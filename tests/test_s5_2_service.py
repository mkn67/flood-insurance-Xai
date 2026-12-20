"""Synthetic-only tests for the offline pilot service and JSONL event log."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.phase5_pilot_contract import FEATURE_SCHEMA
from scripts.phase5_pilot_service import JsonlEventLog, OfflinePilotService
from scripts.phase5_pilot_wrapper import FROZEN_CONFIG_VERSION, FROZEN_EXPECTED_HASHES, FROZEN_MODEL_VERSION


def case(case_id="synthetic-case-001", run_id="synthetic-run-001"):
    features = {}
    for name, spec in FEATURE_SCHEMA.items():
        if spec["type"] == "string":
            features[name] = "synthetic-value"
        elif spec["type"] == "integer":
            features[name] = int(spec.get("minimum", 1))
        else:
            lo, hi = spec.get("minimum", 0), spec.get("maximum", spec.get("minimum", 0) + 10)
            features[name] = float((lo + hi) / 2)
    features["ratedFloodZone"] = "RAW_FEATURE_SENTINEL"
    features["total_limit_real_2020"] = 0.0  # wrapper policy: zero limit is not capped
    return {
        "pilot_case_id": case_id,
        "pilot_run_id": run_id,
        "schema_version": "pilot-input.v1",
        "data_source": "synthetic",
        "county_fips": "01001",
        "features": features,
    }


def provenance(*, inference=True, verified=True):
    return {
        "schema_version": "pilot-input.v1",
        "model_version": FROZEN_MODEL_VERSION,
        "config_version": FROZEN_CONFIG_VERSION,
        "artifact_verified": verified,
        "expected_artifact_hashes": dict(FROZEN_EXPECTED_HASHES),
        "verified_artifact_hashes": dict(FROZEN_EXPECTED_HASHES) if verified else {},
        "inference_called": inference,
    }


def accepted_result(output=None):
    return {
        "output_status": "accepted_for_review",
        "provenance": provenance(),
        "research_output": output or {
            "severity_usd_2020": 100.0,
            "conformal_interval_usd_2020": {"lower": 10.0, "upper": 200.0},
            "uncapped_width_usd_2020": 190.0,
            "county_tier": "Sparse",
            "county_tier_fallback": False,
            "pooled_quantile_fallback": False,
            "review_suggestion": "escalate",
            "shap_weight": 0.0,
            "rq2_positive": False,
        },
    }


class MockWrapper:
    def __init__(self, results):
        self.results = list(results)
        self.calls = 0

    def run(self, payload):
        result = self.results[min(self.calls, len(self.results) - 1)]
        self.calls += 1
        if isinstance(result, Exception):
            raise result
        return result


class FailingEventLog:
    def append(self, event):
        raise OSError("do-not-echo-this-exception")


def service(tmp_path: Path, wrapper=None, event_log=None):
    return OfflinePilotService(
        wrapper=wrapper or MockWrapper([{
            "output_status": "research_output_unavailable",
            "provenance": provenance(inference=False, verified=False),
            "errors": [{"error_code": "inference_not_approved"}],
        }]),
        event_log=event_log or JsonlEventLog(tmp_path / "events.jsonl", trusted_root=tmp_path),
    )


def test_single_case_processing_writes_one_event(tmp_path):
    wrapper = MockWrapper([{
        "output_status": "research_output_unavailable",
        "provenance": provenance(inference=False, verified=False),
    }])
    result = service(tmp_path, wrapper=wrapper).process_case(case())
    assert result["output_status"] == "research_output_unavailable"
    assert result["event_logged"]
    event = json.loads((tmp_path / "events.jsonl").read_text())
    assert result["event_id"] == event["event_id"]
    assert result["event_time_utc"] == event["event_time_utc"]
    assert wrapper.calls == 1
    assert len((tmp_path / "events.jsonl").read_text().splitlines()) == 1


def test_batch_returns_multiple_output_statuses(tmp_path):
    wrapper = MockWrapper([
        accepted_result(),
        {"output_status": "research_output_unavailable", "provenance": provenance(inference=False, verified=False)},
        {"output_status": "processing_error", "provenance": provenance(inference=False, verified=False), "errors": [{"error_code": "mock_error"}], "research_output": {"stale": True}},
    ])
    invalid = case("synthetic-case-002")
    invalid["features"]["core_net_loss_real_2020"] = 1.0
    batch = [case("synthetic-case-001"), invalid, case("synthetic-case-003"), case("synthetic-case-004")]
    result = service(tmp_path, wrapper=wrapper).process_batch(batch)
    assert result["batch_status"] == "completed"
    assert [item["output_status"] for item in result["results"]] == [
        "accepted_for_review", "invalid_input", "research_output_unavailable", "processing_error"
    ]
    assert "research_output" not in result["results"][2]
    assert all(item["event_logged"] for item in result["results"])


def test_invalid_input_does_not_call_wrapper(tmp_path):
    wrapper = MockWrapper([accepted_result()])
    invalid = case()
    invalid["features"]["core_net_loss_real_2020"] = 100
    result = service(tmp_path, wrapper=wrapper).process_case(invalid)
    assert result["output_status"] == "invalid_input"
    assert result["errors"][0]["error_code"] == "forbidden_target_field"
    assert wrapper.calls == 0


def test_default_pending_manifest_yields_unavailable_and_provenance(tmp_path):
    result = OfflinePilotService(event_log=JsonlEventLog(tmp_path / "events.jsonl", trusted_root=tmp_path)).process_case(case())
    assert result["output_status"] == "research_output_unavailable"
    assert result["provenance"]["configured_model_version"] == FROZEN_MODEL_VERSION
    assert result["provenance"]["model_version_used"] is None
    assert not result["provenance"]["artifact_verified"]
    assert not result["provenance"]["inference_called"]


def test_mock_accepted_output_has_separate_configured_and_used_provenance(tmp_path):
    result = service(tmp_path, wrapper=MockWrapper([accepted_result()])).process_case(case())
    assert result["output_status"] == "accepted_for_review"
    assert result["provenance"]["configured_model_version"] == FROZEN_MODEL_VERSION
    assert result["provenance"]["model_version_used"] == FROZEN_MODEL_VERSION
    assert result["provenance"]["artifact_verified"]
    assert result["research_output"]["severity_usd_2020"] == 100.0


def test_processing_error_never_returns_stale_output(tmp_path):
    raw = {
        "output_status": "processing_error",
        "provenance": provenance(inference=True),
        "errors": [{"error_code": "processing_failure"}],
        "research_output": {"private_stale_output": True},
    }
    result = service(tmp_path, wrapper=MockWrapper([raw])).process_case(case())
    assert result["output_status"] == "processing_error"
    assert "research_output" not in result


@pytest.mark.parametrize("batch,code", [
    ([case("synthetic-case-001"), case("synthetic-case-001")], "duplicate_pilot_case_id"),
    ([case("synthetic-case-001", "synthetic-run-001"), case("synthetic-case-002", "synthetic-run-002")], "mixed_pilot_run_id"),
])
def test_batch_duplicate_ids_and_mixed_runs_are_rejected(tmp_path, batch, code):
    wrapper = MockWrapper([accepted_result()])
    result = service(tmp_path, wrapper=wrapper).process_batch(batch)
    assert result["batch_status"] == "rejected"
    assert all(item["output_status"] == "invalid_input" for item in result["results"])
    assert result["errors"][0]["error_code"] == code
    assert wrapper.calls == 0


def test_batch_size_cap_is_provisional_fail_closed(tmp_path):
    wrapper = MockWrapper([accepted_result()])
    batch = [case(f"synthetic-case-{i:03d}") for i in range(1, 22)]
    result = service(tmp_path, wrapper=wrapper).process_batch(batch)
    assert result["batch_status"] == "invalid_input"
    assert result["errors"][0]["error_code"] == "batch_size_limit_exceeded"
    assert wrapper.calls == 0


def test_oversized_batch_does_not_validate_or_log(monkeypatch, tmp_path):
    import scripts.phase5_pilot_service as service_module
    monkeypatch.setattr(service_module, "validate_case", lambda case: pytest.fail("validator must not run"))
    wrapper = MockWrapper([accepted_result()])
    result = service(tmp_path, wrapper=wrapper).process_batch([{}] * 21)
    assert result["results"] == []
    assert result["batch_status"] == "invalid_input"
    assert wrapper.calls == 0
    assert not (tmp_path / "events.jsonl").exists()


def test_duplicate_id_checked_when_one_record_has_invalid_features(tmp_path):
    first = case("synthetic-case-001")
    second = case("synthetic-case-001")
    second["features"]["core_net_loss_real_2020"] = 1
    result = service(tmp_path).process_batch([first, second])
    assert result["batch_status"] == "rejected"
    assert result["errors"][0]["error_code"] == "duplicate_pilot_case_id"


def test_event_log_has_required_provenance_and_no_payload_or_pii(tmp_path):
    payload = case()
    payload["features"]["ratedFloodZone"] = "RAW_FEATURE_SENTINEL"
    wrapper_result = accepted_result()
    result = service(tmp_path, wrapper=MockWrapper([wrapper_result])).process_case(payload)
    event = json.loads((tmp_path / "events.jsonl").read_text().splitlines()[0])
    required = {
        "event_id", "pilot_case_id", "pilot_run_id", "event_time_utc", "event_type",
        "validation_status", "output_status", "schema_version", "model_version",
        "config_version", "artifact_verified", "inference_called", "error_codes",
        "processing_duration_ms",
    }
    assert required <= set(event)
    assert event["pilot_case_id"] == "synthetic-case-001"
    assert event["model_version_used"] == FROZEN_MODEL_VERSION
    logged = (tmp_path / "events.jsonl").read_text()
    assert "RAW_FEATURE_SENTINEL" not in logged
    assert "01001" not in logged
    assert "severity_usd_2020" not in logged
    assert "conformal_interval" not in logged
    assert "features" not in logged


def test_sensitive_or_unapproved_identifier_is_not_written_raw(tmp_path):
    payload = case(case_id="synthetic-case-001")
    payload["pilot_case_id"] = "person@example.com"
    payload["pilot_run_id"] = "synthetic-run-001"
    result = service(tmp_path).process_case(payload)
    assert result["output_status"] == "invalid_input"
    logged = (tmp_path / "events.jsonl").read_text()
    assert "person@example.com" not in logged
    event = json.loads(logged)
    assert event["pilot_case_id"] is None


def test_event_log_failure_overrides_success_and_stops_batch(tmp_path):
    wrapper = MockWrapper([accepted_result()])
    pilot = OfflinePilotService(wrapper=wrapper, event_log=FailingEventLog())
    single = pilot.process_case(case())
    assert single["output_status"] == "processing_error"
    assert "research_output" not in single
    assert single["event_logged"] is False
    assert single["event_log_may_be_partial"] is True

    batch = pilot.process_batch([case("synthetic-case-002"), case("synthetic-case-003")])
    assert batch["batch_status"] == "processing_error"
    assert batch["stopped_early"]
    assert len(batch["results"]) == 1
    assert wrapper.calls == 2


@pytest.mark.parametrize("bad_value", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_mock_output_is_rejected_and_json_serializable(tmp_path, bad_value):
    result = service(tmp_path, wrapper=MockWrapper([accepted_result({"severity_usd_2020": bad_value})])).process_case(case())
    assert result["output_status"] == "processing_error"
    assert "research_output" not in result
    json.dumps(result, allow_nan=False)


def test_input_is_not_mutated(tmp_path):
    payload = case()
    before = json.dumps(payload, sort_keys=True)
    service(tmp_path).process_case(payload)
    assert json.dumps(payload, sort_keys=True) == before


@pytest.mark.parametrize("mutate", [
    lambda out: {},
    lambda out: {**out, "surprise": 1},
    lambda out: {k: v for k, v in out.items() if k != "rq2_positive"},
    lambda out: {**out, "severity_usd_2020": True},
    lambda out: {**out, "conformal_interval_usd_2020": {"lower": 10.0, "upper": 200.0, "extra": 1}},
    lambda out: {**out, "conformal_interval_usd_2020": {"lower": 300.0, "upper": 200.0}},
])
def test_accepted_output_strict_schema_rejected(tmp_path, mutate):
    wrapped = accepted_result()
    wrapped["research_output"] = mutate(wrapped["research_output"])
    result = service(tmp_path, wrapper=MockWrapper([wrapped])).process_case(case())
    assert result["output_status"] == "processing_error"
    assert "research_output" not in result


@pytest.mark.parametrize("provenance_change", [
    {"model_version": "unapproved-but-regex-valid"},
    {"config_version": "unapproved-config"},
    {"expected_artifact_hashes": {**FROZEN_EXPECTED_HASHES, "cqr_bundle": "0" * 64}},
    {"verified_artifact_hashes": {**FROZEN_EXPECTED_HASHES, "locked_config": "F" * 64}},
])
def test_accepted_output_strict_provenance_rejected(tmp_path, provenance_change):
    wrapped = accepted_result()
    wrapped["provenance"].update(provenance_change)
    result = service(tmp_path, wrapper=MockWrapper([wrapped])).process_case(case())
    assert result["output_status"] == "processing_error"
    assert "research_output" not in result


def test_positive_policy_limit_applies_to_both_interval_bounds(tmp_path):
    wrapped = accepted_result()
    wrapped["research_output"]["conformal_interval_usd_2020"] = {"lower": 101.0, "upper": 150.0}
    payload = case()
    payload["features"]["total_limit_real_2020"] = 100.0
    result = service(tmp_path, wrapper=MockWrapper([wrapped])).process_case(payload)
    assert result["output_status"] == "processing_error"
    assert "research_output" not in result


def test_arbitrary_wrapper_error_codes_and_paths_are_sanitized(tmp_path):
    wrapped = {"output_status": "processing_error", "provenance": provenance(), "errors": [{"error_code": "pii@example.com", "field_path": "person@example.com"}]}
    result = service(tmp_path, wrapper=MockWrapper([wrapped])).process_case(case())
    assert result["errors"] == [{"error_code": "processing_error"}]


def test_symlink_event_log_is_rejected(tmp_path):
    target = tmp_path / "outside.jsonl"
    target.write_text("safe")
    link = tmp_path / "events.jsonl"
    link.symlink_to(target)
    with pytest.raises(OSError):
        JsonlEventLog(link, trusted_root=tmp_path).append({"event_id": "synthetic"})
    assert target.read_text() == "safe"


def test_parent_directory_symlink_is_rejected(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (tmp_path / "linked-dir").symlink_to(outside, target_is_directory=True)
    with pytest.raises(OSError):
        JsonlEventLog(tmp_path / "linked-dir" / "events.jsonl", trusted_root=tmp_path).append({"event_id": "synthetic"})
    assert list(outside.iterdir()) == []


def test_hardlinked_event_log_is_rejected_before_write_or_permission_change(tmp_path):
    original = tmp_path / "original.jsonl"
    original.write_text("prior\n")
    original.chmod(0o640)
    alias = tmp_path / "events.jsonl"
    alias.hardlink_to(original)
    with pytest.raises(OSError):
        JsonlEventLog(alias, trusted_root=tmp_path).append({"event_id": "synthetic"})
    assert original.read_text() == "prior\n"
    assert original.stat().st_mode & 0o777 == 0o640


@pytest.mark.parametrize("field,value", [
    ("schema_version", "caller-schema"),
    ("model_version", "caller-model"),
    ("config_version", "caller-config"),
])
def test_untrusted_versions_never_echo_and_fail_closed(tmp_path, field, value):
    wrapped = {"output_status": "research_output_unavailable", "provenance": provenance(inference=False, verified=False)}
    wrapped["provenance"][field] = value
    result = service(tmp_path, wrapper=MockWrapper([wrapped])).process_case(case())
    assert result["output_status"] == "processing_error"
    assert result["provenance"]["schema_version"] == "pilot-input.v1"
    assert result["provenance"]["configured_model_version"] == FROZEN_MODEL_VERSION
    assert result["provenance"]["config_version"] == FROZEN_CONFIG_VERSION
    assert value not in json.dumps(result)
    event = json.loads((tmp_path / "events.jsonl").read_text())
    assert value not in json.dumps(event)
    assert event["schema_version"] == "pilot-input.v1"
    assert event["model_version"] == FROZEN_MODEL_VERSION
    assert event["config_version"] == FROZEN_CONFIG_VERSION
    event = json.loads((tmp_path / "events.jsonl").read_text())
    assert value not in json.dumps(event)
    assert event["schema_version"] == "pilot-input.v1"
    assert event["model_version"] == FROZEN_MODEL_VERSION
    assert event["config_version"] == FROZEN_CONFIG_VERSION


def test_accepted_requires_feature_completeness_and_county_fips(tmp_path):
    payload = case()
    payload.pop("county_fips")
    wrapped = accepted_result()
    result = service(tmp_path, wrapper=MockWrapper([wrapped])).process_case(payload)
    assert result["output_status"] == "processing_error"
    assert "research_output" not in result

    incomplete = case("synthetic-case-002")
    nullable_feature = next(name for name, spec in FEATURE_SCHEMA.items() if spec.get("nullable"))
    incomplete["features"][nullable_feature] = None
    result = service(tmp_path, wrapper=MockWrapper([accepted_result()])).process_case(incomplete)
    assert result["output_status"] == "processing_error"
    assert "research_output" not in result


def test_contract_and_wrapper_error_codes_survive_allowlist():
    from scripts.phase5_pilot_service import OfflinePilotService
    expected = {"invalid_type", "non_finite_number", "forbidden_split_field", "forbidden_cpi_field", "artifact_hash_mismatch", "predictor_output_non_finite"}
    sanitized = OfflinePilotService._safe_errors([{"error_code": code} for code in expected])
    assert {item["error_code"] for item in sanitized} == expected


def test_default_log_path_is_fixed_under_phase5_output():
    default_log = OfflinePilotService()._event_log
    expected = Path(__file__).resolve().parents[1] / "output" / "phase5_pilot" / "events.jsonl"
    assert default_log.path == expected


def test_contract_and_wrapper_error_codes_survive_allowlist():
    from scripts.phase5_pilot_service import OfflinePilotService
    expected = {"invalid_type", "non_finite_number", "forbidden_split_field", "forbidden_cpi_field", "artifact_hash_mismatch", "predictor_output_non_finite"}
    sanitized = OfflinePilotService._safe_errors([{"error_code": code} for code in expected])
    assert {item["error_code"] for item in sanitized} == expected


def test_default_log_path_is_fixed_under_phase5_output():
    default_log = OfflinePilotService()._event_log
    expected = Path(__file__).resolve().parents[1] / "output" / "phase5_pilot" / "events.jsonl"
    assert default_log.path == expected
