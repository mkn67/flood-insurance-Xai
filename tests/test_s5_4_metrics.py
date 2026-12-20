"""Known-value and fail-closed tests for S5.4B2 metrics."""

from __future__ import annotations

import json
import os
import stat
import uuid
from pathlib import Path

import pytest

import scripts.phase5_operational_metrics as metrics_module
import scripts.phase5_pilot_replay as replay_module
import scripts.phase5_replay_observations as observations_module
from scripts.phase5_pilot_contract import FEATURE_SCHEMA, SCHEMA_VERSION
from scripts.phase5_pilot_review import validate_review_action
from scripts.phase5_pilot_review_log import ReviewerActionEventLogger
from scripts.phase5_pilot_service import JsonlEventLog
from scripts.phase5_replay_observations import OperatorObservationRecorder, ReplayObservationRecorder
from scripts.phase5_operational_metrics import MetricsInputError, aggregate_operational_metrics


REVIEWER = "synthetic-reviewer-123456789012"


def _case(run_id, case_hex, variant="complete"):
    features = {}
    for name, spec in FEATURE_SCHEMA.items():
        if spec["type"] == "string":
            features[name] = spec.get("const", (spec.get("enum") or ["synthetic"])[0])
        elif spec["type"] == "integer":
            features[name] = spec.get("minimum", 0)
        else:
            features[name] = float(spec.get("minimum", 0))
    if variant == "invalid":
        feature = next(name for name, spec in FEATURE_SCHEMA.items() if spec["type"] == "number")
        features[feature] = "bad numeric"
    if variant == "incomplete":
        feature = next(name for name, spec in FEATURE_SCHEMA.items() if spec.get("nullable"))
        features[feature] = None
    return {
        "pilot_case_id": f"synthetic-case-{case_hex}", "pilot_run_id": run_id,
        "schema_version": SCHEMA_VERSION, "data_source": "synthetic", "county_fips": "01001",
        "features": features,
    }


def _context(tmp_path, monkeypatch, suffix="a1", variants=("complete", "invalid", "incomplete")):
    project = tmp_path / "project"
    project.mkdir(exist_ok=True)
    root = project / "output" / "phase5_replay"
    monkeypatch.setattr(replay_module, "PROJECT_ROOT", project)
    monkeypatch.setattr(replay_module, "REPLAY_ROOT", root)
    monkeypatch.setattr(metrics_module, "REPLAY_ROOT", root)
    monkeypatch.setattr(__import__("scripts.phase5_replay_observations", fromlist=["REPLAY_ROOT"]), "REPLAY_ROOT", root)
    run_id = f"synthetic-run-{suffix}"
    cases = [_case(run_id, f"{suffix}{i+1:02x}", variant) for i, variant in enumerate(variants)]
    replay = replay_module.OfflineReplayRunner().run(cases)
    assert replay["run_status"] == "completed"
    return {"root": root, "run_id": run_id, "run_dir": Path(replay["run_dir"]), "cases": cases}


def _events(context):
    return [json.loads(line) for line in (context["run_dir"] / "events.jsonl").read_text().splitlines()]


def _record_review(context, source, *, action, reviewer=REVIEWER, reason=None):
    draft = validate_review_action(
        action=action, reason_code=reason, note="", reviewer_id=reviewer,
        pilot_case_id=source["pilot_case_id"], pilot_run_id=context["run_id"],
        source_event_id=source["event_id"], source_event_logged=True,
        output_status=source["output_status"], research_output_available=False,
    )
    assert draft.valid
    return ReviewerActionEventLogger(
        JsonlEventLog(context["run_dir"] / "events.jsonl", trusted_root=context["run_dir"]),
    ).record(draft, source_output_status=source["output_status"], source_event_time_utc=source["event_time_utc"])


def _record_observation(context, source, review, *, ticks, feedback_prompted, feedback_received,
                        feedback=None, tracking="complete", intervention=False, reason=None):
    tick_iter = iter(ticks)
    recorder = ReplayObservationRecorder(context["run_dir"], clock_ns=lambda: next(tick_iter),
                                         utc_now=lambda: "2026-12-21T12:00:00Z")
    handle = recorder.begin_review(pilot_case_id=source["pilot_case_id"], reviewer_id=REVIEWER,
                                   source_event_id=source["event_id"])
    return recorder.confirm_review(
        handle, reviewer_event_id=review["event_id"], feedback_prompted=feedback_prompted,
        feedback_received=feedback_received, understandability_feedback=feedback,
        intervention_tracking_status=tracking,
        intervention_occurred=intervention if tracking == "complete" else None,
        intervention_reason_code=reason,
    )


def _record_operator(context, source, *, reason_codes=(), complete=False):
    recorder = OperatorObservationRecorder(context["run_dir"], utc_now=lambda: "2026-12-21T12:00:00Z")
    for reason in reason_codes:
        recorder.record_intervention(
            pilot_case_id=source["pilot_case_id"], source_event_id=source["event_id"],
            reason_code=reason, submission_id=str(uuid.uuid4()),
        )
    if complete:
        recorder.complete_tracking(
            pilot_case_id=source["pilot_case_id"], source_event_id=source["event_id"],
            submission_id=str(uuid.uuid4()),
        )


def _write_json(path, value):
    path.write_text(json.dumps(value, sort_keys=True) + "\n")
    os.chmod(path, 0o600)


def _read_json(path):
    return json.loads(path.read_text())


def test_known_operational_metrics_and_linear_percentiles(tmp_path, monkeypatch):
    context = _context(tmp_path, monkeypatch)
    events = _events(context)
    case_events = [event for event in events if event["event_type"] == "case_processed"]
    first_review = _record_review(context, case_events[0], action="escalate", reason="model_output_unavailable_or_error")
    second_review = _record_review(context, case_events[2], action="continue_review")
    _record_observation(context, case_events[0], first_review, ticks=(1_000_000_000, 1_100_000_000),
                        feedback_prompted=True, feedback_received=True, feedback="clear",
                        intervention=True, reason="input_correction")
    _record_observation(context, case_events[2], second_review, ticks=(2_000_000_000, 2_400_000_000),
                        feedback_prompted=True, feedback_received=False, tracking="unavailable")

    result = aggregate_operational_metrics(context["run_dir"])
    assert result["run_status"] == "completed"
    assert result["run_mode"] == "synthetic_developer_preview"
    availability, usefulness = result["availability"], result["usefulness"]
    assert availability["scheduled_count"]["value"] == 3
    assert availability["attempted_count"]["value"] == 3
    assert availability["terminal_response_count"]["value"] == 3
    assert availability["logged_count"]["value"] == 3
    assert availability["remaining_count"]["value"] == 0
    assert availability["completion_rate"]["value"] == pytest.approx(1.0)
    assert availability["completion_rate"]["numerator"] == 3
    assert availability["completion_rate"]["denominator"] == 3
    assert availability["output_status_distribution"]["invalid_input"]["count"] == 1
    assert availability["output_status_distribution"]["research_output_unavailable"]["count"] == 2
    assert "accepted_for_review" not in result["availability"]["output_status_distribution"] or availability["output_status_distribution"]["accepted_for_review"]["count"] == 0
    assert availability["error_counts_by_code"]["invalid_type"]["count"] == 1
    assert availability["error_counts_by_code"]["inference_not_approved"]["count"] == 2
    attempts = [json.loads(line) for line in (context["run_dir"] / "case_attempts.jsonl").read_text().splitlines()]
    latencies = sorted(row["service_call_duration_ms"] for row in attempts)
    assert availability["latency_p50"]["sample_count"] == 3
    assert availability["latency_p95"]["sample_count"] == 3
    assert availability["latency_p50"]["value"] == pytest.approx(latencies[1])
    assert availability["latency_p95"]["value"] == pytest.approx(latencies[1] + 0.9 * (latencies[2] - latencies[1]))
    assert usefulness["review_duration_p50"]["value"] == 250.0
    assert usefulness["review_duration_p95"]["value"] == 385.0
    assert usefulness["review_duration_p95"]["unit"] == "ms"
    assert usefulness["feedback_response_rate"]["value"] == 0.5
    assert usefulness["feedback_response_rate"]["numerator"] == 1
    assert usefulness["feedback_response_rate"]["denominator"] == 2
    assert usefulness["understandability_feedback_distribution"]["value"] == {"clear": 1}
    assert usefulness["escalation_rate"]["value"] == 0.5
    assert usefulness["override_rate"]["value"] is None
    assert usefulness["override_rate"]["availability"] == "not_measured"
    assert usefulness["reason_code_distribution"]["value"] == {"model_output_unavailable_or_error": 1}
    assert usefulness["missing_reason_count"]["value"] == 1
    assert availability["operator_intervention_count"]["value"] is None
    assert availability["operator_intervention_count"]["availability"] == "not_measured"
    assert availability["operator_intervention_observed_count"]["value"] == 1
    assert availability["operator_intervention_observed_count"]["availability"] == "partial"
    assert availability["operator_intervention_rate"]["value"] is None
    assert availability["operator_intervention_rate"]["denominator"] == 3
    assert availability["operator_intervention_rate"]["unit"] == "events/case"
    assert all(value["availability"] == "not_measured" for value in result["model_performance"].values())
    serialized = json.dumps(result, allow_nan=False)
    assert "synthetic" in serialized and "prediction_interval" not in serialized.lower()


def test_zero_denominators_and_missing_measurements_are_null_not_zero(tmp_path, monkeypatch):
    context = _context(tmp_path, monkeypatch, suffix="b1", variants=("complete",))
    result = aggregate_operational_metrics(context["run_dir"])
    assert result["usefulness"]["review_duration_p50"]["value"] is None
    assert result["usefulness"]["review_duration_p50"]["availability"] == "not_measured"
    assert result["usefulness"]["feedback_response_rate"]["value"] is None
    assert result["usefulness"]["escalation_rate"]["value"] is None
    assert result["usefulness"]["override_rate"]["denominator"] == 0
    assert result["usefulness"]["override_rate"]["value"] is None
    assert result["availability"]["operator_intervention_count"]["value"] is None
    assert result["availability"]["operator_intervention_count"]["missing_count"] == 1


def test_zero_interventions_is_measured_only_with_complete_tracking(tmp_path, monkeypatch):
    context = _context(tmp_path, monkeypatch, suffix="b2", variants=("complete",))
    source = next(event for event in _events(context) if event["event_type"] == "case_processed")
    review = _record_review(context, source, action="continue_review")
    _record_observation(context, source, review, ticks=(0, 0), feedback_prompted=False, feedback_received=False,
                        tracking="complete", intervention=False)
    result = aggregate_operational_metrics(context["run_dir"])
    assert result["availability"]["operator_intervention_count"]["value"] == 0
    assert result["availability"]["operator_intervention_rate"]["value"] == 0.0
    assert result["availability"]["operator_intervention_rate"]["denominator"] == 1
    assert result["availability"]["operator_intervention_rate"]["unit"] == "events/case"


def test_complete_intervention_tracking_uses_attempted_cases_denominator(tmp_path, monkeypatch):
    context = _context(tmp_path, monkeypatch, suffix="b4", variants=("complete", "complete"))
    cases = [event for event in _events(context) if event["event_type"] == "case_processed"]
    first = _record_review(context, cases[0], action="continue_review")
    second = _record_review(context, cases[1], action="continue_review")
    _record_observation(context, cases[0], first, ticks=(10, 20), feedback_prompted=False,
                        feedback_received=False, tracking="complete", intervention=True, reason="input_correction")
    _record_observation(context, cases[1], second, ticks=(20, 30), feedback_prompted=False,
                        feedback_received=False, tracking="complete", intervention=False)
    result = aggregate_operational_metrics(context["run_dir"])
    count = result["availability"]["operator_intervention_count"]
    rate = result["availability"]["operator_intervention_rate"]
    assert count["value"] == 1 and count["availability"] == "measured"
    assert count["denominator"] == 2 and count["sample_count"] == 2
    assert rate["value"] == 0.5
    assert rate["numerator"] == 1 and rate["denominator"] == 2
    assert rate["unit"] == "events/case"


def test_missing_latency_is_counted_and_percentile_uses_only_measured_samples(tmp_path, monkeypatch):
    context = _context(tmp_path, monkeypatch, suffix="b3", variants=("complete", "complete", "complete"))
    path = context["run_dir"] / "case_attempts.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    rows[0]["service_call_duration_ms"] = None
    path.write_text("".join(json.dumps(row, allow_nan=False) + "\n" for row in rows))
    os.chmod(path, 0o600)
    result = aggregate_operational_metrics(context["run_dir"])
    latency = result["availability"]["latency_p50"]
    assert latency["sample_count"] == 2
    assert latency["missing_count"] == 1
    assert latency["value"] is not None


def test_valid_early_stopped_run_returns_partial_metrics(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    root = project / "output" / "phase5_replay"
    monkeypatch.setattr(replay_module, "PROJECT_ROOT", project)
    monkeypatch.setattr(replay_module, "REPLAY_ROOT", root)
    monkeypatch.setattr(metrics_module, "REPLAY_ROOT", root)
    monkeypatch.setattr(observations_module, "REPLAY_ROOT", root)
    original = JsonlEventLog.append
    calls = {"n": 0}

    def fail_second_case(self, event):
        if self.path.name == "events.jsonl" and event.get("event_type") == "case_processed":
            calls["n"] += 1
            if calls["n"] == 2:
                raise OSError("private audit issue")
        return original(self, event)

    monkeypatch.setattr(JsonlEventLog, "append", fail_second_case)
    run_id = "synthetic-run-c1"
    runner = replay_module.OfflineReplayRunner()
    result = runner.run([_case(run_id, "c101"), _case(run_id, "c102")])
    assert result["run_status"] == "stopped_early"
    assert ReplayObservationRecorder(result["run_dir"])._read_observations() == []
    metrics = aggregate_operational_metrics(result["run_dir"])
    assert metrics["run_status"] == "partial"
    assert metrics["availability"]["scheduled_count"]["value"] == 2
    assert metrics["availability"]["attempted_count"]["value"] == 2
    assert metrics["availability"]["logged_count"]["value"] == 1
    assert metrics["availability"]["remaining_count"]["value"] == 0
    assert metrics["availability"]["completion_rate"]["value"] == 0.5
    assert metrics["availability"]["completion_rate"]["availability"] == "partial"


def test_malformed_partial_or_duplicate_event_logs_fail_closed(tmp_path, monkeypatch):
    context = _context(tmp_path, monkeypatch, suffix="d1", variants=("complete",))
    events_path = context["run_dir"] / "events.jsonl"
    with events_path.open("ab") as stream:
        stream.write(b'{"partial":')
    with pytest.raises(MetricsInputError):
        aggregate_operational_metrics(context["run_dir"])

    context2 = _context(tmp_path, monkeypatch, suffix="d2", variants=("complete",))
    events_path2 = context2["run_dir"] / "events.jsonl"
    content = events_path2.read_bytes()
    with events_path2.open("ab") as stream:
        stream.write(content)
    with pytest.raises(MetricsInputError):
        aggregate_operational_metrics(context2["run_dir"])


@pytest.mark.parametrize("mutation", [
    "manifest_provenance", "attempt_provenance", "summary_provenance", "counter", "attempt_id", "unknown_key",
])
def test_cross_file_mismatch_provenance_ids_and_schema_fail_closed(tmp_path, monkeypatch, mutation):
    context = _context(tmp_path, monkeypatch, suffix="e1", variants=("complete",))
    if mutation == "manifest_provenance":
        path = context["run_dir"] / "run_manifest.json"
        row = _read_json(path)
        row["model_version"] = "unfrozen"
    elif mutation == "attempt_provenance":
        path = context["run_dir"] / "case_attempts.jsonl"
        row = json.loads(path.read_text().splitlines()[0])
        row["provenance"]["config_version"] = "unfrozen"
        path.write_text(json.dumps(row) + "\n")
        os.chmod(path, 0o600)
        with pytest.raises(MetricsInputError):
            aggregate_operational_metrics(context["run_dir"])
        return
    elif mutation == "summary_provenance":
        path = context["run_dir"] / "run_summary.json"
        row = _read_json(path)
        row["provenance"]["inference_called"] = True
    elif mutation == "counter":
        path = context["run_dir"] / "run_summary.json"
        row = _read_json(path)
        row["logged_count"] = 0
    elif mutation == "attempt_id":
        path = context["run_dir"] / "case_attempts.jsonl"
        row = json.loads(path.read_text().splitlines()[0])
        row["event_id"] = "bad-id"
        path.write_text(json.dumps(row) + "\n")
        os.chmod(path, 0o600)
        with pytest.raises(MetricsInputError):
            aggregate_operational_metrics(context["run_dir"])
        return
    else:
        path = context["run_dir"] / "run_summary.json"
        row = _read_json(path)
        row["private_nested_payload"] = {"note": "PII-MARKER"}
    _write_json(path, row)
    with pytest.raises(MetricsInputError) as captured:
        aggregate_operational_metrics(context["run_dir"])
    assert "PII-MARKER" not in str(captured.value)


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "fifo"])
def test_allowlisted_file_paths_reject_symlink_hardlink_and_nonregular(tmp_path, monkeypatch, kind):
    context = _context(tmp_path, monkeypatch, suffix="f1", variants=("complete",))
    path = context["run_dir"] / "run_summary.json"
    original = path.read_bytes()
    path.unlink()
    if kind == "symlink":
        outside = tmp_path / "outside.json"
        outside.write_bytes(original)
        os.chmod(outside, 0o600)
        path.symlink_to(outside)
    elif kind == "hardlink":
        outside = tmp_path / "outside.json"
        outside.write_bytes(original)
        os.chmod(outside, 0o600)
        os.link(outside, path)
    else:
        os.mkfifo(path)
    with pytest.raises(MetricsInputError):
        aggregate_operational_metrics(context["run_dir"])


def test_outside_run_directory_and_unallowlisted_input_are_rejected(tmp_path, monkeypatch):
    context = _context(tmp_path, monkeypatch, suffix="f2", variants=("complete",))
    outside = tmp_path / "outside" / context["run_id"]
    outside.mkdir(parents=True)
    os.chmod(outside, 0o700)
    with pytest.raises(MetricsInputError):
        aggregate_operational_metrics(outside)
    with pytest.raises(MetricsInputError, match="metrics_file_not_allowlisted"):
        metrics_module._read_json(context["run_dir"] / "research_artifact.bin")


def test_symlink_parent_component_is_rejected(tmp_path, monkeypatch):
    context = _context(tmp_path, monkeypatch, suffix="f4", variants=("complete",))
    real_root = context["root"]
    outside = tmp_path / "outside"
    outside.mkdir()
    linked = context["root"].parent / "linked_replay"
    linked.symlink_to(outside, target_is_directory=True)
    monkeypatch.setattr(metrics_module, "REPLAY_ROOT", linked)
    with pytest.raises(MetricsInputError):
        aggregate_operational_metrics(context["run_dir"])
    monkeypatch.setattr(metrics_module, "REPLAY_ROOT", real_root)


def test_metrics_output_has_no_raw_note_payload_or_fake_model_metrics(tmp_path, monkeypatch):
    context = _context(tmp_path, monkeypatch, suffix="f3", variants=("complete",))
    result = aggregate_operational_metrics(context["run_dir"])
    rendered = json.dumps(result, allow_nan=False)
    assert "coverage" in result["model_performance"]
    assert all(item["value"] is None and item["availability"] == "not_measured" for item in result["model_performance"].values())
    assert "PII" not in rendered and "raw_note" not in rendered and "prediction_interval" not in rendered
    assert result["acceptance_thresholds"] == {"status": "not_set", "values": None}


def test_all_three_cases_tracked_with_zero_interventions_reports_measured_zero(tmp_path, monkeypatch):
    context = _context(tmp_path, monkeypatch, suffix="a7", variants=("complete", "invalid", "incomplete"))
    case_events = [row for row in _events(context) if row["event_type"] == "case_processed"]
    for source in case_events:
        _record_operator(context, source, complete=True)
    result = aggregate_operational_metrics(context["run_dir"])
    assert result["availability"]["operator_intervention_tracking_completeness"]["value"] == 1.0
    assert result["availability"]["operator_intervention_count"]["value"] == 0
    assert result["availability"]["operator_intervention_rate"]["value"] == 0.0
    assert result["availability"]["operator_intervention_rate"]["denominator"] == 3


def test_one_intervention_over_three_attempts_is_one_third(tmp_path, monkeypatch):
    context = _context(tmp_path, monkeypatch, suffix="a8", variants=("complete", "invalid", "incomplete"))
    case_events = [row for row in _events(context) if row["event_type"] == "case_processed"]
    _record_operator(context, case_events[0], reason_codes=("audit_log_check",), complete=True)
    _record_operator(context, case_events[1], complete=True)
    _record_operator(context, case_events[2], complete=True)
    result = aggregate_operational_metrics(context["run_dir"])
    assert result["availability"]["operator_intervention_count"]["value"] == 1
    assert result["availability"]["operator_intervention_rate"]["value"] == pytest.approx(1 / 3)


def test_multiple_operator_interventions_on_one_case_are_counted_as_events(tmp_path, monkeypatch):
    context = _context(tmp_path, monkeypatch, suffix="a9", variants=("complete", "invalid", "incomplete"))
    case_events = [row for row in _events(context) if row["event_type"] == "case_processed"]
    _record_operator(context, case_events[0], reason_codes=("audit_log_check", "workflow_recovery"), complete=True)
    _record_operator(context, case_events[1], complete=True)
    _record_operator(context, case_events[2], complete=True)
    result = aggregate_operational_metrics(context["run_dir"])
    assert result["availability"]["operator_intervention_count"]["value"] == 2
    assert result["availability"]["operator_intervention_rate"]["value"] == pytest.approx(2 / 3)


def test_operator_events_do_not_change_reviewer_action_metrics_and_legacy_is_not_double_counted(tmp_path, monkeypatch):
    context = _context(tmp_path, monkeypatch, suffix="aa", variants=("complete", "complete", "complete"))
    case_events = [row for row in _events(context) if row["event_type"] == "case_processed"]
    review = _record_review(context, case_events[0], action="escalate", reason="model_output_unavailable_or_error")
    _record_observation(context, case_events[0], review, ticks=(100, 200), feedback_prompted=False,
                        feedback_received=False, tracking="complete", intervention=True, reason="input_correction")
    before = aggregate_operational_metrics(context["run_dir"])
    _record_operator(context, case_events[0], reason_codes=("input_correction",), complete=True)
    for source in case_events[1:]:
        _record_operator(context, source, complete=True)
    after = aggregate_operational_metrics(context["run_dir"])
    assert after["usefulness"]["escalation_rate"] == before["usefulness"]["escalation_rate"]
    assert after["availability"]["operator_intervention_count"]["value"] == 1
    assert after["availability"]["operator_intervention_observed_count"]["value"] == 1
    assert after["availability"]["operator_intervention_rate"]["value"] == pytest.approx(1 / 3)


def test_conflicting_legacy_and_operator_tracking_fails_closed(tmp_path, monkeypatch):
    context = _context(tmp_path, monkeypatch, suffix="ab", variants=("complete", "complete"))
    source = next(row for row in _events(context) if row["event_type"] == "case_processed")
    review = _record_review(context, source, action="continue_review")
    _record_observation(context, source, review, ticks=(1, 2), feedback_prompted=False,
                        feedback_received=False, tracking="complete", intervention=False)
    _record_operator(context, source, reason_codes=("audit_log_check",), complete=True)
    with pytest.raises(MetricsInputError, match="metrics_intervention_tracking_conflict"):
        aggregate_operational_metrics(context["run_dir"])


def test_partial_operator_tracking_reports_official_metrics_unavailable_and_observed_count(tmp_path, monkeypatch):
    context = _context(tmp_path, monkeypatch, suffix="ac", variants=("complete", "invalid", "complete"))
    case_events = [row for row in _events(context) if row["event_type"] == "case_processed"]
    _record_operator(context, case_events[1], reason_codes=("workflow_recovery",), complete=False)
    result = aggregate_operational_metrics(context["run_dir"])
    assert result["availability"]["operator_intervention_count"]["value"] is None
    assert result["availability"]["operator_intervention_rate"]["value"] is None
    assert result["availability"]["operator_intervention_observed_count"]["value"] == 1
    assert result["availability"]["operator_intervention_observed_count"]["availability"] == "partial"
