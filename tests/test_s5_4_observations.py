"""Synthetic-only tests for Sprint 5.4B1 operational observations."""

from __future__ import annotations

import json
import os
import stat
import uuid
from pathlib import Path

import pytest

import scripts.phase5_pilot_replay as replay_module
import scripts.phase5_replay_observations as observations_module
from scripts.phase5_pilot_contract import FEATURE_SCHEMA, SCHEMA_VERSION
from scripts.phase5_pilot_review import SAFE_REVIEWER_ID, validate_review_action
from scripts.phase5_pilot_review_log import ReviewerActionEventLogger
from scripts.phase5_pilot_service import JsonlEventLog
from scripts.phase5_pilot_wrapper import FROZEN_CONFIG_VERSION, FROZEN_MODEL_VERSION
from scripts.phase5_replay_observations import (
    OBSERVATION_FILENAME,
    OBSERVATION_SCHEMA_VERSION,
    OPERATOR_OBSERVATION_FILENAME,
    OperatorObservationRecorder,
    ObservationError,
    ReplayObservationRecorder,
)


REVIEWER_ID = "synthetic-reviewer-123456789012"


def _case(run_id: str, case_hex: str) -> dict:
    features = {}
    for name, spec in FEATURE_SCHEMA.items():
        if spec["type"] == "string":
            features[name] = spec.get("const", (spec.get("enum") or ["synthetic"])[0])
        elif spec["type"] == "integer":
            features[name] = spec.get("minimum", 0)
        else:
            features[name] = float(spec.get("minimum", 0))
    return {
        "pilot_case_id": f"synthetic-case-{case_hex}",
        "pilot_run_id": run_id,
        "schema_version": SCHEMA_VERSION,
        "data_source": "synthetic",
        "county_fips": "01001",
        "features": features,
    }


def _setup(tmp_path, monkeypatch, suffix="a1", *, reviewer_id=REVIEWER_ID):
    project = tmp_path / "project"
    project.mkdir(exist_ok=True)
    root = project / "output" / "phase5_replay"
    monkeypatch.setattr(replay_module, "PROJECT_ROOT", project)
    monkeypatch.setattr(replay_module, "REPLAY_ROOT", root)
    monkeypatch.setattr(observations_module, "REPLAY_ROOT", root)
    run_id = f"synthetic-run-{suffix}"
    case_id = f"synthetic-case-{suffix}01"
    result = replay_module.OfflineReplayRunner().run([_case(run_id, f"{suffix}01")])
    assert result["run_status"] == "completed"
    run_dir = Path(result["run_dir"])
    events_path = run_dir / "events.jsonl"
    source = json.loads(events_path.read_text().splitlines()[0])
    draft = validate_review_action(
        action="continue_review",
        reason_code=None,
        note="",
        reviewer_id=reviewer_id,
        pilot_case_id=case_id,
        pilot_run_id=run_id,
        source_event_id=source["event_id"],
        source_event_logged=True,
        output_status="research_output_unavailable",
        research_output_available=False,
    )
    assert draft.valid
    reviewer_result = ReviewerActionEventLogger(
        JsonlEventLog(events_path, trusted_root=run_dir),
    ).record(draft, source_output_status=source["output_status"], source_event_time_utc=source["event_time_utc"])
    return {
        "run_dir": run_dir,
        "run_id": run_id,
        "case_id": case_id,
        "source_id": source["event_id"],
        "reviewer_event_id": reviewer_result["event_id"],
        "events_path": events_path,
        "reviewer_id": reviewer_id,
    }


def _recorder(context, clock_values=(1_000_000_000, 2_250_000_000)):
    values = iter(clock_values)
    return ReplayObservationRecorder(
        context["run_dir"],
        clock_ns=lambda: next(values),
        utc_now=lambda: "2026-12-21T10:11:12Z",
    )


def _begin(recorder, context):
    return recorder.begin_review(
        pilot_case_id=context["case_id"],
        reviewer_id=context["reviewer_id"],
        source_event_id=context["source_id"],
    )


def _confirm(recorder, handle, context, **changes):
    values = {
        "reviewer_event_id": context["reviewer_event_id"],
        "feedback_prompted": True,
        "feedback_received": True,
        "understandability_feedback": "partly_clear",
        "intervention_tracking_status": "complete",
        "intervention_occurred": False,
        "intervention_reason_code": None,
    }
    values.update(changes)
    return recorder.confirm_review(handle, **values)


def _read_rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_records_monotonic_duration_correlated_ids_provenance_and_separate_file(tmp_path, monkeypatch):
    context = _setup(tmp_path, monkeypatch)
    original_event_history = context["events_path"].read_bytes()
    recorder = _recorder(context)
    handle = _begin(recorder, context)
    record = _confirm(recorder, handle, context)
    assert record["observation_schema_version"] == OBSERVATION_SCHEMA_VERSION
    assert record["event_type"] == "review_observation_recorded"
    assert record["review_duration_ms"] == 1250.0
    assert record["feedback_availability"] == "measured"
    assert record["understandability_feedback"] == "partly_clear"
    assert record["pilot_run_id"] == context["run_id"]
    assert record["pilot_case_id"] == context["case_id"]
    assert record["source_event_id"] == context["source_id"]
    assert record["reviewer_event_id"] == context["reviewer_event_id"]
    assert record["reviewer_id"] == context["reviewer_id"]
    assert record["schema_version"] == SCHEMA_VERSION
    assert record["model_version"] == FROZEN_MODEL_VERSION
    assert record["config_version"] == FROZEN_CONFIG_VERSION
    assert record["model_version_used"] is None
    assert record["artifact_verified"] is False and record["inference_called"] is False
    assert context["events_path"].read_bytes() == original_event_history
    assert recorder.observation_path.name == OBSERVATION_FILENAME
    assert stat.S_IMODE(recorder.observation_path.stat().st_mode) == 0o600
    assert len(_read_rows(recorder.observation_path)) == 1


@pytest.mark.parametrize("prompted,received,feedback,availability", [
    (False, False, None, "not_prompted"),
    (True, False, None, "not_received"),
    (True, True, "clear", "measured"),
])
def test_feedback_prompt_and_receipt_availability_are_explicit(
    tmp_path, monkeypatch, prompted, received, feedback, availability,
):
    context = _setup(tmp_path, monkeypatch, suffix="b1")
    recorder = _recorder(context)
    handle = _begin(recorder, context)
    record = _confirm(
        recorder, handle, context,
        feedback_prompted=prompted,
        feedback_received=received,
        understandability_feedback=feedback,
    )
    assert record["feedback_prompted"] is prompted
    assert record["feedback_received"] is received
    assert record["feedback_availability"] == availability


def test_intervention_complete_none_and_tracking_unavailable_are_distinct(tmp_path, monkeypatch):
    context = _setup(tmp_path, monkeypatch, suffix="c1")
    recorder = _recorder(context)
    handle = _begin(recorder, context)
    no_intervention = _confirm(recorder, handle, context)
    assert no_intervention["intervention_tracking_status"] == "complete"
    assert no_intervention["intervention_occurred"] is False
    assert no_intervention["intervention_reason_code"] is None

    context2 = _setup(tmp_path, monkeypatch, suffix="c2")
    recorder2 = _recorder(context2)
    handle2 = _begin(recorder2, context2)
    unavailable = _confirm(
        recorder2, handle2, context2,
        intervention_tracking_status="unavailable",
        intervention_occurred=None,
    )
    assert unavailable["intervention_tracking_status"] == "unavailable"
    assert unavailable["intervention_occurred"] is None
    assert unavailable["intervention_reason_code"] is None


def test_intervention_reason_is_enum_and_no_free_text_is_accepted(tmp_path, monkeypatch):
    context = _setup(tmp_path, monkeypatch, suffix="d1")
    recorder = _recorder(context)
    handle = _begin(recorder, context)
    with pytest.raises(ObservationError, match="observation_intervention_reason_invalid"):
        _confirm(
            recorder, handle, context,
            intervention_occurred=True,
            intervention_reason_code="PII or free text",
        )


@pytest.mark.parametrize("changes", [
    {"feedback_prompted": 1},
    {"feedback_received": True, "feedback_prompted": False},
    {"feedback_received": True, "understandability_feedback": "free text / PII"},
    {"feedback_received": False, "understandability_feedback": "clear"},
    {"intervention_tracking_status": "other"},
    {"intervention_tracking_status": "complete", "intervention_occurred": None},
    {"intervention_occurred": True},
])
def test_invalid_observation_enums_and_missing_pairs_are_rejected(tmp_path, monkeypatch, changes):
    context = _setup(tmp_path, monkeypatch, suffix="d2")
    recorder = _recorder(context)
    handle = _begin(recorder, context)
    with pytest.raises(ObservationError):
        _confirm(recorder, handle, context, **changes)
    assert not recorder.observation_path.exists()


@pytest.mark.parametrize("clock_values", [
    (10, 9),
    (float("nan"), 20),
    (float("inf"), 20),
    (True, 20),
])
def test_negative_nonfinite_or_wrong_type_monotonic_clock_is_rejected(tmp_path, monkeypatch, clock_values):
    context = _setup(tmp_path, monkeypatch, suffix="e1")
    recorder = _recorder(context, clock_values)
    if isinstance(clock_values[0], int) and not isinstance(clock_values[0], bool):
        handle = _begin(recorder, context)
        with pytest.raises(ObservationError, match="observation_duration_invalid"):
            _confirm(recorder, handle, context)
    else:
        with pytest.raises(ObservationError, match="observation_clock_invalid"):
            _begin(recorder, context)


def test_missing_or_mismatched_reviewer_event_correlation_is_rejected(tmp_path, monkeypatch):
    context = _setup(tmp_path, monkeypatch, suffix="f1")
    recorder = _recorder(context)
    handle = _begin(recorder, context)
    with pytest.raises(ObservationError, match="observation_review_correlation_invalid"):
        _confirm(recorder, handle, context, reviewer_event_id=str(uuid.uuid4()))
    assert not recorder.observation_path.exists()


def test_unsafe_identifiers_and_unknown_fields_are_rejected_without_echo(tmp_path, monkeypatch):
    context = _setup(tmp_path, monkeypatch, suffix="f2")
    recorder = _recorder(context)
    with pytest.raises(ObservationError, match="observation_reviewer_id_invalid"):
        recorder.begin_review(
            pilot_case_id=context["case_id"], reviewer_id="person@example.invalid",
            source_event_id=context["source_id"],
        )
    with pytest.raises(ObservationError, match="observation_unknown_field") as captured:
        recorder.begin_review(
            pilot_case_id=context["case_id"], reviewer_id=context["reviewer_id"],
            source_event_id=context["source_id"], raw_note="PRIVATE-MARKER",
        )
    assert "PRIVATE-MARKER" not in str(captured.value)
    assert "PRIVATE-MARKER" not in str(recorder.observation_path)


def test_no_observation_is_not_measured_not_zero():
    empty = ReplayObservationRecorder.not_measured()
    assert empty["measurement_status"] == "not_measured"
    assert empty["review_duration_ms"] is None
    assert empty["feedback_availability"] == "unavailable"
    assert empty["understandability_feedback"] is None
    assert empty["intervention_tracking_status"] == "unavailable"
    assert empty["intervention_occurred"] is None


def test_duplicate_and_conflicting_observations_are_rejected(tmp_path, monkeypatch):
    context = _setup(tmp_path, monkeypatch, suffix="d3")
    values = iter((100, 200, 300, 400))
    recorder = ReplayObservationRecorder(context["run_dir"], clock_ns=lambda: next(values))
    first = _begin(recorder, context)
    second = _begin(recorder, context)
    _confirm(recorder, first, context)
    with pytest.raises(ObservationError, match="observation_duplicate"):
        _confirm(recorder, second, context)
    assert len(_read_rows(recorder.observation_path)) == 1


@pytest.mark.parametrize("target_kind", ["symlink", "hardlink", "fifo"])
def test_observation_target_symlink_hardlink_and_nonregular_are_rejected(tmp_path, monkeypatch, target_kind):
    context = _setup(tmp_path, monkeypatch, suffix="e3")
    target = context["run_dir"] / OBSERVATION_FILENAME
    if target_kind == "symlink":
        outside = tmp_path / "outside.jsonl"
        outside.write_text("synthetic only\n")
        target.symlink_to(outside)
    elif target_kind == "hardlink":
        original = tmp_path / "original.jsonl"
        original.write_text("synthetic only\n")
        os.chmod(original, 0o600)
        os.link(original, target)
    else:
        os.mkfifo(target)
    recorder = ReplayObservationRecorder(context["run_dir"])
    with pytest.raises(ObservationError):
        recorder._read_observations()


def test_parent_symlink_and_outside_run_directory_are_rejected(tmp_path, monkeypatch):
    context = _setup(tmp_path, monkeypatch, suffix="e4")
    real_root = context["run_dir"].parent
    outside = tmp_path / "outside"
    outside.mkdir()
    link_root = context["run_dir"].parent.parent / "linked"
    link_root.symlink_to(outside, target_is_directory=True)
    monkeypatch.setattr(observations_module, "REPLAY_ROOT", link_root)
    with pytest.raises(ObservationError):
        ReplayObservationRecorder(context["run_dir"])
    monkeypatch.setattr(observations_module, "REPLAY_ROOT", real_root)
    with pytest.raises(ObservationError, match="observation_path_outside_replay_root"):
        ReplayObservationRecorder(outside / "synthetic-run-e5")


def test_append_failure_is_fail_closed_and_never_retried(tmp_path, monkeypatch):
    context = _setup(tmp_path, monkeypatch, suffix="f3")
    recorder = _recorder(context)
    handle = _begin(recorder, context)
    original = JsonlEventLog.append
    calls = {"count": 0}

    def fail_observation_append(self, event):
        if self.path.name == OBSERVATION_FILENAME:
            calls["count"] += 1
            raise OSError("private append failure")
        return original(self, event)

    monkeypatch.setattr(JsonlEventLog, "append", fail_observation_append)
    with pytest.raises(ObservationError, match="observation_write_failed"):
        _confirm(recorder, handle, context)
    with pytest.raises(ObservationError, match="observation_recorder_stopped"):
        _begin(recorder, context)
    assert calls["count"] == 1


def test_provenance_mismatch_in_actual_case_and_reviewer_events_is_rejected(tmp_path, monkeypatch):
    context = _setup(tmp_path, monkeypatch, suffix="f4")
    rows = _read_rows(context["events_path"])
    rows[0]["model_version"] = "caller-controlled-version"
    context["events_path"].write_text("".join(json.dumps(row) + "\n" for row in rows))
    os.chmod(context["events_path"], 0o600)
    recorder = ReplayObservationRecorder(context["run_dir"])
    with pytest.raises(ObservationError, match="observation_audit_log_invalid"):
        _begin(recorder, context)


def test_unknown_nested_record_keys_and_raw_note_are_not_persisted(tmp_path, monkeypatch):
    context = _setup(tmp_path, monkeypatch, suffix="f5")
    recorder = _recorder(context)
    handle = _begin(recorder, context)
    marker = "PII-NOTE-PAYLOAD-MARKER"
    with pytest.raises(ObservationError, match="observation_unknown_field"):
        _confirm(recorder, handle, context, note={"nested": {"raw": marker}})
    assert not recorder.observation_path.exists()
    assert marker not in str(context["run_dir"])


def _operator_case_setup(tmp_path, monkeypatch, suffix="g1", *, invalid=False):
    project = tmp_path / "project"
    project.mkdir(exist_ok=True)
    root = project / "output" / "phase5_replay"
    monkeypatch.setattr(replay_module, "PROJECT_ROOT", project)
    monkeypatch.setattr(replay_module, "REPLAY_ROOT", root)
    monkeypatch.setattr(observations_module, "REPLAY_ROOT", root)
    run_id = f"synthetic-run-{suffix}"
    case = _case(run_id, f"{suffix}01")
    if invalid:
        numeric = next(name for name, spec in FEATURE_SCHEMA.items() if spec["type"] == "number")
        case["features"][numeric] = "invalid synthetic number"
    result = replay_module.OfflineReplayRunner().run([case])
    run_dir = Path(result["run_dir"])
    source = json.loads((run_dir / "events.jsonl").read_text().splitlines()[0])
    return {
        "run_dir": run_dir, "run_id": run_id, "case": case, "source": source,
        "events_path": run_dir / "events.jsonl",
    }


def _operator_recorder(context):
    return OperatorObservationRecorder(context["run_dir"], utc_now=lambda: "2026-12-21T10:11:12Z")


def _record_intervention(recorder, context, reason="audit_log_check", submission_id=None):
    return recorder.record_intervention(
        pilot_case_id=context["case"]["pilot_case_id"],
        source_event_id=context["source"]["event_id"],
        reason_code=reason,
        submission_id=submission_id or str(uuid.uuid4()),
    )


def test_invalid_case_accepts_independent_operator_intervention_and_tracking(tmp_path, monkeypatch):
    context = _operator_case_setup(tmp_path, monkeypatch, "a1", invalid=True)
    assert context["source"]["output_status"] == "invalid_input"
    assert context["source"]["validation_status"] == "invalid"
    recorder = _operator_recorder(context)
    intervention = _record_intervention(recorder, context)
    tracking = recorder.complete_tracking(
        pilot_case_id=context["case"]["pilot_case_id"], source_event_id=context["source"]["event_id"],
        submission_id=str(uuid.uuid4()),
    )
    assert intervention["event_type"] == "operator_intervention_recorded"
    assert tracking["event_type"] == "operator_tracking_completed"
    rows = recorder.read_events()
    assert len(rows) == 2
    assert all(row["source_event_id"] == context["source"]["event_id"] for row in rows)
    assert all(row["pilot_case_id"] == context["case"]["pilot_case_id"] for row in rows)
    assert not any(row["event_type"] == "reviewer_action_recorded" for row in _read_rows(context["events_path"]))
    assert stat.S_IMODE(os.lstat(context["run_dir"] / OPERATOR_OBSERVATION_FILENAME).st_mode) == 0o600


def test_operator_submission_is_idempotent_and_multiple_events_are_allowed_before_completion(tmp_path, monkeypatch):
    context = _operator_case_setup(tmp_path, monkeypatch, "a2")
    recorder = _operator_recorder(context)
    submission_id = str(uuid.uuid4())
    first = _record_intervention(recorder, context, "audit_log_check", submission_id)
    duplicate = _record_intervention(recorder, context, "audit_log_check", submission_id)
    second = _record_intervention(recorder, context, "workflow_recovery")
    assert first["event_id"] == duplicate["event_id"]
    assert duplicate["already_recorded"] is True
    assert second["event_id"] != first["event_id"]
    assert len(recorder.read_events()) == 2
    recorder.complete_tracking(
        pilot_case_id=context["case"]["pilot_case_id"], source_event_id=context["source"]["event_id"],
        submission_id=str(uuid.uuid4()),
    )
    with pytest.raises(ObservationError, match="operator_tracking_already_complete"):
        _record_intervention(recorder, context, "audit_log_check")


def test_operator_rejects_unsafe_reason_correlation_and_bad_provenance(tmp_path, monkeypatch):
    context = _operator_case_setup(tmp_path, monkeypatch, "a3")
    recorder = _operator_recorder(context)
    with pytest.raises(ObservationError, match="operator_intervention_reason_invalid"):
        _record_intervention(recorder, context, "free text reason")
    with pytest.raises(ObservationError, match="operator_source_event_unavailable"):
        recorder.record_intervention(
            pilot_case_id=context["case"]["pilot_case_id"], source_event_id=str(uuid.uuid4()),
            reason_code="audit_log_check", submission_id=str(uuid.uuid4()),
        )
    rows = _read_rows(context["events_path"])
    rows[0]["config_version"] = "caller-controlled"
    context["run_dir"].joinpath("events.jsonl").write_text(json.dumps(rows[0]) + "\n")
    os.chmod(context["run_dir"] / "events.jsonl", 0o600)
    with pytest.raises(ObservationError, match="operator_case_event_log_invalid"):
        _record_intervention(recorder, context)


@pytest.mark.parametrize("unsafe_kind", ["symlink", "hardlink"])
def test_operator_log_rejects_symlink_and_hardlink_targets(tmp_path, monkeypatch, unsafe_kind):
    context = _operator_case_setup(tmp_path, monkeypatch, "a4")
    recorder = _operator_recorder(context)
    _record_intervention(recorder, context)
    path = context["run_dir"] / OPERATOR_OBSERVATION_FILENAME
    original = path.read_bytes()
    path.unlink()
    outside = tmp_path / "outside-operator.jsonl"
    outside.write_bytes(original)
    os.chmod(outside, 0o600)
    if unsafe_kind == "symlink":
        path.symlink_to(outside)
    else:
        os.link(outside, path)
    with pytest.raises(ObservationError):
        _record_intervention(recorder, context, "workflow_recovery")
    assert outside.read_bytes() == original


def test_operator_log_partial_write_is_fail_closed(tmp_path, monkeypatch):
    context = _operator_case_setup(tmp_path, monkeypatch, "a5")
    path = context["run_dir"] / OPERATOR_OBSERVATION_FILENAME
    path.write_bytes(b"{partial")
    os.chmod(path, 0o600)
    recorder = _operator_recorder(context)
    with pytest.raises(ObservationError, match="operator_observation_log_partial"):
        recorder.read_events()
