"""Sprint 3 (S3.2): Time-Weighted Conformal (V3), ACI (V4), and County-Cluster Bootstrap."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from scripts.pretest_parquet import resolve_pretest_parquet
from scripts.phase3_conformal_static import (
    ALLOWED_SPLITS,
    M2_CAL_PATH,
    M2_VAL_PATH,
    MASTER_PATH,
    OUT_PREDS_DIR,
    OUT_TABLES_DIR,
    REPO_ROOT,
    TIER_PATH,
    TIERS,
    _predict_sigma_log,
    apply_usd_bounds_and_cap,
    conformal_quantile,
    load_config,
)


S3_1_INTERVALS_PATH = OUT_PREDS_DIR / "s3_1_conformal_intervals.parquet"
S2_OOF_PATH = MASTER_PATH.parents[1] / "phase2_models" / "predictions" / "s2_5_m2_oof_train.parquet"
DEFAULT_HALF_LIFE_DAYS = 365.0
DEFAULT_ACI_GAMMA = 0.01
DEFAULT_BOOTSTRAP_B = 500


def weighted_conformal_quantile(
    scores: np.ndarray,
    weights: np.ndarray,
    alpha: float = 0.10,
) -> float:
    """Compute weighted conformal quantile at level (1 - alpha)."""
    scores_arr = np.asarray(scores, dtype=np.float64)
    weights_arr = np.asarray(weights, dtype=np.float64)
    valid = np.isfinite(scores_arr) & np.isfinite(weights_arr) & (weights_arr > 0.0)
    scores_arr = scores_arr[valid]
    weights_arr = weights_arr[valid]
    if len(scores_arr) == 0:
        raise ValueError("Cannot compute weighted quantile on empty scores.")

    order = np.argsort(scores_arr)
    sorted_scores = scores_arr[order]
    sorted_weights = weights_arr[order]
    cum_weights = np.cumsum(sorted_weights) / np.sum(sorted_weights)
    target = min(1.0, 1.0 - alpha)
    idx = int(np.searchsorted(cum_weights, target, side="left"))
    idx = min(idx, len(sorted_scores) - 1)
    return float(sorted_scores[idx])


def update_aci_alpha(
    alpha_t: float,
    err_t: float,
    alpha: float = 0.10,
    gamma: float = DEFAULT_ACI_GAMMA,
    alpha_min: float = 0.01,
    alpha_max: float = 0.30,
) -> float:
    """Update ACI alpha_t using matured feedback error err_t in {0, 1}."""
    next_alpha = alpha_t + gamma * (alpha - err_t)
    return float(np.clip(next_alpha, alpha_min, alpha_max))


def run_delayed_v3_v4(
    df: pd.DataFrame,
    q_pooled: float,
    alpha: float = 0.10,
    n_min_stratum: int = 200,
    maturity_days: int = 180,
    half_life_days: float = DEFAULT_HALF_LIFE_DAYS,
    gamma: float = DEFAULT_ACI_GAMMA,
    initial_scores: np.ndarray | None = None,
) -> pd.DataFrame:
    """Run tier-conditional V3/V4; only matured past outcomes can update intervals."""
    if half_life_days <= 0:
        raise ValueError("half_life_days must be positive")
    if not 0.0 <= gamma:
        raise ValueError("gamma must be non-negative")
    work = df.sort_values(["loss_date", "id"]).reset_index(drop=True).copy()
    loss_dates = pd.to_datetime(work["loss_date"]).to_numpy(dtype="datetime64[D]")
    matured_dates = loss_dates + np.timedelta64(maturity_days, "D")

    scores = (
        np.abs(
            work["y_log_core_real"].to_numpy(dtype=np.float64)
            - work["pred_m2_log1p"].to_numpy(dtype=np.float64)
        )
        / work["sigma_log"].to_numpy(dtype=np.float64)
    )
    pred_log = work["pred_m2_log1p"].to_numpy(dtype=np.float64)
    sigma_log = work["sigma_log"].to_numpy(dtype=np.float64)
    limits = work["total_limit_real_2020"].to_numpy(dtype=np.float64)
    y_true_usd = work["core_net_loss_real_2020"].to_numpy(dtype=np.float64)

    n = len(work)
    q_v3 = np.empty(n, dtype=np.float64)
    q_v4 = np.empty(n, dtype=np.float64)
    lambda_decay = math.log(2.0) / half_life_days
    tiers = work["county_tier"].fillna("Sparse").to_numpy(dtype=object)
    seed_scores = np.asarray(initial_scores if initial_scores is not None else [], dtype=np.float64)
    seed_scores = seed_scores[np.isfinite(seed_scores)]
    feedback_covered = np.zeros(n, dtype=bool)
    alpha_by_tier = {tier: alpha for tier in TIERS}
    matured_ptr = 0

    # A claim is predicted before any feedback becoming mature on its loss date is consumed.
    # Update ACI alpha_t once per (date, tier) batch using mean miscoverage so large storm days
    # do not trigger runaway per-claim updates slamming alpha_t into clipping bounds.
    unique_dates, starts, counts = np.unique(loss_dates, return_index=True, return_counts=True)
    for t, start, count in zip(unique_dates, starts, counts):
        batch_errs_by_tier: dict[str, list[float]] = {tier: [] for tier in TIERS}
        while matured_ptr < start and matured_dates[matured_ptr] <= t:
            j = matured_ptr
            tier_j = tiers[j] if tiers[j] in TIERS else "Sparse"
            batch_errs_by_tier[tier_j].append(float(not feedback_covered[j]))
            matured_ptr += 1
        for tier_j, errs in batch_errs_by_tier.items():
            if errs:
                alpha_by_tier[tier_j] = update_aci_alpha(
                    alpha_by_tier[tier_j], float(np.mean(errs)), alpha=alpha, gamma=gamma
                )

        end = start + count
        history = np.arange(matured_ptr, dtype=int)
        hist_scores = scores[history] if len(history) else seed_scores
        day_tiers = tiers[start:end]
        for tier_i in TIERS:
            row_idx = np.arange(start, end)[day_tiers == tier_i]
            if not len(row_idx):
                continue
            tier_history = history[tiers[history] == tier_i] if len(history) else np.array([], dtype=int)

            # Under-supported tiers explicitly back off to pooled past-only history.
            if len(tier_history) >= n_min_stratum:
                v3_scores = scores[tier_history]
                v3_dates = loss_dates[tier_history]
                weights = np.exp(-lambda_decay * (t - v3_dates).astype(np.float64))
                qt_v3 = weighted_conformal_quantile(v3_scores, weights, alpha=alpha)
                qt_v4 = conformal_quantile(scores[tier_history], alpha=alpha_by_tier[tier_i])
            elif len(hist_scores) >= n_min_stratum:
                hist_dates = loss_dates[history]
                weights = (np.exp(-lambda_decay * (t - hist_dates).astype(np.float64))
                           if len(history) else np.ones(len(seed_scores), dtype=np.float64))
                qt_v3 = weighted_conformal_quantile(hist_scores, weights, alpha=alpha)
                qt_v4 = conformal_quantile(hist_scores, alpha=alpha_by_tier[tier_i])
            elif len(seed_scores):
                qt_v3 = weighted_conformal_quantile(seed_scores, np.ones(len(seed_scores)), alpha=alpha)
                qt_v4 = conformal_quantile(seed_scores, alpha=alpha_by_tier[tier_i])
            else:
                qt_v3 = qt_v4 = float(q_pooled)

            q_v3[row_idx] = qt_v3
            q_v4[row_idx] = qt_v4
            hw = qt_v4 * sigma_log[row_idx]
            lo, hi = apply_usd_bounds_and_cap(
                pred_log[row_idx] - hw, pred_log[row_idx] + hw, limits[row_idx]
            )
            feedback_covered[row_idx] = (y_true_usd[row_idx] >= lo) & (y_true_usd[row_idx] <= hi)

    out_frames: list[pd.DataFrame] = []
    for method_name, q_arr in (("TimeWeighted_V3", q_v3), ("ACI_V4", q_v4)):
        hw = q_arr * sigma_log
        lo_usd, hi_usd = apply_usd_bounds_and_cap(pred_log - hw, pred_log + hw, limits)
        cov = (y_true_usd >= lo_usd) & (y_true_usd <= hi_usd)
        out_frames.append(
            pd.DataFrame(
                {
                    "id": work["id"].to_numpy(),
                    "split_4way": work["split_4way"].to_numpy(),
                    "county_fips": work["county_fips"].to_numpy(),
                    "county_tier": work["county_tier"].to_numpy(),
                    "y_true_usd": y_true_usd,
                    "y_pred_usd": work["pred_m2_usd_2020"].to_numpy(dtype=np.float64),
                    "lower_usd": lo_usd,
                    "upper_usd": hi_usd,
                    "covered": cov,
                    "width_usd": hi_usd - lo_usd,
                    "method": method_name,
                    "evaluation_role": "sequential_online_diagnostic_not_independent_test",
                }
            )
        )
    return pd.concat(out_frames, ignore_index=True)


def county_cluster_bootstrap(
    df: pd.DataFrame,
    n_boot: int = DEFAULT_BOOTSTRAP_B,
    seed: int = 42,
) -> dict[str, float]:
    """Compute 95% county-cluster bootstrap CIs for coverage and mean_width_usd."""
    if len(df) == 0:
        return {
            "n_samples": 0,
            "n_counties": 0,
            "coverage": np.nan,
            "coverage_ci_low": np.nan,
            "coverage_ci_high": np.nan,
            "mean_width_usd": np.nan,
            "width_ci_low": np.nan,
            "width_ci_high": np.nan,
        }

    grouped = (
        df.groupby("county_fips", sort=True)
        .agg(
            n=("covered", "size"),
            cov_sum=("covered", "sum"),
            width_sum=("width_usd", "sum"),
        )
        .reset_index()
    )
    n_c = grouped["n"].to_numpy(dtype=np.float64)
    cov_c = grouped["cov_sum"].to_numpy(dtype=np.float64)
    wid_c = grouped["width_sum"].to_numpy(dtype=np.float64)
    n_clusters = len(n_c)

    point_cov = float(np.sum(cov_c) / np.sum(n_c))
    point_wid = float(np.sum(wid_c) / np.sum(n_c))

    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n_clusters, size=(n_boot, n_clusters))
    boot_n = np.sum(n_c[idx], axis=1)
    boot_cov = np.sum(cov_c[idx], axis=1) / boot_n
    boot_wid = np.sum(wid_c[idx], axis=1) / boot_n

    return {
        "n_samples": int(len(df)),
        "n_counties": int(n_clusters),
        "coverage": point_cov,
        "coverage_ci_low": float(np.percentile(boot_cov, 2.5)),
        "coverage_ci_high": float(np.percentile(boot_cov, 97.5)),
        "mean_width_usd": point_wid,
        "width_ci_low": float(np.percentile(boot_wid, 2.5)),
        "width_ci_high": float(np.percentile(boot_wid, 97.5)),
    }


def run_s3_2(n_boot: int = DEFAULT_BOOTSTRAP_B) -> dict[str, Any]:
    """Run S3.2 Time-Weighted (V3), ACI (V4), and County-Cluster Bootstrap."""
    cfg = load_config()
    seed = int(cfg["project"]["seed"])
    nominal_cov = float(cfg["project"]["nominal_coverage"])
    alpha = 1.0 - nominal_cov
    n_min_stratum = int(cfg["project"]["n_min_stratum"])
    maturity_days = int(cfg["project"]["maturity_days"])

    pretest_path = resolve_pretest_parquet(REPO_ROOT, cfg)
    master_all = pd.read_parquet(
        pretest_path, filters=[("split_4way", "in", ["train", "validation", "calibration"])]
    )
    master = master_all[master_all["split_4way"].isin(["validation", "calibration"])].copy()

    preds = pd.concat(
        [pd.read_parquet(M2_CAL_PATH), pd.read_parquet(M2_VAL_PATH)],
        ignore_index=True,
    )[["id", "pred_m2_log1p", "pred_m2_usd_2020"]]
    tiers = pd.read_parquet(TIER_PATH)[["county_fips", "county_tier"]]

    df = master.merge(preds, on="id", how="inner", validate="one_to_one")
    df = df.merge(tiers, on="county_fips", how="left")
    df["county_tier"] = df["county_tier"].fillna("Sparse")
    sigma_log, _ = _predict_sigma_log(df)
    df["sigma_log"] = sigma_log

    cal_df = df[df["split_4way"] == "calibration"]
    cal_scores = (
        np.abs(
            cal_df["y_log_core_real"].to_numpy(dtype=np.float64)
            - cal_df["pred_m2_log1p"].to_numpy(dtype=np.float64)
        )
        / cal_df["sigma_log"].to_numpy(dtype=np.float64)
    )
    # Cold-start scores come only from temporally out-of-fold Train predictions.
    if not S2_OOF_PATH.is_file():
        raise FileNotFoundError(f"Required train-only OOF residual artifact is missing: {S2_OOF_PATH}")
    oof = pd.read_parquet(S2_OOF_PATH)
    train = master_all.loc[master_all["split_4way"].eq("train")].merge(
        oof[["id", "pred_log_oof"]], on="id", how="inner", validate="one_to_one"
    )
    if train.empty or train["id"].duplicated().any():
        raise ValueError("Train OOF predictions are empty or duplicated")
    sigma_oof, _ = _predict_sigma_log(train)
    initial_scores = np.abs(
        train["y_log_core_real"].to_numpy(dtype=np.float64)
        - train["pred_log_oof"].to_numpy(dtype=np.float64)
    ) / sigma_oof
    q_pooled = conformal_quantile(initial_scores, alpha=alpha)

    v3_v4_df = run_delayed_v3_v4(
        df=df,
        q_pooled=q_pooled,
        alpha=alpha,
        n_min_stratum=n_min_stratum,
        maturity_days=maturity_days,
        initial_scores=initial_scores,
    )

    s3_1_df = pd.read_parquet(S3_1_INTERVALS_PATH)
    s3_1_df = s3_1_df.merge(df[["id", "county_fips"]].drop_duplicates(), on="id", how="left")
    all_intervals = pd.concat([s3_1_df, v3_v4_df], ignore_index=True)

    summary_rows: list[dict[str, Any]] = []
    rq1_rows: list[dict[str, Any]] = []
    methods = ("Pooled_V0", "Mondrian_V1", "TimeWeighted_V3", "ACI_V4")

    for method in methods:
        sub_m = all_intervals[
            (all_intervals["method"] == method) & (all_intervals["split_4way"] == "calibration")
        ]
        for tier in ("ALL", *TIERS):
            sub_t = sub_m if tier == "ALL" else sub_m[sub_m["county_tier"] == tier]
            stats = county_cluster_bootstrap(sub_t, n_boot=n_boot, seed=seed)
            summary_rows.append({"method": method, "county_tier": tier, **stats})

            cov_gap = stats["coverage"] - nominal_cov
            rq1_rows.append(
                {
                    "method": method,
                    "county_tier": tier,
                    "coverage": stats["coverage"],
                    "coverage_gap_vs_90": cov_gap,
                    "coverage_ci_low": stats["coverage_ci_low"],
                    "coverage_ci_high": stats["coverage_ci_high"],
                    "mean_width_usd": stats["mean_width_usd"],
                    "ci_contains_nominal_90": bool(
                        stats["coverage_ci_low"] <= nominal_cov <= stats["coverage_ci_high"]
                    ),
                }
            )

    summary_df = pd.DataFrame(summary_rows)
    rq1_df = pd.DataFrame(rq1_rows)
    # Registered primary contrast: paired county-cluster bootstrap, V4 minus V0 in Sparse.
    sparse = all_intervals[
        (all_intervals["split_4way"] == "calibration")
        & (all_intervals["county_tier"] == "Sparse")
        & (all_intervals["method"].isin(["Pooled_V0", "ACI_V4"]))
    ].pivot(index=["id", "county_fips"], columns="method", values="covered").dropna()
    contrast = county_cluster_difference_bootstrap(
        sparse.reset_index().assign(difference=lambda x: x["ACI_V4"].astype(float) - x["Pooled_V0"].astype(float)),
        value_col="difference", n_boot=n_boot, seed=seed,
    ) if not sparse.empty else {"difference": np.nan, "ci_low": np.nan, "ci_high": np.nan, "n_counties": 0}
    rq1_df["evaluation_role"] = "calibration_online_diagnostic_not_independent_rolling_origin"
    rq1_df["registered_primary_comparison"] = False

    OUT_PREDS_DIR.mkdir(parents=True, exist_ok=True)
    OUT_TABLES_DIR.mkdir(parents=True, exist_ok=True)

    intervals_path = OUT_PREDS_DIR / "s3_2_adaptive_intervals.parquet"
    summary_path = OUT_TABLES_DIR / "s3_2_adaptive_summary.csv"
    rq1_path = OUT_TABLES_DIR / "s3_2_rq1_summary.csv"

    v3_v4_df.to_parquet(intervals_path, index=False)
    summary_df.to_csv(summary_path, index=False)
    rq1_df.to_csv(rq1_path, index=False)
    pd.DataFrame([{"contrast": "ACI_V4 - Pooled_V0", "county_tier": "Sparse",
                   "evaluation_role": "calibration_online_diagnostic_not_independent_rolling_origin",
                   **contrast}]).to_csv(
        OUT_TABLES_DIR / "s3_2_calibration_online_contrast_diagnostic.csv", index=False
    )

    print(rq1_df.to_string(index=False))
    return {
        "intervals_path": str(intervals_path),
        "summary_path": str(summary_path),
        "rq1_path": str(rq1_path),
        "primary_contrast": contrast,
        "initial_score_source": str(S2_OOF_PATH),
        "evaluation_note": "Calibration stream is adaptive online diagnostic; rolling-origin dev evaluation is required for independent RQ1 inference.",
    }


def county_cluster_difference_bootstrap(
    df: pd.DataFrame, value_col: str, n_boot: int = DEFAULT_BOOTSTRAP_B, seed: int = 42
) -> dict[str, float]:
    """Bootstrap a mean row-level contrast while resampling counties as clusters."""
    grouped = df.groupby("county_fips", sort=True)[value_col].agg(["sum", "count"])
    if grouped.empty:
        return {"difference": np.nan, "ci_low": np.nan, "ci_high": np.nan, "n_counties": 0}
    sums, counts = grouped["sum"].to_numpy(float), grouped["count"].to_numpy(float)
    point = float(sums.sum() / counts.sum())
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(sums), size=(n_boot, len(sums)))
    boot = sums[idx].sum(axis=1) / counts[idx].sum(axis=1)
    return {"difference": point, "ci_low": float(np.percentile(boot, 2.5)),
            "ci_high": float(np.percentile(boot, 97.5)), "n_counties": int(len(sums))}


if __name__ == "__main__":
    run_s3_2()
