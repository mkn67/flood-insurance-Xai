"""Unit and Streamlit AppTest verification for RainCheck Control Room."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from scripts.phase5_control_room_data import (
    BANNED_REVIEWER_TOKENS,
    ControlRoomDataError,
    DEFAULT_SNAPSHOT_PATH,
    load_and_validate_snapshot,
    render_gonogo_html,
    render_gonogo_markdown,
    validate_snapshot,
)

APP_PATH = Path(__file__).resolve().parents[1] / "app" / "raincheck_control_room.py"


def _load_raw_snapshot() -> dict:
    return json.loads(DEFAULT_SNAPSHOT_PATH.read_text(encoding="utf-8"))


def test_default_snapshot_loads_cleanly() -> None:
    snap = load_and_validate_snapshot()
    assert snap["meta"]["decision_status"] == "PENDING OWNER/QA DECISION"
    assert snap["meta"]["inference_enabled"] is False
    assert snap["meta"]["shap_weight"] == 0.0
    assert len(snap["walkthrough_cases"]) == 5
    assert len(snap["sprint5_runs"]) == 5
    assert len(snap["governance"]["dod_items"]) == 9


def test_missing_file_fails_closed(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.json"
    with pytest.raises(ControlRoomDataError) as exc_info:
        load_and_validate_snapshot(missing)
    assert exc_info.value.code == "snapshot_missing"


def test_unknown_top_level_key_rejected() -> None:
    raw = _load_raw_snapshot()
    raw["sneaky_extra"] = {"leak": 123}
    with pytest.raises(ControlRoomDataError) as exc_info:
        validate_snapshot(raw)
    assert exc_info.value.code == "unknown_key"


def test_unknown_nested_key_rejected() -> None:
    raw = _load_raw_snapshot()
    raw["walkthrough_cases"][0]["extra_flag"] = True
    with pytest.raises(ControlRoomDataError) as exc_info:
        validate_snapshot(raw)
    assert exc_info.value.code == "unknown_key"


def test_missing_or_invalid_data_origin_rejected() -> None:
    raw = _load_raw_snapshot()
    raw["walkthrough_cases"][0]["data_origin"] = "production_real"
    with pytest.raises(ControlRoomDataError) as exc_info:
        validate_snapshot(raw)
    assert exc_info.value.code == "invalid_data_origin"

    raw_missing = _load_raw_snapshot()
    del raw_missing["walkthrough_cases"][0]["data_origin"]
    with pytest.raises(ControlRoomDataError) as exc_info:
        validate_snapshot(raw_missing)
    assert exc_info.value.code == "missing_key"


def test_mock_requires_receipt_and_contract_forbids_receipt() -> None:
    raw_mock = _load_raw_snapshot()
    raw_mock["walkthrough_cases"][0]["receipt"] = None
    with pytest.raises(ControlRoomDataError) as exc_info:
        validate_snapshot(raw_mock)
    assert exc_info.value.code == "missing_mock_receipt"

    raw_real = _load_raw_snapshot()
    raw_real["walkthrough_cases"][2]["receipt"] = copy.deepcopy(
        raw_real["walkthrough_cases"][0]["receipt"]
    )
    with pytest.raises(ControlRoomDataError) as exc_info:
        validate_snapshot(raw_real)
    assert exc_info.value.code == "unexpected_contract_receipt"


def test_reviewer_copy_and_plain_fields_have_zero_jargon() -> None:
    snap = load_and_validate_snapshot()
    texts: list[tuple[str, str]] = []

    def _collect(prefix: str, obj: object) -> None:
        if isinstance(obj, str):
            texts.append((prefix, obj))
        elif isinstance(obj, list):
            for idx, item in enumerate(obj):
                _collect(f"{prefix}[{idx}]", item)
        elif isinstance(obj, dict):
            for k, v in obj.items():
                _collect(f"{prefix}.{k}", v)

    _collect("roles_copy.reviewer", snap["roles_copy"]["reviewer"])
    for c_idx, case in enumerate(snap["walkthrough_cases"]):
        for key in ("trigger_field_plain", "refusal_summary_plain", "reason_plain"):
            texts.append((f"case[{c_idx}].{key}", case[key]))
        if case["receipt"] is not None:
            texts.append((f"case[{c_idx}].receipt.county_tier_plain", case["receipt"]["county_tier_plain"]))
        for s_idx, step in enumerate(case["steps"]):
            for key in ("short_plain", "what_plain", "why_plain"):
                texts.append((f"case[{c_idx}].step[{s_idx}].{key}", step[key]))
    for sec_key, sec in snap["xai_sections"].items():
        texts.append((f"xai.{sec_key}.title_plain", sec["title_plain"]))
        texts.append((f"xai.{sec_key}.summary_plain", sec["summary_plain"]))

    violations: list[str] = []
    for path, value in texts:
        for token in BANNED_REVIEWER_TOKENS:
            if re.search(rf"(?<![A-Za-z0-9_]){re.escape(token)}(?![A-Za-z0-9_])", value, flags=re.IGNORECASE):
                violations.append(f"{path} chứa '{token}': {value}")

    assert not violations, "Phát hiện thuật ngữ kỹ thuật trong chế độ Chuyên viên:\n" + "\n".join(violations)


def test_gonogo_exports_preserve_pending_and_escape_html() -> None:
    snap = load_and_validate_snapshot()
    md = render_gonogo_markdown(snap)
    assert "PENDING OWNER/QA DECISION" in md
    assert "— Chưa đo (N/A)" in md
    assert "277 passed, 1 skipped, 0 failed" in md
    assert "273 passed, 1 skipped, 0 failed" in md
    assert "Ái Mỹ" in md and "Kim Ngân" in md
    assert "Chữ ký" in md

    tampered = copy.deepcopy(snap)
    tampered["governance"]["pending_approvals"][0] = "<script>alert(1)</script>Owner"
    html_doc = render_gonogo_html(tampered)
    assert "PENDING OWNER/QA DECISION" in html_doc
    assert "@page { size: A4;" in html_doc
    assert "<script>alert(1)</script>" not in html_doc
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_doc


def _all_rendered_markdown(at: AppTest) -> str:
    return "\n".join(m.value for m in at.markdown)


def _main_page_markdown_outside_popover(at: AppTest) -> str:
    popover_ids = {
        id(m)
        for pop in at.get("popover")
        for m in pop.markdown
    }
    return "\n".join(m.value for m in at.markdown if id(m) not in popover_ids)


def test_apptest_default_state_and_no_forbidden_buttons() -> None:
    at = AppTest.from_file(str(APP_PATH), default_timeout=20).run()
    assert not at.exception
    assert at.session_state["rc_role"] == "leader"
    assert at.session_state["rc_scenario_id"] == "narrow_normal"
    assert at.session_state["rc_selected_step"] == 1

    # No Approve / Deny / Premium buttons anywhere
    button_labels = [b.label.lower() for b in at.button]
    for banned in ("duyệt chi", "approve", "deny", "từ chối bảo hiểm", "báo giá", "premium"):
        assert not any(banned in lbl for lbl in button_labels), f"Nút bị cấm xuất hiện: {banned}"

    md = _all_rendered_markdown(at)
    assert "Ví dụ minh họa" in md
    assert "RainCheck Control Room" in md


def test_apptest_scenarios_tabs_timeline_and_role_state_preservation() -> None:
    at = AppTest.from_file(str(APP_PATH), default_timeout=20).run()
    assert not at.exception

    # Switch to scenario 4 (post-loss leak) and verify locked receipt + step auto-jump to 2
    btn_leak = next(b for b in at.button if b.key == "rc_case_btn_post_loss_leak")
    btn_leak.click().run()
    assert not at.exception
    assert at.session_state["rc_scenario_id"] == "post_loss_leak"
    assert at.session_state["rc_selected_step"] == 2
    assert "Không sinh dự báo ở trạng thái này" in _all_rendered_markdown(at)

    # Switch to Cloud Smoke in Tier 3 and confirm yellow warning banner appears
    btn_cloud = next(b for b in at.button if b.key == "rc_run_btn_cloud_smoke")
    btn_cloud.click().run()
    assert not at.exception
    assert "Chỉ kiểm chứng khởi động cơ bản" in _all_rendered_markdown(at)

    # Switch back to E6 run and confirm Cloud warning disappears
    btn_e6 = next(b for b in at.button if b.key == "rc_run_btn_a1b2c3d4e5f6")
    btn_e6.click().run()
    assert "Chỉ kiểm chứng khởi động cơ bản" not in _all_rendered_markdown(at)

    # Switch role to Kiểm toán & QA and confirm scenario_id + selected_step persist
    at.session_state["rc_role"] = "qa"
    at.run()
    assert not at.exception
    assert at.session_state["rc_scenario_id"] == "post_loss_leak"
    assert at.session_state["rc_selected_step"] == 2
    qa_md = _all_rendered_markdown(at)
    assert "277 passed, 1 skipped, 0 failed" in qa_md
    assert "273/1/0" in qa_md
    assert "os.fchmod" in qa_md
    assert "Ái Mỹ" in qa_md and "Kim Ngân" in qa_md

    # Switch role to Chuyên viên and confirm main-page jargon & QA footer disappear while state persists
    at.session_state["rc_role"] = "reviewer"
    at.run()
    assert not at.exception
    assert at.session_state["rc_scenario_id"] == "post_loss_leak"
    assert at.session_state["rc_selected_step"] == 2
    rev_main_md = _main_page_markdown_outside_popover(at)
    for banned_tok in ("os.fchmod", "v1.0-pretest-freeze", "QA-04", "provenance", "waterDepth"):
        assert banned_tok not in rev_main_md, f"Thuật ngữ '{banned_tok}' còn lộ trên màn hình Chuyên viên"
    # Export popover still preserves PENDING OWNER/QA DECISION & release metadata
    pop_md = "\n".join(m.value for pop in at.get("popover") for m in pop.markdown)
    assert "PENDING OWNER/QA DECISION" in pop_md
    assert "v1.0-pretest-freeze" in pop_md

    # Verify Tier 2 buttons work
    for sec_key in ("rq2_shap", "models_and_features", "human_in_the_loop", "rq1_uncertainty"):
        sec_btn = next(b for b in at.button if b.key == f"rc_xai_btn_{sec_key}")
        sec_btn.click().run()
        assert not at.exception
        assert at.session_state["rc_xai_tab"] == sec_key

    # Verify Reset returns to default scenario & step
    reset_btn = next(b for b in at.button if b.key == "rc_reset_btn")
    reset_btn.click().run()
    assert not at.exception
    assert at.session_state["rc_scenario_id"] == "narrow_normal"
    assert at.session_state["rc_selected_step"] == 1
