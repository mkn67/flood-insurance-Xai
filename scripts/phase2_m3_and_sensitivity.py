"""Phase 2 (M3 Hybrid OLS+LightGBM & SPEC §11 Sensitivities) on Pre-Test parquet only.

M3 follows SPEC.md §4 Option 1 strictly (Jensen-consistent scale):
  - Fit OLS baseline on log(1 + L_core_real_2020) using Train-only design matrix.
  - Use pred_ols_log1p as init_score for LightGBM objective='regression' learning
    the log1p residual (y_log - init_score).
  - Predict log1p(L) as init_score + residual_model.predict(X), then convert to USD
    with Train-only smearing check (selected on Validation WAPE like M1/M2).

Sensitivities (SPEC.md §11, Pre-Test only):
  - Drop Hurricane Harvey from Train (refit M2 config, evaluate on Validation 2020).
  - RCBAP / policyCount > 1 stratification & exclusion check on Validation 2020.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import duckdb
import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
import statsmodels.api as sm
import yaml

from scripts.phase2_models import (
    S23Preprocessor,
    _m0_design,
    _sql_literal,
    resolve_project_root,
    s2_3_feature_names,
    s2_3_to_usd,
)
from scripts.phase2_validation_audit import serious_error_counts
from scripts.pretest_parquet import resolve_pretest_parquet


M0_NUMERIC = (
    "building_age_at_loss",
    "elevationDifference",
    "baseFloodElevation",
    "lowestFloorElevation",
    "lowestAdjacentGrade",
    "bldg_coverage_real_2020",
    "cont_coverage_real_2020",
)
M0_CATEGORICAL = (
    "ratedFloodZone",
    "occupancyType",
    "obstructionType",
    "crsClassificationCode",
)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def fit_and_predict_m3(
    rows: pd.DataFrame,
    features: tuple[str, ...],
    *,
    seed: int = 42,
    candidates: tuple[int, ...] = (15, 31),
) -> tuple[dict[str, Any], dict[str, pd.DataFrame]]:
    """Jensen-consistent M3: OLS on log1p(L) + LightGBM residual on log1p(L)."""
    split = rows["split_4way"]
    if not set(split).issubset({"train", "validation", "calibration"}):
        raise ValueError("M3 forbids Test or unknown splits")
    train_mask = split.eq("train")
    valid_mask = split.eq("validation")

    y_log = pd.to_numeric(rows["y_log_core_real"], errors="coerce").to_numpy(dtype=float)
    y_usd = pd.to_numeric(rows["core_net_loss_real_2020"], errors="coerce").to_numpy(dtype=float)
    if not np.isfinite(y_log).all() or (y_usd <= 0).any():
        raise ValueError("M3 requires finite positive losses")

    # 1. Fit OLS on log1p(L) on Train only (matching SPEC §4 Option 1 scale).
    x_ols_all = _m0_design(rows, train_mask, M0_NUMERIC, M0_CATEGORICAL)
    ols = sm.OLS(y_log[train_mask], x_ols_all.loc[train_mask]).fit()
    init_all = np.asarray(ols.predict(x_ols_all), dtype=float)
    if not np.isfinite(init_all).all():
        raise RuntimeError("Non-finite OLS init_score for M3")

    # 2. Fit LightGBM residual model on (y_log - init_score) using Train-only preprocessor.
    pre = S23Preprocessor(features).fit(rows.loc[train_mask])
    x_lgb_all = pre.transform(rows)
    resid_train = y_log[train_mask] - init_all[train_mask]
    resid_valid = y_log[valid_mask] - init_all[valid_mask]

    trials = []
    for leaves in candidates:
        estimator = lgb.LGBMRegressor(
            objective="regression",
            n_estimators=1000,
            learning_rate=0.05,
            num_leaves=leaves,
            random_state=seed,
            deterministic=True,
            n_jobs=1,
            verbosity=-1,
        )
        estimator.fit(
            x_lgb_all.loc[train_mask],
            resid_train,
            categorical_feature=list(pre.categories),
            eval_set=[(x_lgb_all.loc[valid_mask], resid_valid)],
            eval_metric="l2",
            callbacks=[lgb.early_stopping(30, verbose=False)],
        )
        best_iter = int(estimator.best_iteration_)
        pred_log_train = init_all[train_mask] + estimator.predict(
            x_lgb_all.loc[train_mask], num_iteration=best_iter
        )
        pred_log_valid = init_all[valid_mask] + estimator.predict(
            x_lgb_all.loc[valid_mask], num_iteration=best_iter
        )
        raw_smear = float(np.mean(np.exp(y_log[train_mask] - pred_log_train)))
        for use_smear in (False, True):
            factor = raw_smear if use_smear else 1.0
            pred_usd_valid = s2_3_to_usd(pred_log_valid, factor)
            wape = float(np.sum(np.abs(y_usd[valid_mask] - pred_usd_valid)) / np.sum(y_usd[valid_mask]))
            trials.append((wape, leaves, use_smear, raw_smear, estimator, best_iter))

    wape, leaves, use_smear, raw_smear, estimator, best_iter = min(
        trials, key=lambda item: (item[0], item[1], item[2])
    )
    smear_factor = raw_smear if use_smear else 1.0
    bundle = {
        "model": estimator,
        "ols_params": ols.params.to_dict(),
        "ols_numeric": M0_NUMERIC,
        "ols_categorical": M0_CATEGORICAL,
        "preprocessor": pre,
        "features": features,
        "smearing_factor": smear_factor,
        "raw_smearing_factor": raw_smear,
        "use_smearing": use_smear,
        "best_iteration": best_iter,
        "num_leaves": leaves,
        "seed": seed,
        "objective": "ols_log1p_plus_lgbm_residual_regression",
        "jensen_scale_rule": "SPEC v5.2 section 4 Option 1: OLS on log(1+L) + LightGBM residual on log(1+L)",
        "selection_metric": "validation_WAPE",
        "validation_wape": wape,
    }

    predictions = {}
    for split_name in ("validation", "calibration"):
        mask = split.eq(split_name)
        if not mask.any():
            continue
        out = rows.loc[mask, ["id", "loss_date", "split_4way", "core_net_loss_real_2020"]].copy()
        pred_log = init_all[mask] + estimator.predict(x_lgb_all.loc[mask], num_iteration=best_iter)
        out["pred_m3_ols_log1p"] = init_all[mask]
        out["pred_m3_log1p"] = pred_log
        out["pred_m3_usd_2020"] = s2_3_to_usd(pred_log, smear_factor)
        predictions[split_name] = out
    return bundle, predictions


def _score_summary(y_usd: np.ndarray, pred_usd: np.ndarray, q90: float) -> dict[str, float]:
    err = np.abs(y_usd - pred_usd)
    serious = y_usd >= q90
    n_ser_err, n_ser, ser = serious_error_counts(
        pd.Series(y_usd), pd.Series(pred_usd), pd.Series(serious)
    )
    return {
        "n": int(len(y_usd)),
        "wape_ratio": float(err.sum() / y_usd.sum()) if y_usd.sum() > 0 else float("nan"),
        "mae_usd_2020": float(err.mean()),
        "n_serious": int(n_ser),
        "n_serious_errors": int(n_ser_err),
        "serious_mae_usd_2020": float(err[serious].mean()) if serious.any() else float("nan"),
        "ser_ratio": float(ser),
    }


def run_m3_and_sensitivities(project_root: Path | None = None) -> dict[str, Any]:
    root = resolve_project_root(project_root)
    config = yaml.safe_load((root / "configs/config.yaml").read_text(encoding="utf-8"))
    pretest = resolve_pretest_parquet(root, config)
    base = root / "output/phase2_models"
    features_m2 = s2_3_feature_names(config, "M2")
    constants = json.loads((base / "tables/s2_1_fit_constants.json").read_text(encoding="utf-8"))
    q90 = float(constants["q90_train"]["value"])
    seed = int(config["project"]["seed"])

    cols = list(
        dict.fromkeys(
            [
                "id",
                "loss_date",
                "yearOfLoss",
                "split_4way",
                "county_fips",
                "eval_flood_event",
                "y_log_core_real",
                "core_net_loss_real_2020",
                *features_m2,
            ]
        )
    )
    select_sql = ", ".join('"' + c.replace('"', '""') + '"' for c in cols)
    with duckdb.connect() as con:
        rows = con.execute(
            f"SELECT {select_sql} FROM read_parquet({_sql_literal(pretest.as_posix())}) "
            "WHERE split_4way IN ('train', 'validation', 'calibration') "
            "ORDER BY loss_date, id"
        ).fetchdf()

    if set(rows["split_4way"]) != {"train", "validation", "calibration"}:
        raise ValueError("Unexpected splits in pretest parquet")

    # --- 1. M3 Hybrid (OLS log1p + LightGBM residual) ---
    m3_bundle, m3_preds = fit_and_predict_m3(rows, features_m2, seed=seed)
    val_m3 = m3_preds["validation"]
    m3_metrics = _score_summary(
        val_m3["core_net_loss_real_2020"].to_numpy(float),
        val_m3["pred_m3_usd_2020"].to_numpy(float),
        q90,
    )

    (base / "models").mkdir(parents=True, exist_ok=True)
    (base / "predictions").mkdir(parents=True, exist_ok=True)
    (base / "tables").mkdir(parents=True, exist_ok=True)
    joblib.dump(m3_bundle, base / "models/m3_bundle.joblib")
    for split_name, pred_df in m3_preds.items():
        pred_df.to_parquet(base / "predictions" / f"m3_{split_name}.parquet", index=False)

    # --- 2. SPEC §11 Sensitivity: Drop Hurricane Harvey from Train ---
    train_all = rows.loc[rows.split_4way.eq("train")].copy()
    valid_all = rows.loc[rows.split_4way.eq("validation")].copy()
    ev_lower = train_all["eval_flood_event"].fillna("").astype(str).str.lower()
    harvey_mask = ev_lower.str.contains("harvey", regex=False)
    n_harvey_dropped = int(harvey_mask.sum())
    train_no_harvey = train_all.loc[~harvey_mask].copy()

    m2_bundle = joblib.load(base / "models/m2_bundle.joblib")
    pre_nh = S23Preprocessor(features_m2).fit(train_no_harvey)
    x_tr_nh = pre_nh.transform(train_no_harvey)
    x_va_nh = pre_nh.transform(valid_all)
    m2_nh = lgb.LGBMRegressor(
        objective="regression",
        n_estimators=int(m2_bundle["best_iteration"]),
        learning_rate=0.05,
        num_leaves=int(m2_bundle["num_leaves"]),
        random_state=seed,
        deterministic=True,
        n_jobs=1,
        verbosity=-1,
    )
    m2_nh.fit(
        x_tr_nh,
        train_no_harvey["y_log_core_real"].to_numpy(float),
        categorical_feature=list(pre_nh.categories),
    )
    pred_nh_usd = s2_3_to_usd(
        m2_nh.predict(x_va_nh), float(m2_bundle["smearing_factor"])
    )
    no_harvey_metrics = _score_summary(
        valid_all["core_net_loss_real_2020"].to_numpy(float), pred_nh_usd, q90
    )

    # --- 3. SPEC §11 Sensitivity: RCBAP / policyCount > 1 ---
    m2_val = pd.read_parquet(base / "predictions/m2_validation.parquet")
    val_rcbap = valid_all[["id", "policyCount", "occupancyType", "core_net_loss_real_2020"]].merge(
        m2_val[["id", "pred_m2_usd_2020"]], on="id", validate="one_to_one"
    )
    pol_cnt = pd.to_numeric(val_rcbap["policyCount"], errors="coerce").fillna(1)
    rcbap_rows = []
    for label, mask in (
        ("all_validation", np.ones(len(val_rcbap), dtype=bool)),
        ("policyCount_eq_1", pol_cnt.eq(1).to_numpy()),
        ("policyCount_gt_1_rcbap", pol_cnt.gt(1).to_numpy()),
    ):
        sub = val_rcbap.loc[mask]
        if len(sub) == 0:
            continue
        rcbap_rows.append(
            {
                "subset": label,
                **_score_summary(
                    sub["core_net_loss_real_2020"].to_numpy(float),
                    sub["pred_m2_usd_2020"].to_numpy(float),
                    q90,
                ),
            }
        )
    # Also refit M2 excluding policyCount > 1 from Train
    train_single_pol = train_all.loc[
        pd.to_numeric(train_all["policyCount"], errors="coerce").fillna(1).eq(1)
    ].copy()
    pre_sp = S23Preprocessor(features_m2).fit(train_single_pol)
    m2_sp = lgb.LGBMRegressor(
        objective="regression",
        n_estimators=int(m2_bundle["best_iteration"]),
        learning_rate=0.05,
        num_leaves=int(m2_bundle["num_leaves"]),
        random_state=seed,
        deterministic=True,
        n_jobs=1,
        verbosity=-1,
    )
    m2_sp.fit(
        pre_sp.transform(train_single_pol),
        train_single_pol["y_log_core_real"].to_numpy(float),
        categorical_feature=list(pre_sp.categories),
    )
    single_va_mask = pol_cnt.eq(1).to_numpy()
    pred_sp_usd = s2_3_to_usd(
        m2_sp.predict(pre_sp.transform(valid_all.loc[single_va_mask])),
        float(m2_bundle["smearing_factor"]),
    )
    rcbap_rows.append(
        {
            "subset": "refit_no_rcbap_eval_single_policy",
            **_score_summary(
                valid_all.loc[single_va_mask, "core_net_loss_real_2020"].to_numpy(float),
                pred_sp_usd,
                q90,
            ),
        }
    )

    sens_df = pd.DataFrame(
        [
            {"sensitivity": "M3_hybrid_validation", **m3_metrics},
            {"sensitivity": "M2_drop_harvey_train_eval_val2020", **no_harvey_metrics},
            *[{"sensitivity": f"M2_rcbap_{r['subset']}", **{k: v for k, v in r.items() if k != "subset"}} for r in rcbap_rows],
        ]
    )
    sens_csv = base / "tables/s2_m3_and_spec_sensitivities.csv"
    sens_df.to_csv(sens_csv, index=False)

    meta = {
        "source_parquet": pretest.relative_to(root).as_posix(),
        "pretest_sha256": _sha256_file(pretest),
        "test_accessed": False,
        "seed": seed,
        "q90_train_usd_2020": q90,
        "m3": {
            "objective": m3_bundle["objective"],
            "jensen_scale_rule": m3_bundle["jensen_scale_rule"],
            "num_leaves": m3_bundle["num_leaves"],
            "best_iteration": m3_bundle["best_iteration"],
            "use_smearing": m3_bundle["use_smearing"],
            "raw_smearing_factor": m3_bundle["raw_smearing_factor"],
            "smearing_factor": m3_bundle["smearing_factor"],
            "validation_metrics": m3_metrics,
        },
        "drop_harvey_train": {
            "n_harvey_rows_dropped_from_train": n_harvey_dropped,
            "n_train_remaining": int(len(train_no_harvey)),
            "validation_metrics": no_harvey_metrics,
        },
        "rcbap_sensitivity": rcbap_rows,
    }
    meta_path = base / "models/m3_and_sensitivities_config.json"
    meta_path.write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"metadata": meta, "summary": sens_df, "summary_path": sens_csv, "meta_path": meta_path}


if __name__ == "__main__":
    res = run_m3_and_sensitivities()
    print("=== M3 & SPEC §11 SENSITIVITIES COMPLETED ===")
    print(res["summary"].to_string(index=False))
