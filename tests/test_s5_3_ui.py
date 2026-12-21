"""Streamlit UI checks with synthetic records and injected temporary audit logs."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import uuid
from datetime import datetime, timezone

import pytest
from streamlit.testing.v1 import AppTest

from app.phase5_pilot_app import (
    BACKEND_KEY, EXECUTION_MODE_KEY, PREVIEW_ONLY_MODE, RESULT_KEY, REVIEW_DRAFT_KEY, STOP_KEY,
    SESSION_LOG_ID_KEY, PreviewOnlyWrapper, _ensure_session_log_id, _session_event_log,
    create_preview_service, synthetic_preview_cases,
)
from scripts.phase5_pilot_contract import SCHEMA_VERSION
from scripts.phase5_pilot_review import validate_review_action
from scripts.phase5_pilot_review_log import ReviewerActionEventLogger
from scripts.phase5_pilot_service import (
    SAFE_SYNTHETIC_CASE_ID,
    SAFE_SYNTHETIC_RUN_ID,
    JsonlEventLog,
    OfflinePilotService,
)
from scripts.phase5_pilot_wrapper import FROZEN_CONFIG_VERSION, FROZEN_EXPECTED_HASHES, FROZEN_MODEL_VERSION

APP_PATH = Path(__file__).resolve().parents[1] / "app" / "phase5_pilot_app.py"
EVENT_ID = "00000000-0000-4000-8000-000000000001"
EVENT_TIME = "2026-12-20T12:00:00Z"


def provenance(accepted):
    return {
        "schema_version": SCHEMA_VERSION, "configured_model_version": FROZEN_MODEL_VERSION,
        "model_version_used": FROZEN_MODEL_VERSION if accepted else None,
        "config_version": FROZEN_CONFIG_VERSION, "artifact_verified": accepted,
        "expected_artifact_hashes": dict(FROZEN_EXPECTED_HASHES),
        "verified_artifact_hashes": dict(FROZEN_EXPECTED_HASHES) if accepted else {},
        "inference_called": accepted,
    }


def research_output():
    return {
        "severity_usd_2020": 1234.5, "conformal_interval_usd_2020": {"lower": 100.0, "upper": 3000.0},
        "uncapped_width_usd_2020": 2900.0, "county_tier": "Sparse", "county_tier_fallback": False,
        "pooled_quantile_fallback": False, "review_suggestion": "review normally", "shap_weight": 0.0,
        "rq2_positive": False,
    }


def response(status="accepted_for_review", accepted=True, validation="valid"):
    return {
        "output_status": status, "validation_status": validation, "provenance": provenance(accepted),
        "research_output": research_output() if accepted else None, "errors": [], "event_id": EVENT_ID,
        "event_time_utc": EVENT_TIME, "event_logged": True, "event_log_may_be_partial": False,
    }


class MockBackend:
    def __init__(self, result, event_log, payload_mutator=None, *, preview_only=False):
        self.result, self.event_log, self.calls, self.payloads = result, event_log, 0, []
        self.payload_mutator = payload_mutator
        self.service = (
            OfflinePilotService(wrapper=PreviewOnlyWrapper(), event_log=event_log)
            if preview_only else None
        )

    def process_case(self, payload):
        self.calls += 1
        if self.payload_mutator is not None:
            self.payload_mutator(payload)
        self.payloads.append(payload)
        case_id = payload.get("pilot_case_id")
        run_id = payload.get("pilot_run_id")
        self.event_log.append({
            "event_id": self.result["event_id"], "event_type": "case_processed",
            "pilot_case_id": case_id if isinstance(case_id, str) and SAFE_SYNTHETIC_CASE_ID.fullmatch(case_id) else None,
            "pilot_run_id": run_id if isinstance(run_id, str) and SAFE_SYNTHETIC_RUN_ID.fullmatch(run_id) else None,
            "event_time_utc": self.result["event_time_utc"], "validation_status": self.result["validation_status"],
            "output_status": self.result["output_status"], "schema_version": SCHEMA_VERSION,
            "model_version": FROZEN_MODEL_VERSION,
            "model_version_used": FROZEN_MODEL_VERSION if self.result["provenance"]["artifact_verified"] else None,
            "config_version": FROZEN_CONFIG_VERSION,
            "artifact_verified": self.result["provenance"]["artifact_verified"],
            "inference_called": self.result["provenance"]["inference_called"],
            "verified_artifact_hashes": self.result["provenance"]["verified_artifact_hashes"],
            "error_codes": [], "processing_duration_ms": 1.0,
        })
        return self.result


def rendered(app):
    parts = []
    for group in (app.title, app.subheader, app.markdown, app.caption, app.info, app.warning, app.error, app.metric, app.text, app.success):
        for item in group:
            parts.extend([str(getattr(item, "label", "")), str(getattr(item, "value", item))])
    return "\n".join(parts)


def app_with(tmp_path, result=None, review_logger=None, payload_mutator=None, *, preview_only=False):
    log = JsonlEventLog(tmp_path / "events.jsonl", trusted_root=tmp_path)
    backend = MockBackend(result or response(), log, payload_mutator=payload_mutator, preview_only=preview_only)
    app = AppTest.from_file(str(APP_PATH), default_timeout=10)
    app.session_state["_phase5_backend"] = backend
    app.session_state["_phase5_review_logger"] = review_logger or ReviewerActionEventLogger(log)
    if preview_only:
        app.session_state[EXECUTION_MODE_KEY] = PREVIEW_ONLY_MODE
    return app.run(), backend, log


def app_with_real_preview_service(tmp_path, payload_mutator=None):
    log = JsonlEventLog(tmp_path / "events.jsonl", trusted_root=tmp_path)
    service = OfflinePilotService(wrapper=PreviewOnlyWrapper(), event_log=log)

    class PayloadFixtureAdapter:
        def __init__(self):
            self.service = service

        def process_case(self, payload):
            if payload_mutator is not None:
                payload_mutator(payload)
            return service.process_case(payload)

    app = AppTest.from_file(str(APP_PATH), default_timeout=10)
    app.session_state[BACKEND_KEY] = PayloadFixtureAdapter()
    app.session_state["_phase5_review_logger"] = ReviewerActionEventLogger(log)
    return app.run(), log


def process(app):
    app.button[0].click().run()
    return app


def submit(app, action="continue_review", reason="", note=""):
    app.radio[0].set_value(action)
    app.selectbox[1].select(reason)
    app.text_area[0].set_value(note)
    app.get("form_submit_button")[0].click().run()
    return app


def test_banner_pending_disabled_and_no_upload(tmp_path):
    app, _, _ = app_with(tmp_path)
    text = rendered(app)
    assert "Research support only — Not an insurance decision" in text
    assert "Synthetic-only developer preview" in text and "Owner approval pending" in text
    assert "Inference disabled" in text and len(app.file_uploader) == 0


def test_backend_only_runs_after_explicit_process_action(tmp_path):
    app, backend, _ = app_with(tmp_path)
    app.run()
    assert backend.calls == 0
    process(app)
    assert backend.calls == 1


@pytest.mark.parametrize("entrypoint", [
    Path(__file__).resolve().parents[1] / "app" / "phase5_pilot_app.py",
    Path(__file__).resolve().parents[1] / "app" / "phase5_replay_review_app.py",
])
def test_streamlit_entrypoint_bootstraps_repository_imports_without_pythonpath(tmp_path, entrypoint):
    probe = (
        "import runpy, sys; from pathlib import Path; "
        "app = Path(sys.argv[1]).resolve(); root = app.parents[1]; "
        "runpy.run_path(str(app), run_name='_isolated_import_probe_'); "
        "assert 'scripts.phase5_pilot_contract' in sys.modules; "
        "assert sum(Path(item or '.').resolve() == root for item in sys.path) == 1"
    )
    isolated_env = dict(os.environ)
    isolated_env.pop("PYTHONPATH", None)
    completed = subprocess.run(
        [sys.executable, "-c", probe, str(entrypoint)],
        cwd=tmp_path,
        env=isolated_env,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 0, completed.stderr[-2000:]


def test_default_session_logs_are_isolated_and_case_reviewer_events_share_one_log(tmp_path, monkeypatch):
    import app.phase5_pilot_app as pilot_ui

    monkeypatch.setattr(pilot_ui, "PROJECT_ROOT", tmp_path)
    first_state, second_state = {}, {}
    first_id = _ensure_session_log_id(first_state)
    second_id = _ensure_session_log_id(second_state)
    assert first_id == _ensure_session_log_id(first_state)
    assert first_id != second_id
    first_state[SESSION_LOG_ID_KEY] = "../caller-controlled"
    replacement_id = _ensure_session_log_id(first_state)
    assert replacement_id != "../caller-controlled"

    logs = [_session_event_log(session_id) for session_id in (replacement_id, second_id)]
    assert logs[0].path != logs[1].path
    assert all(log.path.is_relative_to(tmp_path) for log in logs)
    for index, log in enumerate(logs):
        run_id = f"synthetic-run-{index + 1:012x}"
        case = synthetic_preview_cases(run_id, f"{index + 1:012x}")["Complete synthetic preview"]
        result = create_preview_service(log).process_case(case)
        draft = validate_review_action(
            action="continue_review", reason_code=None, note="",
            reviewer_id=f"synthetic-reviewer-{index + 1:012x}",
            pilot_case_id=case["pilot_case_id"], pilot_run_id=run_id,
            source_event_id=result["event_id"], source_event_logged=result["event_logged"],
            output_status=result["output_status"], research_output_available=False,
        )
        assert draft.valid
        reviewer = ReviewerActionEventLogger(log).record(
            draft, source_output_status=result["output_status"],
            source_event_time_utc=result["event_time_utc"],
        )
        rows = [json.loads(line) for line in log.path.read_text(encoding="utf-8").splitlines()]
        assert [row["event_type"] for row in rows] == ["case_processed", "reviewer_action_recorded"]
        assert rows[1]["source_event_id"] == rows[0]["event_id"]
        assert reviewer["event_id"] == rows[1]["event_id"]

    first_rows = [json.loads(line) for line in logs[0].path.read_text(encoding="utf-8").splitlines()]
    second_rows = [json.loads(line) for line in logs[1].path.read_text(encoding="utf-8").splitlines()]
    assert first_rows[0]["pilot_run_id"] != second_rows[0]["pilot_run_id"]
    assert not ({row["event_id"] for row in first_rows} & {row["event_id"] for row in second_rows})
    assert all(log.path.stat().st_mode & 0o777 == 0o600 for log in logs)


def test_valid_accepted_output_is_rendered_and_source_event_logged(tmp_path):
    app, _, log = app_with(tmp_path)
    process(app)
    text = rendered(app)
    assert "Research severity support" in text and "$1,234.50" in text
    assert app.session_state[RESULT_KEY]["event_logged"] is True
    assert json.loads(log.path.read_text().splitlines()[0])["event_type"] == "case_processed"


@pytest.mark.parametrize("status,validation", [("invalid_input", "invalid"), ("research_output_unavailable", "valid"), ("processing_error", "valid")])
def test_nonaccepted_status_never_renders_prediction(tmp_path, status, validation):
    app, _, _ = app_with(tmp_path, response(status, False, validation))
    process(app)
    text = rendered(app)
    assert "$1,234.50" not in text and "Research severity support" not in text


def test_invalid_payload_and_pii_are_not_rendered(tmp_path):
    result = response("invalid_input", False, "invalid")
    result["errors"] = [{"error_code": "forbidden_split_field", "field_path": "<forbidden_field>"}]
    result["raw_payload"] = {"email": "private@example.test", "waterDepth": 999}
    app, _, _ = app_with(tmp_path, result)
    app.selectbox[0].select("Invalid source preview").run()
    process(app)
    text = rendered(app)
    assert "forbidden_split_field" in text
    assert "private@example.test" not in text and "waterDepth" not in text


@pytest.mark.parametrize("mutator,stop", [
    (lambda r: r.update(event_logged=False), True),
    (lambda r: r.update(event_id="not-an-event"), True),
    (lambda r: r.update(event_time_utc="not-a-utc-timestamp"), True),
    (lambda r: r.update(event_log_may_be_partial=True), True),
    (lambda r: r.update(validation_status="invalid"), False),
])
def test_invalid_correlation_or_validation_hides_output_and_stops(tmp_path, mutator, stop):
    result = response()
    mutator(result)
    app, _, _ = app_with(tmp_path, result)
    process(app)
    assert "Research severity support" not in rendered(app)
    assert app.session_state[STOP_KEY] is stop


@pytest.mark.parametrize("action,reason", [
    ("continue_review", ""), ("escalate", "interval_or_signal_needs_review"),
    ("override_ignore_suggestion", "reviewer_disagrees_with_suggestion"),
])
def test_explicit_action_submission_writes_one_correlated_event(tmp_path, action, reason):
    app, backend, log = app_with(tmp_path)
    process(app)
    submit(app, action, reason)
    rows = [json.loads(line) for line in log.path.read_text().splitlines()]
    assert len(rows) == 2
    reviewer = rows[1]
    assert reviewer["event_type"] == "reviewer_action_recorded"
    assert reviewer["source_event_id"] == EVENT_ID
    assert reviewer["pilot_case_id"] == backend.payloads[0]["pilot_case_id"]
    assert reviewer["reviewer_action"] == action
    assert "Reviewer action recorded." in rendered(app)
    assert reviewer["event_id"] in rendered(app)


def test_streamlit_rerun_does_not_duplicate_reviewer_event(tmp_path):
    app, _, log = app_with(tmp_path)
    process(app)
    submit(app)
    before = len(log.path.read_text().splitlines())
    app.run()
    assert before == len(log.path.read_text().splitlines()) == 2


def test_log_failure_sets_persistent_stop_and_no_success(tmp_path):
    app, _, log = app_with(tmp_path)
    process(app)
    log.path.unlink()
    log.path.parent.rmdir()
    log.path.parent.mkdir()
    log.path.symlink_to(tmp_path / "outside.jsonl")
    submit(app)
    assert app.session_state[STOP_KEY] is True
    assert "Reviewer action recorded." not in rendered(app)
    assert RESULT_KEY not in app.session_state
    assert not app.get("form_submit_button")
    assert app.button[0].disabled is True
    app.selectbox[0].select("Incomplete synthetic preview").run()
    assert app.session_state[STOP_KEY] is True


def test_case_change_clears_action_state_and_rerun_does_not_process(tmp_path):
    app, backend, log = app_with(tmp_path)
    process(app)
    submit(app)
    assert app.session_state[REVIEW_DRAFT_KEY]["recorded"] is True
    calls = backend.calls
    app.selectbox[0].select("Incomplete synthetic preview").run()
    assert REVIEW_DRAFT_KEY not in app.session_state
    assert backend.calls == calls
    assert len(log.path.read_text().splitlines()) == 2


def test_invalid_action_is_not_logged_and_notes_are_not_saved(tmp_path):
    app, _, log = app_with(tmp_path)
    process(app)
    submit(app, "escalate")
    assert app.session_state[REVIEW_DRAFT_KEY]["valid"] is False
    assert len(log.path.read_text().splitlines()) == 1

    app, _, log = app_with(tmp_path / "second")
    process(app)
    note = "contact private@example.test"
    submit(app, "continue_review", "other_non_sensitive", note)
    draft = app.session_state[REVIEW_DRAFT_KEY]
    assert draft["note_present"] is True and "note" not in draft and note not in repr(draft)
    assert note not in log.path.read_text()


def test_unavailable_disables_override_and_allows_manual_review(tmp_path):
    app, _, _ = app_with(tmp_path, response("research_output_unavailable", False))
    process(app)
    assert list(app.radio[0].options) == ["continue_review", "escalate"]


@pytest.mark.parametrize("reply", [
    {"recorded": False, "already_recorded": False, "event_id": EVENT_ID},
    {"recorded": True, "already_recorded": False, "event_id": "not-an-event"},
    {"recorded": True, "already_recorded": False, "event_id": EVENT_ID, "untrusted": "PII"},
])
def test_invalid_logger_confirmation_stops_clears_output_and_reruns(tmp_path, reply):
    class BadReplyLogger:
        def record(self, draft, *, source_output_status, source_event_time_utc):
            return reply

    app, _, _ = app_with(tmp_path, review_logger=BadReplyLogger())
    process(app)
    assert "Research severity support" in rendered(app)
    submit(app)
    assert app.session_state[STOP_KEY] is True
    assert RESULT_KEY not in app.session_state
    text = rendered(app)
    assert "Research severity support" not in text
    assert "Operator stop is active" in text or "audit" in text.lower()
    assert app.button[0].disabled is True
    assert not app.get("form_submit_button")


@pytest.mark.parametrize(
    "qa_case_id,payload_mutator,error_code,redacted_field,unsafe_marker",
    [
        (
            "QA-04",
            lambda payload: payload.pop("pilot_run_id"),
            "missing_required_field",
            "pilot_run_id",
            "QA04_RUN_ID_MUST_NOT_APPEAR",
        ),
        (
            "QA-20",
            lambda payload: payload.__setitem__("pilot_case_id", "!QA20_SENSITIVE_CASE_ID_SENTINEL"),
            "invalid_format",
            "pilot_case_id",
            "!QA20_SENSITIVE_CASE_ID_SENTINEL",
        ),
    ],
)
def test_qa04_qa20_real_service_invalid_ids_remain_invalid_input(
    tmp_path, qa_case_id, payload_mutator, error_code, redacted_field, unsafe_marker,
):
    app, log = app_with_real_preview_service(tmp_path, payload_mutator=payload_mutator)
    process(app)

    result = app.session_state[RESULT_KEY]
    rows = [json.loads(line) for line in log.path.read_text().splitlines()]
    assert len(rows) == 1
    event = rows[0]
    assert event["event_type"] == "case_processed"
    assert event["validation_status"] == "invalid"
    assert event["output_status"] == "invalid_input"
    assert event["error_codes"] == [error_code]
    assert result["validation_status"] == "invalid"
    assert result["error_codes"] == [error_code]
    assert result["event_logged"] is True
    assert str(uuid.UUID(result["event_id"])) == result["event_id"] == event["event_id"]
    parsed_time = datetime.fromisoformat(result["event_time_utc"].replace("Z", "+00:00"))
    assert parsed_time.tzinfo == timezone.utc
    assert result["event_time_utc"] == event["event_time_utc"]
    assert result["pilot_case_id"] != unsafe_marker
    assert event[redacted_field] is None
    if redacted_field == "pilot_run_id":
        assert event["pilot_case_id"] is not None and result["pilot_run_id"] is None
    else:
        assert event["pilot_run_id"] is not None and result["pilot_run_id"] is None
    assert result["research_output"] is None
    text = rendered(app)
    assert unsafe_marker not in text
    assert "Research severity support" not in text and "Conformal interval:" not in text
    assert not app.get("form_submit_button")
    assert not any(row["event_type"] == "reviewer_action_recorded" for row in rows)
    # Keep this desired-behavior assertion last so preceding checks also expose
    # the safe event/error behavior while the original identifiers_ok bug exists.
    assert result["output_status"] == "invalid_input", f"{qa_case_id} normalized to {result['output_status']}"


def test_qa11_invalid_source_is_control_and_stays_invalid_input(tmp_path):
    app, log = app_with_real_preview_service(tmp_path)
    app.selectbox[0].select("Invalid source preview").run()
    process(app)

    result = app.session_state[RESULT_KEY]
    event = json.loads(log.path.read_text().splitlines()[0])
    assert result["validation_status"] == "invalid"
    assert result["output_status"] == "invalid_input"
    assert result["error_codes"] == ["unsupported_value"]
    assert event["pilot_case_id"] is not None and event["pilot_run_id"] is not None
    assert event["output_status"] == "invalid_input"
    assert result["research_output"] is None
    assert not app.get("form_submit_button")


@pytest.mark.parametrize("payload_mutator", [
    lambda payload: payload.pop("pilot_run_id"),
    lambda payload: payload.__setitem__("pilot_case_id", "UNSAFE_CASE_ID_SENTINEL"),
])
def test_valid_unavailable_reply_with_missing_or_unsafe_id_fails_closed(tmp_path, payload_mutator):
    app, _, _ = app_with(
        tmp_path,
        response("research_output_unavailable", False, "valid"),
        payload_mutator=payload_mutator,
    )
    process(app)
    result = app.session_state[RESULT_KEY]
    assert result["output_status"] == "processing_error"
    assert result["research_output"] is None
    assert "UNSAFE_CASE_ID_SENTINEL" not in rendered(app)
    assert not app.get("form_submit_button")


def test_response_identifier_mismatch_fails_closed(tmp_path):
    mismatched = response("research_output_unavailable", False, "valid")
    mismatched["pilot_case_id"] = "synthetic-case-deadbeef"
    mismatched["pilot_run_id"] = "synthetic-run-deadbeef"
    app, _, _ = app_with(tmp_path, mismatched)
    process(app)

    result = app.session_state[RESULT_KEY]
    assert result["output_status"] == "processing_error"
    assert result["research_output"] is None
    assert not app.get("form_submit_button")


@pytest.mark.parametrize("provenance_mutator", [
    lambda value: value.__setitem__("inference_called", True),
    lambda value: value.__setitem__("artifact_verified", True),
    lambda value: value.__setitem__("model_version_used", "unexpected-model-version"),
    lambda value: value.__setitem__("verified_artifact_hashes", dict(FROZEN_EXPECTED_HASHES)),
    lambda value: value.update({
        "inference_called": True,
        "artifact_verified": True,
        "model_version_used": FROZEN_MODEL_VERSION,
        "verified_artifact_hashes": dict(FROZEN_EXPECTED_HASHES),
    }),
])
def test_unavailable_response_rejects_non_preview_provenance(tmp_path, provenance_mutator):
    unavailable = response("research_output_unavailable", accepted=False, validation="valid")
    provenance_mutator(unavailable["provenance"])
    app, _, log = app_with(tmp_path, unavailable, preview_only=True)
    process(app)

    result = app.session_state[RESULT_KEY]
    event = json.loads(log.path.read_text().splitlines()[0])
    assert event["event_id"] == result["event_id"]
    assert event["output_status"] == "research_output_unavailable"
    assert event["model_version"] == FROZEN_MODEL_VERSION
    assert event["config_version"] == FROZEN_CONFIG_VERSION
    assert result["research_output"] is None
    assert result["output_status"] == "processing_error"
    assert result["stop_required"] is True
    assert not app.get("form_submit_button")
    assert "Conformal interval:" not in rendered(app)


def test_unavailable_preview_provenance_remains_reviewable(tmp_path):
    unavailable = response("research_output_unavailable", accepted=False, validation="valid")
    app, _, _ = app_with(tmp_path, unavailable, preview_only=True)
    process(app)

    result = app.session_state[RESULT_KEY]
    assert result["output_status"] == "research_output_unavailable"
    assert result["provenance"]["model_version_used"] is None
    assert result["provenance"]["artifact_verified"] is False
    assert result["provenance"]["inference_called"] is False
    assert result["research_output"] is None
    assert not result["stop_required"]


@pytest.mark.parametrize("status", ["invalid_input", "processing_error"])
def test_nonpreview_provenance_fails_closed_for_other_statuses(tmp_path, status):
    result = response(status, accepted=False, validation="invalid" if status == "invalid_input" else "valid")
    result["provenance"]["model_version_used"] = FROZEN_MODEL_VERSION
    result["provenance"]["artifact_verified"] = True
    result["provenance"]["inference_called"] = True
    result["provenance"]["verified_artifact_hashes"] = dict(FROZEN_EXPECTED_HASHES)
    if status == "invalid_input":
        app, _, _ = app_with(
            tmp_path, result,
            payload_mutator=lambda payload: payload.__setitem__("data_source", "not-synthetic"),
            preview_only=True,
        )
    else:
        app, _, _ = app_with(tmp_path, result)
    process(app)

    normalized = app.session_state[RESULT_KEY]
    assert normalized["output_status"] == "processing_error"
    assert normalized["research_output"] is None
    assert normalized["stop_required"] is True
    assert not app.get("form_submit_button")
