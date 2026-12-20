"""Pure review-action contract tests using only synthetic metadata."""

from __future__ import annotations

import pytest

from scripts.phase5_pilot_review import REASON_CODES, validate_review_action


BASE = {
    "action": "continue_review",
    "reason_code": None,
    "note": "",
    "reviewer_id": "synthetic-reviewer-abcdef123456",
    "pilot_case_id": "synthetic-case-abcdef12345601",
    "pilot_run_id": "synthetic-run-abcdef123456",
    "source_event_id": "00000000-0000-4000-8000-000000000001",
    "source_event_logged": True,
    "source_event_may_be_partial": False,
    "output_status": "accepted_for_review",
    "research_output_available": True,
    "session_stop": False,
}


@pytest.mark.parametrize("action,reason", [
    ("continue_review", None),
    ("escalate", "interval_or_signal_needs_review"),
    ("override_ignore_suggestion", "reviewer_disagrees_with_suggestion"),
])
def test_three_actions_validate_for_verified_accepted_case(action, reason):
    result = validate_review_action(**{**BASE, "action": action, "reason_code": reason})
    assert result.valid
    assert result.action == action


def test_protocol_reason_code_allowlist_is_exact():
    assert REASON_CODES == {
        "missing_or_unclear_input", "out_of_scope_or_unusual_case", "model_output_unavailable_or_error",
        "interval_or_signal_needs_review", "contradicts_available_case_context",
        "policy_or_process_requires_manual_review", "reviewer_disagrees_with_suggestion", "other_non_sensitive",
    }


@pytest.mark.parametrize("action", ["continue_review", "escalate"])
def test_manual_review_without_research_suggestion_allows_continue_and_escalate(action):
    reason = "model_output_unavailable_or_error" if action == "escalate" else None
    result = validate_review_action(**{
        **BASE, "action": action, "reason_code": reason,
        "output_status": "research_output_unavailable", "research_output_available": False,
    })
    assert result.valid


def test_override_is_blocked_without_suggestion():
    result = validate_review_action(**{
        **BASE, "action": "override_ignore_suggestion", "reason_code": "reviewer_disagrees_with_suggestion",
        "output_status": "research_output_unavailable", "research_output_available": False,
    })
    assert not result.valid
    assert "override_without_suggestion" in result.error_codes


@pytest.mark.parametrize("status,stop", [("invalid_input", False), ("processing_error", False), ("accepted_for_review", True)])
def test_invalid_error_and_stop_states_block_action(status, stop):
    result = validate_review_action(**{**BASE, "output_status": status, "session_stop": stop})
    assert not result.valid
    assert "review_action_blocked_by_case_status" in result.error_codes


def test_escalate_and_override_require_a_reason():
    for action in ("escalate", "override_ignore_suggestion"):
        result = validate_review_action(**{**BASE, "action": action})
        assert not result.valid
        assert "reason_code_required" in result.error_codes


def test_other_non_sensitive_requires_a_note_but_continue_reason_is_optional():
    result = validate_review_action(**{**BASE, "reason_code": "other_non_sensitive"})
    assert not result.valid
    assert "note_required_for_other" in result.error_codes
    assert validate_review_action(**BASE).valid


def test_note_over_240_characters_is_rejected():
    result = validate_review_action(**{**BASE, "note": "x" * 241})
    assert not result.valid
    assert "note_too_long" in result.error_codes


@pytest.mark.parametrize("changes", [
    {"source_event_id": None},
    {"source_event_id": "not-an-event-id"},
    {"source_event_logged": False},
    {"source_event_may_be_partial": True},
])
def test_bad_or_missing_source_event_correlation_is_rejected(changes):
    result = validate_review_action(**{**BASE, **changes})
    assert not result.valid
    assert "source_event_correlation_invalid" in result.error_codes


def test_note_is_never_returned_or_stored_in_validation_result():
    raw_note = "synthetic preview contact secret@example.com"
    result = validate_review_action(**{
        **BASE, "action": "escalate", "reason_code": "other_non_sensitive", "note": raw_note,
    })
    assert result.valid
    assert result.note_present
    assert raw_note not in repr(result)
    assert not hasattr(result, "note")


def test_real_or_malformed_reviewer_identifier_is_rejected():
    result = validate_review_action(**{**BASE, "reviewer_id": "person@example.com"})
    assert not result.valid
    assert "reviewer_id_invalid" in result.error_codes
