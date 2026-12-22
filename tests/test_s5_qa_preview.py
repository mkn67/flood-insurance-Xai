"""QA tests for built-in preview fixtures, independent of the 20-case replay."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta
from pathlib import Path
from uuid import UUID

import pytest
from streamlit.testing.v1 import AppTest

from app.phase5_pilot_app import (
    BACKEND_KEY,
    RESULT_KEY,
    REVIEW_LOGGER_KEY,
    STOP_KEY,
    PreviewOnlyWrapper,
    create_preview_service,
)
from scripts.phase5_pilot_contract import SCHEMA_VERSION
from scripts.phase5_pilot_review_log import ReviewerActionEventLogger
from scripts.phase5_pilot_service import JsonlEventLog, OfflinePilotService
from scripts.phase5_pilot_wrapper import FROZEN_CONFIG_VERSION, FROZEN_MODEL_VERSION


APP_PATH = Path(__file__).resolve().parents[1] / "app" / "phase5_pilot_app.py"
PROVENANCE_FIELDS = {
    "schema_version", "model_version", "model_version_used", "config_version",
    "artifact_verified", "inference_called", "verified_artifact_hashes",
}
CASE_KEYS = PROVENANCE_FIELDS | {
    "event_id", "pilot_case_id", "pilot_run_id", "event_time_utc", "event_type",
    "validation_status", "output_status", "error_codes", "processing_duration_ms",
}
REVIEW_KEYS = PROVENANCE_FIELDS | {
    "event_id", "source_event_id", "pilot_case_id", "pilot_run_id", "reviewer_id",
    "event_time_utc", "event_type", "validation_status", "output_status",
    "reviewer_action", "reason_code", "note_present",
}


class TemporaryQaLog(JsonlEventLog):
    """Test-only writer for exercising the UI and event schema on Windows."""

    def __init__(self, root: Path) -> None:
        self.trusted_root = root
        self.path = root / "events.jsonl"

    def append(self, event) -> None:
        with self.path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(event, allow_nan=False) + "\n")


def _rows(log) -> list[dict]:
    if not log.path.is_file():
        return []
    return [json.loads(line) for line in log.path.read_text(encoding="utf-8").splitlines()]


def _app(log, backend=None):
    app = AppTest.from_file(str(APP_PATH), default_timeout=30)
    app.session_state[BACKEND_KEY] = backend or create_preview_service(log)
    app.session_state[REVIEW_LOGGER_KEY] = ReviewerActionEventLogger(log)
    app.run()
    assert not app.exception
    return app


def _rendered(app) -> str:
    return "\n".join(
        str(getattr(item, "value", item))
        for group in (app.title, app.subheader, app.markdown, app.caption, app.info,
                      app.warning, app.error, app.metric, app.text, app.success)
        for item in group
    )


def _assert_no_research_values(app) -> None:
    text = _rendered(app)
    assert not app.metric
    assert "Research severity support" not in text
    assert "Conformal interval:" not in text
    assert "Review suggestion:" not in text
    assert app.session_state[RESULT_KEY]["research_output"] is None


def _process(app, label: str):
    app.selectbox[0].select(label).run()
    app.button[0].click().run()
    assert not app.exception
    return app.session_state[RESULT_KEY]


def _assert_provenance(event: dict) -> None:
    assert UUID(event["event_id"])
    assert datetime.fromisoformat(event["event_time_utc"]).utcoffset() == timedelta(0)
    assert re.fullmatch(r"synthetic-case-[0-9A-Fa-f]{1,32}", event["pilot_case_id"])
    assert re.fullmatch(r"synthetic-run-[0-9A-Fa-f]{1,32}", event["pilot_run_id"])
    assert event["schema_version"] == SCHEMA_VERSION
    assert event["model_version"] == FROZEN_MODEL_VERSION
    assert event["config_version"] == FROZEN_CONFIG_VERSION
    assert event["model_version_used"] is None
    assert event["artifact_verified"] is False
    assert event["inference_called"] is False
    assert event["verified_artifact_hashes"] == {}


def test_preview_native_logger_failure_stops_processing(tmp_path, monkeypatch):
    def _fail_permissions(_fd, _path):
        raise OSError("permission_lock_failed")

    monkeypatch.setattr("scripts.phase5_pilot_service.restrict_private_file", _fail_permissions)
    log = JsonlEventLog(tmp_path / "events.jsonl", trusted_root=tmp_path)
    app = _app(log)
    app.button[0].click().run()
    assert not app.exception
    result = app.session_state[RESULT_KEY]
    assert result["output_status"] == "processing_error"
    assert result["event_logged"] is False
    assert result["event_log_may_be_partial"] is True
    assert "event_log_write_failed" in result["error_codes"]
    assert app.session_state[STOP_KEY] is True
    assert app.button[0].disabled
    assert not app.get("form_submit_button")
    _assert_no_research_values(app)
    assert _rows(log) == []
    print("NATIVE_LOG_FAILURE: processing_error; stop=True; complete_events=0")


def test_builtin_preview_cases_and_reviewer_with_temporary_log(tmp_path):
    log = TemporaryQaLog(tmp_path)
    app = _app(log)
    assert "Research support only" in _rendered(app)
    assert _rows(log) == []

    expected = [
        ("Complete synthetic preview", "valid", "research_output_unavailable", "inference_not_approved"),
        ("Incomplete synthetic preview", "valid", "research_output_unavailable", "inference_not_approved"),
        ("Invalid source preview", "invalid", "invalid_input", "unsupported_value"),
    ]
    case_events = []
    for index, (label, validation, status, error_code) in enumerate(expected):
        before = len(_rows(log))
        result = _process(app, label)
        assert result["validation_status"] == validation
        assert result["output_status"] == status
        assert result["error_codes"] == [error_code]
        assert result["event_logged"] is True
        assert status in _rendered(app) and error_code in _rendered(app)
        _assert_no_research_values(app)
        rows = _rows(log)
        assert len(rows) == before + 1
        event = rows[-1]
        assert set(event) == CASE_KEYS
        _assert_provenance(event)
        assert event["event_id"] == result["event_id"]
        assert event["event_time_utc"] == result["event_time_utc"]
        assert event["pilot_case_id"] == result["pilot_case_id"]
        assert event["pilot_run_id"] == result["pilot_run_id"]
        assert event["validation_status"] == validation
        assert event["output_status"] == status
        assert event["error_codes"] == [error_code]
        case_events.append(event)

        if validation == "valid":
            assert list(app.radio[0].options) == ["continue_review", "escalate"]
        else:
            assert not app.get("form_submit_button")
        if index == 0:
            app.radio[0].set_value("escalate")
            app.selectbox[1].select("model_output_unavailable_or_error")
            app.text_area[0].set_value("QA_REVIEW_NOTE_SENTINEL")
            app.get("form_submit_button")[0].click().run()
            assert not app.exception
            assert "Reviewer action recorded." in _rendered(app)
            rows = _rows(log)
            assert len(rows) == 2
            reviewer = rows[1]
            assert set(reviewer) == REVIEW_KEYS
            _assert_provenance(reviewer)
            assert re.fullmatch(r"synthetic-reviewer-[0-9a-f]{12}", reviewer["reviewer_id"])
            assert reviewer["source_event_id"] == event["event_id"]
            for field in PROVENANCE_FIELDS | {"pilot_case_id", "pilot_run_id"}:
                assert reviewer[field] == event[field]
            assert reviewer["reviewer_action"] == "escalate"
            assert reviewer["reason_code"] == "model_output_unavailable_or_error"
            assert reviewer["note_present"] is True
            assert "QA_REVIEW_NOTE_SENTINEL" not in log.path.read_text(encoding="utf-8")
            app.run()
            assert len(_rows(log)) == 2

    rows = _rows(log)
    assert len(rows) == 4
    assert len({event["event_id"] for event in rows}) == 4
    assert len({event["pilot_case_id"] for event in case_events}) == 3
    assert len({event["pilot_run_id"] for event in case_events}) == 1
    assert all(event["event_type"] == "case_processed" for event in case_events)
    print("TEMP_PREVIEW: 3/3 case statuses; 4/4 event schemas/provenance; 1 reviewer event; 0/1 invalid outputs displayed as research")


def test_invalid_ui_does_not_echo_untrusted_backend_fields(tmp_path):
    log = TemporaryQaLog(tmp_path)

    class UntrustedResponseService(OfflinePilotService):
        def process_case(self, payload):
            result = super().process_case(payload)
            result["raw_payload"] = {"email": "qa-ui@example.invalid", "waterDepth": "QA_DEPTH_SENTINEL"}
            return result

    backend = UntrustedResponseService(wrapper=PreviewOnlyWrapper(), event_log=log)
    app = _app(log, backend)
    result = _process(app, "Invalid source preview")
    assert result["output_status"] == "invalid_input"
    _assert_no_research_values(app)
    text = _rendered(app)
    assert "unsupported_value" in text
    assert "qa-ui@example.invalid" not in text
    assert "QA_DEPTH_SENTINEL" not in text
    assert "raw_payload" not in text
    print("INJECTED_RESPONSE: 2/2 synthetic sentinel values hidden by UI")
