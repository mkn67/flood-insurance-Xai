"""S4.3: export verified, pre-Test data for the one-page audit demo.

No model is loaded and no master parquet is opened. Formal release is fail-closed.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
OUT = Path("output/phase4_selective/demo_ready")
MAX_BYTES = 10_000_000
SEED = 42
MODEL_NAMES = {"M0": "Gamma GLM", "M1": "LightGBM OpenFEMA", "M2": "LightGBM OpenFEMA + NOAA + SVI", "M3": "Hybrid / GLM residual"}
METHOD_NAMES = {"V0": "Pooled Split", "V1": "Mondrian Split", "V2": "Mondrian CQR", "V3": "Mondrian Time-Weighted", "V4": "Mondrian Delayed-Feedback ACI"}
STRATEGIES = ("Random", "Predicted-Loss", "CQR USD-width", "Dual-confidence", "Oracle-Error", "Oracle-Serious")
RANKING_STRATEGIES = (*STRATEGIES, "Validation width prototype")
AUTOMATION_GRID = (60, 65, 70, 75, 80, 85)
FILES = ("model_ladder", "uncertainty_ladder", "risk_coverage", "conformal_coverage", "claim_audit")
SCHEMAS = {
    "model_ladder": {"model": "string", "name": "string", "status": "string", "evaluation_role": "string", "split": "string", "n": "Int64", "wape_ratio": "float64", "serious_mae_usd_2020": "float64", "ser_ratio": "float64", "serious_share_error_ratio": "float64", "reason": "string"},
    "uncertainty_ladder": {"method": "string", "name": "string", "status": "string", "evaluation_role": "string", "split": "string", "n": "Int64", "coverage_ratio": "float64", "mean_width_usd_2020": "float64", "reason": "string"},
    "risk_coverage": {"strategy": "string", "split": "string", "evaluation_role": "string", "automation_rate": "float64", "wape_ratio": "float64", "ser_ratio": "float64", "serious_share_error_ratio": "float64", "serious_escalation_recall": "float64"},
    "conformal_coverage": {"method": "string", "split": "string", "evaluation_role": "string", "county_tier": "string", "n": "Int64", "coverage_ratio": "float64", "mean_width_usd_2020": "float64", "median_width_usd_2020": "float64", "ci_lower_ratio": "float64", "ci_upper_ratio": "float64"},
    "claim_audit": {"id": "string", "split": "string", "county_tier": "string", "y_pred_usd_2020": "float64", "lower_usd_2020": "float64", "upper_usd_2020": "float64", "width_usd_uncapped": "float64", "reliability_rank_full": "Int64", "n_ranked_full": "Int64", "rank_percentile_full": "float64", "evaluation_role": "string"},
}
SOURCE_KEYS = {"model_metrics": "model_ladder", "uncertainty_metrics": "uncertainty_ladder", "risk_coverage": "risk_coverage", "conformal_coverage": "conformal_coverage", "claim_audit": "claim_audit"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def assert_parquet_split(path: Path, allowed: set[str], *, allow_null: bool = False) -> None:
    """Reject mixed/unknown split row groups using metadata before reading row values."""
    parquet = pq.ParquetFile(path)
    meta = parquet.metadata
    names = [meta.schema.column(i).name for i in range(meta.num_columns)]
    if "split" not in names:
        raise ValueError(f"{path.name}: missing split metadata")
    index = names.index("split")
    for group_index in range(meta.num_row_groups):
        group = meta.row_group(group_index)
        if group.num_rows == 0:
            continue
        stats = group.column(index).statistics
        if stats is None or stats.null_count is None:
            raise ValueError(f"{path.name}: missing split statistics")
        if stats.null_count and not allow_null:
            raise ValueError(f"{path.name}: invalid null split metadata")
        if stats.null_count == group.num_rows:
            continue
        if not stats.has_min_max:
            raise ValueError(f"{path.name}: missing split min/max")
        bounds = (stats.min, stats.max)
        values = {value.decode("utf-8") if isinstance(value, bytes) else str(value) for value in bounds}
        if len(values) != 1 or not values.issubset(allowed):
            raise ValueError(f"{path.name}: forbidden split in parquet metadata")


def load_registry(path: Path | None) -> dict:
    """A registry entry requires path, SHA-256, split, and evaluation_role."""
    if path is None:
        return {"sources": {}}
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload.get("sources"), dict):
        raise ValueError("Registry must contain sources object")
    return payload


def empty_table(name: str) -> pd.DataFrame:
    return pd.DataFrame({column: pd.Series(dtype=dtype) for column, dtype in SCHEMAS[name].items()})


def _coerce_table(name: str, frame: pd.DataFrame) -> pd.DataFrame:
    schema = SCHEMAS[name]
    if set(frame.columns) != set(schema):
        raise ValueError(f"{name}: wrong schema; expected {list(schema)}")
    result = frame[list(schema)].copy()
    for column, dtype in schema.items():
        if dtype == "string":
            result[column] = result[column].astype("string")
        elif dtype == "Int64":
            result[column] = pd.to_numeric(result[column], errors="raise").astype("Int64")
        else:
            result[column] = pd.to_numeric(result[column], errors="raise").astype("float64")
            if np.isinf(result[column].to_numpy(dtype=float)).any():
                raise ValueError(f"{name}.{column}: infinity")
    return result


def _validate(name: str, frame: pd.DataFrame) -> pd.DataFrame:
    frame = _coerce_table(name, frame)
    if "split" in frame and not frame.split.dropna().isin(["validation", "calibration"]).all():
        raise ValueError(f"{name}: forbidden split")
    if name in ("risk_coverage", "conformal_coverage", "claim_audit") and len(frame):
        if frame[["split", "evaluation_role"]].isna().any().any() or not frame.evaluation_role.isin(["diagnostic", "formal"]).all():
            raise ValueError(f"{name}: missing or invalid split/evaluation role")
    if name in ("model_ladder", "uncertainty_ladder"):
        key = "model" if name == "model_ladder" else "method"
        expected = MODEL_NAMES if key == "model" else METHOD_NAMES
        if set(frame[key]) != set(expected) or not frame[key].is_unique:
            raise ValueError(f"{name}: missing or duplicate ladder entry")
        for _, row in frame.iterrows():
            metric_columns = [c for c, dtype in SCHEMAS[name].items() if dtype in ("Int64", "float64")]
            if row["status"] == "unavailable" and any(pd.notna(row[c]) for c in metric_columns):
                raise ValueError(f"{name}: unavailable row has metrics")
            if row["status"] not in ("unavailable", "diagnostic", "approved_formal"):
                raise ValueError(f"{name}: invalid status")
            if row["status"] != "unavailable":
                required = ("n", "wape_ratio", "serious_mae_usd_2020", "ser_ratio") if name == "model_ladder" else ("n", "coverage_ratio", "mean_width_usd_2020")
                if any(pd.isna(row[c]) for c in required):
                    raise ValueError(f"{name}: available row has missing metrics")
                if pd.isna(row["split"]) or row["evaluation_role"] not in ("diagnostic", "formal"):
                    raise ValueError(f"{name}: available row lacks provenance")
                if row["status"] == "approved_formal" and row["evaluation_role"] != "formal":
                    raise ValueError(f"{name}: formal status with diagnostic role")
                if row["n"] <= 0:
                    raise ValueError(f"{name}: invalid count")
                if name == "model_ladder":
                    if row["wape_ratio"] < 0 or row["serious_mae_usd_2020"] < 0 or not 0 <= row["ser_ratio"] <= 1:
                        raise ValueError("model_ladder: invalid metric range")
                    share = row["serious_share_error_ratio"]
                    if pd.notna(share) and not 0 <= share <= 1:
                        raise ValueError("model_ladder: invalid Serious Share Error")
                elif not 0 <= row["coverage_ratio"] <= 1 or row["mean_width_usd_2020"] < 0:
                    raise ValueError("uncertainty_ladder: invalid metric range")
    if name in ("risk_coverage", "conformal_coverage") and len(frame):
        numeric = (["automation_rate", "wape_ratio"]
                   if name == "risk_coverage" else ["n", "coverage_ratio", "mean_width_usd_2020"])
        if frame[numeric].isna().any().any():
            raise ValueError(f"{name}: missing numeric values")
        if name == "risk_coverage":
            levels = frame.automation_rate.mul(100).round().astype(int)
            if not levels.isin(AUTOMATION_GRID).all() or not np.allclose(frame.automation_rate, levels / 100, rtol=0, atol=1e-10):
                raise ValueError("risk_coverage: automation rate outside registered grid")
            if not frame.strategy.isin(STRATEGIES).all() or frame[["strategy", "split", "evaluation_role", "automation_rate"]].duplicated().any():
                raise ValueError("risk_coverage: invalid or duplicate strategy/rate")
            if (frame.wape_ratio < 0).any():
                raise ValueError("risk_coverage: negative WAPE")
            for metric in ("ser_ratio", "serious_share_error_ratio", "serious_escalation_recall"):
                if not frame[metric].dropna().between(0, 1).all():
                    raise ValueError(f"risk_coverage: {metric} outside 0–1")
        if name == "conformal_coverage" and not frame.coverage_ratio.between(0, 1).all():
            raise ValueError("conformal_coverage: coverage outside 0–1")
        if name == "conformal_coverage":
            if not frame.method.isin(METHOD_NAMES).all() or not frame.county_tier.isin(["ALL", "Dense", "Moderate", "Sparse"]).all() or frame[["method", "split", "evaluation_role", "county_tier"]].duplicated().any():
                raise ValueError("conformal_coverage: invalid or duplicate method/tier")
            if (frame.n <= 0).any() or (frame.mean_width_usd_2020 < 0).any():
                raise ValueError("conformal_coverage: invalid count or width")
            for optional in ("median_width_usd_2020", "ci_lower_ratio", "ci_upper_ratio"):
                if optional.startswith("ci_") and not frame[optional].dropna().between(0, 1).all():
                    raise ValueError("conformal_coverage: invalid CI")
                if optional == "median_width_usd_2020" and (frame[optional].dropna() < 0).any():
                    raise ValueError("conformal_coverage: invalid median width")
            if ((frame.ci_lower_ratio.notna() ^ frame.ci_upper_ratio.notna()).any()
                    or (frame.ci_lower_ratio.dropna() > frame.ci_upper_ratio.dropna()).any()):
                raise ValueError("conformal_coverage: incomplete or reversed CI")
    if name == "claim_audit" and len(frame):
        if frame.id.isna().any() or not frame.id.is_unique:
            raise ValueError("claim_audit: duplicate or missing ID")
        if frame[["y_pred_usd_2020", "lower_usd_2020", "upper_usd_2020", "width_usd_uncapped", "rank_percentile_full"]].isna().any().any():
            raise ValueError("claim_audit: missing numeric value")
        if (frame[["y_pred_usd_2020", "lower_usd_2020", "upper_usd_2020", "width_usd_uncapped"]] < 0).any().any() or (frame.lower_usd_2020 > frame.upper_usd_2020).any():
            raise ValueError("claim_audit: invalid interval")
        if frame[["reliability_rank_full", "n_ranked_full"]].isna().any().any() or (frame.reliability_rank_full < 1).any() or (frame.reliability_rank_full > frame.n_ranked_full).any():
            raise ValueError("claim_audit: invalid full-population rank")
        if ((frame.rank_percentile_full < 0) | (frame.rank_percentile_full > 1)).any():
            raise ValueError("claim_audit: invalid percentile")
        if not frame.county_tier.isin(["Dense", "Moderate", "Sparse"]).all() or not frame.evaluation_role.isin(["diagnostic", "formal"]).all():
            raise ValueError("claim_audit: invalid tier or evaluation role")
        if (frame.width_usd_uncapped + 1e-7 < frame.upper_usd_2020 - frame.lower_usd_2020).any():
            raise ValueError("claim_audit: uncapped width below capped width")
    return frame


def auto_accept(frame: pd.DataFrame, automation_rate: float) -> pd.Series:
    """Apply the saved full-population rank; never rank the sampled demo rows."""
    if not 0.60 <= automation_rate <= 0.85:
        raise ValueError("Automation rate must be 60–85%")
    return frame.reliability_rank_full <= np.floor(automation_rate * frame.n_ranked_full)


def _verified_source(root: Path, key: str, entry: dict) -> tuple[Path, dict]:
    required = {"path", "sha256", "split", "evaluation_role"}
    if not required.issubset(entry):
        raise ValueError(f"{key}: incomplete provenance")
    if entry["split"] not in ("validation", "calibration"):
        raise ValueError(f"{key}: Test and mixed splits are forbidden")
    if key == "claim_audit" and entry.get("ranking_strategy") not in RANKING_STRATEGIES:
        raise ValueError("claim_audit: ranking_strategy provenance is required")
    relative = Path(entry["path"])
    path = (root / relative).resolve()
    if relative.is_absolute() or not path.is_relative_to((root / "output").resolve()):
        raise ValueError(f"{key}: source must be inside output")
    if not path.is_file():
        raise FileNotFoundError(path)
    actual = sha256(path)
    if actual != entry["sha256"].upper():
        raise ValueError(f"{key}: SHA-256 mismatch")
    provenance = {"path": entry["path"], "sha256": actual, "split": entry["split"], "evaluation_role": entry["evaluation_role"]}
    if key == "claim_audit":
        provenance["ranking_strategy"] = entry["ranking_strategy"]
    return path, provenance


def _read_registered(path: Path, name: str, entry: dict) -> pd.DataFrame:
    if path.suffix == ".parquet":
        assert_parquet_split(path, {entry["split"]})
    elif not (name == "model_ladder" and entry.get("format") == "s2_4_validation_metrics" and path.suffix == ".csv"):
        raise ValueError("Only Parquet or native S2.4 metrics CSV are supported")
    frame = pd.read_parquet(path) if path.suffix == ".parquet" else pd.read_csv(path)
    if name == "model_ladder" and entry.get("format") == "s2_4_validation_metrics":
        required = {"scope", "group", "model", "n", "wape_ratio", "serious_mae_usd_2020", "ser_ratio"}
        if not required.issubset(frame.columns):
            raise ValueError("S2.4 metrics schema mismatch")
        frame = frame.loc[frame.scope.eq("overall") & frame.group.eq("All") & frame.model.isin(["M0", "M1", "M2"])]
        frame = frame[["model", "n", "wape_ratio", "serious_mae_usd_2020", "ser_ratio"]].copy()
        frame["name"] = frame.model.map(MODEL_NAMES)
        frame["status"] = "diagnostic"
        frame["evaluation_role"] = entry["evaluation_role"]
        frame["split"] = entry["split"]
        frame["serious_share_error_ratio"] = np.nan
        frame["reason"] = "Validation S2.4; Serious Share Error is an S4.2 metric"
    if name in ("model_ladder", "uncertainty_ladder"):
        frame = _coerce_table(name, frame)
        key = "model" if name == "model_ladder" else "method"
        if frame[key].isna().any() or not frame[key].is_unique or not set(frame[key]).issubset(MODEL_NAMES if key == "model" else METHOD_NAMES):
            raise ValueError(f"{name}: invalid or duplicate ladder code")
    else:
        frame = _validate(name, frame)
    if "split" in frame and len(frame) and not frame.split.eq(entry["split"]).all():
        raise ValueError(f"{name}: split differs from registry")
    if "evaluation_role" in frame and len(frame) and not frame.evaluation_role.eq(entry["evaluation_role"]).all():
        raise ValueError(f"{name}: evaluation role differs from registry")
    return frame


def _validate_full_ranking(frame: pd.DataFrame, entry: dict) -> None:
    """The source must contain every ranked claim before demo sampling."""
    n_full = entry.get("n_ranked_full")
    if not isinstance(n_full, int) or n_full <= 0 or len(frame) != n_full:
        raise ValueError("claim_audit: join completeness / full-population count failed")
    if not frame.n_ranked_full.eq(n_full).all():
        raise ValueError("claim_audit: inconsistent full-population count")
    ranks = frame.reliability_rank_full.to_numpy(dtype=np.int64)
    if not np.array_equal(np.sort(ranks), np.arange(1, n_full + 1)):
        raise ValueError("claim_audit: incomplete or duplicate full-population rank")


def _ladder(name: str, incoming: pd.DataFrame | None, reasons: dict[str, str]) -> pd.DataFrame:
    labels = MODEL_NAMES if name == "model_ladder" else METHOD_NAMES
    key = "model" if name == "model_ladder" else "method"
    rows = []
    for code, label in labels.items():
        row = {column: pd.NA for column in SCHEMAS[name]}
        row.update({key: code, "name": label, "status": "unavailable", "reason": reasons.get(code, "No verified artifact")})
        if incoming is not None and code in set(incoming[key]):
            raw = incoming.loc[incoming[key].eq(code)]
            if len(raw) != 1:
                raise ValueError(f"{name}: duplicate {code}")
            row.update(raw.iloc[0].to_dict())
            row["name"] = label
        rows.append(row)
    return _validate(name, pd.DataFrame(rows))


def _sample_claims(frame: pd.DataFrame, limit: int | None) -> tuple[pd.DataFrame, str]:
    frame = frame.sort_values("id").reset_index(drop=True)
    if limit is None or len(frame) <= limit:
        return frame, "none"
    if limit < 1:
        raise ValueError("sample limit must be positive")
    chosen = frame.sample(n=limit, random_state=SEED).sort_values("id").reset_index(drop=True)
    return chosen, f"uniform_without_replacement_seed_{SEED}"


def export_demo(project_root: Path | None = None, *, mode: str = "partial", registry_path: Path | None = None,
                replace: bool = False, sample_limit: int | None = None, max_bytes: int = MAX_BYTES) -> dict:
    """Export five tables atomically. Formal mode requires an explicit Gate 3 release."""
    root = (project_root or ROOT).resolve()
    if mode not in ("partial", "formal"):
        raise ValueError("mode must be partial or formal")
    registry = load_registry(registry_path)
    release = registry.get("release", {})
    if mode == "formal" and not all(release.get(k) is True for k in ("gate3_approved", "rq1_rolling_origin_complete", "v2_cqr_approved", "rq2_resolved", "s4_2_approved")):
        raise ValueError("Formal export blocked: Gate 3/S4.2 release is incomplete")
    sources = registry["sources"]
    unknown = set(sources) - set(SOURCE_KEYS)
    if unknown:
        raise ValueError(f"Unknown source keys: {sorted(unknown)}")
    verified = {}
    incoming = {}
    for key, entry in sorted(sources.items()):
        path, provenance = _verified_source(root, key, entry)
        verified[key] = provenance
        incoming[key] = _read_registered(path, SOURCE_KEYS[key], entry)
    reasons = {"M3": "M3 artifact unavailable; Jensen-compatible model not implemented", "V2": "Registered Mondrian CQR unavailable"}
    tables = {
        "model_ladder": _ladder("model_ladder", incoming.get("model_metrics"), reasons),
        "uncertainty_ladder": _ladder("uncertainty_ladder", incoming.get("uncertainty_metrics"), reasons),
        "risk_coverage": incoming.get("risk_coverage", empty_table("risk_coverage")),
        "conformal_coverage": incoming.get("conformal_coverage", empty_table("conformal_coverage")),
        "claim_audit": incoming.get("claim_audit", empty_table("claim_audit")),
    }
    if mode == "formal":
        if set(sources) != set(SOURCE_KEYS) or any((tables[name].status != "approved_formal").any() for name in ("model_ladder", "uncertainty_ladder")) or any(tables[name].empty for name in ("risk_coverage", "conformal_coverage", "claim_audit")):
            raise ValueError("Formal export requires complete approved ladders and S4.2 data")
        if any(info["evaluation_role"] != "formal" or sources[key].get("approved") is not True for key, info in verified.items()):
            raise ValueError("Formal export cannot use diagnostic sources")
    for name in ("risk_coverage", "conformal_coverage", "claim_audit"):
        tables[name] = _validate(name, tables[name])
    if not tables["claim_audit"].empty and "claim_audit" in sources:
        _validate_full_ranking(tables["claim_audit"], sources["claim_audit"])
    tables["claim_audit"], sampling = _sample_claims(tables["claim_audit"], sample_limit)
    destination = root / OUT
    if destination.exists() and not replace:
        raise FileExistsError(destination)
    if max_bytes <= 0:
        raise ValueError("max_bytes must be positive")
    parent = destination.parent
    parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix="demo_ready_stage_", dir=parent))
    backup = None
    try:
        for name in FILES:
            tables[name].to_parquet(stage / f"{name}.parquet", index=False, compression="zstd")
        total = sum((stage / f"{name}.parquet").stat().st_size for name in FILES)
        if total >= max_bytes:
            raise ValueError(f"Demo parquet total {total} exceeds limit {max_bytes}")
        metadata = {"mode": mode, "seed": SEED, "test_accessed": False, "sources": verified,
                    "source_registry_sha256": sha256(registry_path) if registry_path else None,
                    "release": release, "sampling": sampling, "sample_metrics_recomputed": False,
                    "paurc": registry.get("paurc") if mode == "formal" else None,
                    "rows": {name: len(tables[name]) for name in FILES},
                    "bytes": {name: (stage / f"{name}.parquet").stat().st_size for name in FILES},
                    "output_sha256": {name: sha256(stage / f"{name}.parquet") for name in FILES},
                    "total_parquet_bytes": total,
                    "missing": {name: "No verified source" for name in ("risk_coverage", "conformal_coverage", "claim_audit") if tables[name].empty},
                    "metric_definitions": {"wape_ratio": "sum(abs(y-pred))/sum(y)",
                       "serious_mae_usd_2020": "MAE for y >= frozen Q90_train",
                       "ser_ratio": "project choice: count(abs(pred-y)/y > 0.50 among Serious)/count(Serious)",
                       "serious_share_error_ratio": "sum(abs(y-pred) for Serious auto-accepted)/sum(abs(y-pred) for all Serious)",
                       "coverage_ratio": "fraction inside policy-limit-capped interval; cap only if limit > 0",
                       "ranking": "absolute USD uncapped width; use saved full-population rank"}}
        (stage / "metadata.json").write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        if destination.exists():
            backup = parent / (destination.name + ".previous")
            if backup.exists():
                raise FileExistsError(backup)
            destination.rename(backup)
        try:
            stage.rename(destination)
        except Exception:
            if backup is not None:
                backup.rename(destination)
            raise
        return metadata
    finally:
        if stage.exists():
            shutil.rmtree(stage)
