"""Synthetic-only tests: never open the project master or Test artifact."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from scripts.phase4_demo_export import (
    FILES, MODEL_NAMES, METHOD_NAMES, SCHEMAS, _ladder, _validate, auto_accept,
    empty_table, export_demo, sha256,
)


def _source(root: Path, key: str, frame: pd.DataFrame, role="diagnostic") -> dict:
    path = root / "output" / f"{key}.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(path, index=False)
    return {"path": str(path.relative_to(root)).replace("\\", "/"), "sha256": sha256(path),
            "split": "validation", "evaluation_role": role,
            **({"n_ranked_full": len(frame), "ranking_strategy": "CQR USD-width"} if key == "claim_audit" else {})}


def _registry(root: Path, sources: dict, release=None) -> Path:
    path = root / "registry.json"
    path.write_text(json.dumps({"sources": sources, "release": release or {}}), encoding="utf-8")
    return path


def _claims() -> pd.DataFrame:
    return pd.DataFrame({"id": ["b", "a", "c"], "split": ["validation"] * 3,
        "county_tier": ["Dense"] * 3, "y_pred_usd_2020": [10.0] * 3,
        "lower_usd_2020": [1.0] * 3, "upper_usd_2020": [20.0] * 3,
        "width_usd_uncapped": [25.0] * 3, "reliability_rank_full": pd.Series([1, 2, 3], dtype="Int64"),
        "n_ranked_full": pd.Series([3] * 3, dtype="Int64"),
        "rank_percentile_full": [0.0, 0.5, 1.0], "evaluation_role": ["diagnostic"] * 3})


def test_empty_partial_has_all_contracts_and_no_fake_claims(tmp_path):
    meta = export_demo(tmp_path)
    assert meta["mode"] == "partial" and meta["test_accessed"] is False
    assert meta["rows"] == {"model_ladder": 4, "uncertainty_ladder": 5,
                            "risk_coverage": 0, "conformal_coverage": 0, "claim_audit": 0}
    folder = tmp_path / "output/phase4_selective/demo_ready"
    for name in FILES:
        assert list(pd.read_parquet(folder / f"{name}.parquet").columns) == list(SCHEMAS[name])
    assert pd.read_parquet(folder / "model_ladder.parquet").wape_ratio.isna().all()
    assert meta["total_parquet_bytes"] < 10_000_000
    with pytest.raises(FileExistsError):
        export_demo(tmp_path)


@pytest.mark.parametrize("problem", ["missing", "hash", "schema", "duplicate", "nan", "inf", "test", "join"])
def test_rejects_invalid_claim_sources_before_publication(tmp_path, problem):
    frame = _claims()
    if problem == "schema":
        frame = frame.drop(columns="county_tier")
    elif problem == "duplicate":
        frame.loc[1, "id"] = "b"
    elif problem == "nan":
        frame.loc[1, "y_pred_usd_2020"] = np.nan
    elif problem == "inf":
        frame.loc[1, "width_usd_uncapped"] = np.inf
    elif problem == "test":
        frame.loc[1, "split"] = "test"
    elif problem == "join":
        frame = frame.iloc[:-1].copy()
    entry = _source(tmp_path, "claim_audit", frame)
    if problem == "missing":
        (tmp_path / entry["path"]).unlink()
    elif problem == "hash":
        entry["sha256"] = "0" * 64
    reg = _registry(tmp_path, {"claim_audit": entry})
    with pytest.raises((ValueError, FileNotFoundError)):
        export_demo(tmp_path, registry_path=reg)
    assert not (tmp_path / "output/phase4_selective/demo_ready").exists()


def test_sampling_and_threshold_use_full_population(tmp_path):
    entry = _source(tmp_path, "claim_audit", _claims())
    reg = _registry(tmp_path, {"claim_audit": entry})
    export_demo(tmp_path, registry_path=reg, sample_limit=2)
    saved = pd.read_parquet(tmp_path / "output/phase4_selective/demo_ready/claim_audit.parquet")
    assert len(saved) == 2
    assert saved.n_ranked_full.eq(3).all()
    full = _claims()
    assert auto_accept(full, 0.60).tolist() == [True, False, False]
    assert auto_accept(full.iloc[:2], 0.60).tolist() == [True, False]


def test_formal_rejects_missing_gate_and_incomplete_ladders(tmp_path):
    with pytest.raises(ValueError, match="Gate 3"):
        export_demo(tmp_path, mode="formal")
    release = {key: True for key in ("gate3_approved", "rq1_rolling_origin_complete",
               "v2_cqr_approved", "rq2_resolved", "s4_2_approved")}
    with pytest.raises(ValueError, match="complete approved"):
        export_demo(tmp_path, mode="formal", registry_path=_registry(tmp_path, {}, release))


def test_ladders_keep_registered_codes_and_null_missing_metrics():
    model = _ladder("model_ladder", None, {})
    uncertainty = _ladder("uncertainty_ladder", None, {})
    assert model.model.tolist() == list(MODEL_NAMES)
    assert uncertainty.method.tolist() == list(METHOD_NAMES)
    assert model.loc[model.model.eq("M3"), "wape_ratio"].isna().all()
    with pytest.raises(ValueError, match="missing or duplicate"):
        _validate("model_ladder", model.iloc[:-1])


def test_ladder_metric_ranges_fail_closed():
    model = _ladder("model_ladder", None, {})
    model.loc[model.model.eq("M0"), ["status", "evaluation_role", "split", "n", "wape_ratio", "serious_mae_usd_2020", "ser_ratio"]] = ["diagnostic", "diagnostic", "validation", 10, -0.1, 5.0, 0.2]
    with pytest.raises(ValueError, match="invalid metric range"):
        _validate("model_ladder", model)
    model.loc[model.model.eq("M0"), "wape_ratio"] = 0.1
    model.loc[model.model.eq("M0"), "serious_share_error_ratio"] = 1.1
    with pytest.raises(ValueError, match="invalid Serious Share Error"):
        _validate("model_ladder", model)


def test_size_failure_leaves_existing_output_intact(tmp_path):
    first = export_demo(tmp_path)
    folder = tmp_path / "output/phase4_selective/demo_ready"
    before = sha256(folder / "metadata.json")
    with pytest.raises(ValueError, match="exceeds limit"):
        export_demo(tmp_path, replace=True, max_bytes=1)
    assert sha256(folder / "metadata.json") == before
    assert first["total_parquet_bytes"] > 1


def test_verified_native_s2_metrics_are_mapped_without_serious_share_error(tmp_path):
    native = pd.DataFrame({"scope": ["overall"] * 3, "group": ["All"] * 3,
        "model": ["M0", "M1", "M2"], "n": [10] * 3,
        "wape_ratio": [0.8, 0.7, 0.6], "serious_mae_usd_2020": [20.0, 21.0, 22.0],
        "ser_ratio": [0.2, 0.3, 0.4]})
    native_path = tmp_path / "output/model_metrics.csv"
    native_path.parent.mkdir(parents=True, exist_ok=True)
    native.to_csv(native_path, index=False)
    entry = {"path": "output/model_metrics.csv", "sha256": sha256(native_path),
             "split": "validation", "evaluation_role": "diagnostic"}
    entry["format"] = "s2_4_validation_metrics"
    export_demo(tmp_path, registry_path=_registry(tmp_path, {"model_metrics": entry}))
    saved = pd.read_parquet(tmp_path / "output/phase4_selective/demo_ready/model_ladder.parquet")
    assert saved.loc[saved.model.eq("M2"), "wape_ratio"].iloc[0] == pytest.approx(0.6)
    assert saved.serious_share_error_ratio.isna().all()
    assert saved.loc[saved.model.eq("M3"), "status"].iloc[0] == "unavailable"


def test_sampling_is_deterministic_and_keeps_original(tmp_path):
    entry = _source(tmp_path, "claim_audit", _claims())
    source = tmp_path / entry["path"]
    source_hash = sha256(source)
    registry = _registry(tmp_path, {"claim_audit": entry})
    export_demo(tmp_path, registry_path=registry, sample_limit=2)
    folder = tmp_path / "output/phase4_selective/demo_ready"
    first = sha256(folder / "claim_audit.parquet")
    export_demo(tmp_path, registry_path=registry, sample_limit=2, replace=True)
    assert sha256(folder / "claim_audit.parquet") == first
    assert sha256(source) == source_hash
    assert (tmp_path / "output/phase4_selective/demo_ready.previous").is_dir()


def test_split_preflight_rejects_test_before_pandas_reads_rows(tmp_path, monkeypatch):
    frame = _claims()
    frame.loc[1, "split"] = "test"
    entry = _source(tmp_path, "claim_audit", frame)
    registry = _registry(tmp_path, {"claim_audit": entry})
    monkeypatch.setattr(pd, "read_parquet", lambda *args, **kwargs: pytest.fail("row data was read"))
    with pytest.raises(ValueError, match="forbidden split in parquet metadata"):
        export_demo(tmp_path, registry_path=registry)


def test_split_preflight_rejects_test_between_allowed_min_max(tmp_path, monkeypatch):
    frame = _claims()
    frame["split"] = ["calibration", "test", "validation"]
    entry = _source(tmp_path, "claim_audit", frame)
    registry = _registry(tmp_path, {"claim_audit": entry})
    monkeypatch.setattr(pd, "read_parquet", lambda *args, **kwargs: pytest.fail("row data was read"))
    with pytest.raises(ValueError, match="forbidden split in parquet metadata"):
        export_demo(tmp_path, registry_path=registry)


@pytest.mark.parametrize("splits", [
    ["validation", "calibration", "validation"],
    ["validation", None, "validation"],
    ["validation", "train", "validation"],
])
def test_split_preflight_rejects_mixed_null_or_invalid_splits(tmp_path, monkeypatch, splits):
    frame = _claims()
    frame["split"] = splits
    entry = _source(tmp_path, "claim_audit", frame)
    registry = _registry(tmp_path, {"claim_audit": entry})
    monkeypatch.setattr(pd, "read_parquet", lambda *args, **kwargs: pytest.fail("row data was read"))
    with pytest.raises(ValueError, match="split"):
        export_demo(tmp_path, registry_path=registry)


def test_split_preflight_rejects_missing_row_group_statistics(tmp_path, monkeypatch):
    import pyarrow as pa
    import pyarrow.parquet as pq

    frame = _claims()
    entry = _source(tmp_path, "claim_audit", frame)
    path = tmp_path / entry["path"]
    pq.write_table(pa.Table.from_pandas(frame, preserve_index=False), path, write_statistics=False)
    entry["sha256"] = sha256(path)
    registry = _registry(tmp_path, {"claim_audit": entry})
    monkeypatch.setattr(pd, "read_parquet", lambda *args, **kwargs: pytest.fail("row data was read"))
    with pytest.raises(ValueError, match="missing split statistics"):
        export_demo(tmp_path, registry_path=registry)


def test_sampling_is_stable_when_source_row_order_changes(tmp_path):
    entry = _source(tmp_path, "claim_audit", _claims())
    registry = _registry(tmp_path, {"claim_audit": entry})
    export_demo(tmp_path, registry_path=registry, sample_limit=2)
    folder = tmp_path / "output/phase4_selective/demo_ready"
    first_ids = pd.read_parquet(folder / "claim_audit.parquet").id.tolist()
    source = tmp_path / entry["path"]
    pd.read_parquet(source).iloc[::-1].to_parquet(source, index=False)
    entry["sha256"] = sha256(source)
    _registry(tmp_path, {"claim_audit": entry})
    export_demo(tmp_path, registry_path=registry, sample_limit=2, replace=True)
    assert pd.read_parquet(folder / "claim_audit.parquet").id.tolist() == first_ids


def test_large_synthetic_source_is_sampled_below_limit(tmp_path):
    n = 30_000
    base = _claims().iloc[[0]].copy()
    rows = pd.concat([base] * n, ignore_index=True)
    rows["id"] = [f"synthetic_{i:06d}" for i in range(n)]
    rows["reliability_rank_full"] = pd.Series(np.arange(1, n + 1), dtype="Int64")
    rows["n_ranked_full"] = pd.Series([n] * n, dtype="Int64")
    rows["rank_percentile_full"] = np.arange(n) / (n - 1)
    entry = _source(tmp_path, "claim_audit", rows)
    metadata = export_demo(tmp_path, registry_path=_registry(tmp_path, {"claim_audit": entry}), sample_limit=1_000)
    assert metadata["rows"]["claim_audit"] == 1_000
    assert metadata["total_parquet_bytes"] < 10_000_000
    assert metadata["sampling"] == "uniform_without_replacement_seed_42"
