#!/usr/bin/env python3
"""Sprint 2 modeling utilities for S2.1 and S2.2."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import duckdb
import yaml

import numpy as np
import pandas as pd
import statsmodels.api as sm
import lightgbm as lgb
import joblib
from scipy.linalg import qr

from scripts.pretest_parquet import resolve_pretest_parquet

SERIOUS_QUANTILE = 0.90
SPLITS_FOR_SPRINT_2 = ("train", "validation", "calibration")
SPLIT_ORDER = {name: index for index, name in enumerate(SPLITS_FOR_SPRINT_2)}


def s2_3_feature_names(config: dict[str, Any], model: str) -> tuple[str, ...]:
    """Return the exact, ordered M1/M2 allowlist from the frozen config."""
    groups = config["features"]
    if model not in ("M1", "M2"):
        raise ValueError(f"Unsupported S2.3 model: {model}")
    names = list(groups["openfema_features"])
    if model == "M2":
        names.extend(groups["svi_features"])
        names.extend(groups["noaa_features"])
    expected = 33 if model == "M1" else 50
    forbidden = set(config["metadata_and_ids"])
    forbidden.update(
        name
        for group in config["forbidden_columns"].values()
        for name in group
    )
    forbidden.update((config["targets"]["primary_log"], config["targets"]["primary_usd"]))
    if len(names) != expected or len(set(names)) != expected or forbidden.intersection(names):
        raise ValueError(f"Invalid {model} feature allowlist")
    return tuple(names)


def read_s2_3_rows(master: Path, config: dict[str, Any], model: str) -> pd.DataFrame:
    """Read only the three permitted splits and the columns needed by S2.3."""
    features = s2_3_feature_names(config, model)
    targets = (config["targets"]["primary_log"], config["targets"]["primary_usd"])
    columns = ("id", "loss_date", "split_4way", *targets, *features)
    if len(set(columns)) != len(columns):
        raise ValueError("Duplicate S2.3 input columns")
    select_sql = ", ".join('"' + name.replace('"', '""') + '"' for name in columns)
    with duckdb.connect() as con:
        rows = con.execute(
            f"SELECT {select_sql} FROM read_parquet({_sql_literal(master.as_posix())}) "
            "WHERE split_4way IN ('train', 'validation', 'calibration') "
            "ORDER BY loss_date, id"
        ).fetchdf()
    if not set(rows["split_4way"]).issubset(SPLITS_FOR_SPRINT_2):
        raise ValueError("S2.3 query returned a forbidden split")
    return rows


class S23Preprocessor:
    """Train-only numeric conversion and categorical vocabulary."""

    def __init__(self, features: tuple[str, ...]):
        self.features = features
        self.categories: dict[str, list[str]] = {}
        self.numeric: list[str] = []

    def fit(self, train: pd.DataFrame) -> "S23Preprocessor":
        if set(train["split_4way"]) != {"train"}:
            raise ValueError("Preprocessing can only fit on train")
        for name in self.features:
            if pd.api.types.is_numeric_dtype(train[name]):
                self.numeric.append(name)
            else:
                values = train[name].astype("string").str.strip()
                self.categories[name] = sorted(values.dropna().unique().tolist())
        return self

    def transform(self, rows: pd.DataFrame) -> pd.DataFrame:
        if not set(rows["split_4way"]).issubset(SPLITS_FOR_SPRINT_2):
            raise ValueError("Forbidden split in S2.3 preprocessing")
        result = pd.DataFrame(index=rows.index)
        for name in self.features:
            if name in self.numeric:
                result[name] = pd.to_numeric(rows[name], errors="coerce").replace([np.inf, -np.inf], np.nan).astype(float)
            else:
                values = rows[name].astype("string").str.strip().replace("", pd.NA)
                values = values.where(values.isin(self.categories[name]), pd.NA)
                result[name] = pd.Categorical(values, categories=self.categories[name])
        return result


def s2_3_to_usd(pred_log: np.ndarray, smear: float = 1.0) -> np.ndarray:
    """Duan retransformation for log(1 + real USD loss)."""
    if not np.isfinite(smear) or smear <= 0:
        raise ValueError("Smearing factor must be finite and positive")
    return np.maximum(np.exp(np.asarray(pred_log, dtype=float)) * smear - 1.0, 0.0)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _s2_3_train(rows: pd.DataFrame, config: dict[str, Any], model: str,
                candidates: tuple[int, ...] = (15, 31)) -> tuple[dict[str, Any], dict[str, Any]]:
    features = s2_3_feature_names(config, model)
    if not set(rows["split_4way"]).issubset(SPLITS_FOR_SPRINT_2):
        raise ValueError("Test and unknown splits are forbidden")
    split = rows["split_4way"]
    if any((split == name).sum() == 0 for name in SPLITS_FOR_SPRINT_2):
        raise ValueError("Train, validation and calibration are required")
    if rows["id"].isna().any() or not rows["id"].is_unique:
        raise ValueError("Claim IDs must be non-null and unique")
    y_name = config["targets"]["primary_log"]
    usd_name = config["targets"]["primary_usd"]
    y = pd.to_numeric(rows[y_name], errors="coerce").to_numpy(dtype=float)
    usd = pd.to_numeric(rows[usd_name], errors="coerce").to_numpy(dtype=float)
    development = split.isin(("train", "validation")).to_numpy()
    if not np.isfinite(y[development]).all() or not np.isfinite(usd[development]).all() or (usd[development] <= 0).any():
        raise ValueError("S2.3 needs finite positive losses")
    if not np.allclose(y[development], np.log1p(usd[development]), rtol=1e-8, atol=1e-8):
        raise ValueError("Log and USD targets disagree")
    train = split.eq("train").to_numpy()
    valid = split.eq("validation").to_numpy()
    pre = S23Preprocessor(features).fit(rows.loc[train])
    x = pre.transform(rows)
    seed = int(config["project"]["seed"])
    if seed != 42:
        raise ValueError("S2.3 seed must be 42")
    trials = []
    for leaves in candidates:
        estimator = lgb.LGBMRegressor(
            objective="regression", n_estimators=1000, learning_rate=0.05,
            num_leaves=leaves, random_state=seed, deterministic=True,
            n_jobs=1, verbosity=-1,
        )
        estimator.fit(x.loc[train], y[train], categorical_feature=list(pre.categories),
                      eval_set=[(x.loc[valid], y[valid])], eval_metric="l2",
                      callbacks=[lgb.early_stopping(30, verbose=False)])
        train_pred = estimator.predict(x.loc[train], num_iteration=estimator.best_iteration_)
        smear = float(np.mean(np.exp(y[train] - train_pred)))
        valid_pred = estimator.predict(x.loc[valid], num_iteration=estimator.best_iteration_)
        for use_smear in (False, True):
            factor = smear if use_smear else 1.0
            score = float(np.sum(np.abs(usd[valid] - s2_3_to_usd(valid_pred, factor))) /
                          np.sum(usd[valid]))
            trials.append((score, leaves, use_smear, smear, estimator))
    score, leaves, use_smear, smear, estimator = min(trials, key=lambda item: (item[0], item[1], item[2]))
    bundle = {"model": estimator, "preprocessor": pre, "features": features,
              "smearing_factor": smear if use_smear else 1.0,
              "raw_smearing_factor": smear, "use_smearing": use_smear,
              "best_iteration": estimator.best_iteration_, "num_leaves": leaves,
              "seed": seed, "objective": "regression", "selection_metric": "validation_WAPE",
              "validation_wape": score}
    predictions = {}
    for name in ("validation", "calibration"):
        mask = split.eq(name)
        selected = rows.loc[mask, ["id", "loss_date", "split_4way", usd_name]].copy()
        selected[f"pred_{model.lower()}_log1p"] = estimator.predict(
            x.loc[mask], num_iteration=estimator.best_iteration_)
        selected[f"pred_{model.lower()}_usd_2020"] = s2_3_to_usd(
            selected[f"pred_{model.lower()}_log1p"].to_numpy(), bundle["smearing_factor"])
        predictions[name] = selected
    return bundle, predictions


def predict_s2_3_bundle(bundle: dict[str, Any], rows: pd.DataFrame) -> np.ndarray:
    x = bundle["preprocessor"].transform(rows)
    if tuple(x.columns) != tuple(bundle["features"]):
        raise ValueError("Feature order changed")
    pred = bundle["model"].predict(x, num_iteration=bundle["best_iteration"])
    return s2_3_to_usd(pred, bundle["smearing_factor"])


def run_s2_3(project_root: Path | None = None, *, replace_existing: bool = False) -> dict[str, Any]:
    root = resolve_project_root(project_root)
    config = yaml.safe_load((root / "configs/config.yaml").read_text(encoding="utf-8"))
    master = resolve_pretest_parquet(root, config)
    output = root / "output/phase2_models"
    planned = [output / kind / f"{model.lower()}_{split}.parquet"
               for kind, split in (("predictions", "validation"), ("predictions", "calibration"))
               for model in ("M1", "M2")]
    planned += [output / "models" / f"{model.lower()}_bundle.joblib" for model in ("M1", "M2")]
    planned += [output / "models" / "s2_3_run_config.json"]
    existing = [str(path) for path in planned if path.exists()]
    if existing and not replace_existing:
        raise FileExistsError(f"S2.3 outputs already exist: {existing}")
    results = {}
    for model in ("M1", "M2"):
        rows = read_s2_3_rows(master, config, model)
        counts = rows["split_4way"].value_counts().to_dict()
        expected = {name: config["temporal_split"][name]["expected_rows"]
                    for name in SPLITS_FOR_SPRINT_2}
        if counts != expected:
            raise ValueError(f"Invalid non-test split counts: {counts}")
        results[model] = _s2_3_train(rows, config, model)
    for kind in ("models", "predictions"):
        (output / kind).mkdir(parents=True, exist_ok=True)
    report = {"seed": 42, "source": str(master.relative_to(root)),
              "pretest_sha256": _sha256_file(master),
              "test_accessed": False,
              "validation_selection": "minimum WAPE over leaves and train-derived smearing choice",
              "models": {}}
    for model, (bundle, predictions) in results.items():
        model_path = output / "models" / f"{model.lower()}_bundle.joblib"
        joblib.dump(bundle, model_path)
        report["models"][model] = {key: bundle[key] for key in
                                    ("features", "seed", "objective", "num_leaves", "best_iteration",
                                     "smearing_factor", "raw_smearing_factor", "use_smearing",
                                     "selection_metric", "validation_wape")}
        for split, prediction in predictions.items():
            prediction.to_parquet(output / "predictions" / f"{model.lower()}_{split}.parquet", index=False)
    (output / "models" / "s2_3_run_config.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def resolve_project_root(project_root: Path | None = None) -> Path:
    if project_root is not None:
        return project_root.resolve()

    cwd = Path.cwd().resolve()
    for candidate in (cwd, *cwd.parents):
        if (candidate / "configs" / "config.yaml").exists():
            return candidate
    raise FileNotFoundError("Could not find project root containing configs/config.yaml")


def _sql_literal(value: str | Path) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def _write_parquet_atomically(con: duckdb.DuckDBPyConnection, query: str, path: Path) -> None:
    temp_path = path.with_name(f".{path.stem}.tmp.parquet")
    if temp_path.exists():
        temp_path.unlink()
    try:
        con.execute(
            f"COPY ({query}) TO {_sql_literal(temp_path)} "
            "(FORMAT PARQUET, COMPRESSION ZSTD)"
        )
        temp_path.replace(path)
    finally:
        if temp_path.exists():
            temp_path.unlink()


def _write_json_atomically(payload: dict[str, Any], path: Path) -> None:
    temp_path = path.with_name(f".{path.stem}.tmp.json")
    temp_path.write_text(
        json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temp_path.replace(path)


def run_s2_1(project_root: Path | None = None) -> dict[str, Any]:
    """Create S2.1 artifacts without selecting or evaluating the Test lockbox."""
    root = resolve_project_root(project_root)
    config_path = root / "configs" / "config.yaml"
    with config_path.open("r", encoding="utf-8") as handle:
        config = yaml.safe_load(handle)

    master_path = resolve_pretest_parquet(root, config)

    tables_dir = root / "output" / "phase2_models" / "tables"
    tables_dir.mkdir(parents=True, exist_ok=True)
    county_tier_path = tables_dir / "county_tier_train.parquet"
    split_index_path = tables_dir / "split_index.parquet"
    constants_path = tables_dir / "s2_1_fit_constants.json"
    master_sql = _sql_literal(master_path.as_posix())

    con = duckdb.connect()
    try:
        # Restrict every row-level query to train/validation/calibration. The
        # test lockbox is not selected, counted, used for fitting, or exported.
        split_rows = con.execute(
            f"""
            SELECT split_4way, COUNT(*)::BIGINT AS n_rows
            FROM read_parquet({master_sql})
            WHERE split_4way IN ('train', 'validation', 'calibration')
            GROUP BY split_4way
            """
        ).fetchall()
        split_counts = {split: int(count) for split, count in split_rows}

        expected_counts = {
            split: int(config["temporal_split"][split]["expected_rows"])
            for split in SPLITS_FOR_SPRINT_2
        }
        if split_counts != expected_counts:
            raise ValueError(
                "Observed non-test split counts do not match configs/config.yaml: "
                f"observed={split_counts}, expected={expected_counts}"
            )

        fit_row = con.execute(
            f"""
            WITH train_county AS (
                SELECT
                    CAST(county_fips AS VARCHAR) AS county_fips,
                    COUNT(*)::BIGINT AS n_train_claims_with_hu,
                    MAX(svi_e_hu)::DOUBLE AS svi_e_hu_train,
                    COUNT(*)::DOUBLE / MAX(svi_e_hu) AS proxy_density_train
                FROM read_parquet({master_sql})
                WHERE split_4way = 'train'
                  AND county_fips IS NOT NULL
                  AND svi_e_hu IS NOT NULL
                  AND svi_e_hu > 0
                GROUP BY county_fips
            )
            SELECT
                COUNT(*)::BIGINT AS n_counties_with_density,
                QUANTILE_CONT(proxy_density_train, 0.50) AS p50_proxy_density,
                QUANTILE_CONT(proxy_density_train, 0.95) AS p95_proxy_density
            FROM train_county
            """
        ).fetchone()
        n_counties_with_density, p50_proxy_density, p95_proxy_density = fit_row
        if not n_counties_with_density or p50_proxy_density is None or p95_proxy_density is None:
            raise ValueError("Cannot fit county density thresholds from Train")

        q90_row = con.execute(
            f"""
            SELECT
                COUNT(*)::BIGINT AS n_train_positive,
                QUANTILE_CONT(core_net_loss_real_2020, {SERIOUS_QUANTILE}) AS q90_train
            FROM read_parquet({master_sql})
            WHERE split_4way = 'train'
              AND core_net_loss_real_2020 IS NOT NULL
              AND core_net_loss_real_2020 > 0
            """
        ).fetchone()
        n_train_positive, q90_train = q90_row
        if not n_train_positive or q90_train is None:
            raise ValueError("Cannot fit Q90_train from positive Train losses")

        county_tier_query = f"""
            WITH all_train_counties AS (
                SELECT
                    CAST(county_fips AS VARCHAR) AS county_fips,
                    COUNT(*)::BIGINT AS n_train_claims
                FROM read_parquet({master_sql})
                WHERE split_4way = 'train'
                  AND county_fips IS NOT NULL
                GROUP BY county_fips
            ),
            train_density AS (
                SELECT
                    CAST(county_fips AS VARCHAR) AS county_fips,
                    COUNT(*)::BIGINT AS n_train_claims_with_hu,
                    MAX(svi_e_hu)::DOUBLE AS svi_e_hu_train,
                    COUNT(*)::DOUBLE / MAX(svi_e_hu) AS proxy_density_train
                FROM read_parquet({master_sql})
                WHERE split_4way = 'train'
                  AND county_fips IS NOT NULL
                  AND svi_e_hu IS NOT NULL
                  AND svi_e_hu > 0
                GROUP BY county_fips
            ),
            cuts AS (
                SELECT
                    QUANTILE_CONT(proxy_density_train, 0.50) AS p50_proxy_density,
                    QUANTILE_CONT(proxy_density_train, 0.95) AS p95_proxy_density
                FROM train_density
            )
            SELECT
                c.county_fips,
                c.n_train_claims,
                COALESCE(d.n_train_claims_with_hu, 0)::BIGINT AS n_train_claims_with_hu,
                d.svi_e_hu_train,
                d.proxy_density_train,
                CASE
                    WHEN d.proxy_density_train IS NULL THEN 'Sparse'
                    WHEN d.proxy_density_train >= cuts.p95_proxy_density THEN 'Dense'
                    WHEN d.proxy_density_train >= cuts.p50_proxy_density THEN 'Moderate'
                    ELSE 'Sparse'
                END AS county_tier,
                CASE
                    WHEN d.proxy_density_train IS NULL THEN 'no_positive_svi_e_hu_in_train'
                    WHEN d.proxy_density_train >= cuts.p95_proxy_density THEN 'train_proxy_density_at_or_above_p95'
                    WHEN d.proxy_density_train >= cuts.p50_proxy_density THEN 'train_proxy_density_at_or_above_p50'
                    ELSE 'train_proxy_density_below_p50'
                END AS tier_rule
            FROM all_train_counties c
            LEFT JOIN train_density d USING (county_fips)
            CROSS JOIN cuts
            ORDER BY c.county_fips
        """

        split_index_query = f"""
            SELECT
                id,
                split_4way,
                loss_date,
                yearOfLoss,
                CAST(county_fips AS VARCHAR) AS county_fips
            FROM read_parquet({master_sql})
            WHERE split_4way IN ('train', 'validation', 'calibration')
            ORDER BY
                CASE split_4way
                    WHEN 'train' THEN 1
                    WHEN 'validation' THEN 2
                    WHEN 'calibration' THEN 3
                END,
                loss_date,
                id
        """

        _write_parquet_atomically(con, county_tier_query, county_tier_path)
        _write_parquet_atomically(con, split_index_query, split_index_path)

        tier_rows = con.execute(
            f"""
            SELECT county_tier, COUNT(*)::BIGINT AS n_counties,
                   SUM(n_train_claims)::BIGINT AS n_train_claims
            FROM read_parquet({_sql_literal(county_tier_path.as_posix())})
            GROUP BY county_tier
            ORDER BY CASE county_tier
                WHEN 'Dense' THEN 1 WHEN 'Moderate' THEN 2 ELSE 3 END
            """
        ).fetchall()
        constants = {
            "task": "S2.1",
            "source_parquet": master_path.relative_to(root).as_posix(),
            "pretest_sha256": _sha256_file(master_path),
            "fit_split": "train",
            "test_lockbox_accessed": False,
            "split_index_includes": list(SPLITS_FOR_SPRINT_2),
            "split_row_counts": split_counts,
            "county_tier": {
                "method": "county proxy density; thresholds fit across train counties only",
                "proxy_density": "train claims with positive svi_e_hu / max svi_e_hu in train",
                "p50_proxy_density": float(p50_proxy_density),
                "p95_proxy_density": float(p95_proxy_density),
                "labels": {
                    "Dense": "proxy density >= train county P95",
                    "Moderate": "train county P50 <= proxy density < train county P95",
                    "Sparse": "proxy density < train county P50 or no positive svi_e_hu in train",
                },
                "unseen_county_fallback": "Sparse",
                "n_counties_with_density": int(n_counties_with_density),
                "tier_counts": {
                    tier: {"n_counties": int(n_counties), "n_train_claims": int(n_claims)}
                    for tier, n_counties, n_claims in tier_rows
                },
            },
            "q90_train": {
                "quantile": SERIOUS_QUANTILE,
                "target": "core_net_loss_real_2020",
                "unit": "USD 2020",
                "positive_train_rows": int(n_train_positive),
                "value": float(q90_train),
            },
            "artifacts": {
                "county_tier_train": county_tier_path.relative_to(root).as_posix(),
                "split_index": split_index_path.relative_to(root).as_posix(),
            },
        }
        _write_json_atomically(constants, constants_path)

        return {
            "project_root": root,
            "county_tier_path": county_tier_path,
            "split_index_path": split_index_path,
            "constants_path": constants_path,
            "q90_train": float(q90_train),
            "split_counts": split_counts,
            "tier_counts": constants["county_tier"]["tier_counts"],
            "p50_proxy_density": float(p50_proxy_density),
            "p95_proxy_density": float(p95_proxy_density),
        }
    finally:
        con.close()

def _m0_design(rows, train_mask, numeric, categorical):
    design = {"const": np.ones(len(rows))}

    for name in (*numeric, *categorical):
        if name in numeric:
            values = pd.to_numeric(rows[name], errors="coerce").astype(float)
            values = values.replace([np.inf, -np.inf], np.nan)
        else:
            values = rows[name].astype("string").str.strip().replace("", pd.NA)

        observed = values.loc[train_mask].dropna()
        if observed.empty:
            continue
        if values.loc[train_mask].isna().any():
            design[f"is_missing_{name}"] = values.isna().astype(float)

        if name in numeric:
            filled = values.fillna(observed.median())
            train_values = filled.loc[train_mask]
            scale = train_values.std(ddof=0)
            if scale > 0:
                design[name] = (filled - train_values.mean()) / scale
        else:
            counts = observed.value_counts()
            levels = counts.index[:12].tolist()
            reference = levels[0]
            filled = values.fillna(reference)

            for level in levels[1:]:
                design[f"{name}={level}"] = filled.eq(level).astype(float)
            if len(counts) > len(levels):
                design[f"{name} (other)"] = (~filled.isin(levels)).astype(float)

    x = pd.DataFrame(design, index=rows.index)
    slopes = x.columns.drop("const")

    if len(slopes):
        # Remove exact dependencies, e.g. identical elevation missing flags.
        z = x.loc[train_mask, slopes].to_numpy(copy=True)
        z -= z.mean(axis=0)
        r, pivot = qr(z, mode="r", pivoting=True)
        diagonal = np.abs(np.diag(r))
        tol = np.finfo(float).eps * max(z.shape) * diagonal[0]
        independent = sorted(pivot[: np.count_nonzero(diagonal > tol)])
        x = x[["const", *slopes[independent]]]

    return x


def run_s2_2(project_root: Path | None = None) -> dict[str, Any]:
    root = resolve_project_root(project_root)
    config = yaml.safe_load(
        (root / "configs/config.yaml").read_text(encoding="utf-8")
    )
    master = resolve_pretest_parquet(root, config)

    target = config["targets"]["primary_usd"]
    numeric = (
        "building_age_at_loss",
        "elevationDifference",
        "baseFloodElevation",
        "lowestFloorElevation",
        "lowestAdjacentGrade",
        "bldg_coverage_real_2020",
        "cont_coverage_real_2020",
    )
    categorical = (
        "ratedFloodZone",
        "occupancyType",
        "obstructionType",
        "crsClassificationCode",
    )

    if not set(numeric + categorical) <= set(config["features"]["openfema_features"]):
        raise ValueError("M0 features must be in the OpenFEMA allowlist.")

    columns = ("id", "loss_date", "split_4way", target, *numeric, *categorical)
    select_sql = ", ".join(f'"{name}"' for name in columns)

    with duckdb.connect() as con:
        rows = con.execute(
            f"""
            SELECT {select_sql}
            FROM read_parquet({_sql_literal(master.as_posix())})
            WHERE split_4way IN ('train', 'validation', 'calibration')
            ORDER BY loss_date, id
            """
        ).fetchdf()

    counts = rows["split_4way"].value_counts().to_dict()
    expected = {
        name: config["temporal_split"][name]["expected_rows"]
        for name in SPLITS_FOR_SPRINT_2
    }
    if counts != expected or rows["id"].isna().any() or not rows["id"].is_unique:
        raise ValueError(f"Invalid split counts or claim IDs. Observed counts: {counts}")

    train_mask = rows["split_4way"].eq("train")
    x = _m0_design(rows, train_mask, numeric, categorical)
    y = rows[target].astype(float)
    if not np.isfinite(y).all() or (y <= 0).any():
        raise ValueError("M0 requires finite, positive losses.")

    x_train, y_train = x.loc[train_mask], y.loc[train_mask]
    start_params = np.zeros(x_train.shape[1])
    start_params[0] = np.log(y_train.mean())

    gamma = sm.GLM(
        y_train,
        x_train,
        family=sm.families.Gamma(link=sm.families.links.Log()),
    ).fit(
        method="lbfgs",
        start_params=start_params,
        max_start_irls=0,
        maxiter=500,
        cov_type="eim",
        disp=False,
    )

    if not gamma.mle_retvals.get("converged", False):
        raise RuntimeError("M0 Gamma GLM did not converge.")

    ols = sm.OLS(np.log1p(y_train), x_train).fit()
    # Duan's smearing factor is estimated from Train residuals only. Validation
    # is used later to check the retransformation, never to fit this factor.
    smearing_factor = float(np.exp(ols.resid.to_numpy()).mean())
    if not np.isfinite(smearing_factor) or smearing_factor <= 0:
        raise RuntimeError("OLS Duan smearing factor is not finite and positive.")

    coefficients = pd.concat(
        [
            pd.DataFrame(
                {
                    "model": model_name,
                    "term": fit.params.index,
                    "coefficient": fit.params.to_numpy(),
                    "std_error": fit.bse.to_numpy(),
                }
            )
            for model_name, fit in (("M0_gamma", gamma), ("OLS_log1p", ols))
        ],
        ignore_index=True,
    )
    if not np.isfinite(coefficients[["coefficient", "std_error"]]).all().all():
        raise RuntimeError("Encountered non-finite coefficients or standard errors.")

    predictions = {}
    for split in ("validation", "calibration"):
        mask = rows["split_4way"].eq(split)
        result = rows.loc[mask, ["id", "loss_date", "split_4way", target]].copy()
        result["pred_m0_gamma_usd_2020"] = gamma.predict(x.loc[mask])
        result["pred_ols_log1p"] = ols.predict(x.loc[mask])
        result["pred_ols_naive_usd_2020"] = np.maximum(
            np.expm1(result["pred_ols_log1p"].to_numpy()), 0.0
        )
        result["pred_ols_smearing_usd_2020"] = np.maximum(
            np.exp(result["pred_ols_log1p"].to_numpy()) * smearing_factor - 1.0,
            0.0,
        )

        pred_cols = [
            "pred_m0_gamma_usd_2020",
            "pred_ols_log1p",
            "pred_ols_naive_usd_2020",
            "pred_ols_smearing_usd_2020",
        ]
        if not np.isfinite(result[pred_cols]).all().all() or (result[pred_cols[0]] <= 0).any():
            raise RuntimeError(f"Invalid predictions for {split}.")

        predictions[split] = result

    output = root / "output/phase2_models"
    (output / "predictions").mkdir(parents=True, exist_ok=True)
    (output / "tables").mkdir(parents=True, exist_ok=True)

    paths = {}
    for split, result in predictions.items():
        path = output / "predictions" / f"m0_{split}.parquet"
        result.to_parquet(path, index=False)
        paths[split] = path

    paths["coefficients"] = output / "tables/m0_coefficients.csv"
    coefficients.to_csv(paths["coefficients"], index=False)
    metadata = {
        "task": "S2.2",
        "source_parquet": master.relative_to(root).as_posix(),
        "pretest_sha256": _sha256_file(master),
        "target": target,
        "fit_split": "train",
        "prediction_splits": ["validation", "calibration"],
        "test_lockbox_accessed": False,
        "split_counts": {name: int(counts[name]) for name in SPLITS_FOR_SPRINT_2},
        "features": {"numeric": list(numeric), "categorical": list(categorical)},
        "design_terms_per_model": int(len(gamma.params)),
        "ols_diagnostics": {
            "target_transform": "log1p(loss)",
            "duan_smearing_factor": smearing_factor,
            "smearing_fit_split": "train",
            "usd_inverse_transform": "max(exp(pred_ols_log1p) * smearing_factor - 1, 0)",
        },
        "gamma_converged": bool(gamma.mle_retvals.get("converged", False)),
        "artifacts": {
            "validation": paths["validation"].relative_to(root).as_posix(),
            "calibration": paths["calibration"].relative_to(root).as_posix(),
            "coefficients": paths["coefficients"].relative_to(root).as_posix(),
        },
    }
    paths["metadata"] = output / "tables/m0_fit_metadata.json"
    _write_json_atomically(metadata, paths["metadata"])
    return {"counts": counts, "paths": paths, "smearing_factor": smearing_factor}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Sprint 2 modeling tasks")
    parser.add_argument("--project-root", type=Path, default=None)
    parser.add_argument("--task", choices=("s2_1", "s2_2"), default="s2_1")
    args = parser.parse_args()

    if args.task == "s2_2":
        result = run_s2_2(args.project_root)
        print("=== S2.2 COMPLETED (Test lockbox excluded) ===")
        print("Split counts:", result["counts"])
        print("Train-only OLS Duan smearing factor:", f"{result['smearing_factor']:.8f}")
        for name, path in result["paths"].items():
            print(f"{name}:", path)
    else:
        result = run_s2_1(args.project_root)
        print("=== S2.1 COMPLETED (Test lockbox excluded) ===")
        print("County tiers :", result["county_tier_path"])
        print("Split index  :", result["split_index_path"])
        print("Fit constants:", result["constants_path"])
        print("Q90_train USD 2020:", f"{result['q90_train']:,.2f}")
        print("Train-only density cutoffs:", result["p50_proxy_density"], result["p95_proxy_density"])
        print("Included split counts:", result["split_counts"])
        print("County tiers:", result["tier_counts"])


if __name__ == "__main__":
    main()
