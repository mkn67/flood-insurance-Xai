"""Sprint 3 (S3.2): Time-Weighted Conformal (V3), ACI (V4), and County-Cluster Bootstrap."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from scripts.phase3_conformal_static import (
    ALLOWED_SPLITS,
    M2_CAL_PATH,
    M2_VAL_PATH,
    MASTER_PATH,
    OUT_PREDS_DIR,
    OUT_TABLES_DIR,
    TIER_PATH,
    TIERS,
    _predict_sigma_log,
    apply_usd_bounds_and_cap,
    conformal_quantile,
    load_config,
)


S3_1_INTERVALS_PATH = OUT_PREDS_DIR / "s3_1_conformal_intervals.parquet"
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
) -> pd.DataFrame:
    """Run V3 (Time-Weighted) and V4 (ACI) sequentially with strict 180-day delayed feedback."""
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
    alpha_v4_hist = np.empty(n, dtype=np.float64)
    v4_covered_hist = np.empty(n, dtype=bool)

    lambda_decay = math.log(2.0) / half_life_days
    alpha_t = alpha
    matured_ptr = 0

    unique_dates, start_idx, counts = np.unique(loss_dates, return_index=True, return_counts=True)
    for t, s_idx, cnt in zip(unique_dates, start_idx, counts):
        batch_start = matured_ptr
        while matured_ptr < s_idx and matured_dates[matured_ptr] <= t:
            matured_ptr += 1
        if matured_ptr > batch_start:
            batch_err = 1.0 - np.mean(v4_covered_hist[batch_start:matured_ptr].astype(np.float64))
            alpha_t = update_aci_alpha(alpha_t, float(batch_err), alpha=alpha, gamma=gamma)

        e_idx = s_idx + cnt
        if matured_ptr < n_min_stratum:
            qt_v3 = q_pooled
            qt_v4 = q_pooled
        else:
            m_scores = scores[:matured_ptr]
            age_days = (t - loss_dates[:matured_ptr]).astype(np.float64)
            weights = np.exp(-lambda_decay * age_days)
            qt_v3 = weighted_conformal_quantile(m_scores, weights, alpha=alpha)
            qt_v4 = conformal_quantile(m_scores, alpha=alpha_t)

        q_v3[s_idx:e_idx] = qt_v3
        q_v4[s_idx:e_idx] = qt_v4
        alpha_v4_hist[s_idx:e_idx] = alpha_t

        hw_v4 = qt_v4 * sigma_log[s_idx:e_idx]
        lo_v4, hi_v4 = apply_usd_bounds_and_cap(
            pred_log[s_idx:e_idx] - hw_v4,
            pred_log[s_idx:e_idx] + hw_v4,
            limits[s_idx:e_idx],
        )
        v4_covered_hist[s_idx:e_idx] = (y_true_usd[s_idx:e_idx] >= lo_v4) & (
            y_true_usd[s_idx:e_idx] <= hi_v4
        )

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

    master = pd.read_parquet(MASTER_PATH)
    master = master[master["split_4way"].isin(["validation", "calibration"])].copy()
    if (master["split_4way"] == "test").any():
        raise RuntimeError("Anti-leakage violation: test split detected.")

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
    q_pooled = conformal_quantile(cal_scores, alpha=alpha)

    v3_v4_df = run_delayed_v3_v4(
        df=df,
        q_pooled=q_pooled,
        alpha=alpha,
        n_min_stratum=n_min_stratum,
        maturity_days=maturity_days,
    )

    s3_1_df = pd.read_parquet(S3_1_INTERVALS_PATH)
    s3_1_df = s3_1_df.merge(df[["id", "county_fips"]].drop_duplicates(), on="id", how="left")
    all_intervals = pd.concat([s3_1_df, v3_v4_df], ignore_index=True)

    summary_rows: list[dict[str, Any]] = []
    rq1_rows: list[dict[str, Any]] = []
    methods = ("Pooled_V1", "Mondrian_V2", "TimeWeighted_V3", "ACI_V4")

    for method in methods:
        sub_m = all_intervals[
            (all_intervals["method"] == method) & (all_intervals["split_4way"] == "calibration")
        ]
        for tier in ("ALL", *TIERS):
            sub_t = sub_m if tier == "ALL" else sub_m[sub_m["county_tier"] == tier]
            stats = county_cluster_bootstrap(sub_t, n_boot=n_boot, seed=seed)
            summary_rows.append({"method": method, "county_tier": tier, **stats})

            cov_gap = stats["coverage"] - nominal_cov
            meets_target = bool(stats["coverage_ci_high"] >= nominal_cov)
            rq1_rows.append(
                {
                    "method": method,
                    "county_tier": tier,
                    "coverage": stats["coverage"],
                    "coverage_gap_vs_90": cov_gap,
                    "coverage_ci_low": stats["coverage_ci_low"],
                    "coverage_ci_high": stats["coverage_ci_high"],
                    "mean_width_usd": stats["mean_width_usd"],
                    "meets_90_target_ci": meets_target,
                }
            )

    summary_df = pd.DataFrame(summary_rows)
    rq1_df = pd.DataFrame(rq1_rows)

    OUT_PREDS_DIR.mkdir(parents=True, exist_ok=True)
    OUT_TABLES_DIR.mkdir(parents=True, exist_ok=True)

    intervals_path = OUT_PREDS_DIR / "s3_2_adaptive_intervals.parquet"
    summary_path = OUT_TABLES_DIR / "s3_2_adaptive_summary.csv"
    rq1_path = OUT_TABLES_DIR / "s3_2_rq1_summary.csv"

    v3_v4_df.to_parquet(intervals_path, index=False)
    summary_df.to_csv(summary_path, index=False)
    rq1_df.to_csv(rq1_path, index=False)

    print(rq1_df.to_string(index=False))
    return {
        "intervals_path": str(intervals_path),
        "summary_path": str(summary_path),
        "rq1_path": str(rq1_path),
    }


if __name__ == "__main__":
    run_s3_2()
