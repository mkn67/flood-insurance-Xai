"""Synthetic-only tests for reviewer-action event correlation and append safety."""

from __future__ import annotations

import json
import os
from dataclasses import replace

import pytest

from scripts.phase5_pilot_review import validate_review_action
from scripts.phase5_pilot_review_log import ReviewerActionEventLogger, ReviewerActionLogError
from scripts.phase5_pilot_service import JsonlEventLog
from scripts.phase5_pilot_contract import SCHEMA_VERSION
from scripts.phase5_pilot_wrapper import FROZEN_CONFIG_VERSION, FROZEN_EXPECTED_HASHES, FROZEN_MODEL_VERSION


CASE = "synthetic-case-abcdef12345601"
RUN = "synthetic-run-abcdef123456"
REVIEWER = "synthetic-reviewer-abcdef123456"
SOURCE_ID = "00000000-0000-4000-8000-000000000001"


def source_event(**changes):
    event = {
        "event_id": SOURCE_ID, "event_type": "case_processed", "pilot_case_id": CASE,
        "pilot_run_id": RUN, "event_time_utc": "2026-12-20T12:00:00Z",
        "validation_status": "valid", "output_status": "research_output_unavailable",
        "schema_version": SCHEMA_VERSION, "model_version": FROZEN_MODEL_VERSION,
        "model_version_used": None, "config_version": FROZEN_CONFIG_VERSION,
        "artifact_verified": False, "inference_called": False, "verified_artifact_hashes": {},
        "error_codes": ["inference_not_approved"], "processing_duration_ms": 1.0,
    }
    event.update(changes)
    return event


def draft(action="continue_review", reason=None, note=""):
    return validate_review_action(
        action=action, reason_code=reason, note=note, reviewer_id=REVIEWER,
        pilot_case_id=CASE, pilot_run_id=RUN, source_event_id=SOURCE_ID,
        source_event_logged=True, output_status="research_output_unavailable",
        research_output_available=False,
    )


def make_logger(tmp_path):
    log = JsonlEventLog(tmp_path / "events.jsonl", trusted_root=tmp_path)
    return log, ReviewerActionEventLogger(log)


def append_source(log, event=None):
    log.append(event or source_event())


def record(writer, checked, status="research_output_unavailable", event_time="2026-12-20T12:00:00Z"):
    return writer.record(checked, source_output_status=status, source_event_time_utc=event_time)


@pytest.mark.parametrize("action,reason,note", [
    ("continue_review", None, ""),
    ("escalate", "model_output_unavailable_or_error", ""),
    ("override_ignore_suggestion", "reviewer_disagrees_with_suggestion", ""),
])
def test_three_actions_append_safe_correlated_events(tmp_path, action, reason, note):
    log, writer = make_logger(tmp_path)
    if action == "override_ignore_suggestion":
        append_source(log, source_event(
            output_status="accepted_for_review", model_version_used=FROZEN_MODEL_VERSION,
            artifact_verified=True, inference_called=True, verified_artifact_hashes=dict(FROZEN_EXPECTED_HASHES),
        ))
        checked = validate_review_action(
            action=action, reason_code=reason, note=note, reviewer_id=REVIEWER,
            pilot_case_id=CASE, pilot_run_id=RUN, source_event_id=SOURCE_ID,
            source_event_logged=True, output_status="accepted_for_review", research_output_available=True,
        )
    else:
        append_source(log)
        checked = draft(action, reason, note)
    result = record(writer, checked, "accepted_for_review" if action == "override_ignore_suggestion" else "research_output_unavailable")
    rows = [json.loads(line) for line in log.path.read_text().splitlines()]
    event = rows[-1]
    assert result["recorded"] and not result["already_recorded"]
    assert event["event_type"] == "reviewer_action_recorded"
    assert event["source_event_id"] == SOURCE_ID
    assert event["pilot_case_id"] == CASE and event["pilot_run_id"] == RUN
    assert event["reviewer_action"] == action and event["reason_code"] == reason
    assert event["note_present"] is False
    assert event["schema_version"] == SCHEMA_VERSION
    assert event["model_version"] == FROZEN_MODEL_VERSION
    assert event["config_version"] == FROZEN_CONFIG_VERSION
    assert event["artifact_verified"] is (action == "override_ignore_suggestion")
    assert event["inference_called"] is (action == "override_ignore_suggestion")
    assert event["model_version_used"] == (FROZEN_MODEL_VERSION if action == "override_ignore_suggestion" else None)


@pytest.mark.parametrize("event", [
    None,
    source_event(pilot_case_id="synthetic-case-abcdef12345602"),
    source_event(pilot_run_id="synthetic-run-abcdef123457"),
    source_event(output_status="invalid_input", validation_status="invalid"),
    source_event(output_status="processing_error"),
    source_event(output_status="accepted_for_review"),
])
def test_missing_or_uncorrelated_or_blocked_source_is_rejected(tmp_path, event):
    log, writer = make_logger(tmp_path)
    if event is not None:
        append_source(log, event)
    with pytest.raises(ReviewerActionLogError):
        record(writer, draft())


def test_source_provenance_is_copied_and_not_caller_supplied(tmp_path):
    log, writer = make_logger(tmp_path)
    append_source(log, source_event(
        output_status="accepted_for_review", model_version_used=FROZEN_MODEL_VERSION,
        artifact_verified=True, inference_called=True, verified_artifact_hashes=dict(FROZEN_EXPECTED_HASHES),
    ))
    accepted_draft = validate_review_action(
        action="continue_review", reason_code=None, note="", reviewer_id=REVIEWER,
        pilot_case_id=CASE, pilot_run_id=RUN, source_event_id=SOURCE_ID,
        source_event_logged=True, output_status="accepted_for_review", research_output_available=True,
    )
    record(writer, accepted_draft, "accepted_for_review")
    saved = json.loads(log.path.read_text().splitlines()[-1])
    assert saved["artifact_verified"] is True
    assert saved["inference_called"] is True
    assert saved["model_version_used"] == FROZEN_MODEL_VERSION
    assert saved["verified_artifact_hashes"] == FROZEN_EXPECTED_HASHES


def test_logger_revalidates_forged_draft_and_blocks_override_on_real_unavailable_source(tmp_path):
    log, writer = make_logger(tmp_path)
    append_source(log)
    claimed_accepted = validate_review_action(
        action="override_ignore_suggestion", reason_code="reviewer_disagrees_with_suggestion", note="",
        reviewer_id=REVIEWER, pilot_case_id=CASE, pilot_run_id=RUN, source_event_id=SOURCE_ID,
        source_event_logged=True, output_status="accepted_for_review", research_output_available=True,
    )
    assert claimed_accepted.valid
    with pytest.raises(ReviewerActionLogError):
        record(writer, claimed_accepted, "accepted_for_review")
    tampered_reason = replace(draft(), reason_code="caller-injected")
    with pytest.raises(ReviewerActionLogError, match="review_action_invalid"):
        record(writer, tampered_reason)
    tampered_id = replace(draft(), pilot_case_id="real-person-123")
    with pytest.raises(ReviewerActionLogError, match="review_action_invalid"):
        record(writer, tampered_id)


@pytest.mark.parametrize("status,event_time", [
    ("accepted_for_review", "2026-12-20T12:00:00Z"),
    ("research_output_unavailable", "2026-12-20T12:00:01Z"),
    ("research_output_unavailable", "2026-12-20T12:00:00+00:00"),
])
def test_source_status_and_utc_time_must_match_review_context(tmp_path, status, event_time):
    log, writer = make_logger(tmp_path)
    append_source(log)
    with pytest.raises(ReviewerActionLogError):
        record(writer, draft(), status, event_time)


def test_same_submission_is_idempotent_and_conflict_is_rejected(tmp_path):
    log, writer = make_logger(tmp_path)
    append_source(log)
    first = record(writer, draft())
    second = record(writer, draft())
    assert second == {"recorded": True, "already_recorded": True, "event_id": first["event_id"]}
    assert len(log.path.read_text().splitlines()) == 2
    with pytest.raises(ReviewerActionLogError, match="review_action_conflict"):
        record(writer, draft("escalate", "model_output_unavailable_or_error"))
    assert len(log.path.read_text().splitlines()) == 2


@pytest.mark.parametrize("bad_tail", [b'{bad}\n', b'{"partial":'])
def test_malformed_or_partial_log_fails_closed(tmp_path, bad_tail):
    log, writer = make_logger(tmp_path)
    append_source(log)
    with log.path.open("ab") as handle:
        handle.write(bad_tail)
    with pytest.raises(ReviewerActionLogError):
        record(writer, draft())


def test_duplicate_event_ids_and_existing_event_bad_provenance_fail_closed(tmp_path):
    log, writer = make_logger(tmp_path)
    append_source(log)
    with log.path.open("ab") as handle:
        handle.write((json.dumps(source_event()) + "\n").encode())
    with pytest.raises(ReviewerActionLogError, match="event_log_duplicate_event_id"):
        record(writer, draft())

    log.path.unlink()
    append_source(log)
    first = record(writer, draft())
    rows = [json.loads(line) for line in log.path.read_text().splitlines()]
    rows[1]["config_version"] = "untrusted-config"
    log.path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    with pytest.raises(ReviewerActionLogError):
        record(writer, draft())
    assert first["event_id"] == rows[1]["event_id"]


def test_fifo_target_is_rejected_without_blocking(tmp_path):
    fifo = tmp_path / "events.jsonl"
    os.mkfifo(fifo)
    writer = ReviewerActionEventLogger(JsonlEventLog(fifo, trusted_root=tmp_path))
    with pytest.raises(ReviewerActionLogError, match="event_log_path_rejected"):
        record(writer, draft())


def test_symlink_and_hardlink_log_paths_are_rejected(tmp_path):
    outside = tmp_path / "outside.jsonl"
    outside.write_text(json.dumps(source_event()) + "\n")
    symlink_root = tmp_path / "root-link"
    symlink_root.mkdir()
    target = symlink_root / "events.jsonl"
    target.symlink_to(outside)
    with pytest.raises(ReviewerActionLogError):
        record(ReviewerActionEventLogger(JsonlEventLog(target, trusted_root=tmp_path)), draft())

    parent_link = tmp_path / "parent-link"
    parent_link.symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(ReviewerActionLogError):
        record(ReviewerActionEventLogger(JsonlEventLog(parent_link / "events.jsonl", trusted_root=tmp_path)), draft())

    hardlink_root = tmp_path / "hardlink-root"
    hardlink_root.mkdir()
    hardlink_path = hardlink_root / "events.jsonl"
    os.link(outside, hardlink_path)
    with pytest.raises(ReviewerActionLogError):
        record(ReviewerActionEventLogger(JsonlEventLog(hardlink_path, trusted_root=tmp_path)), draft())


def test_raw_note_and_sensitive_text_never_reach_jsonl(tmp_path):
    log, writer = make_logger(tmp_path)
    append_source(log)
    raw_note = "contact person@example.test policy 12345"
    checked = draft("continue_review", "other_non_sensitive", raw_note)
    assert checked.valid and checked.note_present
    record(writer, checked)
    contents = log.path.read_text()
    assert raw_note not in contents and "person@example.test" not in contents
    assert "features" not in contents and "county_fips" not in contents and "severity" not in contents
    assert '"note_present":true' in contents


def test_append_failure_fails_closed(tmp_path):
    class BrokenLog(JsonlEventLog):
        def append(self, event):
            raise OSError("secret stack detail")

    log = BrokenLog(tmp_path / "events.jsonl", trusted_root=tmp_path)
    log.path.write_text(json.dumps(source_event()) + "\n")
    writer = ReviewerActionEventLogger(log)
    with pytest.raises(ReviewerActionLogError, match="review_event_log_write_failed"):
        record(writer, draft())
