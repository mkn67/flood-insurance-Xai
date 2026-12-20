"""Sprint 3 (S3.1): Pooled (V0) and Mondrian (V1) Split Conformal Prediction."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import yaml

from scripts.pretest_parquet import resolve_pretest_parquet


REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO_ROOT / "configs" / "config.yaml"
MASTER_PATH = REPO_ROOT / "output" / "data" / "flood_master_clean.parquet"
M2_CAL_PATH = REPO_ROOT / "output" / "phase2_models" / "predictions" / "m2_calibration.parquet"
M2_VAL_PATH = REPO_ROOT / "output" / "phase2_models" / "predictions" / "m2_validation.parquet"
TIER_PATH = REPO_ROOT / "output" / "phase2_models" / "tables" / "county_tier_train.parquet"
SIGMA_BUNDLE_PATH = REPO_ROOT / "output" / "phase2_models" / "models" / "s2_5_sigma_bundle.joblib"

OUT_DIR = REPO_ROOT / "output" / "phase3_conformal_shap"
OUT_TABLES_DIR = OUT_DIR / "tables"
OUT_PREDS_DIR = OUT_DIR / "predictions"

ALLOWED_SPLITS = ("train", "validation", "calibration")
TIERS = ("Dense", "Moderate", "Sparse")
METHODS = {"Pooled_V0": "Pooled_V0", "Mondrian_V1": "Mondrian_V1"}


def load_config(config_path: Path = CONFIG_PATH) -> dict[str, Any]:
    """Load frozen project configuration from YAML."""
    with config_path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def conformal_quantile(scores: np.ndarray, alpha: float = 0.10) -> float:
    """Compute finite-sample split conformal quantile: ceil((n+1)*(1-alpha))/n."""
    scores_arr = np.asarray(scores, dtype=np.float64)
    scores_arr = scores_arr[np.isfinite(scores_arr)]
    n = len(scores_arr)
    if n == 0:
        raise ValueError("Cannot compute conformal quantile on empty scores.")
    k = min(n, math.ceil((n + 1) * (1.0 - alpha)))
    return float(np.sort(scores_arr)[k - 1])


def fit_pooled_and_mondrian(
    cal_scores: np.ndarray,
    cal_tiers: np.ndarray,
    alpha: float = 0.10,
    n_min_stratum: int = 200,
) -> tuple[float, dict[str, dict[str, Any]]]:
    """Fit Pooled (V1) and Mondrian (V2) quantiles with small-stratum fallback."""
    q_pooled = conformal_quantile(cal_scores, alpha=alpha)
    mondrian_info: dict[str, dict[str, Any]] = {}
    tiers_arr = np.asarray(cal_tiers, dtype=object)

    for tier in TIERS:
        mask = tiers_arr == tier
        n_tier = int(np.sum(mask))
        if n_tier < n_min_stratum:
            mondrian_info[tier] = {
                "quantile": q_pooled,
                "n_cal": n_tier,
                "used_fallback": True,
            }
        else:
            q_tier = conformal_quantile(cal_scores[mask], alpha=alpha)
            mondrian_info[tier] = {
                "quantile": q_tier,
                "n_cal": n_tier,
                "used_fallback": False,
            }
    return q_pooled, mondrian_info


def apply_usd_bounds_and_cap(
    lower_log: np.ndarray,
    upper_log: np.ndarray,
    total_limit_real_2020: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Invert log1p bounds to USD 2020, enforce >= 0, and cap at positive policy limit."""
    lower_usd = np.maximum(np.expm1(lower_log), 0.0)
    upper_usd = np.maximum(np.expm1(upper_log), 0.0)

    limits = np.asarray(total_limit_real_2020, dtype=np.float64)
    pos_limit_mask = np.isfinite(limits) & (limits > 0.0)
    upper_usd = np.where(pos_limit_mask, np.minimum(upper_usd, limits), upper_usd)
    upper_usd = np.maximum(upper_usd, lower_usd)
    return lower_usd, upper_usd


def _predict_sigma_log(df_master: pd.DataFrame) -> tuple[np.ndarray, str]:
    """Predict sigma_log using S2.5 bundle (inverting log1p with expm1); fallback to 1.0 if unavailable."""
    if not SIGMA_BUNDLE_PATH.exists():
        return np.ones(len(df_master), dtype=np.float64), "absolute_log_residual_fallback"

    try:
        bundle = joblib.load(SIGMA_BUNDLE_PATH)
        features = bundle["features"]
        preprocessor = bundle["preprocessor"]
        model = bundle["model"]
        floor_log = float(bundle.get("floor_log", 1e-4))
        x_trans = preprocessor.transform(df_master[["split_4way", *features]])
        raw = np.expm1(np.asarray(model.predict(x_trans), dtype=np.float64))
        if not np.all(np.isfinite(raw)):
            raise ValueError("Non-finite sigma predictions.")
        sigma = np.maximum(raw, floor_log)
        return sigma, "normalized_sigma_log"
    except Exception:
        return np.ones(len(df_master), dtype=np.float64), "absolute_log_residual_fallback"


def _build_intervals_df(
    df: pd.DataFrame,
    quantiles: np.ndarray,
    method: str,
) -> pd.DataFrame:
    """Construct conformal interval dataframe for a given method and per-row quantiles."""
    half_width_log = quantiles * df["sigma_log"].to_numpy(dtype=np.float64)
    pred_log = df["pred_m2_log1p"].to_numpy(dtype=np.float64)
    lower_log = pred_log - half_width_log
    upper_log = pred_log + half_width_log

    lower_usd, upper_usd = apply_usd_bounds_and_cap(
        lower_log=lower_log,
        upper_log=upper_log,
        total_limit_real_2020=df["total_limit_real_2020"].to_numpy(dtype=np.float64),
    )
    upper_uncapped_usd = np.maximum(np.expm1(upper_log), 0.0)
    width_usd_uncapped = upper_uncapped_usd - lower_usd
    y_true_usd = df["core_net_loss_real_2020"].to_numpy(dtype=np.float64)
    covered = (y_true_usd >= lower_usd) & (y_true_usd <= upper_usd)
    width_usd = upper_usd - lower_usd

    return pd.DataFrame(
        {
            "id": df["id"].to_numpy(),
            "split_4way": df["split_4way"].to_numpy(),
            "county_tier": df["county_tier"].to_numpy(),
            "y_true_usd": y_true_usd,
            "y_pred_usd": df["pred_m2_usd_2020"].to_numpy(dtype=np.float64),
            "lower_usd": lower_usd,
            "upper_usd": upper_usd,
            "covered": covered,
            "width_usd": width_usd,
            "width_usd_uncapped": width_usd_uncapped,
            "method": method,
        }
    )


def _summarize_intervals(
    intervals_df: pd.DataFrame,
    q_pooled: float,
    mondrian_info: dict[str, dict[str, Any]],
) -> pd.DataFrame:
    """Summarize coverage and width by split, method, and county_tier."""
    rows: list[dict[str, Any]] = []
    for split_name in ("calibration", "validation"):
        sub_split = intervals_df[intervals_df["split_4way"] == split_name]
        for method in ("Pooled_V0", "Mondrian_V1"):
            sub_m = sub_split[sub_split["method"] == method]
            if method == "Pooled_V0":
                rows.append(
                    {
                        "split_4way": split_name,
                        "method": method,
                        "county_tier": "ALL",
                        "n_samples": int(len(sub_m)),
                        "coverage": float(sub_m["covered"].mean()),
                        "mean_width_usd": float(sub_m["width_usd"].mean()),
                        "median_width_usd": float(sub_m["width_usd"].median()),
                        "quantile": q_pooled,
                        "used_fallback": False,
                    }
                )
            for tier in TIERS:
                sub_t = sub_m[sub_m["county_tier"] == tier]
                q_val = q_pooled if method == "Pooled_V0" else mondrian_info[tier]["quantile"]
                fb_val = False if method == "Pooled_V0" else mondrian_info[tier]["used_fallback"]
                rows.append(
                    {
                        "split_4way": split_name,
                        "method": method,
                        "county_tier": tier,
                        "n_samples": int(len(sub_t)),
                        "coverage": float(sub_t["covered"].mean()) if len(sub_t) > 0 else np.nan,
                        "mean_width_usd": float(sub_t["width_usd"].mean()) if len(sub_t) > 0 else np.nan,
                        "median_width_usd": float(sub_t["width_usd"].median()) if len(sub_t) > 0 else np.nan,
                        "quantile": float(q_val),
                        "used_fallback": bool(fb_val),
                    }
                )
    return pd.DataFrame(rows)


def run_s3_1() -> dict[str, Any]:
    """Run S3.1 Pooled (V1) and Mondrian (V2) Conformal Prediction."""
    cfg = load_config()
    alpha = 1.0 - float(cfg["project"]["nominal_coverage"])
    n_min_stratum = int(cfg["project"]["n_min_stratum"])

    pretest_path = resolve_pretest_parquet(REPO_ROOT, cfg)
    master = pd.read_parquet(
        pretest_path, filters=[("split_4way", "in", ["validation", "calibration"])]
    )

    preds = pd.concat(
        [pd.read_parquet(M2_CAL_PATH), pd.read_parquet(M2_VAL_PATH)],
        ignore_index=True,
    )
    preds = preds[["id", "pred_m2_log1p", "pred_m2_usd_2020"]]

    tiers = pd.read_parquet(TIER_PATH)[["county_fips", "county_tier"]]
    df = master.merge(preds, on="id", how="inner", validate="one_to_one")
    df = df.merge(tiers, on="county_fips", how="left")
    df["county_tier"] = df["county_tier"].fillna("Sparse")

    sigma_log, score_mode = _predict_sigma_log(df)
    df["sigma_log"] = sigma_log

    cal_df = df[df["split_4way"] == "calibration"].copy()
    cal_scores = np.abs(
        cal_df["y_log_core_real"].to_numpy(dtype=np.float64)
        - cal_df["pred_m2_log1p"].to_numpy(dtype=np.float64)
    ) / cal_df["sigma_log"].to_numpy(dtype=np.float64)

    q_pooled, mondrian_info = fit_pooled_and_mondrian(
        cal_scores=cal_scores,
        cal_tiers=cal_df["county_tier"].to_numpy(),
        alpha=alpha,
        n_min_stratum=n_min_stratum,
    )

    q_pooled_arr = np.full(len(df), q_pooled, dtype=np.float64)
    q_mondrian_arr = df["county_tier"].map(lambda t: mondrian_info[t]["quantile"]).to_numpy(dtype=np.float64)

    intervals_df = pd.concat(
        [
            _build_intervals_df(df, q_pooled_arr, method="Pooled_V0"),
            _build_intervals_df(df, q_mondrian_arr, method="Mondrian_V1"),
        ],
        ignore_index=True,
    )
    summary_df = _summarize_intervals(intervals_df, q_pooled=q_pooled, mondrian_info=mondrian_info)
    # Calibration rows are included only as fit diagnostics, never as independent coverage evidence.
    summary_df["evaluation_role"] = np.where(
        summary_df["split_4way"].eq("calibration"), "fit_diagnostic_not_evaluation", "non_temporal_diagnostic"
    )

    OUT_TABLES_DIR.mkdir(parents=True, exist_ok=True)
    OUT_PREDS_DIR.mkdir(parents=True, exist_ok=True)

    summary_path = OUT_TABLES_DIR / "s3_1_conformal_summary.csv"
    intervals_path = OUT_PREDS_DIR / "s3_1_conformal_intervals.parquet"
    meta_path = OUT_TABLES_DIR / "s3_1_conformal_metadata.json"

    summary_df.to_csv(summary_path, index=False)
    intervals_df.to_parquet(intervals_path, index=False)
    with meta_path.open("w", encoding="utf-8") as f:
        json.dump(
            {
                "score_mode": score_mode,
                "alpha": alpha,
                "n_min_stratum": n_min_stratum,
                "q_pooled": q_pooled,
                "mondrian": mondrian_info,
                "calibration_coverage_is_in_sample": True,
                "validation_is_not_temporal_holdout_for_calibration": True,
                "methods": {"Pooled_V0": "Pooled Split Conformal", "Mondrian_V1": "Mondrian Split Conformal"},
            },
            f,
            indent=2,
        )

    print(summary_df.to_string(index=False))
    return {
        "score_mode": score_mode,
        "q_pooled": q_pooled,
        "mondrian": mondrian_info,
        "summary_path": str(summary_path),
        "intervals_path": str(intervals_path),
    }


if __name__ == "__main__":
    run_s3_1()
