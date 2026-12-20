"""Pre-Test S4.2 risk-coverage calculations; no data loading or Test access."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
import pandas as pd


AUTOMATION_GRID = tuple(np.arange(0.60, 0.851, 0.05).round(2))
STRATEGIES = (
    "Random",
    "Predicted-Loss",
    "CQR USD-width",
    "Dual-confidence",
    "Oracle-Error",
    "Oracle-Serious",
)


def _rank_risk(values: np.ndarray) -> np.ndarray:
    series = pd.Series(values)
    return series.rank(method="average", pct=True).to_numpy(dtype=float)


def _risk_scores(
    frame: pd.DataFrame,
    *,
    seed: int,
    rq2_positive: bool,
    shap_weight: float,
    serious_threshold_usd_2020: float,
) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    ids = frame["id"].astype(str).to_numpy()
    if pd.Series(ids).duplicated().any():
        raise ValueError("Claim IDs must be unique")

    y = frame["core_net_loss_real_2020"].to_numpy(dtype=float)
    pred = frame["pred_usd_2020"].to_numpy(dtype=float)
    width = frame["width_usd_uncapped"].to_numpy(dtype=float)
    if not np.isfinite(y).all() or (y <= 0).any():
        raise ValueError("Targets must be finite and positive")
    if not np.isfinite(pred).all() or (pred < 0).any():
        raise ValueError("Predictions must be finite and nonnegative")
    if not np.isfinite(width).all() or (width < 0).any():
        raise ValueError("Uncapped CQR widths must be finite and nonnegative")

    width_rank = _rank_risk(width)
    predicted_loss_rank = _rank_risk(pred)
    if rq2_positive:
        if "shap_model_local_cosine_instability" not in frame:
            raise ValueError("Positive RQ2 requires the registered SHAP instability input")
        shap = frame["shap_model_local_cosine_instability"].to_numpy(dtype=float)
        if not np.isfinite(shap).all() or (shap < 0).any():
            raise ValueError("SHAP instability must be finite and nonnegative")
        if not np.isfinite(shap_weight) or shap_weight <= 0:
            raise ValueError("Positive RQ2 requires a positive finite locked SHAP weight")
        dual = width_rank + shap_weight * _rank_risk(shap)
        dual_raw = width + shap_weight * shap
    else:
        dual = width_rank.copy()
        dual_raw = width.copy()

    ordered_ids = np.argsort(ids, kind="stable")
    random_values = np.empty(len(frame), dtype=float)
    random_values[ordered_ids] = np.random.default_rng(seed).random(len(frame))
    error = np.abs(y - pred)
    raw = {
        "Random": random_values,
        "Predicted-Loss": pred,
        "CQR USD-width": width,
        "Dual-confidence": dual_raw,
        "Oracle-Error": error,
        "Oracle-Serious": (y >= serious_threshold_usd_2020).astype(float),
    }
    ranked = {
        "Random": random_values,
        "Predicted-Loss": predicted_loss_rank,
        "CQR USD-width": width_rank,
        "Dual-confidence": dual,
        "Oracle-Error": _rank_risk(error),
        "Oracle-Serious": (y >= serious_threshold_usd_2020).astype(float),
    }
    return ranked, raw


def _risk_at_k(
    frame: pd.DataFrame,
    scores: np.ndarray,
    n_keep: int,
    serious_threshold: float,
) -> dict[str, float | int]:
    n = len(frame)
    order = np.lexsort((frame["id"].astype(str).to_numpy(), scores))
    accepted = frame.iloc[order[:n_keep]]
    y = accepted["core_net_loss_real_2020"].to_numpy(dtype=float)
    pred = accepted["pred_usd_2020"].to_numpy(dtype=float)
    abs_error = np.abs(y - pred)
    serious = y >= serious_threshold
    all_y = frame["core_net_loss_real_2020"].to_numpy(dtype=float)
    all_pred = frame["pred_usd_2020"].to_numpy(dtype=float)
    all_serious = all_y >= serious_threshold
    total_serious_error = np.abs(all_y[all_serious] - all_pred[all_serious]).sum()
    accepted_serious_error = abs_error[serious].sum()
    n_serious_all = int(all_serious.sum())
    n_serious_kept = int(serious.sum())

    return {
        "n_claims": n,
        "n_auto_accept": n_keep,
        "automation_rate": n_keep / n,
        "wape_ratio": float(abs_error.sum() / y.sum()) if len(y) else float("nan"),
        "ser_ratio": (
            float(np.mean(abs_error[serious] / y[serious] > 0.50))
            if n_serious_kept
            else float("nan")
        ),
        "serious_share_error_ratio": (
            float(accepted_serious_error / total_serious_error)
            if total_serious_error > 0
            else float("nan")
        ),
        "serious_escalation_recall": (
            float((n_serious_all - n_serious_kept) / n_serious_all)
            if n_serious_all
            else float("nan")
        ),
    }


def evaluate_risk_coverage(
    frame: pd.DataFrame,
    *,
    serious_threshold_usd_2020: float,
    split: str,
    seed: int = 42,
    rq2_positive: bool = False,
    shap_weight: float = 0.0,
    fixed_tau: Mapping[str, float] | None = None,
    automation_grid: Sequence[float] = AUTOMATION_GRID,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute rank-top-k curves and separately locked fixed-tau operating points.

    Only Validation or Calibration data are accepted; Test has no file-loading
    path in this module and is rejected explicitly if supplied.
    """
    if split not in {"validation", "calibration"}:
        raise ValueError("Pre-Test S4.2 accepts only Validation or Calibration")
    if "split_4way" not in frame or set(frame["split_4way"].dropna()) != {split}:
        raise ValueError("S4.2 input must contain exactly the declared pre-Test split")
    if not np.isfinite(serious_threshold_usd_2020) or serious_threshold_usd_2020 <= 0:
        raise ValueError("Serious threshold must be finite and positive")
    if frame.empty:
        raise ValueError("S4.2 input cannot be empty")
    if "id" not in frame:
        raise ValueError("S4.2 input requires claim IDs")

    frame = frame.reset_index(drop=True)
    scores, raw_scores = _risk_scores(
        frame,
        seed=seed,
        rq2_positive=rq2_positive,
        shap_weight=shap_weight,
        serious_threshold_usd_2020=serious_threshold_usd_2020,
    )

    rows = []
    for strategy in STRATEGIES:
        risk = scores[strategy]
        for rate in automation_grid:
            if not 0 < float(rate) < 1:
                raise ValueError("Rank-top-k automation rates must be between zero and one")
            n_keep = int(np.floor(float(rate) * len(frame)))
            rows.append(
                {
                    "strategy": strategy,
                    "split": split,
                    "evaluation_role": "pretest_diagnostic",
                    "target_automation_rate": float(rate),
                    **_risk_at_k(frame, risk, n_keep, serious_threshold_usd_2020),
                }
            )
    rank_metrics = pd.DataFrame(rows)

    if fixed_tau is None:
        fixed_metrics = pd.DataFrame(
            columns=["strategy", "split", "evaluation_role", "tau", "target_automation_rate",
                     "n_claims", "n_auto_accept", "automation_rate", "wape_ratio", "ser_ratio",
                     "serious_share_error_ratio", "serious_escalation_recall"]
        )
    else:
        unknown = set(fixed_tau) - set(STRATEGIES)
        if unknown:
            raise ValueError(f"Unknown fixed-tau strategy: {sorted(unknown)}")
        fixed_rows = []
        for strategy, tau in fixed_tau.items():
            if not np.isfinite(tau):
                raise ValueError(f"Fixed tau must be finite for {strategy}")
            n_keep = int(np.sum(raw_scores[strategy] <= tau))
            fixed_rows.append(
                {
                    "strategy": strategy,
                    "split": split,
                    "evaluation_role": "pretest_diagnostic",
                    "tau": float(tau),
                    "target_automation_rate": np.nan,
                    **_risk_at_k(frame, raw_scores[strategy], n_keep,
                                 serious_threshold_usd_2020),
                }
            )
        fixed_metrics = pd.DataFrame(fixed_rows)

    return rank_metrics, fixed_metrics


def summarize_partial_aurc(rank_metrics: pd.DataFrame) -> pd.DataFrame:
    """Integrate rank-top-k WAPE and SER over the SPEC 60–85% grid."""
    if rank_metrics.empty:
        raise ValueError("Risk-coverage table cannot be empty")
    rows = []
    for (strategy, split), group in rank_metrics.groupby(["strategy", "split"], sort=True):
        group = group.sort_values("target_automation_rate")
        x = group["target_automation_rate"].to_numpy(dtype=float)
        if len(x) != len(AUTOMATION_GRID) or not np.allclose(x, AUTOMATION_GRID):
            raise ValueError("pAURC requires the complete SPEC 60–85% grid in 5-point steps")
        rows.append(
            {
                "strategy": strategy,
                "split": split,
                "evaluation_role": "pretest_diagnostic",
                "pAURC_WAPE": float(np.trapezoid(group.wape_ratio, x) / 0.25),
                "pAURC_SER": float(np.trapezoid(group.ser_ratio, x) / 0.25),
                "pAURC_SeriousShareError": (
                    float(np.trapezoid(group.serious_share_error_ratio, x) / 0.25)
                    if "serious_share_error_ratio" in group
                    else float("nan")
                ),
            }
        )
    return pd.DataFrame(rows)


def county_bootstrap_primary_contrast(
    frame: pd.DataFrame,
    *,
    serious_threshold_usd_2020: float,
    split: str,
    n_boot: int = 500,
    seed: int = 42,
    automation: float = 0.80,
) -> pd.DataFrame:
    """Paired county-cluster bootstrap for CQR-width versus Predicted-Loss."""
    if "county_fips" not in frame or frame["county_fips"].isna().any():
        raise ValueError("County-cluster bootstrap requires non-null county_fips")
    if n_boot < 1 or not 0 < automation < 1:
        raise ValueError("Invalid bootstrap count or automation rate")
    if split not in {"validation", "calibration"}:
        raise ValueError("Pre-Test S4.2 accepts only Validation or Calibration")
    if "split_4way" not in frame or set(frame["split_4way"].dropna()) != {split}:
        raise ValueError("S4.2 input must contain exactly the declared pre-Test split")

    frame = frame.reset_index(drop=True)
    scores, _ = _risk_scores(
        frame,
        seed=seed,
        rq2_positive=False,
        shap_weight=0.0,
        serious_threshold_usd_2020=serious_threshold_usd_2020,
    )
    county_rows = [part.index.to_numpy() for _, part in frame.groupby("county_fips", sort=True)]
    if len(county_rows) < 2:
        raise ValueError("County-cluster bootstrap requires at least two counties")
    rng = np.random.default_rng(seed)
    deltas = []
    for _ in range(n_boot):
        selected = rng.integers(0, len(county_rows), size=len(county_rows))
        indices = np.concatenate([county_rows[index] for index in selected])
        sample = frame.iloc[indices].reset_index(drop=True)
        n_keep = int(np.floor(automation * len(sample)))
        cqr = _risk_at_k(
            sample, scores["CQR USD-width"][indices], n_keep,
            serious_threshold_usd_2020,
        )
        predicted = _risk_at_k(
            sample, scores["Predicted-Loss"][indices], n_keep,
            serious_threshold_usd_2020,
        )
        deltas.append(
            {
                "serious_share_error_ratio_difference_cqr_minus_predicted":
                    cqr["serious_share_error_ratio"] - predicted["serious_share_error_ratio"],
                "wape_ratio_difference_cqr_minus_predicted":
                    cqr["wape_ratio"] - predicted["wape_ratio"],
                "ser_ratio_difference_cqr_minus_predicted":
                    cqr["ser_ratio"] - predicted["ser_ratio"],
            }
        )
    delta_frame = pd.DataFrame(deltas)
    return pd.DataFrame(
        [{
            "split": split,
            "evaluation_role": "pretest_diagnostic",
            "automation_rate": automation,
            "n_boot": n_boot,
            "seed": seed,
            "n_counties": len(county_rows),
            "serious_share_error_ratio_difference_mean": float(
                np.nanmean(delta_frame["serious_share_error_ratio_difference_cqr_minus_predicted"])
            ),
            **{
                f"{metric}_ci_{bound}": float(
                    np.nanpercentile(delta_frame[metric], percentile)
                )
                for metric in delta_frame.columns
                for bound, percentile in (("lower", 2.5), ("upper", 97.5))
            },
        }]
    )
