"""Standalone, synthetic-only controlled pilot review UI for Sprint 5."""

from __future__ import annotations

import math
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import streamlit as st

_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if not any(Path(entry or ".").resolve() == _REPOSITORY_ROOT for entry in sys.path):
    sys.path.insert(0, str(_REPOSITORY_ROOT))

from scripts.phase5_pilot_contract import SCHEMA_VERSION, FEATURE_SCHEMA, validate_case
from scripts.phase5_pilot_service import (
    KNOWN_ERROR_CODES,
    SAFE_SYNTHETIC_CASE_ID,
    SAFE_SYNTHETIC_RUN_ID,
    JsonlEventLog,
    OfflinePilotService,
)
from scripts.phase5_pilot_wrapper import FROZEN_CONFIG_VERSION, FROZEN_EXPECTED_HASHES, FROZEN_MODEL_VERSION
from scripts.phase5_pilot_review import REASON_CODES, validate_review_action
from scripts.phase5_pilot_review_log import ReviewerActionEventLogger, ReviewerActionLogError


RESULT_KEY = "phase5_case_result"
BACKEND_KEY = "_phase5_backend"
SELECTOR_KEY = "phase5_synthetic_case"
RUN_ID_KEY = "phase5_preview_run_id"
RUN_TOKEN_KEY = "phase5_preview_run_token"
STOP_KEY = "phase5_operator_stop_required"
STOP_MESSAGE_KEY = "phase5_operator_stop_message"
REVIEWER_ID_KEY = "phase5_preview_reviewer_id"
REVIEW_DRAFT_KEY = "phase5_review_action_draft"
ACTION_WIDGET_KEY = "phase5_review_action"
REASON_WIDGET_KEY = "phase5_review_reason"
NOTE_WIDGET_KEY = "phase5_review_note"
REVIEW_LOGGER_KEY = "_phase5_review_logger"
EXECUTION_MODE_KEY = "_phase5_trusted_execution_mode"
SESSION_LOG_ID_KEY = "_phase5_session_log_id"
PREVIEW_ONLY_MODE = "preview_only"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
STATUS_VALUES = {"accepted_for_review", "invalid_input", "research_output_unavailable", "processing_error"}
OUTPUT_KEYS = {
    "severity_usd_2020", "conformal_interval_usd_2020", "uncapped_width_usd_2020", "county_tier",
    "county_tier_fallback", "pooled_quantile_fallback", "review_suggestion", "shap_weight", "rq2_positive",
}


def _build_synthetic_case(case_id: str, run_id: str) -> dict[str, Any]:
    """Small contract-shaped developer fixture; no prediction or claim data."""
    features: dict[str, Any] = {}
    for name, spec in FEATURE_SCHEMA.items():
        kind = spec["type"]
        if kind == "string":
            features[name] = spec.get("const", (spec.get("enum") or ["synthetic"])[0])
        elif kind == "integer":
            features[name] = spec.get("minimum", 0)
        else:
            features[name] = float(spec.get("minimum", 0))
    return {
        "pilot_case_id": case_id,
        "pilot_run_id": run_id,
        "schema_version": SCHEMA_VERSION,
        "data_source": "synthetic",
        "county_fips": "01001",
        "features": features,
    }


def synthetic_preview_cases(run_id: str | None = None, run_token: str | None = None) -> dict[str, dict[str, Any]]:
    """Developer-only synthetic records; not Kim Ngân's synthetic QA suite."""
    token = run_token or uuid.uuid4().hex[:12]
    safe_run_id = run_id or f"synthetic-run-{token}"
    if SAFE_SYNTHETIC_RUN_ID.fullmatch(safe_run_id) is None or not token.isalnum():
        raise ValueError("preview_identity_invalid")
    complete = _build_synthetic_case(f"synthetic-case-{token}01", safe_run_id)
    incomplete = _build_synthetic_case(f"synthetic-case-{token}02", safe_run_id)
    nullable = next((name for name, spec in FEATURE_SCHEMA.items() if spec.get("nullable")), None)
    if nullable:
        incomplete["features"][nullable] = None
    invalid = _build_synthetic_case(f"synthetic-case-{token}03", safe_run_id)
    invalid["data_source"] = "not-synthetic"
    return {
        "Complete synthetic preview": complete,
        "Incomplete synthetic preview": incomplete,
        "Invalid source preview": invalid,
    }


class PreviewOnlyWrapper:
    """Never reads manifest/artifacts and cannot invoke a predictor."""

    def run(self, payload: Any) -> dict[str, Any]:
        del payload
        return {
            "output_status": "research_output_unavailable",
            "provenance": {
                "schema_version": SCHEMA_VERSION,
                "model_version": FROZEN_MODEL_VERSION,
                "config_version": FROZEN_CONFIG_VERSION,
                "artifact_verified": False,
                "expected_artifact_hashes": dict(FROZEN_EXPECTED_HASHES),
                "verified_artifact_hashes": {},
                "inference_called": False,
            },
            "errors": [{"error_code": "inference_not_approved"}],
        }


def create_preview_service(event_log: JsonlEventLog | None = None) -> OfflinePilotService:
    """Construct the UI backend with an inference-incapable wrapper."""
    return OfflinePilotService(wrapper=PreviewOnlyWrapper(), event_log=event_log)


def _ensure_session_log_id(state: Any) -> str:
    """Return one system-generated safe identifier stable for this UI session."""
    current = state.get(SESSION_LOG_ID_KEY)
    if not isinstance(current, str) or re.fullmatch(r"[0-9a-f]{32}", current) is None:
        current = uuid.uuid4().hex
        state[SESSION_LOG_ID_KEY] = current
    return current


def _session_event_log(session_id: str) -> JsonlEventLog:
    """Build the fixed, session-scoped log path; callers cannot supply a path."""
    if not isinstance(session_id, str) or re.fullmatch(r"[0-9a-f]{32}", session_id) is None:
        raise ValueError("session_log_id_invalid")
    path = PROJECT_ROOT / "output" / "phase5_pilot" / "sessions" / f"session-{session_id}" / "events.jsonl"
    return JsonlEventLog(path, trusted_root=PROJECT_ROOT)


def _event_log_from_backend(backend: Any) -> JsonlEventLog | None:
    candidates = (
        getattr(backend, "event_log", None),
        getattr(backend, "_event_log", None),
        getattr(getattr(backend, "service", None), "_event_log", None),
    )
    return next((candidate for candidate in candidates if isinstance(candidate, JsonlEventLog)), None)


def _trusted_inference_disabled(backend: Any, configured_mode: Any = None) -> bool:
    """Read mode from the configured backend object, never from its response."""
    if configured_mode == PREVIEW_ONLY_MODE:
        return True
    if isinstance(backend, OfflinePilotService):
        return isinstance(backend._wrapper, PreviewOnlyWrapper)
    service = getattr(backend, "service", None)
    if isinstance(service, OfflinePilotService):
        return isinstance(service._wrapper, PreviewOnlyWrapper)
    return False


def _safe_error_codes(result: Mapping[str, Any]) -> list[str]:
    errors = result.get("errors")
    if not isinstance(errors, list):
        return []
    return sorted({
        item.get("error_code") for item in errors
        if isinstance(item, Mapping) and item.get("error_code") in KNOWN_ERROR_CODES
    })


def _finite_nonnegative(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value) and value >= 0


def _valid_research_output(output: Any, payload: Mapping[str, Any]) -> bool:
    if not isinstance(output, Mapping) or set(output) != OUTPUT_KEYS:
        return False
    interval = output.get("conformal_interval_usd_2020")
    if not isinstance(interval, Mapping) or set(interval) != {"lower", "upper"}:
        return False
    values = (output.get("severity_usd_2020"), interval.get("lower"), interval.get("upper"), output.get("uncapped_width_usd_2020"))
    if not all(_finite_nonnegative(value) for value in values):
        return False
    if interval["lower"] > interval["upper"]:
        return False
    policy_limit = payload.get("features", {}).get("total_limit_real_2020")
    if isinstance(policy_limit, bool) or not isinstance(policy_limit, (int, float)) or not math.isfinite(policy_limit):
        return False
    if policy_limit > 0 and (interval["lower"] > policy_limit or interval["upper"] > policy_limit):
        return False
    return (
        output.get("county_tier") in {"Dense", "Moderate", "Sparse"}
        and type(output.get("county_tier_fallback")) is bool
        and type(output.get("pooled_quantile_fallback")) is bool
        and output.get("review_suggestion") in {"review normally", "escalate"}
        and not isinstance(output.get("shap_weight"), bool)
        and isinstance(output.get("shap_weight"), (int, float))
        and math.isfinite(output.get("shap_weight"))
        and output.get("shap_weight") == 0.0
        and output.get("rq2_positive") is False
    )


def _valid_event_correlation(raw: Mapping[str, Any]) -> tuple[str | None, str | None, bool, bool]:
    event_id = raw.get("event_id")
    event_time = raw.get("event_time_utc")
    logged_value = raw.get("event_logged")
    logged = logged_value is True
    if not isinstance(event_id, str):
        return None, None, logged, False
    try:
        parsed_id = uuid.UUID(event_id)
        if str(parsed_id) != event_id:
            return None, None, logged, False
    except (ValueError, AttributeError):
        return None, None, logged, False
    if not isinstance(event_time, str):
        return event_id, None, logged, False
    try:
        parsed_time = datetime.fromisoformat(event_time.replace("Z", "+00:00"))
        if parsed_time.tzinfo is None or parsed_time.utcoffset() != timezone.utc.utcoffset(parsed_time):
            return event_id, None, logged, False
    except ValueError:
        return event_id, None, logged, False
    partial = raw.get("event_log_may_be_partial", False)
    partial_valid = type(partial) is bool
    return event_id, event_time, logged, logged and partial_valid and not partial


def _expected_safe_id(value: Any, pattern: Any) -> str | None:
    return value if isinstance(value, str) and pattern.fullmatch(value) is not None else None


def _verify_logged_case_event(
    raw: Mapping[str, Any], payload: Mapping[str, Any], event_log: JsonlEventLog | None,
    validation: Any, event_id: str | None, event_time: str | None, *, inference_disabled: bool,
) -> bool:
    """Verify response correlation against the actual, safely-read case event."""
    if event_log is None or event_id is None or event_time is None:
        return False
    expected_case = _expected_safe_id(payload.get("pilot_case_id"), SAFE_SYNTHETIC_CASE_ID)
    expected_run = _expected_safe_id(payload.get("pilot_run_id"), SAFE_SYNTHETIC_RUN_ID)
    status = raw.get("output_status")
    response_validation = raw.get("validation_status")
    if response_validation not in {"valid", "invalid"}:
        return False
    expected_validation = response_validation
    if status == "invalid_input":
        if validation.valid:
            return False
    elif status in {"accepted_for_review", "research_output_unavailable"}:
        if not validation.valid or expected_case is None or expected_run is None:
            return False
    else:
        return False

    # Older service responses omit identifiers. If they are supplied, require
    # exact agreement with the safe values the service is expected to log.
    for key, expected in (("pilot_case_id", expected_case), ("pilot_run_id", expected_run)):
        if key in raw and raw.get(key) != expected:
            return False

    try:
        events = ReviewerActionEventLogger(event_log)._read_events()
    except (ReviewerActionLogError, OSError, ValueError, TypeError):
        return False
    matches = [event for event in events if event.get("event_id") == event_id]
    if len(matches) != 1:
        return False
    event = matches[0]
    provenance = raw.get("provenance")
    if not isinstance(provenance, Mapping):
        return False
    expected_errors = _safe_error_codes(raw)
    expected_artifact_verified = provenance.get("artifact_verified") is True
    expected_inference = provenance.get("inference_called") is True
    verified_hashes = provenance.get("verified_artifact_hashes")
    if inference_disabled and (
        provenance.get("model_version_used") is not None
        or provenance.get("artifact_verified") is not False
        or provenance.get("inference_called") is not False
        or verified_hashes != {}
    ):
        return False
    if expected_artifact_verified:
        if verified_hashes != FROZEN_EXPECTED_HASHES or not expected_inference:
            return False
    elif verified_hashes != {} or expected_inference:
        return False
    expected_model_used = FROZEN_MODEL_VERSION if expected_artifact_verified else None
    if (
        event.get("event_type") != "case_processed"
        or event.get("event_time_utc") != event_time
        or event.get("pilot_case_id") != expected_case
        or event.get("pilot_run_id") != expected_run
        or event.get("validation_status") != expected_validation
        or event.get("output_status") != status
        or event.get("schema_version") != SCHEMA_VERSION
        or event.get("model_version") != FROZEN_MODEL_VERSION
        or event.get("model_version_used") != expected_model_used
        or event.get("config_version") != FROZEN_CONFIG_VERSION
        or event.get("artifact_verified") is not expected_artifact_verified
        or event.get("inference_called") is not expected_inference
        or event.get("verified_artifact_hashes") != verified_hashes
        or event.get("error_codes") != expected_errors
        or not _finite_nonnegative(event.get("processing_duration_ms"))
    ):
        return False
    return True


def _normalize_display_result(
    raw: Any, payload: Mapping[str, Any], event_log: JsonlEventLog | None = None,
    *, inference_disabled: bool = True,
) -> dict[str, Any]:
    """Keep only allowlisted status, codes, canonical provenance, and accepted output."""
    status = raw.get("output_status") if isinstance(raw, Mapping) else None
    if status not in STATUS_VALUES:
        status = "processing_error"
        raw = {}
    provenance = raw.get("provenance") if isinstance(raw, Mapping) else None
    provenance = provenance if isinstance(provenance, Mapping) else {}
    validation = validate_case(payload)
    county_ok = isinstance(payload.get("county_fips"), str) and len(payload["county_fips"]) == 5 and payload["county_fips"].isdigit()
    event_id, event_time, event_logged, event_ok = _valid_event_correlation(raw) if isinstance(raw, Mapping) else (None, None, False, False)
    safe_case_id = payload.get("pilot_case_id")
    safe_run_id = payload.get("pilot_run_id")
    expected_case_id = _expected_safe_id(safe_case_id, SAFE_SYNTHETIC_CASE_ID)
    expected_run_id = _expected_safe_id(safe_run_id, SAFE_SYNTHETIC_RUN_ID)
    identifiers_ok = expected_case_id is not None and expected_run_id is not None
    backend_validation = raw.get("validation_status") if isinstance(raw, Mapping) else None
    validation_matches = backend_validation == ("valid" if validation.valid else "invalid")
    if status == "invalid_input":
        validation_matches = validation_matches and not validation.valid
    elif status in {"accepted_for_review", "research_output_unavailable"}:
        validation_matches = validation_matches and validation.valid
    provenance_ok = (
        provenance.get("schema_version") == SCHEMA_VERSION
        and provenance.get("configured_model_version") == FROZEN_MODEL_VERSION
        and provenance.get("config_version") == FROZEN_CONFIG_VERSION
        and provenance.get("expected_artifact_hashes") == FROZEN_EXPECTED_HASHES
    )
    accepted_output = raw.get("research_output") if isinstance(raw, Mapping) else None
    event_matches = (
        isinstance(raw, Mapping)
        and _verify_logged_case_event(
            raw, payload, event_log, validation, event_id, event_time,
            inference_disabled=inference_disabled,
        )
    )
    preview_provenance_ok = not inference_disabled or (
        provenance.get("model_version_used") is None
        and provenance.get("artifact_verified") is False
        and provenance.get("inference_called") is False
        and provenance.get("verified_artifact_hashes") == {}
    )
    verified = (
        status == "accepted_for_review"
        and validation.valid and validation.feature_complete and county_ok
        and raw.get("validation_status") == "valid"
        and validation_matches
        and identifiers_ok
        and event_ok
        and event_matches
        and provenance_ok
        and provenance.get("artifact_verified") is True
        and provenance.get("verified_artifact_hashes") == FROZEN_EXPECTED_HASHES
        and provenance.get("inference_called") is True
        and provenance.get("model_version_used") == FROZEN_MODEL_VERSION
        and _valid_research_output(accepted_output, payload)
    )
    identifier_state_ok = (
        identifiers_ok
        if status in {"accepted_for_review", "research_output_unavailable"}
        else status == "invalid_input"
    )
    if (status == "accepted_for_review" and not verified) or not provenance_ok or not preview_provenance_ok or not validation_matches or not identifier_state_ok or not event_ok or not event_matches:
        status = "processing_error"
    return {
        "pilot_case_id": expected_case_id if expected_case_id is not None else "Synthetic case",
        # Keep the displayed correlation pair redacted when either component
        # is unsafe; the independently verified event still retains the other
        # safe identifier for audit correlation.
        "pilot_run_id": expected_run_id if expected_case_id is not None else None,
        "validation_status": "valid" if validation.valid else "invalid",
        "output_status": status,
        "error_codes": _safe_error_codes(raw) if isinstance(raw, Mapping) else [],
        "provenance": {
            "schema_version": SCHEMA_VERSION,
            "configured_model_version": FROZEN_MODEL_VERSION,
            "model_version_used": FROZEN_MODEL_VERSION if verified else None,
            "config_version": FROZEN_CONFIG_VERSION,
            "artifact_verified": bool(verified),
            "inference_called": bool(verified),
        },
        "research_output": dict(accepted_output) if verified else None,
        "event_id": event_id,
        "event_time_utc": event_time,
        "event_logged": event_logged,
        "event_log_may_be_partial": raw.get("event_log_may_be_partial") is True if isinstance(raw, Mapping) else False,
        "stop_required": not event_ok or not event_matches,
    }


def _clear_result() -> None:
    st.session_state.pop(RESULT_KEY, None)


def _clear_review_state() -> None:
    st.session_state.pop(REVIEW_DRAFT_KEY, None)
    for key in (ACTION_WIDGET_KEY, REASON_WIDGET_KEY, NOTE_WIDGET_KEY):
        st.session_state.pop(key, None)


def _stop_after_audit_failure(error_code: str) -> None:
    messages = {
        "source_event_context_mismatch": "The source event does not match the case currently under review.",
        "source_event_status_blocked": "The source event status does not allow a reviewer action.",
        "review_action_unavailable": "This reviewer action is unavailable for the verified source status.",
        "event_log_malformed": "The audit log is malformed or incomplete.",
        "event_log_duplicate_event_id": "The audit log contains duplicate event IDs.",
        "event_log_path_rejected": "The audit log path failed its safety checks.",
        "existing_review_event_invalid": "An existing reviewer event failed verification.",
        "review_event_response_invalid": "The audit logger returned an invalid confirmation.",
        "review_event_log_write_failed": "The reviewer event could not be safely written.",
    }
    _clear_result()
    st.session_state[STOP_KEY] = True
    st.session_state[STOP_MESSAGE_KEY] = messages.get(
        error_code, "The audit event could not be verified. Stop and inspect the log."
    )


def _selected_case_changed() -> None:
    _clear_result()
    _clear_review_state()


def _render_review_form(result: Mapping[str, Any], payload: Mapping[str, Any], session_stop: bool) -> None:
    status = result["output_status"]
    if session_stop or status in {"invalid_input", "processing_error"}:
        st.info("Reviewer actions are unavailable for this case state. Correct input or resolve the operator stop first.")
        return
    if status not in {"accepted_for_review", "research_output_unavailable"}:
        return
    if not (
        result.get("event_logged") is True
        and result.get("event_id")
        and result.get("event_time_utc")
        and result.get("pilot_case_id") == payload.get("pilot_case_id")
        and result.get("pilot_run_id") == payload.get("pilot_run_id")
    ):
        st.info("Reviewer actions are unavailable because this case has no verified source event correlation.")
        return

    st.subheader("Human review action")
    st.caption("Provisional action contract — owner/QA approval pending. No insurance decision is made here.")
    st.write(f"**Synthetic reviewer ID:** `{st.session_state[REVIEWER_ID_KEY]}`")
    if status == "research_output_unavailable":
        action_options = ["continue_review", "escalate"]
        st.info("Research suggestion is unavailable; continue review or escalate manually. Override is disabled.")
    else:
        action_options = ["continue_review", "escalate", "override_ignore_suggestion"]

    with st.form("phase5_review_action_form", clear_on_submit=True):
        action = st.radio("Reviewer action", action_options, key=ACTION_WIDGET_KEY)
        reason = st.selectbox("Reason code (required for escalate/override)", [""] + sorted(REASON_CODES), key=REASON_WIDGET_KEY)
        note = st.text_area("Optional note (maximum 240 characters)", max_chars=240, key=NOTE_WIDGET_KEY)
        st.caption("Do not enter names, contact details, claim/policy identifiers, addresses, or other sensitive information.")
        submitted = st.form_submit_button("Confirm review action")

    if submitted:
        checked = validate_review_action(
            action=action,
            reason_code=reason or None,
            note=note,
            reviewer_id=st.session_state[REVIEWER_ID_KEY],
            pilot_case_id=payload.get("pilot_case_id"),
            pilot_run_id=payload.get("pilot_run_id"),
            source_event_id=result.get("event_id"),
            source_event_logged=result.get("event_logged"),
            source_event_may_be_partial=result.get("event_log_may_be_partial"),
            output_status=status,
            research_output_available=result.get("research_output") is not None,
            session_stop=st.session_state[STOP_KEY],
        )
        draft = {
            "valid": checked.valid,
            "error_codes": checked.error_codes,
            "action": checked.action,
            "reason_code": checked.reason_code,
            "note_present": checked.note_present,
            "reviewer_id": checked.reviewer_id,
            "pilot_case_id": checked.pilot_case_id,
            "pilot_run_id": checked.pilot_run_id,
            "source_event_id": checked.source_event_id,
        }
        if checked.valid:
            try:
                logger = st.session_state.get(REVIEW_LOGGER_KEY)
                if logger is None:
                    session_id = _ensure_session_log_id(st.session_state)
                    logger = ReviewerActionEventLogger(_session_event_log(session_id))
                    st.session_state[REVIEW_LOGGER_KEY] = logger
                logged = logger.record(
                    checked,
                    source_output_status=status,
                    source_event_time_utc=result.get("event_time_utc"),
                )
                event_id = logged.get("event_id") if isinstance(logged, Mapping) else None
                try:
                    valid_event_id = isinstance(event_id, str) and str(uuid.UUID(event_id)) == event_id
                except (ValueError, AttributeError):
                    valid_event_id = False
                if (
                    not isinstance(logged, Mapping)
                    or set(logged) != {"recorded", "already_recorded", "event_id"}
                    or logged.get("recorded") is not True
                    or type(logged.get("already_recorded")) is not bool
                    or not valid_event_id
                ):
                    raise ReviewerActionLogError("review_event_response_invalid")
                draft["recorded"] = True
                draft["event_id"] = event_id
                draft["already_recorded"] = logged["already_recorded"]
            except ReviewerActionLogError as exc:
                draft["recorded"] = False
                _stop_after_audit_failure(exc.code)
            except Exception:
                draft["recorded"] = False
                _stop_after_audit_failure("review_event_log_write_failed")
        if draft.get("valid") is True and draft.get("recorded") is not True and st.session_state.get(STOP_KEY):
            st.rerun()
        st.session_state[REVIEW_DRAFT_KEY] = draft

    draft = st.session_state.get(REVIEW_DRAFT_KEY)
    if isinstance(draft, Mapping):
        if draft.get("valid") is True:
            if draft.get("recorded") is True:
                label = "Reviewer action was already recorded." if draft.get("already_recorded") else "Reviewer action recorded."
                st.success(label)
                st.write(f"**Reviewer event ID:** `{draft['event_id']}`")
            elif st.session_state.get(STOP_KEY):
                st.error(st.session_state.get(STOP_MESSAGE_KEY, "Audit event failed. Stop and inspect the audit log before continuing."))
            st.write(f"Action: `{draft['action']}` · Reason: `{draft['reason_code'] or 'none'}` · Note present: `{str(draft['note_present']).lower()}`")
        else:
            st.warning("Review action draft did not pass validation.")
            if draft.get("error_codes"):
                st.write("**Safe action error codes:** " + ", ".join(f"`{code}`" for code in draft["error_codes"]))


def _render_result(result: Mapping[str, Any]) -> None:
    st.subheader("Case review")
    st.write(f"**Case ID:** `{result['pilot_case_id']}`")
    st.write(f"**Validation status:** `{result['validation_status']}`")
    st.write(f"**Output status:** `{result['output_status']}`")
    if result["error_codes"]:
        st.write("**Safe error codes:** " + ", ".join(f"`{code}`" for code in result["error_codes"]))
    provenance = result["provenance"]
    with st.expander("Provenance", expanded=True):
        st.write(f"Schema: `{provenance['schema_version']}`")
        st.write(f"Configured model: `{provenance['configured_model_version']}`")
        st.write(f"Model used: `{provenance['model_version_used'] or 'not used'}`")
        st.write(f"Config: `{provenance['config_version']}`")
        st.write(f"Artifact verified: `{str(provenance['artifact_verified']).lower()}`")
        st.write(f"Inference called: `{str(provenance['inference_called']).lower()}`")

    status = result["output_status"]
    if status == "accepted_for_review":
        output = result["research_output"]
        interval = output["conformal_interval_usd_2020"]
        st.metric("Research severity support", f"${output['severity_usd_2020']:,.2f}")
        st.write(f"**Conformal interval:** ${interval['lower']:,.2f} – ${interval['upper']:,.2f} (USD 2020)")
        st.write(f"**Review suggestion:** {output['review_suggestion']}")
        st.caption("Advisory research output only. Reviewer makes the independent claim review.")
    elif status == "invalid_input":
        st.warning("Input validation failed. Correct the synthetic contract fields before processing. No prediction is available.")
    elif status == "research_output_unavailable":
        st.info("Research output is unavailable. Manual review may continue without prediction values.")
    else:
        st.error("Processing failed. Any previous research output has been cleared.")
        if result["event_log_may_be_partial"] or not result["event_logged"]:
            st.warning("Stop processing and have the operator inspect the event log before another run.")


def main() -> None:
    st.set_page_config(page_title="Controlled Pilot Audit Explorer", layout="centered")
    st.title("Flood Insurance — Controlled Pilot Audit Explorer")
    st.error("Research support only — Not an insurance decision")
    st.info("Synthetic-only developer preview · Owner approval pending · Inference disabled")
    st.caption("Developer preview fixtures are synthetic examples only and do not replace Kim Ngân’s synthetic QA dataset.")
    st.caption("No upload is available. Do not enter or upload real claim data.")

    if RUN_TOKEN_KEY not in st.session_state:
        st.session_state[RUN_TOKEN_KEY] = uuid.uuid4().hex[:12]
    if RUN_ID_KEY not in st.session_state:
        st.session_state[RUN_ID_KEY] = f"synthetic-run-{st.session_state[RUN_TOKEN_KEY]}"
    if REVIEWER_ID_KEY not in st.session_state:
        st.session_state[REVIEWER_ID_KEY] = f"synthetic-reviewer-{uuid.uuid4().hex[:12]}"
    st.session_state.setdefault(STOP_KEY, False)
    cases = synthetic_preview_cases(st.session_state[RUN_ID_KEY], st.session_state[RUN_TOKEN_KEY])
    selected_payload = cases[st.session_state.get(SELECTOR_KEY, next(iter(cases)))]
    selected_validation = validate_case(selected_payload)
    st.selectbox("Select synthetic preview case", list(cases), key=SELECTOR_KEY, on_change=_selected_case_changed)
    if selected_validation.valid:
        st.subheader("Synthetic case details")
        preview_fields = (
            ("Building coverage limit", "bldg_coverage_real_2020"),
            ("Contents coverage limit", "cont_coverage_real_2020"),
            ("Building age at loss", "building_age_at_loss"),
            ("Building floors", "numberOfFloorsInTheInsuredBuilding"),
            ("Rated flood zone", "ratedFloodZone"),
        )
        for label, field in preview_fields:
            if field in FEATURE_SCHEMA:
                value = selected_payload["features"].get(field)
                st.write(f"**{label}:** {value if value is not None else 'Missing'}")
    if st.session_state[STOP_KEY]:
        st.error(st.session_state.get(STOP_MESSAGE_KEY, "Operator stop is active. Inspect the event log before continuing."))
    if st.button("Process case", type="primary", disabled=st.session_state[STOP_KEY]):
        _clear_result()
        _clear_review_state()
        payload = cases[st.session_state[SELECTOR_KEY]]
        try:
            backend = st.session_state.get(BACKEND_KEY)
            review_logger = st.session_state.get(REVIEW_LOGGER_KEY)
            if review_logger is None:
                event_log = _event_log_from_backend(backend) if backend is not None else None
                if event_log is None:
                    session_id = _ensure_session_log_id(st.session_state)
                    event_log = _session_event_log(session_id)
                review_logger = ReviewerActionEventLogger(event_log)
                st.session_state[REVIEW_LOGGER_KEY] = review_logger
            event_log = getattr(review_logger, "event_log", None)
            if not isinstance(event_log, JsonlEventLog):
                event_log = _event_log_from_backend(backend) if backend is not None else None
            if not isinstance(event_log, JsonlEventLog):
                session_id = _ensure_session_log_id(st.session_state)
                event_log = _session_event_log(session_id)
                if isinstance(review_logger, ReviewerActionEventLogger):
                    review_logger = ReviewerActionEventLogger(event_log)
                    st.session_state[REVIEW_LOGGER_KEY] = review_logger
            if backend is None:
                backend = create_preview_service(event_log)
                st.session_state[EXECUTION_MODE_KEY] = PREVIEW_ONLY_MODE
            raw_result = backend.process_case(payload)
            normalized = _normalize_display_result(
                raw_result, payload, event_log,
                inference_disabled=_trusted_inference_disabled(
                    backend, st.session_state.get(EXECUTION_MODE_KEY),
                ),
            )
            st.session_state[RESULT_KEY] = normalized
            if normalized["stop_required"]:
                st.session_state[STOP_KEY] = True
                st.rerun()
        except Exception:
            st.session_state[RESULT_KEY] = _normalize_display_result({}, payload)
            st.session_state[STOP_KEY] = True
            st.rerun()

    result = st.session_state.get(RESULT_KEY)
    if isinstance(result, Mapping):
        _render_result(result)
        selected_payload = cases[st.session_state[SELECTOR_KEY]]
        _render_review_form(result, selected_payload, st.session_state[STOP_KEY])


if __name__ == "__main__":
    main()
