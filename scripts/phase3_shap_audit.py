"""Sprint 3.4: Validation-only stability, partial association, and routing audit."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import rankdata, spearmanr
from sklearn.model_selection import GroupKFold


ROOT = Path(__file__).resolve().parents[1]
SHAP_PATH = ROOT / "output/phase3_conformal_shap/predictions/s3_3_shap_validation_by_claim.parquet"
CONFORMAL_CQR_PATH = ROOT / "output/phase3_conformal_shap/predictions/fold2_dev_2020_cqr_intervals.parquet"
M2_VAL_PATH = ROOT / "output/phase2_models/predictions/m2_validation.parquet"
Q90_PATH = ROOT / "output/phase2_models/tables/s2_1_fit_constants.json"
OUT = ROOT / "output/phase3_conformal_shap"
COVERAGE_GRID = np.array([0.60, 0.65, 0.70, 0.75, 0.80, 0.85])
W_GRID = (0.0, 0.25, 0.5, 1.0, 2.0)


def _partial_spearman(y: np.ndarray, x: np.ndarray, controls: pd.DataFrame) -> float:
    """Spearman partial correlation using rank residualization and tier fixed effects."""
    yr, xr = rankdata(y), rankdata(x)
    nuisance = pd.get_dummies(controls, columns=["county_tier"], drop_first=True, dtype=float)
    z = np.column_stack([np.ones(len(nuisance)), nuisance.to_numpy(dtype=float)])
    yr_res = yr - z @ np.linalg.lstsq(z, yr, rcond=None)[0]
    xr_res = xr - z @ np.linalg.lstsq(z, xr, rcond=None)[0]
    if np.std(yr_res) == 0 or np.std(xr_res) == 0:
        return float("nan")
    return float(np.corrcoef(yr_res, xr_res)[0, 1])


def _risk_at_coverage(df: pd.DataFrame, score: np.ndarray, coverage: float,
                      serious_threshold: float) -> dict[str, float]:
    n_keep = max(1, int(np.floor(coverage * len(df))))
    order = np.lexsort((df.id.astype(str).to_numpy(), score))
    accepted = df.iloc[order[:n_keep]]
    y_usd = accepted.core_net_loss_real_2020.to_numpy()
    pred_col = "pred_m2_usd_2020" if "pred_m2_usd_2020" in df.columns else "pred_usd_ensemble_mean"
    pred_usd = accepted[pred_col].to_numpy()
    abs_usd_err = np.abs(y_usd - pred_usd)
    serious = y_usd >= serious_threshold
    serious_all = df.core_net_loss_real_2020.to_numpy() >= serious_threshold
    all_serious_error = np.abs(df.core_net_loss_real_2020.to_numpy()[serious_all]
                               - df[pred_col].to_numpy()[serious_all]).sum()
    accepted_serious_error = abs_usd_err[serious].sum()
    return {
        "automation": float(n_keep / len(df)),
        "wape": float(abs_usd_err.sum() / max(y_usd.sum(), 1e-12)),
        "ser": float(np.mean(abs_usd_err[serious] / np.maximum(y_usd[serious], 1e-12) > 0.5)) if serious.any() else float("nan"),
        "serious_share_error": float(accepted_serious_error / all_serious_error) if all_serious_error > 0 else float("nan"),
        "serious_escalation_recall": float(1.0 - accepted.core_net_loss_real_2020.ge(serious_threshold).sum()
                                               / max(df.core_net_loss_real_2020.ge(serious_threshold).sum(), 1)),
    }


def _partial_aurc(df: pd.DataFrame, score: np.ndarray, serious_threshold: float) -> dict[str, float]:
    rows = [_risk_at_coverage(df, score, c, serious_threshold) for c in COVERAGE_GRID]
    curve = pd.DataFrame(rows)
    norm = COVERAGE_GRID[-1] - COVERAGE_GRID[0]
    return {
        "pAURC_WAPE": float(np.trapezoid(curve.wape, COVERAGE_GRID) / norm),
        "pAURC_SER": float(np.trapezoid(curve.ser.fillna(0), COVERAGE_GRID) / norm),
        "pAURC_SeriousShareError": float(np.trapezoid(curve.serious_share_error, COVERAGE_GRID) / norm),
    }


def _rank_score(values: np.ndarray | pd.Series) -> np.ndarray:
    arr = np.asarray(values, dtype=float)
    return (rankdata(arr, method="average") - 1.0) / max(len(arr) - 1, 1)


def _county_bootstrap(df: pd.DataFrame, weight: float, n_boot: int = 500, seed: int = 42) -> dict[str, float]:
    """Paired county-cluster bootstrap for partial-association and pAURC contrasts."""
    work = df.reset_index(drop=True)
    county_groups = [part.index.to_numpy() for _, part in work.groupby("county_fips", sort=True)]
    rng = np.random.default_rng(seed)
    shap_rho, ensemble_rho, wape_diff, ser_diff, sse_diff = [], [], [], [], []
    q90 = float(json.loads(Q90_PATH.read_text(encoding="utf-8"))["q90_train"]["value"])
    for _ in range(n_boot):
        selected = rng.integers(0, len(county_groups), size=len(county_groups))
        indices = np.concatenate([county_groups[i] for i in selected])
        sample = work.iloc[indices].reset_index(drop=True)
        nuisance = sample[["pred_log_ensemble_mean", "county_tier"]]
        shap_rho.append(_partial_spearman(sample.log_absolute_error.to_numpy(),
                                           sample.shap_model_local_cosine_instability.to_numpy(), nuisance))
        ensemble_rho.append(_partial_spearman(sample.log_absolute_error.to_numpy(),
                                               sample.ensemble_prediction_variance.to_numpy(), nuisance))
        # Compute rank transforms inside the bootstrap resample to avoid leakage.
        local_width = _rank_score(sample.width_usd_uncapped)
        local_shap = _rank_score(sample.shap_model_local_cosine_instability)
        base = _partial_aurc(sample, local_width, q90)
        plus = _partial_aurc(sample, local_width + weight * local_shap, q90)
        wape_diff.append(plus["pAURC_WAPE"] - base["pAURC_WAPE"])
        ser_diff.append(plus["pAURC_SER"] - base["pAURC_SER"])
        sse_diff.append(plus["pAURC_SeriousShareError"] - base["pAURC_SeriousShareError"])
    rho_diff = np.asarray(shap_rho) - np.asarray(ensemble_rho)
    return {
        "n_boot": n_boot,
        "rho_shap_minus_ensemble_ci_low": float(np.nanpercentile(rho_diff, 2.5)),
        "rho_shap_minus_ensemble_ci_high": float(np.nanpercentile(rho_diff, 97.5)),
        "pAURC_WAPE_shap_minus_width_ci_low": float(np.nanpercentile(wape_diff, 2.5)),
        "pAURC_WAPE_shap_minus_width_ci_high": float(np.nanpercentile(wape_diff, 97.5)),
        "pAURC_SER_shap_minus_width_ci_low": float(np.nanpercentile(ser_diff, 2.5)),
        "pAURC_SER_shap_minus_width_ci_high": float(np.nanpercentile(ser_diff, 97.5)),
        "pAURC_SeriousShareError_shap_minus_width_ci_low": float(np.nanpercentile(sse_diff, 2.5)),
        "pAURC_SeriousShareError_shap_minus_width_ci_high": float(np.nanpercentile(sse_diff, 97.5)),
        "n_counties": int(len(county_groups)),
    }


def run_s3_4() -> dict:
    shap_rows = pd.read_parquet(SHAP_PATH)
    intervals = pd.read_parquet(CONFORMAL_CQR_PATH)
    if set(shap_rows.split_4way) != {"validation"}:
        raise ValueError("S3.4 input must be Validation only")
    if set(intervals.method) != {"V2"} or set(intervals.yearOfLoss) != {2020}:
        raise ValueError("S3.4 requires causal Fold 2 Dev (2020) V2 Mondrian CQR intervals")
    widths = intervals[["id", "width_usd_uncapped"]].copy()
    m2_val = pd.read_parquet(M2_VAL_PATH, columns=["id", "pred_m2_usd_2020"])
    df = shap_rows.merge(widths, on="id", validate="one_to_one").merge(
        m2_val, on="id", validate="one_to_one"
    ).reset_index(drop=True)
    if len(df) != len(shap_rows) or df.county_fips.isna().any():
        raise ValueError("Missing causal V2 CQR widths or county clusters")

    controls = df[["pred_log_ensemble_mean", "county_tier"]].copy()
    bg_subset = df.loc[df.shap_bg_local_cosine_instability.notna()]
    metrics = {
        "shap_model_partial_spearman_log_error": _partial_spearman(
            df.log_absolute_error.to_numpy(), df.shap_model_local_cosine_instability.to_numpy(), controls),
        "ensemble_variance_partial_spearman_log_error": _partial_spearman(
            df.log_absolute_error.to_numpy(), df.ensemble_prediction_variance.to_numpy(), controls),
        "shap_bg_partial_spearman_log_error": _partial_spearman(
            bg_subset.log_absolute_error.to_numpy(), bg_subset.shap_bg_local_cosine_instability.to_numpy(),
            bg_subset[["pred_log_ensemble_mean", "county_tier"]]),
        "shap_model_vs_ensemble_spearman": float(spearmanr(
            df.shap_model_local_cosine_instability, df.ensemble_prediction_variance).statistic),
        "shap_model_vs_ensemble_partial_spearman": float(_partial_spearman(
            df.shap_model_local_cosine_instability.to_numpy(),
            df.ensemble_prediction_variance.to_numpy(),
            controls,
        )),
    }

    q90 = float(json.loads(Q90_PATH.read_text(encoding="utf-8"))["q90_train"]["value"])
    groups = df.county_fips.astype(str).to_numpy()
    splitter = GroupKFold(n_splits=5)
    fold_rows = []
    chosen_weights = []
    for fold, (tr, te) in enumerate(splitter.split(df, groups=groups), start=1):
        train = df.iloc[tr].reset_index(drop=True)
        test = df.iloc[te].reset_index(drop=True)
        # Rank strictly within each fold to avoid train/test rank leakage.
        w_tr = _rank_score(train.width_usd_uncapped)
        s_tr = _rank_score(train.shap_model_local_cosine_instability)
        w_te = _rank_score(test.width_usd_uncapped)
        s_te = _rank_score(test.shap_model_local_cosine_instability)
        candidate_scores = {}
        for w in W_GRID:
            sc_train = w_tr + w * s_tr
            candidate_scores[w] = _partial_aurc(train, sc_train, q90)["pAURC_WAPE"]
        w = min(candidate_scores, key=lambda candidate: (candidate_scores[candidate], candidate))
        chosen_weights.append(w)
        baseline = _partial_aurc(test, w_te, q90)
        combined = _partial_aurc(test, w_te + w * s_te, q90)
        for ranking, result in (("conformal_width_only", baseline), ("conformal_width_plus_SHAP", combined)):
            fold_rows.append({"fold": fold, "ranking": ranking, "selected_w": w, **result,
                              "n_validation": len(test), "n_counties": test.county_fips.nunique()})

    fold_df = pd.DataFrame(fold_rows)
    means = fold_df.groupby("ranking", sort=True)[["pAURC_WAPE", "pAURC_SER", "pAURC_SeriousShareError"]].mean()
    shap_improves = bool(means.loc["conformal_width_plus_SHAP", "pAURC_WAPE"] < means.loc["conformal_width_only", "pAURC_WAPE"])
    candidate_weight = float(np.median(chosen_weights))
    bootstrap = _county_bootstrap(df, candidate_weight)
    shap_beats_variance = bool(
        np.isfinite(metrics["shap_model_partial_spearman_log_error"])
        and np.isfinite(metrics["ensemble_variance_partial_spearman_log_error"])
        and bootstrap["rho_shap_minus_ensemble_ci_low"] > 0
    )
    shap_improves = bool(shap_improves and bootstrap["pAURC_WAPE_shap_minus_width_ci_high"] < 0)
    cqr_baseline_available = True
    rq2_positive = shap_improves and shap_beats_variance and cqr_baseline_available
    selected_w = candidate_weight if rq2_positive else 0.0
    formal_conclusion = (
        "positive_retain_shap_in_routing"
        if rq2_positive
        else "negative_drop_shap_from_routing"
    )
    decision = {
        "hypothesis": "SHAP_model has no information beyond ensemble variance",
        "shap_improves_width_only_pAURC_WAPE_out_of_county": shap_improves,
        "shap_partial_association_exceeds_ensemble_variance": shap_beats_variance,
        "registered_cqr_baseline_available": cqr_baseline_available,
        "cqr_baseline_source": str(CONFORMAL_CQR_PATH.relative_to(ROOT).as_posix()),
        "causal_fold2_dev_2020_no_future_cal_leakage": True,
        "rq2_positive": rq2_positive,
        "formal_conclusion": formal_conclusion,
        "test_release_ready": False,
        "retain_shap_in_routing": rq2_positive,
        "locked_w_for_s4_1": selected_w,
        "selection_method": "5-fold GroupKFold by county; within-fold rank scoring; w grid selected on training counties and scored on held-out counties",
        "caveat": "Uses causal Fold 2 Dev (2020) V2 Mondrian CQR (fit 2015-2018, cal 2019). Independent Test remains unopened.",
    }

    table_dir = OUT / "tables"
    table_dir.mkdir(parents=True, exist_ok=True)
    fold_path = table_dir / "s3_4_rq2_groupcv_metrics.csv"
    summary_path = table_dir / "s3_4_rq2_associations.csv"
    decision_path = table_dir / "s3_4_rq2_decision.json"
    fold_df.to_csv(fold_path, index=False)
    pd.DataFrame([metrics]).to_csv(summary_path, index=False)
    decision_path.write_text(json.dumps({**decision, "associations": metrics, "county_bootstrap": bootstrap,
                                        "groupcv_mean_metrics": means.to_dict(),
                                        "fold_selected_w": chosen_weights,
                                        "validation_rows": len(df),
                                        "validation_counties": int(df.county_fips.nunique()),
                                        "split": "validation"}, indent=2, sort_keys=True), encoding="utf-8")
    return {"decision": decision, "associations": metrics, "groupcv_mean_metrics": means.to_dict(),
            "paths": [str(fold_path), str(summary_path), str(decision_path)]}


if __name__ == "__main__":
    print(run_s3_4())
