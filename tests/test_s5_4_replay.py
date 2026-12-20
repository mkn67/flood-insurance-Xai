"""S5.4A replay tests using only small synthetic fixtures and temporary output."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest

import scripts.phase5_pilot_replay as replay_module
from scripts.phase5_pilot_contract import FEATURE_SCHEMA, SCHEMA_VERSION
from scripts.phase5_pilot_replay import OfflineReplayRunner, ReplaySafetyError
from scripts.phase5_pilot_wrapper import FROZEN_CONFIG_VERSION, FROZEN_MODEL_VERSION


def _case(run_id: str, suffix: str, variant: str = "complete") -> dict:
    features = {}
    for name, spec in FEATURE_SCHEMA.items():
        if spec["type"] == "string":
            features[name] = spec.get("const", (spec.get("enum") or ["synthetic"])[0])
        elif spec["type"] == "integer":
            features[name] = spec.get("minimum", 0)
        else:
            features[name] = float(spec.get("minimum", 0))
    if variant == "incomplete":
        nullable = next(name for name, spec in FEATURE_SCHEMA.items() if spec.get("nullable"))
        features[nullable] = None
    elif variant == "invalid":
        numeric = next(name for name, spec in FEATURE_SCHEMA.items() if spec["type"] == "number")
        features[numeric] = "bad numeric"
    return {
        "pilot_case_id": f"synthetic-case-{suffix}",
        "pilot_run_id": run_id,
        "schema_version": SCHEMA_VERSION,
        "data_source": "synthetic",
        "county_fips": "01001",
        "features": features,
    }


@pytest.fixture
def replay_root(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setattr(replay_module, "PROJECT_ROOT", project)
    monkeypatch.setattr(replay_module, "REPLAY_ROOT", project / "output" / "phase5_replay")
    return project / "output" / "phase5_replay"


def _run(tmp_path, monkeypatch, cases):
    project = tmp_path / "project"
    project.mkdir(exist_ok=True)
    monkeypatch.setattr(replay_module, "PROJECT_ROOT", project)
    monkeypatch.setattr(replay_module, "REPLAY_ROOT", project / "output" / "phase5_replay")
    return OfflineReplayRunner().run(cases)


def _read(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_complete_incomplete_and_invalid_cases_have_distinct_terminal_statuses(replay_root):
    cases = [
        _case("synthetic-run-a1", "a101", "complete"),
        _case("synthetic-run-a1", "a102", "incomplete"),
        _case("synthetic-run-a1", "a103", "invalid"),
    ]
    result = OfflineReplayRunner().run(cases)
    assert result["run_status"] == "completed"
    assert result["scheduled_count"] == result["attempted_count"] == 3
    assert result["terminal_response_count"] == result["logged_count"] == 3
    assert result["processing_error_count"] == result["remaining_count"] == 0
    assert result["output_status_counts"] == {
        "research_output_unavailable": 2,
        "invalid_input": 1,
    }
    run_dir = replay_root / "synthetic-run-a1"
    assert {p.name for p in run_dir.iterdir()} == {
        "run_manifest.json", "events.jsonl", "case_attempts.jsonl", "run_summary.json",
    }
    assert len(_read(run_dir / "events.jsonl")) == 3
    assert len(_read(run_dir / "case_attempts.jsonl")) == 3


def test_manifest_provenance_and_private_permissions(replay_root):
    result = OfflineReplayRunner().run([_case("synthetic-run-b1", "b101")])
    run_dir = replay_root / "synthetic-run-b1"
    manifest = json.loads((run_dir / "run_manifest.json").read_text())
    summary = json.loads((run_dir / "run_summary.json").read_text())
    event = _read(run_dir / "events.jsonl")[0]
    assert manifest["run_mode"] == "developer_preview"
    assert manifest["approval_status"] == "pending"
    assert manifest["inference_enabled"] is False
    assert manifest["scheduled_count"] == 1
    for record in (manifest, event):
        assert record["schema_version"] == SCHEMA_VERSION
        assert record["model_version"] == FROZEN_MODEL_VERSION
        assert record["config_version"] == FROZEN_CONFIG_VERSION
        assert record["artifact_verified"] is False
        assert record["inference_called"] is False
    assert manifest["model_version_used"] is None
    assert event["model_version_used"] is None
    assert summary["provenance"]["model_version"] == FROZEN_MODEL_VERSION
    assert summary["provenance"]["model_version_used"] is None
    assert summary["provenance"]["artifact_verified"] is False
    assert summary["provenance"]["inference_called"] is False
    assert stat_mode(run_dir) == 0o700
    for child in run_dir.iterdir():
        assert stat_mode(child) == 0o600
    assert result["run_status"] == "completed"


def stat_mode(path: Path) -> int:
    return path.stat().st_mode & 0o777


@pytest.mark.parametrize("cases,code", [
    ([ _case("synthetic-run-c1", "c101"), _case("synthetic-run-c1", "c101") ], "replay_duplicate_case_ids"),
    ([ _case("synthetic-run-c1", "c101"), _case("synthetic-run-c2", "c102") ], "replay_mixed_run_ids"),
    ([ {**_case("synthetic-run-c1", "c101"), "data_source": "external"} ], "replay_non_synthetic_input"),
    ([ {**_case("synthetic-run-c1", "../escape")} ], "replay_case_id_unsafe"),
])
def test_preflight_rejects_duplicate_mixed_non_synthetic_and_unsafe_inputs(replay_root, cases, code):
    result = OfflineReplayRunner().run(cases)
    assert result["run_status"] == "preflight_rejected"
    assert result["error_codes"] == [code]
    assert not replay_root.exists()


def test_case_cap_rejects_before_any_attempt_or_run_creation(replay_root):
    cases = [_case("synthetic-run-cap1", f"{i:04x}") for i in range(21)]
    result = OfflineReplayRunner().run(cases)
    assert result["error_codes"] == ["replay_case_cap_exceeded"]
    assert result["scheduled_count"] == result["remaining_count"] == 21
    assert result["attempted_count"] == 0
    assert not replay_root.exists()


def test_run_id_is_path_safe_and_existing_run_is_never_overwritten(replay_root):
    unsafe = [_case("../outside", "d101")]
    result = OfflineReplayRunner().run(unsafe)
    assert result["error_codes"] == ["replay_run_id_unsafe"]
    first = OfflineReplayRunner().run([_case("synthetic-run-d1", "d102")])
    original = (replay_root / "synthetic-run-d1" / "run_manifest.json").read_bytes()
    with pytest.raises(ReplaySafetyError, match="replay_run_already_exists"):
        OfflineReplayRunner().run([_case("synthetic-run-d1", "d103")])
    assert first["run_status"] == "completed"
    assert (replay_root / "synthetic-run-d1" / "run_manifest.json").read_bytes() == original


def test_symlink_run_root_is_rejected(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    link = project / "output"
    link.symlink_to(outside, target_is_directory=True)
    monkeypatch.setattr(replay_module, "PROJECT_ROOT", project)
    monkeypatch.setattr(replay_module, "REPLAY_ROOT", link / "phase5_replay")
    with pytest.raises(ReplaySafetyError, match="replay_symlink_rejected"):
        OfflineReplayRunner().run([_case("synthetic-run-e1", "e101")])


def test_symlink_in_nested_parent_is_rejected_before_run_creation(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (project / "output").mkdir()
    (project / "output" / "phase5_replay").symlink_to(outside, target_is_directory=True)
    monkeypatch.setattr(replay_module, "PROJECT_ROOT", project)
    monkeypatch.setattr(replay_module, "REPLAY_ROOT", project / "output" / "phase5_replay")
    with pytest.raises(ReplaySafetyError, match="replay_symlink_rejected"):
        OfflineReplayRunner().run([_case("synthetic-run-e1", "e101")])
    assert list(outside.iterdir()) == []


def test_private_writer_rejects_hardlink_and_fifo_without_blocking(tmp_path):
    original = tmp_path / "original.jsonl"
    original.write_text("safe synthetic contents\n")
    hardlink = tmp_path / "hardlink.jsonl"
    os.link(original, hardlink)
    with pytest.raises(ReplaySafetyError, match="replay_file_rejected"):
        OfflineReplayRunner._append_private_jsonl(hardlink, {"safe": True})
    assert original.read_text() == "safe synthetic contents\n"

    fifo = tmp_path / "fifo.jsonl"
    os.mkfifo(fifo)
    with pytest.raises(ReplaySafetyError):
        OfflineReplayRunner._append_private_jsonl(fifo, {"safe": True})


def test_attempt_log_contains_only_safe_metadata_and_no_input_or_prediction(tmp_path, monkeypatch):
    case = _case("synthetic-run-f1", "f101")
    marker = "synthetic-feature-private-marker"
    string_feature = next(name for name, spec in FEATURE_SCHEMA.items() if spec["type"] == "string")
    case["features"][string_feature] = marker
    result = _run(tmp_path, monkeypatch, [case])
    attempt_file = Path(result["run_dir"]) / "case_attempts.jsonl"
    text = attempt_file.read_text()
    assert marker not in text
    attempt_rows = _read(attempt_file)
    assert all("features" not in row and "research_output" not in row for row in attempt_rows)
    attempt = _read(attempt_file)[0]
    assert attempt["attempt_outcome"] == "logged"
    assert attempt["service_call_duration_ms"] >= 0
    assert attempt["provenance"]["model_version_used"] is None
    assert attempt["provenance"]["artifact_verified"] is False
    assert attempt["provenance"]["inference_called"] is False


def test_service_call_latency_includes_event_log_append(tmp_path, monkeypatch):
    original_append = replay_module.JsonlEventLog.append

    def delayed_append(self, event):
        time.sleep(0.025)
        return original_append(self, event)

    monkeypatch.setattr(replay_module.JsonlEventLog, "append", delayed_append)
    result = _run(tmp_path, monkeypatch, [_case("synthetic-run-c1", "c101")])
    attempt = _read(Path(result["run_dir"]) / "case_attempts.jsonl")[0]
    assert attempt["service_call_duration_ms"] >= 20.0


def test_run_isolation_creates_distinct_directories_and_never_uses_s53_log(tmp_path, monkeypatch):
    one = _run(tmp_path, monkeypatch, [_case("synthetic-run-c1", "c101")])
    two = _run(tmp_path, monkeypatch, [_case("synthetic-run-c2", "c201")])
    assert one["run_dir"] != two["run_dir"]
    assert Path(one["run_dir"]).parent == Path(two["run_dir"]).parent
    assert "phase5_pilot/events.jsonl" not in one["run_dir"]
    assert len(_read(Path(one["run_dir"]) / "events.jsonl")) == 1
    assert len(_read(Path(two["run_dir"]) / "events.jsonl")) == 1


def test_audit_failure_stops_early_without_retrying_append(tmp_path, monkeypatch):
    original_append = replay_module.JsonlEventLog.append
    calls = {"count": 0}

    def fail_after_one_append(self, event):
        calls["count"] += 1
        original_append(self, event)
        raise OSError("private exception detail")

    monkeypatch.setattr(replay_module.JsonlEventLog, "append", fail_after_one_append)
    cases = [_case("synthetic-run-d1", "d101"), _case("synthetic-run-d1", "d102")]
    result = _run(tmp_path, monkeypatch, cases)
    assert calls["count"] == 1
    assert result["run_status"] == "stopped_early"
    assert result["attempted_count"] == 1
    assert result["remaining_count"] == 1
    assert result["processing_error_count"] == 1
    assert result["stop_error_code"] == "event_log_write_failed"
    attempt_text = (Path(result["run_dir"]) / "case_attempts.jsonl").read_text()
    assert "private exception detail" not in attempt_text


def test_partial_event_write_or_fsync_failure_stops_without_retry(tmp_path, monkeypatch):
    original_write = replay_module.os.write
    calls = {"count": 0}

    def partial_then_fail(fd, content):
        calls["count"] += 1
        if calls["count"] == 2:  # first write creates the manifest; second appends the case event
            original_write(fd, content[: max(1, len(content) // 3)])
            raise OSError("private partial write detail")
        return original_write(fd, content)

    monkeypatch.setattr(replay_module.os, "write", partial_then_fail)
    result = _run(tmp_path, monkeypatch, [
        _case("synthetic-run-d2", "d201"), _case("synthetic-run-d2", "d202"),
    ])
    assert result["run_status"] == "stopped_early"
    assert result["attempted_count"] == 1 and result["remaining_count"] == 1
    assert result["logged_count"] == 0
    assert result["stop_error_code"] == "event_log_write_failed"
    assert calls["count"] == 4  # manifest, failed event append, attempt record, summary
    assert "private partial write detail" not in (Path(result["run_dir"]) / "case_attempts.jsonl").read_text()


def test_event_fsync_failure_stops_without_retry(tmp_path, monkeypatch):
    original_fsync = replay_module.os.fsync
    calls = {"count": 0}

    def fail_event_fsync(fd):
        calls["count"] += 1
        if calls["count"] == 4:  # manifest, event file creation, attempt file creation, then case event append
            raise OSError("private fsync detail")
        return original_fsync(fd)

    monkeypatch.setattr(replay_module.os, "fsync", fail_event_fsync)
    result = _run(tmp_path, monkeypatch, [
        _case("synthetic-run-d6", "d601"), _case("synthetic-run-d6", "d602"),
    ])
    assert result["run_status"] == "stopped_early"
    assert result["attempted_count"] == 1 and result["remaining_count"] == 1
    assert result["logged_count"] == 0
    assert result["stop_error_code"] == "event_log_write_failed"
    assert calls["count"] == 6  # manifest, two file creations, failed append, attempt, summary
    assert "private fsync detail" not in (Path(result["run_dir"]) / "case_attempts.jsonl").read_text()


def test_attempt_log_failure_stops_and_summary_never_says_completed(tmp_path, monkeypatch):
    original = replay_module.OfflineReplayRunner._append_private_jsonl
    calls = {"count": 0}

    def fail_attempt_log(path, value):
        if path.name == "case_attempts.jsonl":
            calls["count"] += 1
            raise OSError("private attempt log detail")
        return original(path, value)

    monkeypatch.setattr(replay_module.OfflineReplayRunner, "_append_private_jsonl", staticmethod(fail_attempt_log))
    result = _run(tmp_path, monkeypatch, [
        _case("synthetic-run-d3", "d301"), _case("synthetic-run-d3", "d302"),
    ])
    assert calls["count"] == 1
    assert result["run_status"] == "stopped_early"
    assert result["attempted_count"] == 1 and result["remaining_count"] == 1
    assert result["stop_error_code"] == "replay_file_write_failed"
    assert json.loads((Path(result["run_dir"]) / "run_summary.json").read_text())["run_status"] == "stopped_early"


def test_summary_write_failure_raises_safe_error_without_completed_result(tmp_path, monkeypatch):
    original = replay_module.OfflineReplayRunner._write_private_json

    def fail_summary(path, value):
        if path.name == "run_summary.json":
            raise OSError("private summary write detail")
        return original(path, value)

    monkeypatch.setattr(replay_module.OfflineReplayRunner, "_write_private_json", staticmethod(fail_summary))
    with pytest.raises(ReplaySafetyError, match="replay_summary_write_failed"):
        _run(tmp_path, monkeypatch, [_case("synthetic-run-d4", "d401")])
    run_dir = tmp_path / "project" / "output" / "phase5_replay" / "synthetic-run-d4"
    assert not (run_dir / "run_summary.json").exists()


def test_last_case_audit_failure_is_not_reported_as_completed(tmp_path, monkeypatch):
    original = replay_module.JsonlEventLog.append
    calls = {"count": 0}

    def fail_on_last(self, event):
        calls["count"] += 1
        if calls["count"] == 2:
            raise OSError("private final append detail")
        return original(self, event)

    monkeypatch.setattr(replay_module.JsonlEventLog, "append", fail_on_last)
    result = _run(tmp_path, monkeypatch, [
        _case("synthetic-run-d5", "d501"), _case("synthetic-run-d5", "d502"),
    ])
    assert result["run_status"] == "stopped_early"
    assert result["scheduled_count"] == result["attempted_count"] == 2
    assert result["remaining_count"] == 0
    assert result["terminal_response_count"] == 2
    assert result["logged_count"] == 1
    assert result["processing_error_count"] == 1
    assert result["stop_error_code"] == "event_log_write_failed"


@pytest.mark.parametrize("mutation,expected", [
    (lambda result: result.update(event_id="not-a-uuid"), "replay_correlation_invalid"),
    (lambda result: result.update(event_id="00000000-0000-4000-8000-000000000999"), "replay_event_correlation_mismatch"),
    (lambda result: result.update(event_time_utc="2026-01-01T00:00:00Z"), "replay_event_provenance_mismatch"),
    (lambda result: result["provenance"].update(inference_called=True), "replay_provenance_mismatch"),
    (lambda result: result.update(research_output={"severity_usd_2020": 1.0}), "replay_unexpected_research_output"),
])
def test_malformed_correlation_model_use_and_unexpected_output_fail_closed(tmp_path, monkeypatch, mutation, expected):
    original = replay_module.OfflinePilotService.process_case

    def altered(self, payload):
        result = original(self, payload)
        mutation(result)
        return result

    monkeypatch.setattr(replay_module.OfflinePilotService, "process_case", altered)
    result = _run(tmp_path, monkeypatch, [
        _case("synthetic-run-e1", "e101"), _case("synthetic-run-e1", "e102"),
    ])
    assert result["run_status"] == "stopped_early"
    assert result["attempted_count"] == 1
    assert result["remaining_count"] == 1
    assert result["stop_error_code"] == expected


def test_caller_controlled_nested_response_fields_and_unknown_codes_are_not_logged(tmp_path, monkeypatch):
    original = replay_module.OfflinePilotService.process_case
    secret = "synthetic-private-note-payload-marker"

    def altered(self, payload):
        result = original(self, payload)
        result["errors"] = [{"error_code": "inference_not_approved", "note": secret, "nested": {"payload": secret}}]
        result["caller_private_payload"] = {"feature_values": [secret]}
        return result

    monkeypatch.setattr(replay_module.OfflinePilotService, "process_case", altered)
    result = _run(tmp_path, monkeypatch, [_case("synthetic-run-e2", "e201")])
    assert result["run_status"] == "completed"
    run_dir = Path(result["run_dir"])
    for name in ("case_attempts.jsonl", "run_summary.json"):
        text = (run_dir / name).read_text()
        assert secret not in text
        assert "caller_private_payload" not in text and "feature_values" not in text


def test_duplicate_actual_event_id_fails_closed(tmp_path, monkeypatch):
    original = replay_module.JsonlEventLog.append

    def duplicate_event(self, event):
        original(self, event)
        original(self, event)

    monkeypatch.setattr(replay_module.JsonlEventLog, "append", duplicate_event)
    result = _run(tmp_path, monkeypatch, [_case("synthetic-run-e4", "e401")])
    assert result["run_status"] == "stopped_early"
    assert result["stop_error_code"] == "replay_event_id_duplicate"
    assert result["attempted_count"] == 1 and result["remaining_count"] == 0


def test_unknown_or_non_string_error_code_is_rejected_without_echo(tmp_path, monkeypatch):
    original = replay_module.OfflinePilotService.process_case

    def altered(self, payload):
        result = original(self, payload)
        result["errors"] = [{"error_code": {"private": "value"}}]
        return result

    monkeypatch.setattr(replay_module.OfflinePilotService, "process_case", altered)
    result = _run(tmp_path, monkeypatch, [_case("synthetic-run-e3", "e301")])
    assert result["run_status"] == "stopped_early"
    assert result["stop_error_code"] == "replay_response_malformed"
    attempt_text = (Path(result["run_dir"]) / "case_attempts.jsonl").read_text()
    assert "private" not in attempt_text and "value" not in attempt_text


def test_written_event_case_correlation_mismatch_stops_run(tmp_path, monkeypatch):
    original = replay_module.JsonlEventLog.append

    def altered_event(self, event):
        changed = dict(event)
        changed["pilot_case_id"] = "synthetic-case-000000000000"
        return original(self, changed)

    monkeypatch.setattr(replay_module.JsonlEventLog, "append", altered_event)
    result = _run(tmp_path, monkeypatch, [
        _case("synthetic-run-f1", "f101"), _case("synthetic-run-f1", "f102"),
    ])
    assert result["run_status"] == "stopped_early"
    assert result["attempted_count"] == 1 and result["remaining_count"] == 1
    assert result["stop_error_code"] == "replay_event_provenance_mismatch"
    attempt = _read(Path(result["run_dir"]) / "case_attempts.jsonl")[0]
    assert attempt["attempt_outcome"] == "audit_failure"
    assert "replay_event_provenance_mismatch" in attempt["error_codes"]


def test_preview_adapter_never_calls_frozen_wrapper(monkeypatch, tmp_path):
    from scripts.phase5_pilot_wrapper import PilotV2CQRWrapper

    def forbidden(*args, **kwargs):
        raise AssertionError("real wrapper must not be called")

    monkeypatch.setattr(PilotV2CQRWrapper, "run", forbidden)
    result = _run(tmp_path, monkeypatch, [_case("synthetic-run-e1", "e101")])
    event = _read(Path(result["run_dir"]) / "events.jsonl")[0]
    assert result["run_status"] == "completed"
    assert event["output_status"] == "research_output_unavailable"
    assert event["inference_called"] is False
