#!/usr/bin/env python3
"""Sprint 2 modeling utilities. S2.1 fits spatial tiers and Q90 on Train only."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import duckdb
import yaml

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.linalg import qr

SERIOUS_QUANTILE = 0.90
SPLITS_FOR_SPRINT_2 = ("train", "validation", "calibration")
SPLIT_ORDER = {name: index for index, name in enumerate(SPLITS_FOR_SPRINT_2)}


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

    master_path = root / config["paths"]["master_parquet"]
    if not master_path.is_file():
        raise FileNotFoundError(f"Missing Sprint 1 SSOT parquet: {master_path}")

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
            "source_parquet": config["paths"]["master_parquet"],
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
    master = root / config["paths"]["master_parquet"]
    if not master.is_file():
        raise FileNotFoundError(f"Missing clean Parquet: {master}")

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

        pred_cols = ["pred_m0_gamma_usd_2020", "pred_ols_log1p"]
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
    return {"counts": counts, "paths": paths}

def main() -> None:
    parser = argparse.ArgumentParser(description="Run Sprint 2 S2.1 data artifacts")
    parser.add_argument("--project-root", type=Path, default=None)
    args = parser.parse_args()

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
