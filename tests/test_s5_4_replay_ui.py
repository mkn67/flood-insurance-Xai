"""Synthetic Streamlit and integration tests for the standalone S5.4 UI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import app.phase5_replay_review_app as ui
import scripts.phase5_gonogo_report as report_module
import scripts.phase5_operational_metrics as metrics_module
import scripts.phase5_pilot_replay as replay_module
import scripts.phase5_pilot_review_log as review_log_module
import scripts.phase5_replay_observations as observation_module

APP_PATH = Path(__file__).resolve().parents[1] / "app" / "phase5_replay_review_app.py"


@pytest.fixture
def isolated_ui(tmp_path, monkeypatch):
    root = tmp_path / "output" / "phase5_replay"
    monkeypatch.setattr(replay_module, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(replay_module, "REPLAY_ROOT", root)
    monkeypatch.setattr(observation_module, "REPLAY_ROOT", root)
    monkeypatch.setattr(metrics_module, "REPLAY_ROOT", root)
    monkeypatch.setattr(report_module, "aggregate_operational_metrics", metrics_module.aggregate_operational_metrics)

    recorder_type = observation_module.ReplayObservationRecorder

    class MockClockRecorder(recorder_type):
        def __init__(self, run_dir, **kwargs):
            self._ticks = iter((5_000_000, 7_000_000, 9_000_000, 11_000_000))
            super().__init__(run_dir, clock_ns=lambda: next(self._ticks), **kwargs)

    monkeypatch.setattr(observation_module, "ReplayObservationRecorder", MockClockRecorder)
    return root


def _app():
    return AppTest.from_file(str(APP_PATH), default_timeout=15).run()


def _text(app, *collections):
    return " ".join(str(item.value) for name in collections for item in getattr(app, name))


def _click(app, key):
    matches = [item for item in app.button if item.key == key]
    assert len(matches) == 1, f"button {key} missing; keys={[item.key for item in app.button]}"
    matches[0].click().run()
    return app


def _start(app):
    return _click(app, "s54_start_replay")


def _event_records(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_advisory_synthetic_pending_and_disabled_without_automatic_replay(isolated_ui):
    app = _app()
    rendered = _text(app, "warning", "info", "markdown", "caption")
    assert "Research support only — Not an insurance decision." in rendered
    assert "Synthetic developer preview only" in rendered
    assert "Owner/QA approval pending" in rendered
    assert "Inference disabled" in rendered
    assert len(app.file_uploader) == 0
    assert app.session_state.get(ui.RUN_KEY) is None
    assert list(isolated_ui.glob("**/*")) == []


def test_explicit_start_creates_isolated_three_status_preview_and_no_prediction(isolated_ui):
    app = _start(_app())
    run = app.session_state[ui.RUN_KEY]
    assert run["run_status"] == "completed"
    assert run["scheduled_count"] == 3
    assert run["provenance"]["inference_called"] is False
    assert run["provenance"]["model_version_used"] is None
    run_dir = Path(run["run_dir"])
    assert run_dir.parent == isolated_ui
    records = _event_records(run_dir / "events.jsonl")
    assert [row["output_status"] for row in records] == [
        "research_output_unavailable", "research_output_unavailable", "invalid_input"
    ]
    rendered = _text(app, "json", "markdown", "caption", "info")
    assert "prediction" in rendered.lower()
    assert "severity_usd_2020" not in rendered
    assert "waterDepth" not in rendered


def test_independent_ui_sessions_get_distinct_run_directories_and_audit_logs(isolated_ui):
    first_app = _start(_app())
    second_app = _start(_app())
    first_run = first_app.session_state[ui.RUN_KEY]
    second_run = second_app.session_state[ui.RUN_KEY]
    first_dir = Path(first_run["run_dir"])
    second_dir = Path(second_run["run_dir"])
    assert first_run["run_id"] != second_run["run_id"]
    assert first_dir != second_dir
    assert first_dir.parent == second_dir.parent == isolated_ui
    first_events = _event_records(first_dir / "events.jsonl")
    second_events = _event_records(second_dir / "events.jsonl")
    first_ids = {event["event_id"] for event in first_events}
    second_ids = {event["event_id"] for event in second_events}
    assert len(first_events) == len(second_events) == 3
    assert not first_ids & second_ids
    assert {event["pilot_run_id"] for event in first_events} == {first_run["run_id"]}
    assert {event["pilot_run_id"] for event in second_events} == {second_run["run_id"]}
    assert first_dir.exists() and second_dir.exists()  # Session teardown does not delete audit evidence.


def test_valid_case_shows_only_static_feature_allowlist_and_invalid_hides_values(isolated_ui):
    app = _start(_app())
    rendered = _text(app, "json", "markdown", "info", "caption")
    for field in ui.FEATURE_DISPLAY_ALLOWLIST:
        assert field in rendered
    assert "Override is disabled" in rendered
    invalid_id = app.session_state[ui.CASES_KEY][2]["pilot_case_id"]
    app.selectbox(key="s54_selected_case").select(invalid_id).run()
    rendered_invalid = _text(app, "json", "markdown", "info", "caption")
    assert "Input is invalid; feature values are hidden." in rendered_invalid
    assert "Reviewer actions are unavailable" in rendered_invalid


def test_manual_review_observation_metrics_and_report_finalize_once(isolated_ui):
    app = _start(_app())
    case_id = app.session_state[ui.CASES_KEY][0]["pilot_case_id"]
    source = app.session_state[ui.EVENTS_KEY][case_id]
    _click(app, f"start-review-{case_id}")
    app.radio(key=f"action-{case_id}").set_value("escalate")
    app.selectbox(key=f"reason-{case_id}").select("model_output_unavailable_or_error")
    app.text_input(key=f"note-{case_id}").set_value("synthetic operational note")
    app.selectbox(key=f"prompted-{case_id}").select("Yes")
    app.selectbox(key=f"received-{case_id}").select("Yes")
    app.selectbox(key=f"feedback-{case_id}").select("clear")
    selections = {key: app.selectbox(key=key).value for key in (
        f"reason-{case_id}", f"prompted-{case_id}", f"received-{case_id}", f"feedback-{case_id}",
    )}
    assert selections[f"reason-{case_id}"] == "model_output_unavailable_or_error", selections
    assert selections[f"prompted-{case_id}"] == "Yes", selections
    assert selections[f"received-{case_id}"] == "Yes", selections
    assert selections[f"feedback-{case_id}"] == "clear", selections
    app.get("form_submit_button")[0].click().run()
    run_dir = Path(app.session_state[ui.RUN_KEY]["run_dir"])
    records = _event_records(run_dir / "events.jsonl")
    reviews = [row for row in records if row["event_type"] == "reviewer_action_recorded"]
    assert reviews, _text(app, "error", "success", "caption")
    review = reviews[0]
    observations = _event_records(run_dir / "review_observations.jsonl")
    assert review["source_event_id"] == source["event_id"]
    assert review["reviewer_action"] == "escalate"
    assert observations[0]["reviewer_event_id"] == review["event_id"]
    assert observations[0]["source_event_id"] == source["event_id"]
    assert observations[0]["feedback_availability"] == "measured"
    assert observations[0]["review_duration_ms"] == 2.0
    combined = json.dumps(records + observations)
    assert "synthetic operational note" not in combined
    assert "total_limit_real_2020" not in combined
    assert "severity_usd_2020" not in combined
    assert "not measured" in _text(app, "json", "caption")
    assert app.session_state[ui.STOP_KEY] is False

    app.checkbox(key="s54_operator_finished").check().run()
    _click(app, "s54_finalize_report")
    assert app.session_state[ui.FINALIZED_KEY] is True
    report_path = run_dir / "go_no_go_report.md"
    assert report_path.exists()
    assert "PENDING OWNER/QA DECISION" in report_path.read_text(encoding="utf-8")
    assert "synthetic operational note" not in report_path.read_text(encoding="utf-8")
    assert not any(item.key == "s54_finalize_report" for item in app.button)


def test_review_controls_are_gated_for_invalid_and_override_is_never_offered(isolated_ui):
    app = _start(_app())
    invalid_id = app.session_state[ui.CASES_KEY][2]["pilot_case_id"]
    app.selectbox(key="s54_selected_case").select(invalid_id).run()
    rendered = _text(app, "json", "info")
    assert "Reviewer actions are unavailable" in rendered
    assert not any(item.key == f"start-review-{invalid_id}" for item in app.button)
    assert "override_ignore_suggestion" not in rendered


def test_invalid_case_allows_independent_operator_tracking_but_not_review_action(isolated_ui):
    app = _start(_app())
    invalid_id = app.session_state[ui.CASES_KEY][2]["pilot_case_id"]
    app.selectbox(key="s54_selected_case").select(invalid_id).run()
    assert not any(item.key == f"start-review-{invalid_id}" for item in app.button)
    reason_key = f"operator-reason-{invalid_id}"
    app.selectbox(key=reason_key).select("audit_log_check").run()
    _click(app, f"operator-intervention-{invalid_id}")
    run_dir = Path(app.session_state[ui.RUN_KEY]["run_dir"])
    operator_path = run_dir / "operator_observations.jsonl"
    rows = _event_records(operator_path)
    assert len(rows) == 1 and rows[0]["event_type"] == "operator_intervention_recorded"
    assert rows[0]["pilot_case_id"] == invalid_id
    app.run()
    assert len(_event_records(operator_path)) == 1
    assert not any(row["event_type"] == "reviewer_action_recorded" for row in _event_records(run_dir / "events.jsonl"))
    _click(app, f"operator-complete-{invalid_id}")
    rows = _event_records(operator_path)
    assert [row["event_type"] for row in rows] == ["operator_intervention_recorded", "operator_tracking_completed"]
    rendered = _text(app, "json", "info", "success")
    assert "Reviewer actions are unavailable" in rendered
    assert "Input is invalid; feature values are hidden." in _text(app, "caption")


def test_unselected_feedback_is_not_synthesized_or_logged(isolated_ui):
    app = _start(_app())
    case_id = app.session_state[ui.CASES_KEY][0]["pilot_case_id"]
    _click(app, f"start-review-{case_id}")
    app.radio(key=f"action-{case_id}").set_value("continue_review")
    app.selectbox(key=f"prompted-{case_id}").select("Select")
    app.get("form_submit_button")[0].click().run()
    run_dir = Path(app.session_state[ui.RUN_KEY]["run_dir"])
    records = _event_records(run_dir / "events.jsonl")
    assert not any(row["event_type"] == "reviewer_action_recorded" for row in records)
    assert not (run_dir / "review_observations.jsonl").exists()
    assert app.session_state[ui.STOP_KEY] is False


def test_audit_failure_sets_persistent_stop_and_does_not_retry(isolated_ui, monkeypatch):
    app = _start(_app())
    case_id = app.session_state[ui.CASES_KEY][0]["pilot_case_id"]
    _click(app, f"start-review-{case_id}")

    class BrokenLogger:
        def __init__(self, _log):
            pass

        def record(self, *_args, **_kwargs):
            raise RuntimeError("sensitive exception should be hidden")

    monkeypatch.setattr(review_log_module, "ReviewerActionEventLogger", BrokenLogger)
    app.radio(key=f"action-{case_id}").set_value("escalate")
    app.selectbox(key=f"reason-{case_id}").select("model_output_unavailable_or_error")
    app.selectbox(key=f"prompted-{case_id}").select("No")
    app.get("form_submit_button")[0].click().run()
    assert app.session_state[ui.STOP_KEY] is True
    rendered = _text(app, "error", "caption")
    assert "sensitive exception" not in rendered
    assert "Do not retry" in rendered
    assert not any(item.key == f"start-review-{case_id}" for item in app.button)


def test_operator_append_failure_sets_persistent_stop_without_retry(isolated_ui, monkeypatch):
    app = _start(_app())
    case_id = app.session_state[ui.CASES_KEY][2]["pilot_case_id"]
    app.selectbox(key="s54_selected_case").select(case_id).run()
    app.selectbox(key=f"operator-reason-{case_id}").select("audit_log_check").run()

    def fail_append(self, **_kwargs):
        raise RuntimeError("sensitive operator append detail")

    monkeypatch.setattr(observation_module.OperatorObservationRecorder, "record_intervention", fail_append)
    _click(app, f"operator-intervention-{case_id}")
    assert app.session_state[ui.STOP_KEY] is True
    text = _text(app, "error", "caption")
    assert "sensitive operator append detail" not in text
    assert "Do not retry" in text
    assert not any(item.key == f"operator-intervention-{case_id}" for item in app.button)


def test_report_action_is_explicit_and_run_cannot_write_after_finalize(isolated_ui):
    app = _start(_app())
    assert (Path(app.session_state[ui.RUN_KEY]["run_dir"]) / "go_no_go_report.md").exists() is False
    assert app.button(key="s54_finalize_report").disabled
    case_id = app.session_state[ui.CASES_KEY][0]["pilot_case_id"]
    app.selectbox(key=f"operator-reason-{case_id}").select("audit_log_check").run()
    _click(app, f"operator-intervention-{case_id}")
    _click(app, f"operator-complete-{case_id}")
    run_dir = Path(app.session_state[ui.RUN_KEY]["run_dir"])
    operator_path = run_dir / "operator_observations.jsonl"
    before_operator = operator_path.read_bytes()
    app.checkbox(key="s54_operator_finished").check().run()
    _click(app, "s54_finalize_report")
    assert app.session_state[ui.FINALIZED_KEY] is True
    before = (run_dir / "events.jsonl").read_bytes()
    app.run()
    assert (run_dir / "events.jsonl").read_bytes() == before
    assert operator_path.read_bytes() == before_operator
    assert not any(item.key == "s54_finalize_report" for item in app.button)
    assert not any(item.key == f"operator-complete-{case_id}" for item in app.button)
