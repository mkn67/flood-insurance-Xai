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
    raw_real["walkthrough_cases"][3]["receipt"] = copy.deepcopy(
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


def _go_to_page(at: AppTest, target: str) -> None:
    """Navigate between the 4 pages using footer Next/Prev buttons."""
    # Order: 1=dss, 2=xai, 3=research, 4=readiness
    def _current_page() -> str:
        keys = {b.key for b in at.button}
        if "rc_nav_next_2" in keys:
            return "dss"
        if "rc_nav_prev_1" in keys and "rc_nav_next_3" in keys:
            return "xai"
        if "rc_nav_prev_2" in keys and "rc_nav_next_4" in keys:
            return "research"
        return "readiness"

    order = ["dss", "xai", "research", "readiness"]
    next_keys = {"dss": "rc_nav_next_2", "xai": "rc_nav_next_3", "research": "rc_nav_next_4"}
    prev_keys = {"xai": "rc_nav_prev_1", "research": "rc_nav_prev_2", "readiness": "rc_nav_prev_3"}

    for _ in range(5):
        cur = _current_page()
        if cur == target:
            return
        btn_key = next_keys[cur] if order.index(cur) < order.index(target) else prev_keys[cur]
        next(b for b in at.button if b.key == btn_key).click().run()
        assert not at.exception
    raise AssertionError(f"Không chuyển được tới trang {target}")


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
    assert "Blue Umbrella" in md
    assert "Nhóm KMN" in md
    assert "Chưa hiển thị con số ước tính" not in md
    assert "— Chưa đo (N/A)" not in md
    # Default Page 1 stays focused on Tầng 1 (does not dump Tầng 3–4 on same page)
    assert 'id="tier-1"' in md
    assert 'id="tier-3"' not in md

    # Navigate to Page 3 (research) and confirm verified RQ1 result
    _go_to_page(at, "research")
    assert "91.87%" in _all_rendered_markdown(at)


def test_apptest_scenarios_tabs_timeline_and_role_state_preservation() -> None:
    at = AppTest.from_file(str(APP_PATH), default_timeout=20).run()
    assert not at.exception

    # Switch to scenario 4 (post-loss leak) on Page 1 and verify Security Shield card + step auto-jump to 2
    btn_leak = next(b for b in at.button if b.key == "rc_case_btn_post_loss_leak")
    btn_leak.click().run()
    assert not at.exception
    assert at.session_state["rc_scenario_id"] == "post_loss_leak"
    assert at.session_state["rc_selected_step"] == 2
    leak_md = _all_rendered_markdown(at)
    assert "Lá chắn an toàn đã kích hoạt (Cổng 2)" in leak_md
    assert "Chưa hiển thị con số ước tính" not in leak_md

    # Switch to Page 4 (readiness), click Cloud Smoke and confirm yellow warning banner + zero N/A tiles
    _go_to_page(at, "readiness")
    btn_cloud = next(b for b in at.button if b.key == "rc_run_btn_cloud_smoke")
    btn_cloud.click().run()
    assert not at.exception
    cloud_md = _all_rendered_markdown(at)
    assert "Chỉ kiểm chứng khởi động cơ bản" in cloud_md
    assert "— Chưa đo (N/A)" not in cloud_md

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

    # Verify Page 3 (research) tab buttons work
    _go_to_page(at, "research")
    for sec_key in ("rq2_shap", "models_and_features", "human_in_the_loop", "rq1_uncertainty"):
        sec_btn = next(b for b in at.button if b.key == f"rc_xai_btn_{sec_key}")
        sec_btn.click().run()
        assert not at.exception
        assert at.session_state["rc_xai_tab"] == sec_key

    # Navigate back to Page 1 (dss) and verify Reset returns to default scenario & step
    _go_to_page(at, "dss")
    reset_btn = next(b for b in at.button if b.key == "rc_reset_btn")
    reset_btn.click().run()
    assert not at.exception
    assert at.session_state["rc_scenario_id"] == "narrow_normal"
    assert at.session_state["rc_selected_step"] == 1


def test_apptest_ribbon_states_popover_and_hitl_matrix() -> None:
    at = AppTest.from_file(str(APP_PATH), default_timeout=20).run()
    assert not at.exception

    # Scenario 3 (unlocked borderline low-limit DSS case) shows mock ribbon & full receipt
    next(b for b in at.button if b.key == "rc_case_btn_borderline_cap_review").click().run()
    md_s3 = _all_rendered_markdown(at)
    assert 'class="rc-origin-ribbon mock"' in md_s3
    assert "$162,000" in md_s3
    assert "Biên nhận quyết định:" in md_s3

    # Test interactive DSS action simulator (in-memory human override)
    dss_ctrl = next(w for w in at.segmented_control if w.key == "rc_dss_action")
    dss_ctrl.set_value("Bỏ qua gợi ý").run()
    assert not at.exception
    assert "Chuyên viên điều chỉnh ưu tiên" in _all_rendered_markdown(at)

    # Scenario 4 (post-loss leak) shows crimson 'stop' ribbon
    next(b for b in at.button if b.key == "rc_case_btn_post_loss_leak").click().run()
    md_s4 = _all_rendered_markdown(at)
    assert 'class="rc-origin-ribbon stop"' in md_s4
    assert "dừng cứng ngay tại cổng lỗi" in md_s4

    # Scenario 5 (dirty id) also shows crimson 'stop' ribbon
    next(b for b in at.button if b.key == "rc_case_btn_dirty_id_or_log_error").click().run()
    md_s5 = _all_rendered_markdown(at)
    assert 'class="rc-origin-ribbon stop"' in md_s5

    # Navigate to Page 3 (research) and verify HITL permission matrix
    _go_to_page(at, "research")
    next(b for b in at.button if b.key == "rc_xai_btn_human_in_the_loop").click().run()
    md_hitl = _all_rendered_markdown(at)
    assert "override_ignore_suggestion" in md_hitl
    assert "Approve / Duyệt chi bồi thường" in md_hitl

    # Popover renders compact HTML table & single checkbox boxes (no double bullet '- ☐')
    pop_md = "\n".join(m.value for pop in at.get("popover") for m in pop.markdown)
    assert "rc-pop-table" in pop_md
    assert "rc-sig-box" in pop_md
    assert "- ☐" not in pop_md
    assert "PENDING OWNER/QA DECISION" in pop_md


def test_apptest_step_picker_on_change_no_widget_instantiation_error() -> None:
    snap = load_and_validate_snapshot()
    at = AppTest.from_file(str(APP_PATH), default_timeout=20).run()
    assert not at.exception
    _go_to_page(at, "xai")

    # Click step 2 in default 'leader' role
    leader_step_2 = snap["roles_copy"]["leader"]["step_labels"][1]
    leader_picker = next(w for w in at.segmented_control if w.key == "rc_step_picker_leader")
    leader_picker.set_value(leader_step_2).run()
    assert not at.exception
    assert at.session_state["rc_selected_step"] == 2

    # Switch to 'qa' via role widget, then select step 4 on rc_step_picker_qa
    role_widget = next(w for w in at.segmented_control if w.key == "rc_role_widget")
    role_widget.set_value(snap["roles_copy"]["qa"]["label"]).run()
    assert not at.exception
    assert at.session_state["rc_role"] == "qa"
    assert at.session_state["rc_selected_step"] == 2

    qa_step_4 = snap["roles_copy"]["qa"]["step_labels"][3]
    qa_picker = next(w for w in at.segmented_control if w.key == "rc_step_picker_qa")
    qa_picker.set_value(qa_step_4).run()
    assert not at.exception
    assert at.session_state["rc_selected_step"] == 4

    # Switch to 'reviewer' and confirm step 4 stays selected without error
    role_widget = next(w for w in at.segmented_control if w.key == "rc_role_widget")
    role_widget.set_value(snap["roles_copy"]["reviewer"]["label"]).run()
    assert not at.exception
    assert at.session_state["rc_role"] == "reviewer"
    assert at.session_state["rc_selected_step"] == 4


def test_apptest_four_tiers_and_readiness_bento() -> None:
    snap = load_and_validate_snapshot()
    at = AppTest.from_file(str(APP_PATH), default_timeout=20).run()
    assert not at.exception

    # Each page hosts its own dedicated tier
    assert 'id="tier-1"' in _all_rendered_markdown(at)
    _go_to_page(at, "xai")
    assert 'id="tier-2"' in _all_rendered_markdown(at)
    _go_to_page(at, "readiness")
    rd_md = _all_rendered_markdown(at)
    assert 'id="tier-4"' in rd_md
    assert "5/9" in rd_md and "4/9" in rd_md
    assert "PENDING OWNER/QA DECISION" in rd_md

    # Verify RQ2 & RQ3 verified metrics appear when switching tabs on Page 3 (research)
    _go_to_page(at, "research")
    assert 'id="tier-3"' in _all_rendered_markdown(at)
    next(b for b in at.button if b.key == "rc_xai_btn_rq2_shap").click().run()
    assert "-0.0765" in _all_rendered_markdown(at)
    next(b for b in at.button if b.key == "rc_xai_btn_models_and_features").click().run()
    assert "0.8107" in _all_rendered_markdown(at)
    next(b for b in at.button if b.key == "rc_xai_btn_rq3_routing").click().run()
    rq3_md = _all_rendered_markdown(at)
    assert "-13.38pp" in rq3_md
    assert "97.48%" in rq3_md
    assert "89.62%–93.97%" in rq3_md
    next(b for b in at.button if b.key == "rc_xai_btn_sprint1_data").click().run()
    s1_md = _all_rendered_markdown(at)
    assert "477,632" in s1_md
    assert "377,438" in s1_md

    # Verify 4-Sprint Executive Milestone Strip renders cleanly
    for label in ("SPRINT 1", "SPRINT 2", "SPRINT 3", "SPRINT 4"):
        assert label in s1_md
    assert "91.87%" in s1_md and "-13.38pp" in s1_md and "97.48%" in s1_md

    # Reviewer mode keeps 6 Sprint 1–4 tabs clean with zero technical jargon
    role_widget = next(w for w in at.segmented_control if w.key == "rc_role_widget")
    role_widget.set_value(snap["roles_copy"]["reviewer"]["label"]).run()
    assert not at.exception
    for sec_key in (
        "sprint1_data",
        "models_and_features",
        "rq1_uncertainty",
        "rq2_shap",
        "rq3_routing",
        "human_in_the_loop",
    ):
        next(b for b in at.button if b.key == f"rc_xai_btn_{sec_key}").click().run()
        assert not at.exception
        rev_main_md = _main_page_markdown_outside_popover(at)
        assert "Nhóm KMN" in rev_main_md
        assert "— Chưa đo được" not in rev_main_md
        assert "Chưa hiển thị con số ước tính" not in rev_main_md
        for banned_tok in (
            "os.fchmod",
            "v1.0-pretest-freeze",
            "provenance",
            "waterDepth",
            "tau_width_80",
            "fail-closed",
            "PENDING OWNER/QA DECISION",
            "SHAP",
            "Mondrian",
            "LightGBM",
            "GLM",
        ):
            assert banned_tok not in rev_main_md, f"Thuật ngữ '{banned_tok}' lộ ở Chuyên viên tab {sec_key}"

    _go_to_page(at, "readiness")
    rd_rev_md = _main_page_markdown_outside_popover(at)
    assert "5/9" in rd_rev_md and "4/9" in rd_rev_md
    assert "Đang chờ phê duyệt trước khi dùng thử rộng" in rd_rev_md


def test_rq1_v4_sparse_is_88_78_and_helene_toggle_works() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("rc_app_mod", str(APP_PATH))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    fig_cmp = mod._render_tier3_chart("rq1_uncertainty", "leader", rq1_view="compare")
    sparse_trace = next(t for t in fig_cmp.data if "Sparse" in (t.name or ""))
    y_vals = list(sparse_trace.y)
    assert y_vals[-1] == pytest.approx(88.78, abs=1e-6)
    assert 90.84 not in y_vals

    fig_helene = mod._render_tier3_chart("rq1_uncertainty", "leader", rq1_view="helene")
    assert len(fig_helene.data) == 2

    # Ensure AppTest toggle renders both views cleanly on Page 3 (research)
    at = AppTest.from_file(str(APP_PATH), default_timeout=20).run()
    assert not at.exception
    _go_to_page(at, "research")
    rq1_toggle = next(w for w in at.segmented_control if w.key == "rc_rq1_view_leader")
    rq1_toggle.set_value("Stress-test bão Helene").run()
    assert not at.exception
    assert "90.84%" in _all_rendered_markdown(at)


def test_gate6_syncs_with_tier1_dss_action_and_gate1_has_no_future_leak() -> None:
    snap = load_and_validate_snapshot()
    at = AppTest.from_file(str(APP_PATH), default_timeout=20).run()
    assert not at.exception

    # Change DSS action to override on Page 1 (dss), then switch to Page 2 (xai)
    dss_ctrl = next(w for w in at.segmented_control if w.key == "rc_dss_action")
    dss_ctrl.set_value("Bỏ qua gợi ý").run()
    assert not at.exception
    _go_to_page(at, "xai")

    # Gate 1 summary strip must NOT leak width_uncapped (belongs to Gates 4–5)
    assert "width_uncapped" not in _all_rendered_markdown(at)

    # Switch to Gate 6 and confirm cross-page sync from Page 1
    picker = next(w for w in at.segmented_control if w.key == "rc_step_picker_leader")
    picker.set_value(snap["roles_copy"]["leader"]["step_labels"][5]).run()
    assert not at.exception
    assert "Đã ghi nhận: Bỏ qua gợi ý" in _all_rendered_markdown(at)


def test_reviewer_mode_expanded_zero_jargon_across_cases_and_tabs() -> None:
    at = AppTest.from_file(str(APP_PATH), default_timeout=20).run()
    assert not at.exception
    at.session_state["rc_role"] = "reviewer"
    at.run()
    assert not at.exception

    strict_tokens = (
        "[mock]",
        "[S5]",
        "CQR",
        "WAPE",
        "tau_width_80",
        "QA-04",
        "waterDepth",
        "county_fips",
        "review_normally",
        "continue_review",
        "RQ1",
        "RQ2",
        "RQ3",
        "SSE",
        "SER",
    )

    for cid in ("narrow_normal", "sparse_wide_escalate", "borderline_cap_review", "post_loss_leak", "dirty_id_or_log_error"):
        next(b for b in at.button if b.key == f"rc_case_btn_{cid}").click().run()
        assert not at.exception
        raw_md = _main_page_markdown_outside_popover(at)
        no_style = re.sub(r"<style.*?</style>", " ", raw_md, flags=re.S | re.I)
        visible_text = re.sub(r"<[^>]+>", " ", no_style)
        for tok in strict_tokens:
            if tok.startswith("["):
                assert tok not in visible_text, f"Token '{tok}' leaked in reviewer case={cid}"
            else:
                assert not re.search(rf"(?<![A-Za-z0-9_]){re.escape(tok)}(?![A-Za-z0-9_])", visible_text), (
                    f"Token '{tok}' leaked in reviewer case={cid}"
                )


def test_blocked_scenarios_hide_mock_amount_and_dss_action_buttons() -> None:
    at = AppTest.from_file(str(APP_PATH), default_timeout=20).run()
    assert not at.exception
    for cid in ("post_loss_leak", "dirty_id_or_log_error"):
        next(b for b in at.button if b.key == f"rc_case_btn_{cid}").click().run()
        assert not at.exception
        assert "$42,000" not in _all_rendered_markdown(at)
        assert not any(w.key == "rc_dss_action" for w in at.segmented_control)


def test_query_param_deep_link_initialization() -> None:
    at = AppTest.from_file(str(APP_PATH), default_timeout=20)
    at.query_params["role"] = "chuyen_vien"
    at.query_params["case"] = "2"
    at.query_params["tab"] = "rq3"
    at.query_params["page"] = "research"
    at.run()
    assert not at.exception
    assert at.session_state["rc_role"] == "reviewer"
    assert at.session_state["rc_scenario_id"] == "sparse_wide_escalate"
    assert at.session_state["rc_xai_tab"] == "rq3_routing"
    assert 'id="tier-3"' in _all_rendered_markdown(at)


def test_reviewer_plotly_charts_have_zero_jargon() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("rc_app_mod_charts", str(APP_PATH))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    banned = (
        "CQR",
        "WAPE",
        "SSE",
        "SER",
        "SHAP",
        "Mondrian",
        "Holm",
        "Spearman",
        "Lockbox",
        "Conformal",
        "Dot plot",
        "Predicted-Loss",
        "KernelSHAP",
        "Q90_train",
        "county_tier",
        "seed",
        "RQ1",
        "RQ2",
        "RQ3",
    )

    def _collect_strings(obj: object, out: list[str]) -> None:
        if isinstance(obj, str):
            out.append(obj)
        elif isinstance(obj, (list, tuple)):
            for item in obj:
                _collect_strings(item, out)
        elif isinstance(obj, dict):
            for v in obj.values():
                _collect_strings(v, out)

    checks = [
        ("sprint1_data", "compare"),
        ("models_and_features", "compare"),
        ("rq1_uncertainty", "compare"),
        ("rq1_uncertainty", "helene"),
        ("rq2_shap", "compare"),
        ("rq3_routing", "compare"),
    ]
    for sec_key, view in checks:
        fig = mod._render_tier3_chart(sec_key, "reviewer", rq1_view=view)
        payload = fig.to_plotly_json()
        strings: list[str] = []
        for tr in payload.get("data", []):
            for field in ("name", "text", "customdata", "hovertemplate", "hovertext", "x", "y"):
                if field in tr:
                    _collect_strings(tr[field], strings)
        layout = payload.get("layout", {})
        for axis in ("xaxis", "yaxis"):
            _collect_strings(layout.get(axis, {}).get("title"), strings)
        for ann in layout.get("annotations", []):
            _collect_strings(ann.get("text"), strings)
        joined = " | ".join(strings)
        for tok in banned:
            assert not re.search(rf"(?<![A-Za-z0-9_]){re.escape(tok)}(?![A-Za-z0-9_])", joined, flags=re.I), (
                f"Thuật ngữ '{tok}' còn lộ trên biểu đồ Chuyên viên ({sec_key}/{view}): {joined}"
            )


def test_page2_gate_fips_and_blocked_step1_no_future_leak() -> None:
    snap = load_and_validate_snapshot()
    at = AppTest.from_file(str(APP_PATH), default_timeout=20).run()
    assert not at.exception
    _go_to_page(at, "xai")

    # Scenario 2 (Sparse) Gate 01 must NOT hardcode Miami-Dade 12086
    next(b for b in at.button if b.key == "rc_case_btn_sparse_wide_escalate").click().run()
    assert not at.exception
    s2_md = _all_rendered_markdown(at)
    assert "48999" in s2_md and "12086" not in s2_md

    # Scenario 4 (post_loss_leak): Step 1 must NOT leak waterDepth; Step 3 must show locked status
    next(b for b in at.button if b.key == "rc_case_btn_post_loss_leak").click().run()
    assert not at.exception
    picker = next(w for w in at.segmented_control if w.key == "rc_step_picker_leader")
    picker.set_value(snap["roles_copy"]["leader"]["step_labels"][0]).run()
    assert not at.exception
    step1_summary = re.search(r'<div class="rc-step-summary.*?</div>\s*</div>', _all_rendered_markdown(at), flags=re.S)
    assert step1_summary is not None
    assert "waterDepth" not in step1_summary.group(0)

    picker = next(w for w in at.segmented_control if w.key == "rc_step_picker_leader")
    picker.set_value(snap["roles_copy"]["leader"]["step_labels"][2]).run()
    assert not at.exception
    step3_summary = re.search(r'<div class="rc-step-summary.*?</div>\s*</div>', _all_rendered_markdown(at), flags=re.S)
    assert step3_summary is not None
    assert "Khóa an toàn" in step3_summary.group(0)
    assert "waterDepth" not in step3_summary.group(0)


def test_snapshot_is_not_gitignored() -> None:
    import subprocess

    repo_root = Path(__file__).resolve().parents[1]
    res = subprocess.run(
        ["git", "check-ignore", "docs/sprint 5/raincheck_control_room_snapshot.json"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 1, f"Snapshot vẫn đang bị .gitignore chặn: {res.stdout}"
