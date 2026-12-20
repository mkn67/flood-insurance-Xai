"""Synthetic-only Go/No-Go report generator tests."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest

import scripts.phase5_operational_metrics as metrics_module
import scripts.phase5_gonogo_report as report_module
import scripts.phase5_pilot_replay as replay_module
import scripts.phase5_replay_observations as observations_module
from scripts.phase5_pilot_contract import FEATURE_SCHEMA, SCHEMA_VERSION
from scripts.phase5_pilot_review import validate_review_action
from scripts.phase5_pilot_review_log import ReviewerActionEventLogger
from scripts.phase5_pilot_service import JsonlEventLog
from scripts.phase5_replay_observations import ReplayObservationRecorder
from scripts.phase5_gonogo_report import (
    REPORT_FILENAME,
    ReportGenerationError,
    generate_gonogo_report,
)


REVIEWER = "synthetic-reviewer-123456789012"


def _case(run_id="synthetic-run-a1", case_hex="a101"):
    features = {}
    for name, spec in FEATURE_SCHEMA.items():
        if spec["type"] == "string":
            features[name] = spec.get("const", (spec.get("enum") or ["synthetic"])[0])
        elif spec["type"] == "integer":
            features[name] = spec.get("minimum", 0)
        else:
            features[name] = float(spec.get("minimum", 0))
    return {
        "pilot_case_id": f"synthetic-case-{case_hex}", "pilot_run_id": run_id,
        "schema_version": SCHEMA_VERSION, "data_source": "synthetic", "county_fips": "01001",
        "features": features,
    }


def _setup(tmp_path, monkeypatch, *, suffix="a1", partial=False):
    project = tmp_path / "project"
    project.mkdir(exist_ok=True)
    root = project / "output" / "phase5_replay"
    monkeypatch.setattr(replay_module, "PROJECT_ROOT", project)
    monkeypatch.setattr(replay_module, "REPLAY_ROOT", root)
    monkeypatch.setattr(metrics_module, "REPLAY_ROOT", root)
    monkeypatch.setattr(observations_module, "REPLAY_ROOT", root)
    run_id = f"synthetic-run-{suffix}"
    if partial:
        original = JsonlEventLog.append

        def fail_case_event(self, event):
            if self.path.name == "events.jsonl" and event.get("event_type") == "case_processed":
                raise OSError("synthetic private audit failure")
            return original(self, event)

        monkeypatch.setattr(JsonlEventLog, "append", fail_case_event)
    result = replay_module.OfflineReplayRunner().run([_case(run_id, f"{suffix}01")])
    return {"run_id": run_id, "run_dir": Path(result["run_dir"]), "result": result}


def _add_review_observation(context, note_marker=None):
    events_path = context["run_dir"] / "events.jsonl"
    source = json.loads(events_path.read_text().splitlines()[0])
    draft = validate_review_action(
        action="escalate", reason_code="model_output_unavailable_or_error",
        note=note_marker or "", reviewer_id=REVIEWER,
        pilot_case_id=source["pilot_case_id"], pilot_run_id=context["run_id"],
        source_event_id=source["event_id"], source_event_logged=True,
        output_status=source["output_status"], research_output_available=False,
    )
    review = ReviewerActionEventLogger(JsonlEventLog(events_path, trusted_root=context["run_dir"])).record(
        draft, source_output_status=source["output_status"], source_event_time_utc=source["event_time_utc"],
    )
    ticks = iter((10_000_000, 510_000_000))
    recorder = ReplayObservationRecorder(context["run_dir"], clock_ns=lambda: next(ticks),
                                         utc_now=lambda: "2026-12-21T13:00:00Z")
    handle = recorder.begin_review(pilot_case_id=source["pilot_case_id"], reviewer_id=REVIEWER,
                                   source_event_id=source["event_id"])
    recorder.confirm_review(
        handle, reviewer_event_id=review["event_id"], feedback_prompted=True,
        feedback_received=True, understandability_feedback="clear",
        intervention_tracking_status="complete", intervention_occurred=False,
    )


def test_complete_report_has_required_sections_pending_and_safe_values(tmp_path, monkeypatch):
    context = _setup(tmp_path, monkeypatch)
    _add_review_observation(context, note_marker="PRIVATE-NOTE-MARKER")
    result = generate_gonogo_report(context["run_dir"])
    report_path = Path(result["report_path"])
    text = report_path.read_text()
    assert result["report_status"] == "pending_owner_qa_decision"
    assert result["run_id"] == context["run_id"]
    assert report_path.name == REPORT_FILENAME
    assert stat.S_IMODE(report_path.stat().st_mode) == 0o600
    for heading in (
        "1. Run information", "2. Operational availability", "3. Operational usefulness",
        "4. Safety evidence", "5. Model performance", "6. Go/No-Go decision", "7. Outstanding dependencies",
    ):
        assert heading in text
    assert "PENDING OWNER/QA DECISION" in text
    assert "Coverage: **not measured — inference disabled**" in text
    assert "Audit integrity: **validated by the S5.4 aggregator" in text
    assert "Kim Ngân's QA audit is **not asserted as passed**" in text
    assert "PRIVATE-NOTE-MARKER" not in text
    assert "inference disabled" in text.lower()
    with pytest.raises(ReportGenerationError, match="report_already_exists"):
        generate_gonogo_report(context["run_dir"])


def test_partial_run_is_explicit_and_not_presented_as_completed(tmp_path, monkeypatch):
    context = _setup(tmp_path, monkeypatch, suffix="b1", partial=True)
    assert context["result"]["run_status"] == "stopped_early"
    result = generate_gonogo_report(context["run_dir"])
    text = Path(result["report_path"]).read_text()
    assert "Run status: **partial**" in text
    assert "**PARTIAL RUN:** replay stopped early" in text
    assert "PENDING OWNER/QA DECISION" in text


def test_missing_metrics_are_rendered_as_not_measured(tmp_path, monkeypatch):
    context = _setup(tmp_path, monkeypatch, suffix="c1")
    result = generate_gonogo_report(context["run_dir"])
    text = Path(result["report_path"]).read_text()
    assert "Review duration p50: N/A (not measured)" in text
    assert "Feedback response rate: N/A (not measured)" in text
    assert "Override rate: N/A (not measured)" in text
    assert "Missing feedback is reported as unavailable/not received" in text
    assert "not measured — inference disabled" in text


def test_audit_integrity_failure_creates_no_successful_report(tmp_path, monkeypatch):
    context = _setup(tmp_path, monkeypatch, suffix="d1")
    events_path = context["run_dir"] / "events.jsonl"
    with events_path.open("ab") as stream:
        stream.write(b'{"partial":')
    with pytest.raises(ReportGenerationError, match="report_audit_integrity_failed"):
        generate_gonogo_report(context["run_dir"])
    assert not (context["run_dir"] / REPORT_FILENAME).exists()


@pytest.mark.parametrize("unsafe_target", ["symlink", "hardlink"])
def test_report_path_refuses_symlink_and_hardlink_targets(tmp_path, monkeypatch, unsafe_target):
    context = _setup(tmp_path, monkeypatch, suffix="e1")
    target = context["run_dir"] / REPORT_FILENAME
    other = tmp_path / "existing.md"
    other.write_text("synthetic placeholder\n")
    os.chmod(other, 0o600)
    if unsafe_target == "symlink":
        target.symlink_to(other)
    else:
        os.link(other, target)
    with pytest.raises(ReportGenerationError):
        generate_gonogo_report(context["run_dir"])
    assert other.read_text() == "synthetic placeholder\n"


def test_report_does_not_render_untrusted_summary_fields(tmp_path, monkeypatch):
    context = _setup(tmp_path, monkeypatch, suffix="f1")
    path = context["run_dir"] / "run_summary.json"
    summary = json.loads(path.read_text())
    summary["sensitive_raw_note"] = "PRIVATE-PII-MARKER"
    path.write_text(json.dumps(summary) + "\n")
    os.chmod(path, 0o600)
    with pytest.raises(ReportGenerationError):
        generate_gonogo_report(context["run_dir"])
    assert not (context["run_dir"] / REPORT_FILENAME).exists()


def test_unexpected_aggregator_exception_is_sanitized_and_writes_no_report(tmp_path, monkeypatch):
    context = _setup(tmp_path, monkeypatch, suffix="f2")

    def fail(_directory):
        raise RuntimeError("PRIVATE-EXCEPTION-MARKER")

    monkeypatch.setattr(report_module, "aggregate_operational_metrics", fail)
    with pytest.raises(ReportGenerationError, match="report_audit_integrity_failed") as captured:
        generate_gonogo_report(context["run_dir"])
    assert "PRIVATE-EXCEPTION-MARKER" not in str(captured.value)
    assert not (context["run_dir"] / REPORT_FILENAME).exists()
