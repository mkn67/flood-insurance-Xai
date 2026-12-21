"""Standalone synthetic-only S5.4 controlled replay review UI.

This developer preview uses the fixed PreviewOnlyReplayAdapter through
OfflineReplayRunner. It never imports the S5.3 Streamlit app, accepts uploads,
or exposes a filesystem path input.
"""

from __future__ import annotations

import uuid
from pathlib import Path
import sys
from typing import Any

import streamlit as st

_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if not any(Path(entry or ".").resolve() == _REPOSITORY_ROOT for entry in sys.path):
    sys.path.insert(0, str(_REPOSITORY_ROOT))

from scripts.phase5_operational_metrics import aggregate_operational_metrics
from scripts.phase5_gonogo_report import generate_gonogo_report
from scripts.phase5_pilot_contract import FEATURE_SCHEMA, SCHEMA_VERSION, validate_case
from scripts.phase5_pilot_replay import OfflineReplayRunner
from scripts.phase5_pilot_review import REASON_CODES, validate_review_action
from scripts.phase5_pilot_review_log import ReviewerActionEventLogger
from scripts.phase5_pilot_service import KNOWN_ERROR_CODES, JsonlEventLog
from scripts.phase5_pilot_wrapper import FROZEN_CONFIG_VERSION, FROZEN_MODEL_VERSION
from scripts.phase5_replay_observations import (
    OPERATOR_INTERVENTION_REASONS,
    OperatorObservationRecorder,
    UNDERSTANDABILITY_VALUES,
    ReplayObservationRecorder,
)


STOP_KEY = "s54_replay_stop"
RUN_KEY = "s54_replay_result"
CASES_KEY = "s54_replay_cases"
EVENTS_KEY = "s54_case_events"
REVIEWED_KEY = "s54_reviewed_events"
HANDLES_KEY = "s54_review_handles"
RECORDER_KEY = "s54_observation_recorder"
OPERATOR_RECORDER_KEY = "s54_operator_observation_recorder"
FINALIZED_KEY = "s54_replay_finalized"
FEATURE_DISPLAY_ALLOWLIST = (
    "ratedFloodZone",
    "building_age_at_loss",
    "numberOfFloorsInTheInsuredBuilding",
    "total_limit_real_2020",
)
REVIEWER_IDS = (
    "synthetic-reviewer-000000000001",
    "synthetic-reviewer-000000000002",
)
FEEDBACK_OPTIONS = ("clear", "partly_clear", "unclear")


def _feature_value(spec: dict[str, Any]) -> Any:
    if "const" in spec:
        return spec["const"]
    if spec["type"] == "string":
        return (spec.get("enum") or ["synthetic"])[0]
    if spec["type"] == "integer":
        return int(spec.get("minimum", 0))
    return float(spec.get("minimum", 0))


def build_synthetic_cases(run_id: str) -> list[dict[str, Any]]:
    """Build three small in-memory developer fixtures; never load a dataset."""
    cases: list[dict[str, Any]] = []
    for suffix, variant in (("1", "complete"), ("2", "incomplete"), ("3", "invalid")):
        features = {name: _feature_value(spec) for name, spec in FEATURE_SCHEMA.items()}
        if variant == "incomplete":
            nullable = next(name for name, spec in FEATURE_SCHEMA.items() if spec.get("nullable"))
            features[nullable] = None
        elif variant == "invalid":
            numeric = next(name for name, spec in FEATURE_SCHEMA.items() if spec["type"] == "number")
            features[numeric] = "invalid synthetic value"
        cases.append({
            "pilot_case_id": f"synthetic-case-{uuid.uuid4().hex[:10]}{suffix}",
            "pilot_run_id": run_id,
            "schema_version": SCHEMA_VERSION,
            "data_source": "synthetic",
            "county_fips": "01001",
            "features": features,
        })
    return cases


def _safe_run_id() -> str:
    return f"synthetic-run-{uuid.uuid4().hex[:16]}"


def _set_stop(message: str) -> None:
    st.session_state[STOP_KEY] = True
    st.session_state["s54_stop_message"] = message
    st.session_state.pop("s54_display_output", None)


def _metric_text(metric: dict[str, Any]) -> str:
    value = metric.get("value")
    if value is None:
        return "N/A — not measured"
    unit = metric.get("unit")
    return f"{value} {unit}" if unit else str(value)


def main() -> None:
    st.set_page_config(page_title="Controlled Replay Review", layout="wide")
    if STOP_KEY not in st.session_state:
        st.session_state[STOP_KEY] = False
    if FINALIZED_KEY not in st.session_state:
        st.session_state[FINALIZED_KEY] = False

    st.title("Flood Insurance — Controlled Offline Replay Review")
    st.warning("Research support only — Not an insurance decision.")
    st.info("Synthetic developer preview only · Owner/QA approval pending · Inference disabled · PreviewOnly adapter")

    stopped = st.session_state[STOP_KEY] is True
    finalized = st.session_state[FINALIZED_KEY] is True
    if stopped:
        st.error("Replay stopped for safety. Do not retry; inspect the run audit files before continuing.")
        st.caption(st.session_state.get("s54_stop_message", "A safe audit or correlation check failed."))
    if finalized:
        st.info("This run is finalized in this session. No further review events can be written.")

    run_state = st.session_state.get(RUN_KEY)
    if run_state is None:
        st.caption("Built-in complete, incomplete, and invalid synthetic fixtures are used. No upload or dataset path is accepted.")
        if st.button("Start synthetic replay", disabled=stopped or finalized, key="s54_start_replay"):
            run_id = _safe_run_id()
            cases = build_synthetic_cases(run_id)
            try:
                result = OfflineReplayRunner().run(cases)
                run_dir_value = result.get("run_dir")
                if result.get("run_status") != "completed" or not isinstance(run_dir_value, str):
                    raise RuntimeError("replay_not_completed")
                run_dir = Path(run_dir_value)
                events = ReviewerActionEventLogger(
                    JsonlEventLog(run_dir / "events.jsonl", trusted_root=run_dir)
                )._read_events()
                by_case = {event.get("pilot_case_id"): event for event in events if event.get("event_type") == "case_processed"}
                if len(events) != len(cases) or len(by_case) != len(cases) or any(case["pilot_case_id"] not in by_case for case in cases):
                    raise RuntimeError("case_event_correlation_failed")
                if len({event.get("event_id") for event in events}) != len(events):
                    raise RuntimeError("duplicate_event_id")
                if any(
                    event.get("pilot_run_id") != run_id
                    or not _is_uuid(event.get("event_id"))
                    or not _valid_utc(event.get("event_time_utc"))
                    or event.get("schema_version") != SCHEMA_VERSION
                    or event.get("model_version") != FROZEN_MODEL_VERSION
                    or event.get("model_version_used") is not None
                    or event.get("config_version") != FROZEN_CONFIG_VERSION
                    or event.get("artifact_verified") is not False
                    or event.get("inference_called") is not False
                    or event.get("verified_artifact_hashes") != {}
                    or event.get("research_output") is not None
                    or not isinstance(event.get("error_codes"), list)
                    or any(not isinstance(code, str) or code not in KNOWN_ERROR_CODES for code in event.get("error_codes", []))
                    for event in by_case.values()
                ):
                    raise RuntimeError("run_event_correlation_failed")
                for case in cases:
                    event = by_case[case["pilot_case_id"]]
                    valid = validate_case(case).valid
                    expected_status = "research_output_unavailable" if valid else "invalid_input"
                    if event.get("validation_status") != ("valid" if valid else "invalid") or event.get("output_status") != expected_status:
                        raise RuntimeError("case_status_mismatch")
                st.session_state[RUN_KEY] = result
                st.session_state[CASES_KEY] = cases
                st.session_state[EVENTS_KEY] = by_case
                st.session_state[RECORDER_KEY] = ReplayObservationRecorder(run_dir)
                st.session_state[OPERATOR_RECORDER_KEY] = OperatorObservationRecorder(run_dir)
                st.rerun()
            except Exception:
                _set_stop("Replay creation or audit verification failed.")
                st.rerun()
        return

    run_dir = Path(run_state["run_dir"])
    cases = st.session_state[CASES_KEY]
    events = st.session_state[EVENTS_KEY]
    st.subheader("Run status")
    st.write({
        "run_id": run_state["run_id"],
        "run_mode": "developer_preview",
        "run_status": run_state["run_status"],
        "scheduled": run_state["scheduled_count"],
        "attempted": run_state["attempted_count"],
        "remaining": run_state["remaining_count"],
        "schema_version": run_state["provenance"]["schema_version"],
        "model_version": run_state["provenance"]["model_version"],
        "config_version": run_state["provenance"]["config_version"],
        "inference_called": False,
        "approval": "pending",
    })

    case_ids = [case["pilot_case_id"] for case in cases]
    selected_id = st.selectbox("Synthetic case", case_ids, key="s54_selected_case")
    case = next(item for item in cases if item["pilot_case_id"] == selected_id)
    source = events.get(selected_id)
    if not isinstance(source, dict):
        _set_stop("Case event is missing or ambiguous.")
        st.error("Case event correlation failed; stop and inspect the run.")
        return

    status = source.get("output_status")
    validation_status = source.get("validation_status")
    st.subheader("Case inspection")
    st.write({
        "pilot_case_id": selected_id,
        "validation_status": validation_status,
        "output_status": status,
        "error_codes": [code for code in source.get("error_codes", []) if isinstance(code, str) and code in KNOWN_ERROR_CODES],
        "schema_version": source.get("schema_version"),
        "model_version": source.get("model_version"),
        "config_version": source.get("config_version"),
        "artifact_verified": source.get("artifact_verified"),
        "inference_called": source.get("inference_called"),
    })
    if validation_status == "valid":
        st.markdown("**Validated synthetic fields (allowlist)**")
        allowed = {name for name in FEATURE_DISPLAY_ALLOWLIST if name in FEATURE_SCHEMA}
        st.write({name: case["features"][name] for name in FEATURE_DISPLAY_ALLOWLIST if name in allowed and name in case["features"]})
    else:
        st.caption("Input is invalid; feature values are hidden.")
    st.caption("No prediction or research output is produced by this preview.")

    reviewer_id = st.selectbox("Synthetic reviewer ID", REVIEWER_IDS, key=f"reviewer-{selected_id}")
    reviewed = st.session_state.setdefault(REVIEWED_KEY, {})
    timer_handles = st.session_state.setdefault(HANDLES_KEY, {})
    eligible = status == "research_output_unavailable" and validation_status == "valid"
    already_reviewed = source["event_id"] in reviewed
    if status == "invalid_input":
        st.info("Invalid input: correct the synthetic input before review. Reviewer actions are unavailable.")
    elif status == "processing_error":
        st.error("Processing error: reviewer actions are unavailable.")
    elif status == "research_output_unavailable":
        st.info("Research output unavailable; manual review is available. Override is disabled because no suggestion exists.")
    elif status == "accepted_for_review":
        st.info("No accepted research output is enabled in developer preview; actions remain unavailable here.")
        eligible = False
    else:
        _set_stop("Unknown case output status.")
        return

    if eligible and not stopped and not finalized and not already_reviewed:
        timer_key = source["event_id"]
        if timer_key not in timer_handles:
            if st.button("Start review timer", key=f"start-review-{selected_id}"):
                try:
                    timer_handles[timer_key] = st.session_state[RECORDER_KEY].begin_review(
                        pilot_case_id=selected_id,
                        reviewer_id=reviewer_id,
                        source_event_id=source["event_id"],
                    )
                    st.rerun()
                except Exception:
                    _set_stop("Review timer or source correlation validation failed.")
                    st.rerun()
        else:
            st.caption("Review duration measures from Start review timer to reviewer confirmation; it excludes case preview time.")
            reason_options = ["Select reason", *sorted(REASON_CODES)]
            with st.form(f"review-confirm-{selected_id}"):
                action = st.radio("Reviewer action", ["continue_review", "escalate"], key=f"action-{selected_id}")
                reason = st.selectbox("Reason code", reason_options, key=f"reason-{selected_id}")
                note = st.text_input("Optional non-sensitive note (max 240 chars)", max_chars=240, key=f"note-{selected_id}")
                st.caption("Do not enter personal, claim, financial, or other sensitive information. Notes are not written to logs.")
                feedback_prompted_choice = st.selectbox(
                    "Was understandability feedback prompted?", ["Select", "Yes", "No"], key=f"prompted-{selected_id}"
                )
                feedback_received_choice = st.selectbox(
                    "If prompted, was feedback received?", ["Select", "Yes", "No"], key=f"received-{selected_id}"
                )
                feedback_choice = st.selectbox(
                    "Understandability feedback (provisional scale; pending owner/QA approval)",
                    ["Select", *sorted(UNDERSTANDABILITY_VALUES)], key=f"feedback-{selected_id}"
                )
                confirmed = st.form_submit_button("Confirm reviewer action")

            if confirmed:
                reason_value = None if reason == "Select reason" else reason
                draft = validate_review_action(
                    action=action,
                    reason_code=reason_value,
                    note=note,
                    reviewer_id=reviewer_id,
                    pilot_case_id=selected_id,
                    pilot_run_id=run_state["run_id"],
                    source_event_id=source["event_id"],
                    source_event_logged=True,
                    source_event_may_be_partial=False,
                    output_status=status,
                    research_output_available=False,
                    session_stop=st.session_state[STOP_KEY],
                )
                feedback_valid = feedback_prompted_choice in {"Yes", "No"} and (
                    feedback_prompted_choice == "No"
                    or (feedback_received_choice in {"Yes", "No"} and (feedback_received_choice == "No" or feedback_choice in UNDERSTANDABILITY_VALUES))
                )
                if not draft.valid or not feedback_valid:
                    st.error("Review action or feedback observation is incomplete or invalid. Nothing was recorded.")
                else:
                    try:
                        logger = ReviewerActionEventLogger(JsonlEventLog(run_dir / "events.jsonl", trusted_root=run_dir))
                        logged = logger.record(draft, source_output_status=status, source_event_time_utc=source["event_time_utc"])
                        if logged.get("recorded") is not True or logged.get("already_recorded") is not False or not _is_uuid(logged.get("event_id")):
                            raise RuntimeError("review_event_confirmation_invalid")
                        recorder = st.session_state[RECORDER_KEY]
                        observation = recorder.confirm_review(
                            timer_handles[timer_key],
                            reviewer_event_id=logged["event_id"],
                            feedback_prompted=feedback_prompted_choice == "Yes",
                            feedback_received=feedback_prompted_choice == "Yes" and feedback_received_choice == "Yes",
                            understandability_feedback=feedback_choice if feedback_prompted_choice == "Yes" and feedback_received_choice == "Yes" else None,
                            intervention_tracking_status="unavailable",
                            intervention_occurred=None,
                            intervention_reason_code=None,
                        )
                        if observation.get("reviewer_event_id") != logged["event_id"] or observation.get("source_event_id") != source["event_id"]:
                            raise RuntimeError("observation_correlation_invalid")
                        reviewed[source["event_id"]] = logged["event_id"]
                        timer_handles.pop(timer_key, None)
                        st.success(f"Reviewer action recorded. Event ID: {logged['event_id']}")
                        st.rerun()
                    except Exception:
                        _set_stop("Reviewer event or observation logging failed. Do not retry; inspect the run audit files.")
                        st.rerun()
    elif already_reviewed:
        st.success("Reviewer action and observation already recorded for this case in this session.")

    st.subheader("Independent operator intervention tracking")
    st.caption("Track operator interventions for every attempted case, including invalid input. Reason taxonomy is provisional; no free-text is collected.")
    if st.session_state[STOP_KEY]:
        st.info("Operator tracking is disabled because this session is stopped.")
    elif st.session_state[FINALIZED_KEY]:
        st.info("Operator tracking is locked because this run is finalized.")
    else:
        try:
            operator_recorder = st.session_state[OPERATOR_RECORDER_KEY]
            operator_rows = operator_recorder.read_events()
            case_operator_rows = [row for row in operator_rows if row["source_event_id"] == source["event_id"]]
            completed = any(row["event_type"] == "operator_tracking_completed" for row in case_operator_rows)
            intervention_rows = [row for row in case_operator_rows if row["event_type"] == "operator_intervention_recorded"]
            st.write({"tracking_status": "complete" if completed else "not confirmed", "recorded_intervention_events": len(intervention_rows)})
            if completed:
                st.success("Operator intervention tracking is complete for this case.")
            else:
                intervention_reason = st.selectbox(
                    "Operator intervention reason (provisional)",
                    ["Select reason", *sorted(OPERATOR_INTERVENTION_REASONS)],
                    key=f"operator-reason-{selected_id}",
                )
                if st.button(
                    "Record operator intervention",
                    disabled=intervention_reason == "Select reason",
                    key=f"operator-intervention-{selected_id}",
                ):
                    try:
                        row = operator_recorder.record_intervention(
                            pilot_case_id=selected_id,
                            source_event_id=source["event_id"],
                            reason_code=intervention_reason,
                            submission_id=str(uuid.uuid4()),
                        )
                        if row.get("event_type") != "operator_intervention_recorded" or row.get("source_event_id") != source["event_id"]:
                            raise RuntimeError("operator_event_confirmation_invalid")
                        st.rerun()
                    except Exception:
                        _set_stop("Operator intervention logging failed. Do not retry; inspect the run audit files.")
                        st.rerun()
                if st.button("Confirm intervention tracking complete", key=f"operator-complete-{selected_id}"):
                    try:
                        row = operator_recorder.complete_tracking(
                            pilot_case_id=selected_id,
                            source_event_id=source["event_id"],
                            submission_id=str(uuid.uuid4()),
                        )
                        if row.get("event_type") != "operator_tracking_completed" or row.get("source_event_id") != source["event_id"]:
                            raise RuntimeError("operator_tracking_confirmation_invalid")
                        st.rerun()
                    except Exception:
                        _set_stop("Operator tracking confirmation failed. Do not retry; inspect the run audit files.")
                        st.rerun()
        except Exception:
            _set_stop("Operator observation audit validation failed. Stop and inspect the replay files.")
            st.rerun()

    if st.session_state[STOP_KEY]:
        return
    try:
        metrics = aggregate_operational_metrics(run_dir)
    except Exception:
        _set_stop("Metrics audit validation failed. Stop and inspect the replay files.")
        return
    st.subheader("Operational metrics")
    st.caption("Operational observations only; not model performance. Missing values are N/A.")
    availability = metrics["availability"]
    usefulness = metrics["usefulness"]
    st.write({
        "completion_rate": _metric_text(availability["completion_rate"]),
        "processing_latency_p50": _metric_text(availability["latency_p50"]),
        "processing_latency_p95": _metric_text(availability["latency_p95"]),
        "intervention_count": _metric_text(availability["operator_intervention_count"]),
        "intervention_rate": _metric_text(availability["operator_intervention_rate"]),
        "review_duration_p50": _metric_text(usefulness["review_duration_p50"]),
        "review_duration_p95": _metric_text(usefulness["review_duration_p95"]),
        "feedback_response_rate": _metric_text(usefulness["feedback_response_rate"]),
        "escalation_rate": _metric_text(usefulness["escalation_rate"]),
        "override_rate": _metric_text(usefulness["override_rate"]),
    })
    st.subheader("Model performance (separate)")
    st.write("Coverage, calibration, prediction error, and risk-coverage: not measured — inference disabled.")

    if not st.session_state[STOP_KEY] and not st.session_state[FINALIZED_KEY]:
        done = st.checkbox("I have finished review for this replay", key="s54_operator_finished")
        if st.button("Finalize run and generate pending Go/No-Go report", disabled=not done, key="s54_finalize_report"):
            try:
                report = generate_gonogo_report(run_dir)
                if report.get("report_status") != "pending_owner_qa_decision" or report.get("run_id") != run_state["run_id"]:
                    raise RuntimeError("report_confirmation_invalid")
                st.session_state[FINALIZED_KEY] = True
                st.success("Report generated. Decision remains PENDING OWNER/QA DECISION.")
                st.rerun()
            except Exception:
                _set_stop("Report generation or audit verification failed. No retry is permitted.")
                st.rerun()


def _is_uuid(value: Any) -> bool:
    try:
        return isinstance(value, str) and str(uuid.UUID(value)) == value
    except (ValueError, AttributeError):
        return False


def _valid_utc(value: Any) -> bool:
    if not isinstance(value, str) or not value.endswith("Z"):
        return False
    from datetime import datetime

    try:
        datetime.fromisoformat(value[:-1] + "+00:00")
        return True
    except ValueError:
        return False


if __name__ == "__main__":
    main()
