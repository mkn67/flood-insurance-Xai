"""S4.4 tests use only temporary synthetic demo bundles."""

import json

import pandas as pd
import pytest

from app.audit_data import (DemoDataError, available_risk, bundle_fingerprint,
                            claim_decision, load_demo, risk_rows, routing_counts)
from scripts.phase4_demo_export import export_demo, sha256


def _claim_rows():
    return pd.DataFrame({"id": ["A", "B", "C"], "split": ["validation"] * 3,
        "county_tier": ["Dense", "Moderate", "Sparse"],
        "y_pred_usd_2020": [100.0, 200.0, 300.0],
        "lower_usd_2020": [50.0, 100.0, 200.0],
        "upper_usd_2020": [150.0, 300.0, 400.0],
        "width_usd_uncapped": [120.0, 250.0, 350.0],
        "reliability_rank_full": pd.Series([1, 2, 3], dtype="Int64"),
        "n_ranked_full": pd.Series([3, 3, 3], dtype="Int64"),
        "rank_percentile_full": [0.0, 0.5, 1.0],
        "evaluation_role": ["diagnostic"] * 3})


def _source(root, name, frame):
    path = root / "output" / f"{name}.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(path, index=False)
    entry = {"path": str(path.relative_to(root)).replace("\\", "/"),
             "sha256": sha256(path), "split": "validation", "evaluation_role": "diagnostic"}
    if name == "claim_audit":
        entry["n_ranked_full"] = len(frame)
        entry["ranking_strategy"] = "CQR USD-width"
    return entry


def _registry(root, entries):
    path = root / "registry.json"
    path.write_text(json.dumps({"sources": entries}), encoding="utf-8")
    return path


def test_empty_bundle_loads_and_has_no_research_kpis(tmp_path):
    export_demo(tmp_path)
    folder = tmp_path / "output/phase4_selective/demo_ready"
    metadata, tables = load_demo(folder)
    assert metadata["mode"] == "partial"
    assert tables["claim_audit"].empty and tables["risk_coverage"].empty
    assert routing_counts(tables["claim_audit"], .8) is None


def test_claim_routing_uses_full_rank_and_escalates(tmp_path):
    entry = _source(tmp_path, "claim_audit", _claim_rows())
    export_demo(tmp_path, registry_path=_registry(tmp_path, {"claim_audit": entry}), sample_limit=2)
    _, tables = load_demo(tmp_path / "output/phase4_selective/demo_ready")
    sample = tables["claim_audit"]
    counts = routing_counts(sample, .8)
    assert counts == {"target_rate": .8, "actual_rate": 2/3, "auto_accept": 2,
                      "escalate": 1, "sampled_rows": 2}
    assert claim_decision(_claim_rows().iloc[2], .8) == "Escalate"
    assert claim_decision(_claim_rows().iloc[0], .8) == "Auto-accept"
    with pytest.raises(ValueError):
        routing_counts(sample, .59)
    with pytest.raises(ValueError):
        routing_counts(sample, .86)


def test_exact_risk_rate_no_interpolation_and_dual_gate():
    frame = pd.DataFrame({"strategy": ["Random", "Random", "Dual-confidence"],
        "automation_rate": [.6, .8, .8], "wape_ratio": [.5, .4, .3]})
    assert risk_rows(frame, .7, "Random", dual_allowed=False).empty
    assert risk_rows(frame, .8, "Random", dual_allowed=False).wape_ratio.iloc[0] == .4
    assert "Dual-confidence" not in set(available_risk(frame, dual_allowed=False).strategy)
    assert risk_rows(frame, .8, "Dual-confidence", dual_allowed=True).wape_ratio.iloc[0] == .3


@pytest.mark.parametrize("rate,accepted", [(.60, 3), (.65, 3), (.70, 3), (.75, 3), (.80, 4), (.85, 4)])
def test_all_slider_rates_and_rank_boundary(rate, accepted):
    claims = _claim_rows()
    claims["n_ranked_full"] = 5
    counts = routing_counts(claims, rate)
    assert counts["auto_accept"] == accepted
    assert counts["escalate"] == 5 - accepted
    assert counts["actual_rate"] == accepted / 5
    boundary = claims.iloc[0].copy()
    boundary["reliability_rank_full"] = accepted
    assert claim_decision(boundary, rate) == "Auto-accept"
    boundary["reliability_rank_full"] = accepted + 1
    assert claim_decision(boundary, rate) == "Escalate"


@pytest.mark.parametrize("problem", ["missing", "hash", "schema", "rows", "provenance"])
def test_corrupt_bundle_is_fail_closed(tmp_path, problem):
    export_demo(tmp_path)
    folder = tmp_path / "output/phase4_selective/demo_ready"
    meta_path = folder / "metadata.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    target = folder / "risk_coverage.parquet"
    if problem == "missing":
        target.unlink()
    elif problem == "hash":
        meta["output_sha256"]["risk_coverage"] = "0" * 64
    elif problem == "schema":
        pd.DataFrame({"wrong": []}).to_parquet(target)
        meta["output_sha256"]["risk_coverage"] = sha256(target)
        meta["bytes"]["risk_coverage"] = target.stat().st_size
        meta["total_parquet_bytes"] = sum(meta["bytes"].values())
    elif problem == "rows":
        meta["rows"]["model_ladder"] = 99
    else:
        meta["test_accessed"] = True
    if problem != "missing":
        meta_path.write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(DemoDataError):
        load_demo(folder)


def test_fingerprint_changes_after_valid_replacement(tmp_path):
    export_demo(tmp_path)
    folder = tmp_path / "output/phase4_selective/demo_ready"
    first = bundle_fingerprint(folder)
    entry = _source(tmp_path, "claim_audit", _claim_rows())
    export_demo(tmp_path, registry_path=_registry(tmp_path, {"claim_audit": entry}), replace=True)
    assert bundle_fingerprint(folder) != first


def test_ladder_metric_without_source_provenance_is_rejected(tmp_path):
    export_demo(tmp_path)
    folder = tmp_path / "output/phase4_selective/demo_ready"
    path = folder / "model_ladder.parquet"
    model = pd.read_parquet(path)
    model.loc[model.model.eq("M0"), ["status", "evaluation_role", "split", "n", "wape_ratio", "serious_mae_usd_2020", "ser_ratio"]] = ["diagnostic", "diagnostic", "validation", 10, .8, 20.0, .2]
    model.to_parquet(path, index=False)
    metadata_path = folder / "metadata.json"
    meta = json.loads(metadata_path.read_text(encoding="utf-8"))
    meta["output_sha256"]["model_ladder"] = sha256(path)
    meta["bytes"]["model_ladder"] = path.stat().st_size
    meta["total_parquet_bytes"] = sum(meta["bytes"].values())
    metadata_path.write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(DemoDataError, match="missing source provenance"):
        load_demo(folder)


def test_app_preflight_rejects_test_before_pandas_reads_rows(tmp_path, monkeypatch):
    export_demo(tmp_path)
    folder = tmp_path / "output/phase4_selective/demo_ready"
    path = folder / "risk_coverage.parquet"
    data = pd.DataFrame({"strategy": ["Random"], "split": ["test"],
        "evaluation_role": ["diagnostic"], "automation_rate": [.8],
        "wape_ratio": [.5], "ser_ratio": [.2],
        "serious_share_error_ratio": [.3], "serious_escalation_recall": [.4]})
    data.to_parquet(path, index=False)
    meta_path = folder / "metadata.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["output_sha256"]["risk_coverage"] = sha256(path)
    meta["bytes"]["risk_coverage"] = path.stat().st_size
    meta["rows"]["risk_coverage"] = 1
    meta["total_parquet_bytes"] = sum(meta["bytes"].values())
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    monkeypatch.setattr(pd, "read_parquet", lambda *args, **kwargs: pytest.fail("row data was read"))
    with pytest.raises(DemoDataError, match="forbidden split in parquet metadata"):
        load_demo(folder)


@pytest.mark.parametrize("problem", ["mixed", "null", "no_stats"])
def test_app_preflight_rejects_untrusted_split_metadata_before_row_reads(tmp_path, monkeypatch, problem):
    import pyarrow as pa
    import pyarrow.parquet as pq

    export_demo(tmp_path)
    folder = tmp_path / "output/phase4_selective/demo_ready"
    path = folder / "risk_coverage.parquet"
    frame = pd.DataFrame({"strategy": ["Random", "Random"], "split": ["validation", "calibration"],
        "evaluation_role": ["diagnostic"] * 2, "automation_rate": [.6, .8],
        "wape_ratio": [.5] * 2, "ser_ratio": [.2] * 2,
        "serious_share_error_ratio": [.3] * 2, "serious_escalation_recall": [.4] * 2})
    if problem == "null":
        frame.loc[1, "split"] = None
    pq.write_table(pa.Table.from_pandas(frame, preserve_index=False), path,
                   write_statistics=problem != "no_stats")
    meta_path = folder / "metadata.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["output_sha256"]["risk_coverage"] = sha256(path)
    meta["bytes"]["risk_coverage"] = path.stat().st_size
    meta["rows"]["risk_coverage"] = 2
    meta["total_parquet_bytes"] = sum(meta["bytes"].values())
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    monkeypatch.setattr(pd, "read_parquet", lambda *args, **kwargs: pytest.fail("row data was read"))
    with pytest.raises(DemoDataError, match="split"):
        load_demo(folder)


def _make_complete_synthetic_demo(tmp_path):
    models = pd.DataFrame({"model": ["M0", "M1", "M2", "M3"],
        "name": ["Gamma GLM", "LightGBM OpenFEMA", "LightGBM OpenFEMA + NOAA + SVI", "Hybrid / GLM residual"],
        "status": ["diagnostic"] * 4, "evaluation_role": ["diagnostic"] * 4,
        "split": ["validation"] * 4, "n": [3] * 4,
        "wape_ratio": [.8, .7, .6, .5], "serious_mae_usd_2020": [50.0] * 4,
        "ser_ratio": [.3] * 4, "serious_share_error_ratio": [.2] * 4,
        "reason": [""] * 4})
    uncertainty = pd.DataFrame({"method": [f"V{i}" for i in range(5)],
        "name": ["Pooled Split", "Mondrian Split", "Mondrian CQR", "Mondrian Time-Weighted", "Mondrian Delayed-Feedback ACI"],
        "status": ["diagnostic"] * 5, "evaluation_role": ["diagnostic"] * 5,
        "split": ["validation"] * 5, "n": [3] * 5,
        "coverage_ratio": [.9] * 5, "mean_width_usd_2020": [100.0] * 5,
        "reason": [""] * 5})
    strategies = ["Random", "Predicted-Loss", "CQR USD-width", "Dual-confidence", "Oracle-Error", "Oracle-Serious"]
    risk = pd.DataFrame({"strategy": strategies, "split": ["validation"] * 6,
        "evaluation_role": ["diagnostic"] * 6, "automation_rate": [.8] * 6,
        "wape_ratio": [.5] * 6, "ser_ratio": [.2] * 6,
        "serious_share_error_ratio": [.3] * 6, "serious_escalation_recall": [.4] * 6})
    coverage = pd.DataFrame({"method": ["V2"], "split": ["validation"],
        "evaluation_role": ["diagnostic"], "county_tier": ["ALL"], "n": [3],
        "coverage_ratio": [.9], "mean_width_usd_2020": [100.0],
        "median_width_usd_2020": [90.0], "ci_lower_ratio": [.8], "ci_upper_ratio": [.95]})
    frames = {"model_metrics": models, "uncertainty_metrics": uncertainty,
              "risk_coverage": risk, "conformal_coverage": coverage, "claim_audit": _claim_rows()}
    entries = {name: _source(tmp_path, name, frame) for name, frame in frames.items()}
    export_demo(tmp_path, registry_path=_registry(tmp_path, entries))
    return tmp_path / "output/phase4_selective/demo_ready"


def test_complete_synthetic_demo_contract_and_escalation(tmp_path):
    _, tables = load_demo(_make_complete_synthetic_demo(tmp_path))
    assert len(tables["model_ladder"]) == 4 and len(tables["uncertainty_ladder"]) == 5
    assert len(available_risk(tables["risk_coverage"], dual_allowed=False)) == 5
    assert tables["conformal_coverage"].ci_upper_ratio.iloc[0] == .95
    assert claim_decision(tables["claim_audit"].loc[tables["claim_audit"].id.eq("C")].iloc[0], .8) == "Escalate"


def test_synthetic_dashboard_renders_curve_coverage_and_escalate(tmp_path):
    from streamlit.testing.v1 import AppTest

    demo_dir = _make_complete_synthetic_demo(tmp_path)
    script = tmp_path / "synthetic_app.py"
    script.write_text("from pathlib import Path\nfrom app.streamlit_app import render\nrender(Path(" + repr(str(demo_dir)) + "))\n", encoding="utf-8")
    app = AppTest.from_file(str(script), default_timeout=20).run()
    assert not app.exception
    assert len(app.slider) == 1 and len(app.metric) == 6
    assert any("NHÓM KMN" in item.value and "Kiến Tạo – Mạnh Mẽ – Nâng Tầm" in item.value for item in app.markdown)
    assert all("BẢNG C" not in item.value for item in app.markdown)
    assert len(app.get("plotly_chart")) >= 2
    claim_selector = [item for item in app.selectbox if item.label == "Claim ID"][0]
    selected = claim_selector.set_value("C").run()
    assert not selected.exception
    assert any("Escalate" in item.value for item in selected.markdown)


def test_partial_dashboard_renders_empty_states(tmp_path):
    from streamlit.testing.v1 import AppTest

    export_demo(tmp_path)
    demo_dir = tmp_path / "output/phase4_selective/demo_ready"
    script = tmp_path / "partial_app.py"
    script.write_text("from pathlib import Path\nfrom app.streamlit_app import render\nrender(Path(" + repr(str(demo_dir)) + "))\n", encoding="utf-8")
    app = AppTest.from_file(str(script), default_timeout=20).run()
    assert not app.exception
    assert len(app.slider) == 1
    assert len(app.warning) >= 1
    assert len(app.get("plotly_chart")) == 0


def test_streamlit_theme_uses_teal_primary_color():
    import tomllib
    from pathlib import Path

    config = tomllib.loads((Path(__file__).resolve().parents[1] / ".streamlit/config.toml").read_text(encoding="utf-8"))
    assert config["theme"]["primaryColor"] == "#0D9488"
