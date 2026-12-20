"""Sprint 3.3: Validation-only SHAP instability and ensemble control."""

from __future__ import annotations

import hashlib
import json
import platform
import warnings
from pathlib import Path

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
import shap
import yaml

from scripts.phase2_models import s2_3_feature_names
from scripts.pretest_parquet import resolve_pretest_parquet


ROOT = Path(__file__).resolve().parents[1]
MASTER = ROOT / "output/data/flood_master_clean.parquet"
BASE = ROOT / "output/phase2_models"
M2_BUNDLE = BASE / "models/m2_bundle.joblib"
OUT = ROOT / "output/phase3_conformal_shap"
N_SEEDS = 20
BACKGROUND_SIZE = 20
BACKGROUND_VALIDATION_PER_TIER = 30
KERNEL_NSAMPLES = 100


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _local_instability(values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Mean cosine distance to the cross-run mean attribution vector."""
    center = values.mean(axis=0)
    center_norm = np.linalg.norm(center, axis=1)
    run_norm = np.linalg.norm(values, axis=2)
    denom = run_norm * center_norm[None, :]
    dots = np.einsum("snf,nf->sn", values, center)
    cosine = np.divide(dots, denom, out=np.zeros_like(dots), where=denom > 1e-12)
    both_zero = (run_norm <= 1e-12) & (center_norm[None, :] <= 1e-12)
    cosine[both_zero] = 1.0
    instability = np.mean(1.0 - np.clip(cosine, -1.0, 1.0), axis=0)
    return instability, center


def run_s3_3(n_seeds: int = N_SEEDS) -> dict:
    if n_seeds < 20:
        raise ValueError("RQ2 requires at least 20 retraining seeds")
    cfg = yaml.safe_load((ROOT / "configs/config.yaml").read_text(encoding="utf-8"))
    bundle = joblib.load(M2_BUNDLE)
    features = s2_3_feature_names(cfg, "M2")
    if tuple(bundle["features"]) != features:
        raise ValueError("M2 feature order differs from frozen config")

    # Read only Train and Validation from physically Test-free pretest parquet.
    pretest_path = resolve_pretest_parquet(ROOT, cfg)
    rows = pd.read_parquet(pretest_path, filters=[("split_4way", "in", ["train", "validation"])])
    train = rows.loc[rows.split_4way.eq("train")].copy()
    valid = rows.loc[rows.split_4way.eq("validation")].copy()
    if len(valid) != cfg["temporal_split"]["validation"]["expected_rows"]:
        raise ValueError("Validation row count differs from frozen split config")
    if not valid.id.is_unique or not train.id.is_unique:
        raise ValueError("Claim IDs must be unique")
    pre = bundle["preprocessor"]
    x_train = pre.transform(train)
    x_valid = pre.transform(valid)
    y_train = train["y_log_core_real"].to_numpy(np.float64)
    y_valid = valid["y_log_core_real"].to_numpy(np.float64)
    n_estimators = int(bundle["best_iteration"])
    num_leaves = int(bundle["num_leaves"])
    base_seed = int(bundle["seed"])

    shap_runs: list[np.ndarray] = []
    pred_runs: list[np.ndarray] = []
    seed_records = []
    for seed in range(base_seed, base_seed + n_seeds):
        model = lgb.LGBMRegressor(
            objective="regression", n_estimators=n_estimators, learning_rate=0.05,
            num_leaves=num_leaves, random_state=seed, deterministic=True, n_jobs=1,
            bagging_fraction=0.8, bagging_freq=1, feature_fraction=0.8,
            bagging_seed=seed, feature_fraction_seed=seed, data_random_seed=seed,
            verbosity=-1,
        )
        model.fit(x_train, y_train, categorical_feature=list(pre.categories))
        pred = model.predict(x_valid, num_iteration=n_estimators)
        explainer = shap.TreeExplainer(model.booster_, feature_perturbation="tree_path_dependent")
        sv = np.asarray(explainer.shap_values(x_valid), dtype=np.float32)
        if sv.ndim == 3:
            sv = sv[:, :, 0]
        if sv.shape != (len(valid), len(features)):
            raise ValueError(f"Unexpected SHAP shape for seed {seed}: {sv.shape}")
        pred_runs.append(pred.astype(np.float32))
        shap_runs.append(sv)
        seed_records.append({"seed": seed, "bagging_fraction": 0.8, "bagging_freq": 1,
                             "feature_fraction": 0.8, "num_leaves": num_leaves,
                             "n_estimators": n_estimators, "validation_rows": len(valid)})

    model_values = np.stack(shap_runs)
    model_preds = np.stack(pred_runs)
    model_instability, model_center = _local_instability(model_values)
    pred_mean = model_preds.mean(axis=0)
    pred_var = model_preds.var(axis=0, ddof=1)
    pred_usd_mean = np.maximum(np.exp(pred_mean) * float(bundle["smearing_factor"]) - 1.0, 0.0)

    # The trained M2 contains categorical splits, unsupported by interventional TreeExplainer.
    # Use KernelSHAP for this isolated background-sensitivity control with a fixed 3,000-row
    # Validation cohort; the primary SHAP_model analysis above remains TreeSHAP on all Validation.
    backgrounds = []
    bg_seed_records = []
    category_values = pre.categories
    categorical_features = set(category_values)

    def encode(frame: pd.DataFrame) -> np.ndarray:
        out = np.empty((len(frame), len(features)), dtype=np.float64)
        for j, name in enumerate(features):
            if name in categorical_features:
                out[:, j] = frame[name].cat.codes.to_numpy(dtype=np.float64)
            else:
                out[:, j] = pd.to_numeric(frame[name], errors="coerce").to_numpy(dtype=np.float64)
        return out

    def decode_predict(matrix: np.ndarray) -> np.ndarray:
        frame = pd.DataFrame(matrix, columns=features)
        for name, vocab in category_values.items():
            codes = np.rint(frame[name].to_numpy()).astype(int)
            labels = [vocab[c] if 0 <= c < len(vocab) else None for c in codes]
            frame[name] = pd.Categorical(labels, categories=vocab)
        return np.asarray(bundle["model"].predict(frame, num_iteration=n_estimators), dtype=float)

    tier_frame = train[["county_fips"]].merge(
        pd.read_parquet(BASE / "tables/county_tier_train.parquet", columns=["county_fips", "county_tier"]),
        on="county_fips", how="left", validate="many_to_one")
    tier_frame["county_tier"] = tier_frame.county_tier.fillna("Sparse")
    train_tiers = tier_frame.county_tier.to_numpy()
    valid_tier_rows = valid.merge(
        pd.read_parquet(BASE / "tables/county_tier_train.parquet", columns=["county_fips", "county_tier"]),
        on="county_fips", how="left", validate="many_to_one")
    valid_tier_rows["county_tier"] = valid_tier_rows.county_tier.fillna("Sparse")
    bg_select_rng = np.random.default_rng(base_seed)
    bg_valid_idx = np.concatenate([
        bg_select_rng.choice(tier_pos, size=min(BACKGROUND_VALIDATION_PER_TIER, len(tier_pos)), replace=False)
        for tier in ("Dense", "Moderate", "Sparse")
        for tier_pos in [np.flatnonzero(valid_tier_rows.county_tier.to_numpy() == tier)]
    ])
    x_valid_bg = encode(x_valid.iloc[bg_valid_idx])
    bg_values = []
    for bg_seed in range(base_seed, base_seed + n_seeds):
        bg_rng = np.random.default_rng(bg_seed)
        selected = []
        for tier in ("Dense", "Moderate", "Sparse"):
            tier_pos = np.flatnonzero(train_tiers == tier)
            selected.extend(bg_rng.choice(tier_pos, size=min(BACKGROUND_SIZE, len(tier_pos)), replace=False))
        positions = np.sort(np.asarray(selected, dtype=int))
        backgrounds.append(train.iloc[positions].id.astype(str).tolist())
        bg_x = encode(x_train.iloc[positions])
        explainer = shap.KernelExplainer(decode_predict, bg_x)
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="Linear regression equation is singular")
            values = np.asarray(explainer.shap_values(
                x_valid_bg, nsamples=KERNEL_NSAMPLES, l1_reg="num_features(10)", silent=True
            ), dtype=np.float32)
        if values.ndim == 3:
            values = values[:, :, 0]
        if values.shape != (len(bg_valid_idx), len(features)):
            raise ValueError(f"Unexpected background SHAP shape for seed {bg_seed}: {values.shape}")
        bg_values.append(values)
        bg_seed_records.append({"seed": bg_seed, "background_n": len(positions),
                                "validation_rows_per_tier": BACKGROUND_VALIDATION_PER_TIER})
    bg_instability, bg_center = _local_instability(np.stack(bg_values))

    tier_path = BASE / "tables/county_tier_train.parquet"
    tiers = pd.read_parquet(tier_path, columns=["county_fips", "county_tier"])
    meta_cols = ["id", "county_fips", "split_4way", "yearOfLoss", "eval_flood_event",
                 "core_net_loss_real_2020", "y_log_core_real"]
    result = valid[meta_cols].copy().merge(tiers, on="county_fips", how="left", validate="many_to_one")
    result["county_tier"] = result.county_tier.fillna("Sparse")
    result["pred_log_ensemble_mean"] = pred_mean
    result["pred_usd_ensemble_mean"] = pred_usd_mean
    result["ensemble_prediction_variance"] = pred_var
    result["log_absolute_error"] = np.abs(y_valid - pred_mean)
    result["shap_model_local_cosine_instability"] = model_instability
    added_columns = {
        "shap_bg_local_cosine_instability": pd.Series(np.nan, index=result.index),
    }
    added_columns["shap_bg_local_cosine_instability"].iloc[bg_valid_idx] = bg_instability
    for j, name in enumerate(features):
        added_columns[f"shap_model_mean__{name}"] = model_center[:, j]
        bg_col = np.full(len(result), np.nan, dtype=np.float32)
        bg_col[bg_valid_idx] = bg_center[:, j]
        added_columns[f"shap_bg_mean__{name}"] = bg_col
    result = pd.concat([result, pd.DataFrame(added_columns, index=result.index)], axis=1)

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "predictions").mkdir(exist_ok=True)
    (OUT / "tables").mkdir(exist_ok=True)
    rows_path = OUT / "predictions/s3_3_shap_validation_by_claim.parquet"
    summary_path = OUT / "tables/s3_3_shap_validation_summary.csv"
    meta_path = OUT / "tables/s3_3_shap_run_metadata.json"
    result.to_parquet(rows_path, index=False)
    summary = result.groupby("county_tier", sort=False).agg(
        n=("id", "size"), model_instability_mean=("shap_model_local_cosine_instability", "mean"),
        bg_instability_mean=("shap_bg_local_cosine_instability", "mean"),
        ensemble_variance_mean=("ensemble_prediction_variance", "mean"),
        log_error_mean=("log_absolute_error", "mean"),
    ).reset_index()
    summary.to_csv(summary_path, index=False)
    metadata = {
        "task": "S3.3", "split": "validation", "train_split_for_fits": "train",
        "test_accessed": False, "n_seeds": n_seeds, "seed_runs": seed_records,
        "shap_model_algorithm": "TreeSHAP tree_path_dependent; retrained LightGBM with bagging/feature subsampling",
        "shap_bg_algorithm": "KernelSHAP; fixed S2.3 M2, backgrounds resampled from Train",
        "shap_bg_note": "KernelSHAP used because LightGBM categorical splits are unsupported by interventional TreeExplainer.",
        "background_size_per_tier": BACKGROUND_SIZE, "background_validation_sample_per_tier": BACKGROUND_VALIDATION_PER_TIER,
        "kernel_nsamples": KERNEL_NSAMPLES, "background_seeds": bg_seed_records,
        "background_ids": backgrounds,
        "background_validation_ids": valid.iloc[bg_valid_idx].id.astype(str).tolist(),
        "validation_rows": len(valid),
        "tier_counts": result.county_tier.value_counts().to_dict(),
        "features": list(features), "num_leaves": num_leaves, "n_estimators": n_estimators,
        "pretest_sha256": _sha256(pretest_path), "master_sha256": _sha256(pretest_path), "m2_bundle_sha256": _sha256(M2_BUNDLE),
        "versions": {"python": platform.python_version(), "lightgbm": lgb.__version__,
                     "shap": shap.__version__, "numpy": np.__version__},
        "artifacts": {"by_claim": str(rows_path.relative_to(ROOT)),
                      "summary": str(summary_path.relative_to(ROOT))},
    }
    meta_path.write_text(json.dumps(metadata, indent=2, sort_keys=True), encoding="utf-8")
    return {"rows": len(result), "summary": summary, "metadata": metadata,
            "rows_path": str(rows_path), "summary_path": str(summary_path), "metadata_path": str(meta_path)}


if __name__ == "__main__":
    print(run_s3_3())
