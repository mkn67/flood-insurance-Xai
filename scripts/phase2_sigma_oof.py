"""S2.5 train-only expanding-year OOF log-residual scale for frozen M2."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import duckdb
import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
import yaml

from scripts.phase2_models import S23Preprocessor, _sql_literal, resolve_project_root, s2_3_feature_names
from scripts.pretest_parquet import resolve_pretest_parquet

FLOOR_LOG = 1e-4
HOLDOUT_YEARS = (2016, 2017, 2018, 2019)


def make_oof(rows: pd.DataFrame, features: tuple[str, ...], seed: int,
             num_leaves: int, rounds: int) -> pd.DataFrame:
    """Each holdout is predicted from a model fitted only on prior years."""
    if set(rows.split_4way) != {"train"} or not rows.id.is_unique:
        raise ValueError("OOF input must be unique train IDs only")
    years = set(rows.yearOfLoss)
    if years != set(range(2015, 2020)):
        raise ValueError(f"Unexpected train years: {years}")
    parts = []
    for year in HOLDOUT_YEARS:
        history = rows.loc[rows.yearOfLoss.lt(year)]
        holdout = rows.loc[rows.yearOfLoss.eq(year)]
        if history.empty or holdout.empty or history.yearOfLoss.max() >= year:
            raise ValueError("Invalid temporal OOF fold")
        pre = S23Preprocessor(features).fit(history)
        x_train = pre.transform(history)
        x_holdout = pre.transform(holdout)
        model = lgb.LGBMRegressor(objective="regression", n_estimators=rounds,
                                  learning_rate=0.05, num_leaves=num_leaves,
                                  random_state=seed, deterministic=True, n_jobs=1, verbosity=-1)
        model.fit(x_train, history.y_log_core_real.to_numpy(),
                  categorical_feature=list(pre.categories))
        pred = model.predict(x_holdout)
        part = holdout[["id", "yearOfLoss", "y_log_core_real"]].copy()
        part["fold_train_end_year"] = year - 1
        part["pred_log_oof"] = pred
        part["abs_log_residual_oof"] = np.abs(part.y_log_core_real - pred)
        parts.append(part)
    result = pd.concat(parts, ignore_index=True).sort_values(["yearOfLoss", "id"])
    if result.id.duplicated().any() or 2015 in set(result.yearOfLoss):
        raise ValueError("Invalid OOF IDs or initial year")
    return result


def fit_sigma(rows: pd.DataFrame, oof: pd.DataFrame, features: tuple[str, ...],
              seed: int, num_leaves: int, rounds: int) -> dict:
    matched = rows.merge(oof[["id", "abs_log_residual_oof"]], on="id", validate="one_to_one")
    if len(matched) != len(oof) or set(matched.yearOfLoss) != set(HOLDOUT_YEARS):
        raise ValueError("Sigma fit rows differ from OOF residuals")
    pre = S23Preprocessor(features).fit(matched)
    model = lgb.LGBMRegressor(objective="regression", n_estimators=rounds,
                              learning_rate=0.05, num_leaves=num_leaves,
                              random_state=seed, deterministic=True, n_jobs=1, verbosity=-1)
    model.fit(pre.transform(matched), np.log1p(matched.abs_log_residual_oof.to_numpy()),
              categorical_feature=list(pre.categories))
    return {"model": model, "preprocessor": pre, "features": features,
            "floor_log": FLOOR_LOG, "target": "log1p(abs(y_log-pred_log_oof))",
            "seed": seed, "num_leaves": num_leaves, "n_estimators": rounds}


def predict_sigma(bundle: dict, rows: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    x = bundle["preprocessor"].transform(rows)
    if tuple(x.columns) != tuple(bundle["features"]):
        raise ValueError("Sigma feature order changed")
    raw = np.expm1(bundle["model"].predict(x))
    if not np.isfinite(raw).all():
        raise ValueError("Nonfinite sigma")
    floored = raw <= bundle["floor_log"]
    return np.maximum(raw, bundle["floor_log"]), floored


def sigma_diagnostics(validation: pd.DataFrame) -> pd.DataFrame:
    records = []
    for tier, part in validation.groupby("county_tier", sort=True):
        sigma = part.sigma_log.to_numpy()
        width = part.relative_width_proxy.to_numpy()
        q = np.quantile(sigma, [0.05, 0.25, 0.5, 0.75, 0.95])
        w = np.quantile(width, [0.05, 0.25, 0.5, 0.75, 0.95])
        records.append({"county_tier": tier, "n": len(part), "sigma_min": sigma.min(),
                        "sigma_p05": q[0], "sigma_median": q[2], "sigma_p95": q[4],
                        "sigma_max": sigma.max(), "sigma_iqr": q[3] - q[1],
                        "floor_rate": part.sigma_floored.mean(),
                        "nonfinite_rate": (~np.isfinite(sigma)).mean(),
                        "nonpositive_rate": (sigma <= 0).mean(),
                        "relative_width_proxy_p05": w[0],
                        "relative_width_proxy_median": w[2],
                        "relative_width_proxy_p95": w[4],
                        "relative_width_proxy_iqr": w[3] - w[1],
                        "near_constant": bool((q[3] - q[1]) <= 0.01 * max(q[2], FLOOR_LOG))})
    return pd.DataFrame(records)


def run_s2_5(project_root: Path | None = None) -> dict:
    root = resolve_project_root(project_root)
    cfg = yaml.safe_load((root / "configs/config.yaml").read_text(encoding="utf-8"))
    master = resolve_pretest_parquet(root, cfg)
    features = s2_3_feature_names(cfg, "M2")
    base = root / "output/phase2_models"
    paths = {"oof": base / "predictions/s2_5_m2_oof_train.parquet",
             "validation": base / "predictions/s2_5_sigma_validation.parquet",
             "bundle": base / "models/s2_5_sigma_bundle.joblib",
             "config": base / "models/s2_5_run_config.json",
             "diagnostics": base / "tables/s2_5_sigma_by_tier.csv"}
    existing = [str(p) for p in paths.values() if p.exists()]
    if existing:
        raise FileExistsError(existing)
    m2 = joblib.load(base / "models/m2_bundle.joblib")
    if tuple(m2["features"]) != features or m2["objective"] != "regression":
        raise ValueError("Frozen M2 bundle differs from config")
    seed, leaves, rounds = int(m2["seed"]), int(m2["num_leaves"]), int(m2["best_iteration"])
    select = ["id", "loss_date", "split_4way", "yearOfLoss", "county_fips", "y_log_core_real", *features]
    columns = ", ".join('"' + name.replace('"', '""') + '"' for name in select)
    with duckdb.connect() as con:
        rows = con.execute(f"SELECT {columns} FROM read_parquet({_sql_literal(master.as_posix())}) "
                           "WHERE split_4way IN ('train', 'validation') ORDER BY loss_date, id").fetchdf()
    if rows.id.isna().any() or not rows.id.is_unique or set(rows.split_4way) != {"train", "validation"}:
        raise ValueError("Invalid S2.5 input IDs or splits")
    train = rows.loc[rows.split_4way.eq("train")].copy()
    valid = rows.loc[rows.split_4way.eq("validation")].copy()
    if len(train) != cfg["temporal_split"]["train"]["expected_rows"] or len(valid) != cfg["temporal_split"]["validation"]["expected_rows"]:
        raise ValueError("S2.5 split counts differ from config")
    oof = make_oof(train, features, seed, leaves, rounds)
    bundle = fit_sigma(train, oof, features, seed, leaves, rounds)
    sigma, floored = predict_sigma(bundle, valid)
    point = m2["model"].predict(m2["preprocessor"].transform(valid), num_iteration=rounds)
    tier = pd.read_parquet(base / "tables/county_tier_train.parquet", columns=["county_fips", "county_tier"])
    if not tier.county_fips.is_unique:
        raise ValueError("Duplicate county tier keys")
    result = valid[["id", "yearOfLoss", "county_fips"]].copy()
    result["pred_m2_log1p"] = point
    result["sigma_log"] = sigma
    result["sigma_floored"] = floored
    result["relative_width_proxy"] = 2 * sigma / np.maximum(np.abs(point), 1.0)
    result = result.merge(tier, on="county_fips", how="left", validate="many_to_one")
    result["county_tier"] = result.county_tier.fillna("Sparse")
    if len(result) != len(valid) or not np.isfinite(result.sigma_log).all() or (result.sigma_log <= 0).any():
        raise ValueError("Invalid validation sigma")
    diag = sigma_diagnostics(result)
    digest = hashlib.sha256(master.read_bytes()).hexdigest().upper()
    metadata = {"task": "S2.5", "source_parquet": master.relative_to(root).as_posix(),
                "pretest_sha256": digest, "master_sha256": digest, "seed": seed,
                "features": list(features), "folds": [{"train_start": 2015, "train_end": y - 1,
                                                        "holdout_year": y} for y in HOLDOUT_YEARS],
                "year_2015_oof": False, "point_model": "frozen M2 configuration, refit in each fold",
                "num_leaves": leaves, "n_estimators": rounds, "objective": "regression",
                "sigma_target": bundle["target"], "floor_log": FLOOR_LOG,
                "relative_width_proxy": "2*sigma_log/max(abs(pred_m2_log1p),1.0); dimensionless, uncalibrated",
                "near_constant_rule": "sigma IQR <= 0.01*max(sigma median, floor)",
                "calibration_accessed": False, "test_accessed": False}
    for path in paths.values():
        path.parent.mkdir(parents=True, exist_ok=True)
    oof.to_parquet(paths["oof"], index=False)
    result.to_parquet(paths["validation"], index=False)
    joblib.dump(bundle, paths["bundle"])
    diag.to_csv(paths["diagnostics"], index=False)
    paths["config"].write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"paths": paths, "oof_rows": len(oof), "validation_rows": len(result),
            "diagnostics": diag, "metadata": metadata}
