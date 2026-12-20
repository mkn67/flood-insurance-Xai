"""S2.4 validation-only comparison of frozen M0/M1/M2 predictions."""

from pathlib import Path

import duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yaml
import json
import filecmp
from scipy.stats import rankdata

from scripts.phase2_models import resolve_project_root, _sql_literal
from scripts.pretest_parquet import resolve_pretest_parquet

SER_RELATIVE_ERROR_THRESHOLD = 0.50


def serious_error_counts(y: pd.Series, pred: pd.Series, serious: pd.Series) -> tuple[int, int, float]:
    """Count strict relative errors among positive Serious claims."""
    denominator = int(serious.sum())
    if denominator == 0:
        return 0, 0, np.nan
    serious_y = y.loc[serious]
    if not np.isfinite(serious_y).all() or (serious_y <= 0).any():
        raise ValueError("Serious relative error requires positive finite targets")
    numerator = int(((pred.loc[serious] - serious_y).abs() / serious_y > SER_RELATIVE_ERROR_THRESHOLD).sum())
    return numerator, denominator, numerator / denominator


def score_groups(frame: pd.DataFrame, q90: float, n_min: int) -> pd.DataFrame:
    records = []
    groups = [("overall", "All", frame)]
    for field in ("county_tier", "yearOfLoss", "eval_flood_event"):
        for key, part in frame.groupby(field, dropna=False, sort=True):
            groups.append((field, str(key) if pd.notna(key) else "Missing", part))
    for scope, group, part in groups:
        serious = part["y_usd"] >= q90
        for model in ("M0", "M1", "M2"):
            error = (part["y_usd"] - part[f"pred_{model.lower()}"]).abs()
            n_serious_errors, n_serious, ser = serious_error_counts(
                part["y_usd"], part[f"pred_{model.lower()}"], serious)
            records.append({"scope": scope, "group": group, "model": model,
                            "n": len(part), "n_serious": n_serious,
                            "n_serious_errors": n_serious_errors, "ser_ratio": ser,
                            "below_n_min": len(part) < n_min,
                            "wape_ratio": error.sum() / part["y_usd"].sum() if part["y_usd"].sum() > 0 else np.nan,
                            "mae_usd_2020": error.mean(),
                            "serious_mae_usd_2020": error.loc[serious].mean() if serious.any() else np.nan})
    return pd.DataFrame(records)


def cliffs_delta(a: np.ndarray, b: np.ndarray) -> float:
    """Descriptive dominance P(a>b)-P(a<b), with exact tie handling."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if not len(a) or not len(b) or not np.isfinite(a).all() or not np.isfinite(b).all():
        raise ValueError("Cliff's Delta requires nonempty finite arrays")
    ranks = rankdata(np.concatenate((a, b)), method="average")
    u = ranks[:len(a)].sum() - len(a) * (len(a) + 1) / 2
    return float(2 * u / (len(a) * len(b)) - 1)


def paired_error_comparison(frame: pd.DataFrame) -> pd.DataFrame:
    """Report distributional Delta alongside the ID-paired win rate."""
    records = []
    groups = [("overall", "All", frame)]
    for field in ("county_tier", "yearOfLoss", "eval_flood_event"):
        groups.extend((field, str(key) if pd.notna(key) else "Missing", part)
                      for key, part in frame.groupby(field, dropna=False, sort=True))
    for scope, group, part in groups:
        for first, second in (("M1", "M0"), ("M2", "M0"), ("M2", "M1")):
            a = (part.y_usd - part[f"pred_{first.lower()}"]).abs().to_numpy()
            b = (part.y_usd - part[f"pred_{second.lower()}"]).abs().to_numpy()
            records.append({"scope": scope, "group": group, "model_a": first,
                            "model_b": second, "n_paired_ids": len(part),
                            "cliffs_delta_abs_error_a_vs_b": cliffs_delta(a, b),
                            "paired_a_lower_error_rate": float(np.mean(a < b)),
                            "paired_tie_rate": float(np.mean(a == b))})
    return pd.DataFrame(records)


def validate_and_join(predictions: dict[str, pd.DataFrame], metadata: pd.DataFrame,
                      tier: pd.DataFrame, expected_n: int) -> pd.DataFrame:
    id_sets = []
    for model, table in predictions.items():
        if len(table) != expected_n or table.id.isna().any() or not table.id.is_unique:
            raise ValueError(f"{model} has invalid validation IDs or row count")
        if set(table.split_4way) != {"validation"}:
            raise ValueError(f"{model} includes a non-validation split")
        pred_col = "pred_m0_gamma_usd_2020" if model == "M0" else f"pred_{model.lower()}_usd_2020"
        values = table[pred_col].to_numpy(dtype=float)
        if not np.isfinite(values).all() or (values < 0).any():
            raise ValueError(f"{model} has invalid predictions")
        id_sets.append(set(table.id))
    if not all(ids == id_sets[0] for ids in id_sets):
        raise ValueError("Model validation ID sets differ")
    if len(metadata) != expected_n or metadata.id.isna().any() or not metadata.id.is_unique or set(metadata.id) != id_sets[0]:
        raise ValueError("Metadata validation IDs differ")
    if tier.county_fips.isna().any() or not tier.county_fips.is_unique:
        raise ValueError("Invalid county tier map")
    base = metadata.copy()
    for model, table in predictions.items():
        target = table[["id", "core_net_loss_real_2020"]].rename(columns={"core_net_loss_real_2020": f"target_{model}"})
        pred_col = "pred_m0_gamma_usd_2020" if model == "M0" else f"pred_{model.lower()}_usd_2020"
        target[f"pred_{model.lower()}"] = table[pred_col].to_numpy()
        base = base.merge(target, on="id", validate="one_to_one")
        if len(base) != expected_n:
            raise ValueError("Prediction join lost rows")
    for model in ("M0", "M1", "M2"):
        if not np.allclose(base["core_net_loss_real_2020"], base[f"target_{model}"], rtol=0, atol=1e-7):
            raise ValueError(f"{model} target differs by ID")
    base = base.rename(columns={"core_net_loss_real_2020": "y_usd"})
    base = base.merge(tier[["county_fips", "county_tier"]], on="county_fips", how="left", validate="many_to_one")
    base["county_tier"] = base["county_tier"].fillna("Sparse")
    if len(base) != expected_n or not np.isfinite(base.y_usd).all() or (base.y_usd <= 0).any():
        raise ValueError("Invalid validation target or tier join")
    return base


def run_s2_4(project_root: Path | None = None, *, replace_existing: bool = False,
             backup_dir: Path | None = None) -> dict:
    root = resolve_project_root(project_root)
    config = yaml.safe_load((root / "configs/config.yaml").read_text(encoding="utf-8"))
    base = root / "output/phase2_models"
    tables = base / "tables"
    outputs = (tables / "s2_4_validation_metrics.csv", base / "figures/s2_4_validation_overall.png")
    definition_output = tables / "s2_4_ser_definition.json"
    existing_outputs = [path for path in outputs if path.exists()]
    if existing_outputs:
        if not replace_existing or backup_dir is None:
            raise FileExistsError("S2.4 output already exists; verified backup required")
        for path in existing_outputs:
            saved = backup_dir / path.name
            if not saved.is_file() or not filecmp.cmp(path, saved, shallow=False):
                raise ValueError(f"Missing or mismatched backup: {saved}")
    if definition_output.exists():
        raise FileExistsError(definition_output)
    paths = {model: base / "predictions" / f"{model.lower()}_validation.parquet" for model in ("M0", "M1", "M2")}
    for path in (*paths.values(), tables / "county_tier_train.parquet", tables / "s2_1_fit_constants.json"):
        if not path.is_file():
            raise FileNotFoundError(path)
    constants = json.loads((tables / "s2_1_fit_constants.json").read_text(encoding="utf-8"))
    q90 = float(constants["q90_train"]["value"])
    if constants["q90_train"]["target"] != config["targets"]["primary_usd"] or constants["fit_split"] != "train":
        raise ValueError("S2.1 Q90 provenance differs")
    predictions = {model: pd.read_parquet(path) for model, path in paths.items()}
    master = resolve_pretest_parquet(root, config)
    with duckdb.connect() as con:
        metadata = con.execute(
            f'SELECT id, CAST(county_fips AS VARCHAR) AS county_fips, yearOfLoss, eval_flood_event, '
            f'core_net_loss_real_2020 FROM read_parquet({_sql_literal(master.as_posix())}) '
            "WHERE split_4way = 'validation' ORDER BY id"
        ).fetchdf()
    tier = pd.read_parquet(tables / "county_tier_train.parquet")
    joined = validate_and_join(predictions, metadata, tier,
                               int(config["temporal_split"]["validation"]["expected_rows"]))
    metrics = score_groups(joined, q90, int(config["project"]["n_min_stratum"]))
    tables.mkdir(parents=True, exist_ok=True)
    outputs[1].parent.mkdir(parents=True, exist_ok=True)
    metrics.to_csv(outputs[0], index=False)
    overall = metrics.loc[metrics.scope.eq("overall")]
    fig, axes = plt.subplots(1, 4, figsize=(16, 4))
    for ax, column, title in zip(axes, ("wape_ratio", "mae_usd_2020", "serious_mae_usd_2020", "ser_ratio"),
                                 ("WAPE (ratio)", "MAE (USD 2020)", "Serious MAE (USD 2020)", "SER (ratio)")):
        ax.bar(overall.model, overall[column], color=("#667788", "#3478a4", "#4a9673"))
        ax.set_title(title)
        ax.grid(axis="y", alpha=0.2)
    fig.suptitle("Validation 2020, M0–M2")
    fig.tight_layout()
    fig.savefig(outputs[1], dpi=200)
    plt.close(fig)
    definition = {"name": "Serious Error Rate", "status": "project implementation choice; not defined in frozen SPEC",
                  "serious_rule": "y_usd >= Q90_train", "q90_train_usd_2020": q90,
                  "error_rule": "abs(pred_usd - y_usd) / y_usd > 0.50, both directions, strict greater-than",
                  "relative_error_threshold": SER_RELATIVE_ERROR_THRESHOLD,
                  "numerator_column": "n_serious_errors", "denominator_column": "n_serious",
                  "rate_column": "ser_ratio", "rate_unit": "ratio 0-1",
                  "zero_serious_group": "ser_ratio is NA; n_serious_errors is 0",
                  "scope": "validation only"}
    definition_output.write_text(json.dumps(definition, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"metrics": metrics, "paths": (*outputs, definition_output), "q90": q90}


def run_s2_4_cliffs(project_root: Path | None = None) -> Path:
    """Add paired-model descriptive comparisons without replacing S2.4 results."""
    root = resolve_project_root(project_root)
    config = yaml.safe_load((root / "configs/config.yaml").read_text(encoding="utf-8"))
    base = root / "output/phase2_models"
    target = base / "tables/s2_4_cliffs_delta.csv"
    if target.exists():
        raise FileExistsError(target)
    paths = {model: base / "predictions" / f"{model.lower()}_validation.parquet" for model in ("M0", "M1", "M2")}
    predictions = {model: pd.read_parquet(path) for model, path in paths.items()}
    master = resolve_pretest_parquet(root, config)
    with duckdb.connect() as con:
        metadata = con.execute(
            f'SELECT id, CAST(county_fips AS VARCHAR) AS county_fips, yearOfLoss, eval_flood_event, '
            f'core_net_loss_real_2020 FROM read_parquet({_sql_literal(master.as_posix())}) '
            "WHERE split_4way = 'validation' ORDER BY id"
        ).fetchdf()
    tier = pd.read_parquet(base / "tables/county_tier_train.parquet")
    joined = validate_and_join(predictions, metadata, tier,
                               int(config["temporal_split"]["validation"]["expected_rows"]))
    paired_error_comparison(joined).to_csv(target, index=False)
    return target
