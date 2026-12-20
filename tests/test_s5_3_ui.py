"""Streamlit UI checks with synthetic records and injected temporary audit logs."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app.phase5_pilot_app import RESULT_KEY, REVIEW_DRAFT_KEY, STOP_KEY
from scripts.phase5_pilot_contract import SCHEMA_VERSION
from scripts.phase5_pilot_review_log import ReviewerActionEventLogger
from scripts.phase5_pilot_service import JsonlEventLog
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
    def __init__(self, result, event_log):
        self.result, self.event_log, self.calls, self.payloads = result, event_log, 0, []

    def process_case(self, payload):
        self.calls += 1
        self.payloads.append(payload)
        self.event_log.append({
            "event_id": self.result["event_id"], "event_type": "case_processed",
            "pilot_case_id": payload["pilot_case_id"], "pilot_run_id": payload["pilot_run_id"],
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


def app_with(tmp_path, result=None, review_logger=None):
    log = JsonlEventLog(tmp_path / "events.jsonl", trusted_root=tmp_path)
    backend = MockBackend(result or response(), log)
    app = AppTest.from_file(str(APP_PATH), default_timeout=10)
    app.session_state["_phase5_backend"] = backend
    app.session_state["_phase5_review_logger"] = review_logger or ReviewerActionEventLogger(log)
    return app.run(), backend, log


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
