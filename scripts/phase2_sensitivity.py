"""S2.3 auxiliary-target sensitivities on train and validation only."""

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

from scripts.phase2_models import S23Preprocessor, _sql_literal, resolve_project_root, s2_3_feature_names, s2_3_to_usd
from scripts.pretest_parquet import resolve_pretest_parquet

BRANCHES = ("icc", "dr")
MODELS = ("M1", "M2")
LEAVES = (15, 31)


def _read_rows(master: Path, config: dict, model: str, branch: str) -> pd.DataFrame:
    features = s2_3_feature_names(config, model)
    target = "total_net_loss_real_2020" if branch == "icc" else "building_damage_ratio"
    if target not in config["targets"]["auxiliary"]:
        raise ValueError("Auxiliary target missing from config")
    columns = ("id", "split_4way", "yearOfLoss", "loss_date", target, *features)
    select_sql = ", ".join('"' + name.replace('"', '""') + '"' for name in columns)
    with duckdb.connect() as con:
        return con.execute(
            f"SELECT {select_sql} FROM read_parquet({_sql_literal(master.as_posix())}) "
            "WHERE split_4way IN ('train', 'validation') ORDER BY loss_date, id"
        ).fetchdf()


def _target_and_mask(rows: pd.DataFrame, branch: str) -> tuple[np.ndarray, np.ndarray]:
    name = "total_net_loss_real_2020" if branch == "icc" else "building_damage_ratio"
    values = pd.to_numeric(rows[name], errors="coerce").to_numpy(dtype=float)
    eligible = np.isfinite(values) & (values > 0 if branch == "icc" else values >= 0)
    return values, eligible


def fit_sensitivity(rows: pd.DataFrame, config: dict, model_name: str, branch: str) -> tuple[dict, pd.DataFrame, dict]:
    if branch not in BRANCHES or model_name not in MODELS:
        raise ValueError("Unknown S2.3 sensitivity")
    if not set(rows.split_4way).issubset({"train", "validation"}) or set(rows.split_4way) != {"train", "validation"}:
        raise ValueError("Only train and validation are allowed")
    if rows.id.isna().any() or not rows.id.is_unique:
        raise ValueError("IDs must be unique and non-null")
    features = s2_3_feature_names(config, model_name)
    target, eligible = _target_and_mask(rows, branch)
    train = rows.split_4way.eq("train").to_numpy() & eligible
    valid = rows.split_4way.eq("validation").to_numpy() & eligible
    if not train.any() or not valid.any():
        raise ValueError("No eligible train or validation targets")
    fitted_rows = rows.loc[train]
    validation_rows = rows.loc[valid]
    pre = S23Preprocessor(features).fit(fitted_rows)
    x_train = pre.transform(fitted_rows)
    x_valid = pre.transform(validation_rows)
    seed = int(config["project"]["seed"])
    if seed != 42:
        raise ValueError("Expected frozen seed 42")
    y_train = np.log1p(target[train]) if branch == "icc" else target[train]
    y_valid = np.log1p(target[valid]) if branch == "icc" else target[valid]
    candidates = []
    for leaves in LEAVES:
        regressor = lgb.LGBMRegressor(objective="regression", n_estimators=1000,
                                      learning_rate=0.05, num_leaves=leaves,
                                      random_state=seed, deterministic=True, n_jobs=1, verbosity=-1)
        regressor.fit(x_train, y_train, categorical_feature=list(pre.categories),
                      eval_set=[(x_valid, y_valid)], eval_metric="l2",
                      callbacks=[lgb.early_stopping(30, verbose=False)])
        iteration = int(regressor.best_iteration_)
        pred_valid = regressor.predict(x_valid, num_iteration=iteration)
        if branch == "icc":
            pred_train = regressor.predict(x_train, num_iteration=iteration)
            raw_smear = float(np.mean(np.exp(y_train - pred_train)))
            for use_smear in (False, True):
                factor = raw_smear if use_smear else 1.0
                converted = s2_3_to_usd(pred_valid, factor)
                score = float(np.abs(target[valid] - converted).sum() / target[valid].sum())
                candidates.append((score, leaves, use_smear, regressor, iteration, raw_smear, converted))
        else:
            converted = np.maximum(pred_valid, 0.0)
            score = float(np.mean(np.abs(target[valid] - converted)))
            candidates.append((score, leaves, False, regressor, iteration, 1.0, converted))
    score, leaves, use_smear, regressor, iteration, raw_smear, converted = min(
        candidates, key=lambda c: (c[0], c[1], c[2]))
    if not np.isfinite(converted).all() or (converted < 0).any():
        raise ValueError("Invalid sensitivity predictions")
    bundle = {"model": regressor, "preprocessor": pre, "features": features,
              "branch": branch, "model_name": model_name, "target":
              "total_net_loss_real_2020" if branch == "icc" else "building_damage_ratio",
              "seed": seed, "num_leaves": leaves, "best_iteration": iteration,
              "use_smearing": use_smear, "raw_smearing_factor": raw_smear,
              "smearing_factor": raw_smear if use_smear else 1.0,
              "selection_metric": "validation_WAPE_USD_2020" if branch == "icc" else "validation_MAE_ratio",
              "validation_score": score}
    out = validation_rows[["id", "split_4way", "yearOfLoss", bundle["target"]]].copy()
    out["predicted"] = converted
    if branch == "dr":
        out["dr_gt_1"] = out[bundle["target"]] > 1.0
    counts = {"train_total": int((rows.split_4way == "train").sum()),
              "validation_total": int((rows.split_4way == "validation").sum()),
              "train_eligible": int(train.sum()), "validation_eligible": int(valid.sum()),
              "train_excluded": int((rows.split_4way == "train").sum() - train.sum()),
              "validation_excluded": int((rows.split_4way == "validation").sum() - valid.sum())}
    return bundle, out, counts


def predict_sensitivity(bundle: dict, rows: pd.DataFrame) -> np.ndarray:
    if not set(rows.split_4way).issubset({"train", "validation"}):
        raise ValueError("Only train and validation are allowed")
    x = bundle["preprocessor"].transform(rows)
    raw = bundle["model"].predict(x, num_iteration=bundle["best_iteration"])
    return (s2_3_to_usd(raw, bundle["smearing_factor"]) if bundle["branch"] == "icc"
            else np.maximum(raw, 0.0))


def summarize_sensitivity(predictions: pd.DataFrame, branch: str, model: str) -> list[dict]:
    target = "total_net_loss_real_2020" if branch == "icc" else "building_damage_ratio"
    subsets = [("all_eligible", predictions)]
    if branch == "dr":
        subsets.extend((("dr_le_1", predictions.loc[~predictions.dr_gt_1]),
                        ("dr_gt_1", predictions.loc[predictions.dr_gt_1])))
    records = []
    for group, part in subsets:
        truth = part[target].to_numpy(dtype=float)
        pred = part.predicted.to_numpy(dtype=float)
        records.append({"branch": branch, "model": model, "group": group, "n": len(part),
                        "mae": float(np.mean(np.abs(truth - pred))) if len(part) else np.nan,
                        "wape_ratio": float(np.abs(truth - pred).sum() / truth.sum())
                        if branch == "icc" and len(part) and truth.sum() > 0 else np.nan,
                        "unit": "USD_2020" if branch == "icc" else "ratio"})
    return records


def run_s2_3_sensitivity(project_root: Path | None = None) -> dict:
    root = resolve_project_root(project_root)
    config = yaml.safe_load((root / "configs/config.yaml").read_text(encoding="utf-8"))
    master = resolve_pretest_parquet(root, config)
    output = root / "output/phase2_models/sensitivity"
    paths = [output / "models" / f"{branch}_{model.lower()}.joblib" for branch in BRANCHES for model in MODELS]
    paths += [output / "predictions" / f"{branch}_{model.lower()}_validation.parquet" for branch in BRANCHES for model in MODELS]
    paths += [output / "tables/sensitivity_validation.csv", output / "models/sensitivity_config.json"]
    if any(p.exists() for p in paths):
        raise FileExistsError("Sensitivity outputs already exist")
    result = {}
    records = []
    for branch in BRANCHES:
        for model in MODELS:
            rows = _read_rows(master, config, model, branch)
            expected = {split: int(config["temporal_split"][split]["expected_rows"])
                        for split in ("train", "validation")}
            if rows.split_4way.value_counts().to_dict() != expected:
                raise ValueError("Unexpected train/validation counts")
            bundle, predictions, counts = fit_sensitivity(rows, config, model, branch)
            result[f"{branch}_{model.lower()}"] = (bundle, predictions, counts)
            records.extend(summarize_sensitivity(predictions, branch, model))
    summary = pd.DataFrame(records)
    metadata = {"source_parquet": master.relative_to(root).as_posix(),
                "pretest_sha256": hashlib.sha256(master.read_bytes()).hexdigest().upper(),
                "master_sha256": hashlib.sha256(master.read_bytes()).hexdigest().upper(),
                "seed": 42, "features": {m: list(s2_3_feature_names(config, m)) for m in MODELS},
                "candidates_num_leaves": list(LEAVES), "early_stopping_rounds": 30,
                "objective": "regression", "calibration_accessed": False, "test_accessed": False,
                "branches": {name: {**{k: bundle[k] for k in ("branch", "model_name", "target", "seed", "num_leaves", "best_iteration", "use_smearing", "raw_smearing_factor", "smearing_factor", "selection_metric", "validation_score")},
                                      "counts": counts}
                             for name, (bundle, _, counts) in result.items()}}
    for path in paths:
        path.parent.mkdir(parents=True, exist_ok=True)
    for name, (bundle, predictions, _) in result.items():
        joblib.dump(bundle, output / "models" / f"{name}.joblib")
        predictions.to_parquet(output / "predictions" / f"{name}_validation.parquet", index=False)
    summary.to_csv(output / "tables/sensitivity_validation.csv", index=False)
    (output / "models/sensitivity_config.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"metadata": metadata, "summary": summary, "paths": paths}
