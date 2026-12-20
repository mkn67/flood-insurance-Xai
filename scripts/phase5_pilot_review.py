"""Pure validation for provisional Sprint 5 reviewer-action drafts."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from typing import Any


REVIEW_ACTIONS = frozenset({"continue_review", "escalate", "override_ignore_suggestion"})
REASON_CODES = frozenset({
    "missing_or_unclear_input",
    "out_of_scope_or_unusual_case",
    "model_output_unavailable_or_error",
    "interval_or_signal_needs_review",
    "contradicts_available_case_context",
    "policy_or_process_requires_manual_review",
    "reviewer_disagrees_with_suggestion",
    "other_non_sensitive",
})
OUTPUT_STATUSES = frozenset({"accepted_for_review", "invalid_input", "research_output_unavailable", "processing_error"})
SAFE_CASE_ID = re.compile(r"^synthetic-case-[0-9A-Fa-f]{1,32}$")
SAFE_RUN_ID = re.compile(r"^synthetic-run-[0-9A-Fa-f]{1,32}$")
SAFE_REVIEWER_ID = re.compile(r"^synthetic-reviewer-[0-9a-f]{12}$")


@dataclass(frozen=True)
class ReviewActionValidation:
    valid: bool
    error_codes: tuple[str, ...]
    action: str | None
    reason_code: str | None
    note_present: bool
    reviewer_id: str | None
    pilot_case_id: str | None
    pilot_run_id: str | None
    source_event_id: str | None


def validate_review_action(
    *,
    action: Any,
    reason_code: Any,
    note: Any,
    reviewer_id: Any,
    pilot_case_id: Any,
    pilot_run_id: Any,
    source_event_id: Any,
    source_event_logged: Any,
    source_event_may_be_partial: Any = False,
    output_status: Any,
    research_output_available: Any,
    session_stop: Any = False,
) -> ReviewActionValidation:
    """Validate a draft and return safe metadata only; never return raw note."""
    errors: list[str] = []
    action_value = action if isinstance(action, str) and action in REVIEW_ACTIONS else None
    reason_value = reason_code if isinstance(reason_code, str) and reason_code in REASON_CODES else None
    note_present = isinstance(note, str) and bool(note.strip())

    if action_value is None:
        errors.append("review_action_invalid")
    if not isinstance(output_status, str) or output_status not in OUTPUT_STATUSES:
        errors.append("source_status_invalid")
    elif output_status in {"invalid_input", "processing_error"} or session_stop is True:
        errors.append("review_action_blocked_by_case_status")
    elif output_status == "accepted_for_review" and research_output_available is not True:
        errors.append("research_output_not_available")
    elif output_status == "research_output_unavailable" and action_value == "override_ignore_suggestion":
        errors.append("override_without_suggestion")

    if action_value in {"escalate", "override_ignore_suggestion"} and reason_value is None:
        errors.append("reason_code_required")
    elif reason_code is not None and reason_code != "" and reason_value is None:
        errors.append("reason_code_invalid")
    if reason_value == "other_non_sensitive" and not note_present:
        errors.append("note_required_for_other")
    if note is not None:
        if not isinstance(note, str):
            errors.append("note_invalid")
        elif len(note) > 240:
            errors.append("note_too_long")

    reviewer_value = reviewer_id if isinstance(reviewer_id, str) and SAFE_REVIEWER_ID.fullmatch(reviewer_id) else None
    if reviewer_value is None:
        errors.append("reviewer_id_invalid")
    case_value = pilot_case_id if isinstance(pilot_case_id, str) and SAFE_CASE_ID.fullmatch(pilot_case_id) else None
    run_value = pilot_run_id if isinstance(pilot_run_id, str) and SAFE_RUN_ID.fullmatch(pilot_run_id) else None
    if case_value is None or run_value is None:
        errors.append("case_correlation_invalid")
    event_value = None
    if isinstance(source_event_id, str):
        try:
            parsed = uuid.UUID(source_event_id)
            if str(parsed) == source_event_id:
                event_value = source_event_id
        except (ValueError, AttributeError):
            pass
    if event_value is None or source_event_logged is not True or source_event_may_be_partial is not False:
        errors.append("source_event_correlation_invalid")

    return ReviewActionValidation(
        valid=not errors,
        error_codes=tuple(dict.fromkeys(errors)),
        action=action_value,
        reason_code=reason_value,
        note_present=note_present,
        reviewer_id=reviewer_value,
        pilot_case_id=case_value,
        pilot_run_id=run_value,
        source_event_id=event_value,
    )
