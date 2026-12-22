"""RainCheck Control Room — Projector-ready XAI & Governance Streamlit app."""

from __future__ import annotations

import html
import sys
from pathlib import Path
from typing import Any, Mapping

import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if not any(Path(entry or ".").resolve() == _REPOSITORY_ROOT for entry in sys.path):
    sys.path.insert(0, str(_REPOSITORY_ROOT))

from scripts.phase5_control_room_data import (
    ControlRoomDataError,
    DEFAULT_SNAPSHOT_PATH,
    load_and_validate_snapshot,
    render_gonogo_html,
    render_gonogo_markdown,
)

# RainCheck palette (strictly no rainbow colors, no green GO badge)
BG = "#F5F6F2"
INK = "#12263A"
ACCENT = "#145A75"
WARN = "#E9A93B"
WARN_BG = "#FFF6E0"
STOP = "#B83A3A"
STOP_BG = "#FBEAEA"
LOCKED = "#94A3B8"
SURFACE = "#FFFFFF"
ACCENT_BG = "#E6F0F4"

ROLE_ORDER = ("leader", "reviewer", "qa")
XAI_SECTION_ORDER = (
    "rq1_uncertainty",
    "rq2_shap",
    "models_and_features",
    "human_in_the_loop",
)

# Reviewer-mode translations for Sprint 5 timeline runs (keeps layout identical, 0 jargon)
REVIEWER_RUN_COPY: dict[str, dict[str, str]] = {
    "d048fa57145b4817": {
        "label": "Đợt thử 1 (bản đầu)",
        "short_meta": "3/3 hồ sơ mẫu",
        "env": "Máy tính thử nghiệm nội bộ",
        "proven_left": "3/3 hồ sơ mẫu chạy xong, kiểm tra 2 lượt thao tác của người xem.",
        "unproven_right": "Chưa ghi tách riêng trường hợp nhờ bộ phận hỗ trợ sửa hồ sơ lỗi.",
        "forbidden_accepted": "Chưa nằm trong đợt thử nhỏ này",
    },
    "98a19f5761584abd": {
        "label": "Đợt thử 2 (đã chỉnh)",
        "short_meta": "3/3 theo dõi riêng",
        "env": "Máy tính thử nghiệm nội bộ",
        "proven_left": "3/3 hồ sơ mẫu chạy xong và ghi tách riêng lượt sửa hồ sơ lỗi.",
        "unproven_right": "Chưa thu thập phiếu góp ý của chuyên viên ở đợt này.",
        "forbidden_accepted": "Chưa nằm trong đợt thử nhỏ này",
    },
    "a1b2c3d4e5f6": {
        "label": "Đợt thử 3 (tổng hợp)",
        "short_meta": "17 hồ sơ mẫu",
        "env": "Môi trường thử nghiệm tạm thời",
        "proven_left": "Chặn sạch 6/6 hồ sơ chứa thông tin sau trận ngập; mọi lượt đều có dấu vết.",
        "unproven_right": "Chưa thử tay toàn bộ 20 tình huống trên màn hình.",
        "forbidden_accepted": "0/6 hồ sơ lỗi bị lọt qua",
    },
    "0c39259": {
        "label": "Đợt kiểm tra chéo",
        "short_meta": "Chạy máy chủ Linux",
        "env": "Môi trường kiểm tra chéo độc lập",
        "proven_left": "Xác nhận lại 17 hồ sơ mẫu và 6/6 hồ sơ lỗi đều bị chặn đúng quy định.",
        "unproven_right": "Chưa có đợt luyện tập với chuyên viên bảo hiểm thực tế.",
        "forbidden_accepted": "0/6 hồ sơ lỗi bị lọt qua",
    },
    "cloud_smoke": {
        "label": "Mở thử trên web",
        "short_meta": "3/3 hoàn tất cơ bản",
        "env": "Trang web thử nghiệm trực tuyến",
        "proven_left": "Trang web mở lên bình thường và luôn giữ thông báo chưa bật ước tính thật.",
        "unproven_right": "Lưu trữ lâu dài, phân quyền và nhiều người dùng cùng lúc: Chưa xác minh.",
        "forbidden_accepted": "— Chưa đo được",
    },
}

DEFAULT_SCENARIO_ID = "narrow_normal"
DEFAULT_STEP = 1
DEFAULT_XAI_TAB = "rq1_uncertainty"
DEFAULT_RUN_ID = "a1b2c3d4e5f6"


@st.cache_data(show_spinner=False)
def _load_snapshot_cached(snapshot_path_str: str, mtime_ns: int) -> dict[str, Any]:
    # mtime_ns ensures cache invalidates automatically when the static snapshot changes.
    _ = mtime_ns
    return load_and_validate_snapshot(Path(snapshot_path_str))


def _get_snapshot() -> dict[str, Any]:
    path = DEFAULT_SNAPSHOT_PATH
    if not path.is_file():
        raise ControlRoomDataError(
            "snapshot_missing", "Không tìm thấy file snapshot Control Room tĩnh."
        )
    return _load_snapshot_cached(str(path), path.stat().st_mtime_ns)


def _inject_css() -> None:
    st.markdown(
        f"""
        <style>
        /* Base RainCheck canvas & projector-grade defaults */
        html, body, [class*="stApp"] {{
            background-color: {BG};
            color: {INK};
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            font-variant-numeric: tabular-nums;
            font-size: 14px;
        }}
        .block-container {{
            padding-top: 0.9rem !important;
            padding-bottom: 1.5rem !important;
            padding-left: 1.4rem !important;
            padding-right: 1.4rem !important;
            max-width: 1440px;
        }}
        header[data-testid="stHeader"] {{
            background-color: {BG};
            height: 2.2rem;
        }}
        div[data-testid="stToolbar"] {{
            top: 0.2rem;
        }}
        /* Sharp 0–2px corners & 1px borders across Streamlit controls */
        button, [data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-primary"],
        [data-testid="stPopover"] > button, [data-testid="stDownloadButton"] > button {{
            border-radius: 2px !important;
            border: 1px solid {INK} !important;
            font-size: 13px !important;
            font-weight: 600 !important;
            line-height: 1.25 !important;
            min-height: 2.35rem !important;
            font-variant-numeric: tabular-nums;
        }}
        [data-testid="stBaseButton-primary"] {{
            background-color: {ACCENT} !important;
            color: #FFFFFF !important;
            border-color: {INK} !important;
        }}
        [data-testid="stBaseButton-secondary"] {{
            background-color: {SURFACE} !important;
            color: {INK} !important;
        }}
        div[data-baseweb="button-group"] button {{
            border-radius: 2px !important;
            font-size: 13px !important;
            font-weight: 600 !important;
            font-variant-numeric: tabular-nums;
        }}
        /* Header strip */
        .rc-header-wrap {{
            border: 1px solid {INK};
            background: {SURFACE};
            padding: 10px 14px;
            margin-bottom: 8px;
        }}
        .rc-brand {{
            font-size: 20px;
            font-weight: 800;
            letter-spacing: -0.02em;
            color: {INK};
            line-height: 1.15;
        }}
        .rc-role-banner {{
            display: inline-block;
            margin-top: 4px;
            padding: 3px 8px;
            font-size: 12px;
            font-weight: 700;
            border: 1px solid {INK};
            background: {WARN_BG};
            color: {INK};
        }}
        .rc-role-banner.qa {{
            font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
            background: {INK};
            color: {BG};
        }}
        .rc-role-banner.reviewer {{
            background: {ACCENT_BG};
            color: {INK};
        }}
        .rc-ext-links {{
            display: flex;
            gap: 8px;
            justify-content: flex-end;
            align-items: center;
            flex-wrap: wrap;
            margin-top: 2px;
        }}
        .rc-ext-link {{
            display: inline-block;
            padding: 6px 10px;
            border: 1px solid {INK};
            background: {BG};
            color: {INK} !important;
            text-decoration: none !important;
            font-size: 13px;
            font-weight: 700;
            border-radius: 2px;
        }}
        .rc-ext-link:hover {{
            background: {ACCENT_BG};
            border-color: {ACCENT};
        }}
        /* Banners */
        .rc-sim-banner {{
            border: 1.5px dashed #B87A14;
            background: {WARN_BG};
            color: {INK};
            padding: 6px 10px;
            font-size: 12px;
            font-weight: 700;
            letter-spacing: 0.02em;
            margin: 6px 0 8px 0;
            text-align: center;
        }}
        .rc-origin-ribbon {{
            border: 1px solid {INK};
            padding: 5px 10px;
            font-size: 12.5px;
            font-weight: 700;
            margin: 6px 0 8px 0;
        }}
        .rc-origin-ribbon.mock {{
            background: {WARN_BG};
            border-left: 5px solid {WARN};
        }}
        .rc-origin-ribbon.real {{
            background: {SURFACE};
            border-left: 5px solid {ACCENT};
        }}
        .rc-cloud-warn {{
            border: 1.5px dashed #B87A14;
            background: {WARN_BG};
            color: {INK};
            padding: 7px 12px;
            font-size: 13px;
            font-weight: 700;
            margin: 8px 0;
        }}
        /* Section titles */
        .rc-tier-title {{
            font-size: 15px;
            font-weight: 800;
            color: {INK};
            border-bottom: 2px solid {INK};
            padding-bottom: 4px;
            margin: 10px 0 8px 0;
            letter-spacing: -0.01em;
        }}
        /* Cards & fixed heights to prevent layout jump */
        .rc-card {{
            border: 1px solid {INK};
            background: {SURFACE};
            padding: 12px 14px;
            border-radius: 2px;
        }}
        .rc-receipt-box {{
            border: 1px solid {INK};
            background: {SURFACE};
            padding: 10px 14px;
            min-height: 118px;
            display: flex;
            flex-direction: column;
            justify-content: center;
        }}
        .rc-receipt-locked {{
            border: 1px dashed {LOCKED};
            min-height: 92px;
            display: flex;
            align-items: center;
            justify-content: center;
            padding: 12px;
            text-align: center;
            font-weight: 700;
            font-size: 13.5px;
            color: {INK};
            background: repeating-linear-gradient(
                -45deg,
                #EEF0EB,
                #EEF0EB 8px,
                #E3E6DF 8px,
                #E3E6DF 16px
            );
        }}
        .rc-badge {{
            display: inline-block;
            border: 1px solid {INK};
            padding: 4px 10px;
            font-size: 13px;
            font-weight: 800;
            border-radius: 2px;
            white-space: nowrap;
        }}
        .rc-badge.review_normally {{ background: {ACCENT_BG}; color: {ACCENT}; border-color: {ACCENT}; }}
        .rc-badge.escalate {{ background: {WARN_BG}; color: {INK}; border-color: #B87A14; }}
        .rc-badge.unavailable {{ background: #ECEFF1; color: {INK}; border-style: dashed; }}
        .rc-badge.stop {{ background: {STOP_BG}; color: {STOP}; border-color: {STOP}; }}
        .rc-inspector-box {{
            border: 1px solid {INK};
            background: {SURFACE};
            padding: 12px 14px;
            min-height: 138px;
            font-size: 13.5px;
            line-height: 1.5;
        }}
        .rc-inspector-box.fail {{
            border-left: 5px solid {STOP};
            background: {STOP_BG};
        }}
        .rc-inspector-box.warn {{
            border-left: 5px solid {WARN};
            background: {WARN_BG};
        }}
        .rc-inspector-box.locked {{
            border-style: dashed;
            border-color: {LOCKED};
            background: #F0F2F4;
        }}
        .rc-col-head {{
            font-size: 12px;
            font-weight: 800;
            text-transform: uppercase;
            letter-spacing: 0.03em;
            color: {ACCENT};
            margin-bottom: 5px;
        }}
        .rc-trigger-line {{
            margin-top: 7px;
            padding: 5px 8px;
            border: 1px solid {INK};
            background: {BG};
            font-size: 12.5px;
            font-weight: 600;
        }}
        .rc-trigger-line.fail {{
            border-color: {STOP};
            color: {STOP};
            background: #FFFFFF;
        }}
        .rc-refusal-line {{
            margin-top: 6px;
            font-size: 13px;
            color: {INK};
        }}
        .rc-tier2-panel {{
            border: 1px solid {INK};
            background: {SURFACE};
            padding: 14px 16px;
            min-height: 140px;
        }}
        .rc-tier2-head {{
            font-size: 15px;
            font-weight: 800;
            color: {INK};
            margin-bottom: 6px;
        }}
        .rc-chart-badge {{
            display: inline-block;
            margin-top: 8px;
            padding: 3px 8px;
            font-size: 12px;
            font-weight: 700;
            border: 1px dashed #B87A14;
            background: {WARN_BG};
            color: {INK};
        }}
        /* Dual KPI Card */
        .rc-dual-kpi {{
            display: grid;
            grid-template-columns: 1fr 1fr;
            border: 1px solid {INK};
            background: {SURFACE};
            margin: 8px 0 10px 0;
        }}
        .rc-dual-left {{
            padding: 10px 14px;
            border-right: 1px solid {INK};
            border-left: 6px solid {ACCENT};
            background: {SURFACE};
            font-size: 13.5px;
        }}
        .rc-dual-right {{
            padding: 10px 14px;
            background: {WARN_BG};
            border-left: 4px dashed #B87A14;
            font-size: 13.5px;
        }}
        .rc-dual-label {{
            font-size: 12px;
            font-weight: 800;
            text-transform: uppercase;
            letter-spacing: 0.03em;
            margin-bottom: 4px;
        }}
        .rc-dual-left .rc-dual-label {{ color: {ACCENT}; }}
        .rc-dual-right .rc-dual-label {{ color: {INK}; }}
        /* Metric tiles & hatched N/A tile */
        .rc-metric-tile {{
            border: 1px solid {INK};
            background: {SURFACE};
            padding: 8px 10px;
            min-height: 70px;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
            margin-bottom: 8px;
        }}
        .rc-metric-tile.na {{
            border: 1px dashed {LOCKED};
            background: repeating-linear-gradient(
                -45deg,
                #EEF0EB,
                #EEF0EB 6px,
                #E3E6DF 6px,
                #E3E6DF 12px
            );
        }}
        .rc-metric-k {{
            font-size: 12px;
            font-weight: 700;
            color: {INK};
            opacity: 0.85;
        }}
        .rc-metric-v {{
            font-size: 15px;
            font-weight: 800;
            color: {INK};
            font-variant-numeric: tabular-nums;
            margin-top: 3px;
        }}
        /* QA-only monospace footer strip */
        .rc-qa-footer {{
            margin-top: 6px;
            padding: 5px 10px;
            border: 1px solid {INK};
            border-top: none;
            background: {INK};
            color: {BG};
            font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
            font-size: 12px;
            line-height: 1.4;
            word-break: break-word;
        }}
        .rc-qa-footer-standalone {{
            margin-top: 8px;
            padding: 7px 10px;
            border: 1px solid {INK};
            background: {INK};
            color: {BG};
            font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
            font-size: 12px;
            line-height: 1.45;
        }}
        /* Error card (fail-closed snapshot loader) */
        .rc-error-card {{
            border: 2px solid {STOP};
            background: {STOP_BG};
            color: {INK};
            padding: 18px 20px;
            margin-top: 20px;
            max-width: 760px;
        }}
        /* Responsive adjustments for laptop/projector */
        @media (max-width: 980px) {{
            .rc-dual-kpi {{ grid-template-columns: 1fr; }}
            .rc-dual-left {{ border-right: none; border-bottom: 1px solid {INK}; }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def _init_state(snapshot: Mapping[str, Any]) -> None:
    if "rc_role" not in st.session_state or st.session_state["rc_role"] not in ROLE_ORDER:
        st.session_state["rc_role"] = "leader"
    valid_ids = [c["scenario_id"] for c in snapshot["walkthrough_cases"]]
    if "rc_scenario_id" not in st.session_state or st.session_state["rc_scenario_id"] not in valid_ids:
        st.session_state["rc_scenario_id"] = DEFAULT_SCENARIO_ID
    if "rc_selected_step" not in st.session_state or st.session_state["rc_selected_step"] not in range(1, 7):
        st.session_state["rc_selected_step"] = DEFAULT_STEP
    if "rc_xai_tab" not in st.session_state or st.session_state["rc_xai_tab"] not in XAI_SECTION_ORDER:
        st.session_state["rc_xai_tab"] = DEFAULT_XAI_TAB
    valid_runs = [r["run_id"] for r in snapshot["sprint5_runs"]]
    if "rc_run_id" not in st.session_state or st.session_state["rc_run_id"] not in valid_runs:
        st.session_state["rc_run_id"] = DEFAULT_RUN_ID


def _pick_role_text(mapping: Mapping[str, Any], field_base: str, role: str) -> str:
    return str(mapping[f"{field_base}_plain" if role == "reviewer" else f"{field_base}_tech"])


def _render_xai_svg(
    case: Mapping[str, Any],
    step_labels: list[str],
    role: str,
    selected_step: int,
) -> None:
    """Display-only 6-step XAI flow SVG (pointer-events: none, seamless #F5F6F2)."""
    esc = html.escape
    box_w = 182
    gap = 18
    total_w = 6 * box_w + 5 * gap + 20
    box_h = 92
    y_top = 12

    parts: list[str] = [
        f'<!doctype html><html><head><meta charset="utf-8"><style>'
        f'html,body{{margin:0;padding:0;background:{BG};overflow:hidden;'
        f'font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;}}'
        f'</style></head><body>',
        f'<svg viewBox="0 0 {total_w} 118" width="100%" height="118" '
        f'xmlns="http://www.w3.org/2000/svg" style="display:block;pointer-events:none;background:{BG};">',
        '<defs>'
        f'<marker id="arrow-ink" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">'
        f'<path d="M0,0 L8,4 L0,8 Z" fill="{INK}"/></marker>'
        f'<marker id="arrow-lock" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">'
        f'<path d="M0,0 L8,4 L0,8 Z" fill="{LOCKED}"/></marker>'
        '</defs>',
    ]

    for idx, step in enumerate(case["steps"]):
        x = 10 + idx * (box_w + gap)
        status = step["status"]
        is_selected = step["step"] == selected_step

        if status == "fail":
            fill, stroke, dash, title_color, badge_text = STOP_BG, STOP, "", STOP, "CHẶN"
        elif status == "warn":
            fill, stroke, dash, title_color, badge_text = WARN_BG, "#B87A14", "", INK, "CẢNH BÁO"
        elif status == "locked":
            fill, stroke, dash, title_color, badge_text = "#EFF1F3", LOCKED, 'stroke-dasharray="5,4"', "#52606D", "KHÓA"
        else:
            fill, stroke, dash, title_color, badge_text = SURFACE, ACCENT, "", ACCENT, "ĐẠT"

        stroke_w = "2.6" if is_selected else "1.4"
        label_txt = step_labels[idx]
        short_txt = _pick_role_text(step, "short", role)

        parts.append(
            f'<rect x="{x}" y="{y_top}" width="{box_w}" height="{box_h}" rx="2" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{stroke_w}" {dash}/>'
        )
        # Top indicator bar
        if status != "locked":
            bar_color = STOP if status == "fail" else (WARN if status == "warn" else ACCENT)
            parts.append(f'<rect x="{x}" y="{y_top}" width="{box_w}" height="6" fill="{bar_color}"/>')
        else:
            # Padlock vector icon inside top-right corner
            lx, ly = x + box_w - 22, y_top + 12
            parts.append(
                f'<path d="M{lx+3},{ly+6} V{ly+3.5} a3.5,3.5 0 0 1 7,0 V{ly+6}" '
                f'fill="none" stroke="#52606D" stroke-width="1.5"/>'
                f'<rect x="{lx+1}" y="{ly+6}" width="11" height="8" rx="1" fill="#52606D"/>'
            )

        parts.append(
            f'<text x="{x+10}" y="{y_top+26}" font-size="12.5" font-weight="700" fill="{title_color}">'
            f'{esc(label_txt)}</text>'
        )
        parts.append(
            f'<text x="{x+10}" y="{y_top+53}" font-size="13.5" font-weight="800" fill="{INK if status != "locked" else "#52606D"}" '
            f'style="font-variant-numeric:tabular-nums;">{esc(short_txt)}</text>'
        )
        parts.append(
            f'<text x="{x+10}" y="{y_top+76}" font-size="11.5" font-weight="700" fill="{title_color}">'
            f'[{esc(badge_text)}]</text>'
        )
        if is_selected:
            parts.append(
                f'<polygon points="{x + box_w/2 - 7},{y_top + box_h + 1} '
                f'{x + box_w/2 + 7},{y_top + box_h + 1} '
                f'{x + box_w/2},{y_top + box_h + 11}" fill="{INK}"/>'
            )

        # Connector arrow to next box
        if idx < 5:
            next_status = case["steps"][idx + 1]["status"]
            ax1 = x + box_w + 1
            ax2 = x + box_w + gap - 2
            ay = y_top + box_h / 2
            if status in {"fail", "locked"} or next_status == "locked":
                parts.append(
                    f'<line x1="{ax1}" y1="{ay}" x2="{ax2}" y2="{ay}" '
                    f'stroke="{LOCKED}" stroke-width="1.5" stroke-dasharray="4,3" marker-end="url(#arrow-lock)"/>'
                )
            else:
                parts.append(
                    f'<line x1="{ax1}" y1="{ay}" x2="{ax2}" y2="{ay}" '
                    f'stroke="{INK}" stroke-width="1.8" marker-end="url(#arrow-ink)"/>'
                )

    parts.append("</svg></body></html>")
    components.html("".join(parts), height=122, scrolling=False)


def _render_receipt_chart(receipt: Mapping[str, Any], role: str) -> go.Figure:
    """Horizontal CQR 90% interval vs tau_width_80 reference line (mock/approved only)."""
    low = receipt["lower_usd"]
    pt = receipt["point_usd"]
    high = receipt["upper_usd"]
    tau = receipt["tau_width_80_usd"]
    width = receipt["uncapped_width_usd"]
    is_wide = width > tau
    bar_color = WARN if is_wide else ACCENT
    max_x = max(high, tau) * 1.16

    fig = go.Figure()
    # Reference band for tau width (anchored at lower_usd for direct visual comparison)
    tau_label = (
        f"Mức ưu tiên kiểm tra (≈${tau:,.0f})"
        if role == "reviewer"
        else f"tau_width_80 ≈ ${tau:,.0f}"
    )
    fig.add_trace(
        go.Scatter(
            x=[low, high],
            y=[0, 0],
            mode="lines",
            line=dict(color=bar_color, width=16),
            hoverinfo="text",
            text=[
                f"Cận dưới: ${low:,.0f} (USD 2020)",
                f"Cận trên: ${high:,.0f} (USD 2020)",
            ],
            showlegend=False,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[pt],
            y=[0],
            mode="markers+text",
            marker=dict(color=INK, size=12, symbol="diamond"),
            text=[f"${pt:,.0f}"],
            textposition="top center",
            textfont=dict(size=12, color=INK),
            hoverinfo="text",
            hovertext=f"Ước lượng điểm: ${pt:,.0f} · Độ rộng: ${width:,.0f}",
            showlegend=False,
        )
    )
    fig.add_vline(
        x=tau,
        line_dash="dash",
        line_color=STOP if is_wide else INK,
        line_width=2,
        annotation_text=tau_label,
        annotation_position="top right",
        annotation_font=dict(size=12, color=INK),
    )
    fig.update_layout(
        margin=dict(l=12, r=12, t=28, b=24),
        height=112,
        paper_bgcolor=SURFACE,
        plot_bgcolor=BG,
        font=dict(color=INK, size=12),
        xaxis=dict(
            range=[0, max_x],
            tickprefix="$",
            tickformat=",.0f",
            showgrid=True,
            gridcolor="#DDE2DA",
            fixedrange=True,
        ),
        yaxis=dict(visible=False, range=[-0.6, 0.75], fixedrange=True),
    )
    return fig


def _render_tier2_chart(section_key: str, role: str) -> go.Figure:
    """Conceptual illustrative charts only (no fabricated validation measurements)."""
    fig = go.Figure()
    if section_key == "rq1_uncertainty":
        cats = (
            ["Vùng đông hồ sơ", "Vùng trung bình", "Vùng ít hồ sơ"]
            if role == "reviewer"
            else ["Dense (đủ mẫu)", "Medium", "Sparse (<200 → fallback)"]
        )
        fig.add_trace(
            go.Bar(
                name="Mức chung" if role == "reviewer" else "Pooled (1 độ rộng chung)",
                x=cats,
                y=[1.0, 1.0, 1.0],
                marker_color=LOCKED,
                hovertemplate="%{x}: minh họa cơ chế<extra></extra>",
            )
        )
        fig.add_trace(
            go.Bar(
                name="Theo từng vùng" if role == "reviewer" else "Mondrian CQR (tách vùng)",
                x=cats,
                y=[0.72, 1.05, 1.38],
                marker_color=ACCENT,
                hovertemplate="%{x}: minh họa cơ chế<extra></extra>",
            )
        )
        y_title = "Độ rộng minh họa (tương đối)"
    elif section_key == "rq2_shap":
        seeds = [f"Lần {i}" for i in range(1, 7)] if role == "reviewer" else [f"Seed {i}" for i in range(1, 7)]
        fig.add_trace(
            go.Scatter(
                name="Thứ hạng giải thích (dao động)" if role == "reviewer" else "TreeSHAP rank (khái niệm)",
                x=seeds,
                y=[1, 4, 2, 5, 1, 3],
                mode="lines+markers",
                line=dict(color=STOP, width=2.5, dash="dot"),
                marker=dict(size=9),
            )
        )
        fig.add_trace(
            go.Scatter(
                name="Độ rộng khoảng dự báo (ổn định)" if role == "reviewer" else "CQR width signal (ổn định)",
                x=seeds,
                y=[2.1, 2.2, 2.0, 2.1, 2.2, 2.1],
                mode="lines+markers",
                line=dict(color=ACCENT, width=2.5),
                marker=dict(size=9),
            )
        )
        y_title = "Mức ổn định minh họa (khái niệm)"
    elif section_key == "models_and_features":
        labels = (
            ["Thống kê cơ bản", "+ Dữ liệu hồ sơ", "+ Thời tiết & vùng", "Mô hình kết hợp"]
            if role == "reviewer"
            else ["M0 Gamma GLM", "M1 OpenFEMA", "M2 +NOAA+SVI", "M3 Hybrid"]
        )
        vals = [1, 2, 3, 4]
        fig.add_trace(
            go.Bar(
                x=labels,
                y=vals,
                marker_color=[LOCKED, ACCENT, ACCENT, "#0E4257"],
                text=["Nền tảng", "Đầu vào FNOL", "Thêm ngữ cảnh", "Đóng băng"],
                textposition="outside",
                hovertemplate="%{x}<extra></extra>",
            )
        )
        y_title = "Cấp độ tích hợp dữ liệu"
    else:
        labels = (
            ["Tiếp tục xem", "Chuyển cấp trên", "Bỏ qua gợi ý", "Tự duyệt / Báo giá"]
            if role == "reviewer"
            else ["continue_review", "escalate", "override_ignore", "Approve/Deny/Quote"]
        )
        fig.add_trace(
            go.Bar(
                x=labels,
                y=[1, 1, 1, 1],
                marker_color=[ACCENT, WARN, ACCENT, STOP],
                text=["CHO PHÉP", "CHO PHÉP", "CHO PHÉP", "CẤM"],
                textposition="inside",
                textfont=dict(color="#FFFFFF", size=12),
                hovertemplate="%{x}<extra></extra>",
            )
        )
        y_title = "Trạng thái quyền trên UI"

    fig.update_layout(
        margin=dict(l=16, r=16, t=24, b=36),
        height=230,
        barmode="group",
        paper_bgcolor=SURFACE,
        plot_bgcolor=BG,
        font=dict(color=INK, size=12),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        yaxis=dict(
            title=y_title,
            showticklabels=False if section_key in {"models_and_features", "human_in_the_loop"} else True,
            gridcolor="#DDE2DA",
            fixedrange=True,
        ),
        xaxis=dict(fixedrange=True),
    )
    return fig


def _render_metric_tile(label: str, value: Any, not_measured_label: str, suffix: str = "") -> str:
    esc = html.escape
    if value is None:
        return (
            '<div class="rc-metric-tile na">'
            f'<div class="rc-metric-k">{esc(label)}</div>'
            f'<div class="rc-metric-v">{esc(not_measured_label)}</div>'
            "</div>"
        )
    if isinstance(value, float):
        txt = f"{value:,.3f}{suffix}" if value < 100 else f"{value:,.1f}{suffix}"
    else:
        txt = f"{value}{suffix}"
    return (
        '<div class="rc-metric-tile">'
        f'<div class="rc-metric-k">{esc(label)}</div>'
        f'<div class="rc-metric-v">{esc(txt)}</div>'
        "</div>"
    )


def _set_selected_step(step_num: int, snapshot: Mapping[str, Any]) -> None:
    st.session_state["rc_selected_step"] = step_num
    for role_key in ROLE_ORDER:
        widget_key = f"rc_step_picker_{role_key}"
        st.session_state[widget_key] = snapshot["roles_copy"][role_key]["step_labels"][step_num - 1]


def _render_header(snapshot: Mapping[str, Any], role: str, role_copy: Mapping[str, Any]) -> None:
    esc = html.escape
    meta = snapshot["meta"]
    gov = snapshot["governance"]
    cloud_links_html = "".join(
        f'<a class="rc-ext-link" href="{esc(link["url"])}" target="_blank" '
        f'rel="noopener noreferrer" title="{esc(link["tooltip"])}">{esc(link["label"])}</a>'
        for link in gov["cloud_links"]
    )
    banner_cls = "qa" if role == "qa" else ("reviewer" if role == "reviewer" else "")
    title_col, role_col, actions_col = st.columns([3.4, 2.8, 3.6], vertical_alignment="center")
    with title_col:
        st.markdown(
            f'<div class="rc-brand">{esc(meta["app_name"])}</div>'
            f'<div class="rc-role-banner {banner_cls}">{esc(role_copy["header_banner"])}</div>',
            unsafe_allow_html=True,
        )
    with role_col:
        role_label_map = {k: snapshot["roles_copy"][k]["label"] for k in ROLE_ORDER}
        label_to_role = {v: k for k, v in role_label_map.items()}

        def _sync_role_from_widget() -> None:
            picked = st.session_state.get("rc_role_widget")
            if picked in label_to_role:
                new_role = label_to_role[picked]
                st.session_state["rc_role"] = new_role
                st.session_state["_rc_last_synced_role"] = new_role
                st.session_state[f"rc_step_picker_{new_role}"] = snapshot["roles_copy"][new_role][
                    "step_labels"
                ][st.session_state["rc_selected_step"] - 1]

        expected_role_label = role_label_map[role]
        # Keep widget synced only if role changed externally (never override an in-flight widget click).
        if st.session_state.get("_rc_last_synced_role") != role or "rc_role_widget" not in st.session_state:
            st.session_state["rc_role_widget"] = expected_role_label
            st.session_state["_rc_last_synced_role"] = role

        st.segmented_control(
            "Góc nhìn",
            options=[role_label_map[k] for k in ROLE_ORDER],
            label_visibility="collapsed",
            key="rc_role_widget",
            on_change=_sync_role_from_widget,
        )
    with actions_col:
        link_c, pop_c = st.columns([1.4, 1.3], vertical_alignment="center")
        with link_c:
            st.markdown(f'<div class="rc-ext-links">{cloud_links_html}</div>', unsafe_allow_html=True)
        with pop_c:
            with st.popover("📄 Xem trước & Xuất Go/No-Go", use_container_width=True):
                st.markdown(
                    f"**Trạng thái:** `{meta['decision_status']}`  \n"
                    f"**Bản phát hành:** `{meta['release']}` · `inference=disabled`"
                )
                dod_rows = [
                    {
                        "#": idx,
                        "Hạng mục DoD": dod["item"],
                        "Trạng thái": (
                            "Sẵn sàng kỹ thuật"
                            if dod["status"] == "technical_ready"
                            else "PENDING OWNER/QA"
                        ),
                    }
                    for idx, dod in enumerate(gov["dod_items"], start=1)
                ]
                st.dataframe(dod_rows, use_container_width=True, hide_index=True, height=210)
                st.markdown("**Danh sách ô chờ ký (chưa ký):**")
                for item in gov["pending_approvals"]:
                    st.markdown(f"- ☐ {item}")
                html_bytes = render_gonogo_html(snapshot).encode("utf-8")
                md_bytes = render_gonogo_markdown(snapshot).encode("utf-8")
                d1, d2 = st.columns(2)
                with d1:
                    st.download_button(
                        "Tải .html (in A4)",
                        data=html_bytes,
                        file_name="raincheck_gonogo_packet.html",
                        mime="text/html",
                        use_container_width=True,
                        key="rc_dl_html",
                    )
                with d2:
                    st.download_button(
                        "Tải .md",
                        data=md_bytes,
                        file_name="raincheck_gonogo_packet.md",
                        mime="text/markdown",
                        use_container_width=True,
                        key="rc_dl_md",
                    )


def _render_tier1(snapshot: Mapping[str, Any], role: str, role_copy: Mapping[str, Any]) -> None:
    esc = html.escape
    cases = snapshot["walkthrough_cases"]
    st.markdown(f'<div class="rc-tier-title">{esc(role_copy["tier1_title"])}</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="rc-sim-banner">{esc(role_copy["sim_banner"])}</div>', unsafe_allow_html=True)

    # 5 native scenario buttons + small Reset button
    btn_cols = st.columns([1, 1, 1, 1, 1, 0.45])
    current_id = st.session_state["rc_scenario_id"]
    for idx, case in enumerate(cases):
        with btn_cols[idx]:
            is_active = case["scenario_id"] == current_id
            if st.button(
                role_copy["case_labels"][idx],
                key=f"rc_case_btn_{case['scenario_id']}",
                type="primary" if is_active else "secondary",
                use_container_width=True,
            ):
                st.session_state["rc_scenario_id"] = case["scenario_id"]
                _set_selected_step(case["failed_step"] or DEFAULT_STEP, snapshot)
                st.rerun()
    with btn_cols[5]:
        if st.button("Đặt lại", key="rc_reset_btn", use_container_width=True):
            st.session_state["rc_scenario_id"] = DEFAULT_SCENARIO_ID
            _set_selected_step(DEFAULT_STEP, snapshot)
            st.rerun()

    active_case = next(c for c in cases if c["scenario_id"] == st.session_state["rc_scenario_id"])
    is_mock = active_case["data_origin"] == "illustrative_mock"
    ribbon_text = role_copy["mock_ribbon"] if is_mock else role_copy["real_ribbon"]
    ribbon_cls = "mock" if is_mock else "real"
    st.markdown(f'<div class="rc-origin-ribbon {ribbon_cls}">{esc(ribbon_text)}</div>', unsafe_allow_html=True)

    # Decision Receipt (interval axis iff illustrative_mock; locked hatched box for real Sprint 5 contracts)
    d_key = active_case["decision_key"]
    d_label = role_copy["decision_labels"][d_key]
    reason_text = _pick_role_text(active_case, "reason", role)
    left_r, right_r = st.columns([2.2, 1.3], vertical_alignment="center")
    with left_r:
        if is_mock and active_case["receipt"] is not None:
            fig = _render_receipt_chart(active_case["receipt"], role)
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
        else:
            st.markdown(
                f'<div class="rc-receipt-locked">{esc(role_copy["receipt_empty"])}</div>',
                unsafe_allow_html=True,
            )
    with right_r:
        tier_line = ""
        if is_mock and active_case["receipt"] is not None:
            tier_val = _pick_role_text(active_case["receipt"], "county_tier", role)
            width_val = active_case["receipt"]["uncapped_width_usd"]
            tier_line = (
                f'<div style="font-size:12.5px;margin-top:6px;font-weight:600;">'
                f'{esc(tier_val)} · Độ rộng: <strong>${width_val:,.0f}</strong></div>'
            )
        st.markdown(
            '<div class="rc-receipt-box">'
            f'<div><span class="rc-badge {esc(d_key)}">{esc(d_label)}</span></div>'
            f'<div style="margin-top:7px;font-size:13.5px;line-height:1.4;">{esc(reason_text)}</div>'
            f'{tier_line}'
            "</div>",
            unsafe_allow_html=True,
        )

    # 6-step XAI Flow SVG (display-only, pointer-events: none)
    _render_xai_svg(active_case, role_copy["step_labels"], role, st.session_state["rc_selected_step"])

    # 6-step native Inspector control
    step_labels = role_copy["step_labels"]
    step_map = {lbl: idx + 1 for idx, lbl in enumerate(step_labels)}
    step_widget_key = f"rc_step_picker_{role}"
    expected_step_lbl = step_labels[st.session_state["rc_selected_step"] - 1]
    if step_widget_key not in st.session_state:
        st.session_state[step_widget_key] = expected_step_lbl
    chosen_step_lbl = st.segmented_control(
        "Chọn bước giải thích",
        options=step_labels,
        label_visibility="collapsed",
        key=step_widget_key,
    )
    if chosen_step_lbl is not None and step_map[chosen_step_lbl] != st.session_state["rc_selected_step"]:
        _set_selected_step(step_map[chosen_step_lbl], snapshot)
        st.rerun()

    step_obj = active_case["steps"][st.session_state["rc_selected_step"] - 1]
    box_cls = step_obj["status"] if step_obj["status"] in {"fail", "warn", "locked"} else ""
    trigger_text = _pick_role_text(active_case, "trigger_field", role)
    refusal_text = _pick_role_text(active_case, "refusal_summary", role)
    what_text = _pick_role_text(step_obj, "what", role)
    why_text = _pick_role_text(step_obj, "why", role)
    trig_cls = "fail" if active_case["failed_step"] is not None else ""
    refusal_heading = "Hệ thống từ chối làm gì:" if role != "reviewer" else "Hệ thống giữ nguyên tắc:"

    i_left, i_right = st.columns(2)
    with i_left:
        st.markdown(
            f'<div class="rc-inspector-box {box_cls}">'
            f'<div class="rc-col-head">{esc(role_copy["left_col_title"])}</div>'
            f'<div>{esc(what_text)}</div>'
            f'<div class="rc-trigger-line {trig_cls}">{esc(trigger_text)}</div>'
            f'<div class="rc-refusal-line"><strong>{esc(refusal_heading)}</strong> {esc(refusal_text)}</div>'
            "</div>",
            unsafe_allow_html=True,
        )
    with i_right:
        st.markdown(
            f'<div class="rc-inspector-box {box_cls}">'
            f'<div class="rc-col-head">{esc(role_copy["right_col_title"])}</div>'
            f'<div>{esc(why_text)}</div>'
            "</div>",
            unsafe_allow_html=True,
        )

    if role == "qa":
        meta = snapshot["meta"]
        st.markdown(
            f'<div class="rc-qa-footer">'
            f'step={step_obj["step"]} · data_origin={esc(active_case["data_origin"])} · '
            f'maturity_days={meta["maturity_days"]} · n_min_stratum={meta["n_min_stratum"]} · '
            f'{esc(step_obj["qa_footer"])}'
            "</div>",
            unsafe_allow_html=True,
        )


def _render_tier2(snapshot: Mapping[str, Any], role: str, role_copy: Mapping[str, Any]) -> None:
    esc = html.escape
    st.markdown(f'<div class="rc-tier-title">{esc(role_copy["tier2_title"])}</div>', unsafe_allow_html=True)

    tab_cols = st.columns(4)
    current_tab = st.session_state["rc_xai_tab"]
    for idx, sec_key in enumerate(XAI_SECTION_ORDER):
        with tab_cols[idx]:
            if st.button(
                role_copy["xai_tab_labels"][idx],
                key=f"rc_xai_btn_{sec_key}",
                type="primary" if sec_key == current_tab else "secondary",
                use_container_width=True,
            ):
                st.session_state["rc_xai_tab"] = sec_key
                st.rerun()

    sec = snapshot["xai_sections"][st.session_state["rc_xai_tab"]]
    sec_title = _pick_role_text(sec, "title", role)
    sec_summary = _pick_role_text(sec, "summary", role)
    badge_txt = (
        "Hình minh họa cơ chế — số liệu chi tiết đang chờ phê duyệt"
        if role == "reviewer"
        else sec["chart_badge"]
    )

    p_left, p_right = st.columns([1.15, 1.35], vertical_alignment="center")
    with p_left:
        highlight = ""
        if st.session_state["rc_xai_tab"] == "rq2_shap":
            hl_txt = (
                "Quyết định chính: Không dùng chỉ số giải thích dao động để sắp xếp hồ sơ."
                if role == "reviewer"
                else "Quyết định khoa học: SHAP weight = 0 · Chỉ giữ độ rộng CQR chưa cắt trần (tau_width_80 ≈ $149,729, USD 2020) ở trạng thái đóng băng."
            )
            highlight = (
                f'<div style="margin-top:10px;padding:7px 9px;border:1px solid {INK};'
                f'background:{WARN_BG};font-size:13px;font-weight:700;">{esc(hl_txt)}</div>'
            )
        elif st.session_state["rc_xai_tab"] == "human_in_the_loop":
            hl_txt = (
                "3 thao tác duy nhất: Tiếp tục xem · Chuyển cấp trên · Bỏ qua gợi ý."
                if role == "reviewer"
                else "3 thao tác duy nhất: continue_review · escalate · override_ignore_suggestion. Không có nút Duyệt chi / Từ chối / Báo giá."
            )
            highlight = (
                f'<div style="margin-top:10px;padding:7px 9px;border:1px solid {INK};'
                f'background:{ACCENT_BG};font-size:13px;font-weight:700;">{esc(hl_txt)}</div>'
            )

        st.markdown(
            '<div class="rc-tier2-panel">'
            f'<div class="rc-tier2-head">{esc(sec_title)}</div>'
            f'<div style="font-size:13.5px;line-height:1.55;">{esc(sec_summary)}</div>'
            f'{highlight}'
            f'<div class="rc-chart-badge">{esc(badge_txt)}</div>'
            "</div>",
            unsafe_allow_html=True,
        )
    with p_right:
        fig = _render_tier2_chart(st.session_state["rc_xai_tab"], role)
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

    if role == "qa":
        meta = snapshot["meta"]
        st.markdown(
            f'<div class="rc-qa-footer">'
            f'section={esc(st.session_state["rc_xai_tab"])} · rq2_positive={meta["rq2_positive"]} · '
            f'shap_weight={meta["shap_weight"]:.1f} · validation_metrics=null (locked until approved)'
            "</div>",
            unsafe_allow_html=True,
        )


def _render_tier3(snapshot: Mapping[str, Any], role: str, role_copy: Mapping[str, Any]) -> None:
    esc = html.escape
    runs = snapshot["sprint5_runs"]
    st.markdown(f'<div class="rc-tier-title">{esc(role_copy["tier3_title"])}</div>', unsafe_allow_html=True)

    # 5-stop horizontal Timeline (select 1 run at a time, NEVER sum)
    t_cols = st.columns(5)
    current_run_id = st.session_state["rc_run_id"]
    for idx, run in enumerate(runs):
        with t_cols[idx]:
            if role == "reviewer":
                rc = REVIEWER_RUN_COPY[run["run_id"]]
                btn_lbl = f"{idx+1}. {rc['label']}\n{rc['short_meta']}"
            else:
                btn_lbl = f"{idx+1}. {run['label']}\n{run['short_meta']}"
            if st.button(
                btn_lbl,
                key=f"rc_run_btn_{run['run_id']}",
                type="primary" if run["run_id"] == current_run_id else "secondary",
                use_container_width=True,
            ):
                st.session_state["rc_run_id"] = run["run_id"]
                st.rerun()

    active_run = next(r for r in runs if r["run_id"] == st.session_state["rc_run_id"])
    if role == "reviewer":
        rc = REVIEWER_RUN_COPY[active_run["run_id"]]
        proven_txt = rc["proven_left"]
        unproven_txt = rc["unproven_right"]
        env_txt = rc["env"]
        forb_txt = rc["forbidden_accepted"]
    else:
        proven_txt = active_run["proven_left"]
        unproven_txt = active_run["unproven_right"]
        env_txt = active_run["env"]
        forb_txt = active_run["metrics"]["forbidden_accepted"]

    if active_run["warning_banner"]:
        st.markdown(
            f'<div class="rc-cloud-warn">⚠ {esc(active_run["warning_banner"])}</div>',
            unsafe_allow_html=True,
        )

    # Dual KPI Card (left #145A75 Proven, right pale amber dashed Unproven)
    st.markdown(
        '<div class="rc-dual-kpi">'
        '<div class="rc-dual-left">'
        f'<div class="rc-dual-label">{esc(role_copy["proven_label"])}</div>'
        f'<div>{esc(proven_txt)}</div>'
        "</div>"
        '<div class="rc-dual-right">'
        f'<div class="rc-dual-label">{esc(role_copy["unproven_label"])}</div>'
        f'<div>{esc(unproven_txt)}</div>'
        "</div>"
        "</div>",
        unsafe_allow_html=True,
    )

    m = active_run["metrics"]
    na_lbl = role_copy["not_measured_label"]
    row1 = st.columns(4)
    row2 = st.columns(4)
    if role == "reviewer":
        tiles_r1 = [
            ("Tỷ lệ hoàn tất", m["completion_rate"], ""),
            ("Hồ sơ lỗi lọt qua", forb_txt, ""),
            ("Tốc độ xử lý điển hình", m["latency_p50_ms"], " ms"),
            ("Thời gian xem trung vị", m["review_duration_p50_ms"], " ms"),
        ]
        tiles_r2 = [
            ("Tỷ lệ phản hồi góp ý", m["feedback_response_rate"], ""),
            ("Tỷ lệ chuyển cấp trên", m["escalation_rate"], ""),
            ("Tỷ lệ bỏ qua gợi ý", m["override_rate"], ""),
            ("Môi trường chạy thử", env_txt, ""),
        ]
    else:
        tiles_r1 = [
            ("Tỷ lệ hoàn tất", m["completion_rate"], ""),
            ("Trường cấm được nhận", forb_txt, ""),
            ("Latency p50", m["latency_p50_ms"], " ms"),
            ("Latency p95", m["latency_p95_ms"], " ms"),
        ]
        tiles_r2 = [
            ("Review duration p50", m["review_duration_p50_ms"], " ms"),
            ("Feedback response", m["feedback_response_rate"], ""),
            ("Override rate", m["override_rate"], ""),
            ("Intervention rate", m["intervention_rate"], ""),
        ]

    for col, (lbl, val, sfx) in zip(row1, tiles_r1):
        with col:
            st.markdown(_render_metric_tile(lbl, val, na_lbl, sfx), unsafe_allow_html=True)
    for col, (lbl, val, sfx) in zip(row2, tiles_r2):
        with col:
            st.markdown(_render_metric_tile(lbl, val, na_lbl, sfx), unsafe_allow_html=True)

    # QA-only monospace footer strip (hidden in Leader & Reviewer modes)
    if role == "qa":
        suites = snapshot["test_suites"]
        mac = suites["macos_latest"]
        colab = suites["colab_linux"]
        gov = snapshot["governance"]
        st.markdown(
            '<div class="rc-qa-footer-standalone">'
            f'run_id={esc(active_run["run_id"])} · env={esc(env_txt)} · perm_guard=os.fchmod(0600)/Win-owner-ACL<br>'
            f'pytest ({esc(mac["env"])}): {mac["passed"]} passed, {mac["skipped"]} skipped, {mac["failed"]} failed '
            f'({esc(mac["breakdown"])}) | đối chiếu {esc(colab["env"])} ({esc(colab["commit"])}): '
            f'{colab["passed"]}/{colab["skipped"]}/{colab["failed"]}<br>'
            f'ownership: {esc(gov["ownership"])}'
            "</div>",
            unsafe_allow_html=True,
        )


def main() -> None:
    st.set_page_config(
        page_title="RainCheck Control Room",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    _inject_css()

    try:
        snapshot = _get_snapshot()
    except ControlRoomDataError as exc:
        st.markdown(
            '<div class="rc-error-card">'
            '<div style="font-size:18px;font-weight:800;color:#B83A3A;">Không thể mở RainCheck Control Room (Fail-closed)</div>'
            f'<div style="margin-top:8px;font-size:14px;">Dữ liệu snapshot tĩnh không vượt qua kiểm tra schema/allowlist: <code>{html.escape(exc.code)}</code></div>'
            f'<div style="margin-top:6px;font-size:13px;">{html.escape(str(exc))}</div>'
            "</div>",
            unsafe_allow_html=True,
        )
        return

    _init_state(snapshot)
    role = st.session_state["rc_role"]
    role_copy = snapshot["roles_copy"][role]

    _render_header(snapshot, role, role_copy)
    _render_tier1(snapshot, role, role_copy)
    _render_tier2(snapshot, role, role_copy)
    _render_tier3(snapshot, role, role_copy)


if __name__ == "__main__":
    main()
