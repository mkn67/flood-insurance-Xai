"""Single-page, read-only S4.4 Audit Explorer."""

from __future__ import annotations

import sys
from html import escape
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.audit_data import (  # noqa: E402
    STRATEGIES, RISK_METRICS, DemoDataError, available_risk, bundle_fingerprint,
    claim_decision, load_demo, risk_rows, routing_counts,
)

DEMO_DIR = PROJECT_ROOT / "output/phase4_selective/demo_ready"
NAVY = "#102B46"
TEAL = "#0D9488"
ORANGE = "#D97706"
PLOT_COLORS = [TEAL, NAVY, "#4773A5", "#7B61A8", ORANGE, "#64748B"]
PAGE_CSS = """<style>
  .stApp {background:#F7FAFC; color:#102B46;}
  .block-container {max-width:1380px; padding-top:1.35rem; padding-bottom:2.5rem;}
  h1,h2,h3,h4 {color:#102B46 !important; letter-spacing:-.025em;}
  h2 {font-size:1.34rem !important; margin-top:.2rem !important;}
  p,li {line-height:1.55;}
  [data-testid="stMetric"] {background:#FFFFFF; border:1px solid #DAE4EC; border-radius:12px; padding:.72rem .95rem; min-height:96px; box-shadow:0 2px 10px rgba(16,43,70,.035);}
  [data-testid="stMetricLabel"] {color:#526779; font-size:.84rem; font-weight:650;}
  [data-testid="stMetricValue"] {color:#102B46; font-size:1.65rem; font-weight:700;}
  [data-testid="stCaptionContainer"] {color:#435B6F !important;}
  .hero {background:#102B46; color:#FFFFFF; padding:1.5rem 1.9rem; border-radius:16px; margin-bottom:1rem; border-left:6px solid #0D9488;}
  .hero-top {display:flex; justify-content:space-between; align-items:flex-start; gap:1rem; margin-bottom:.85rem;}
  .hero .brand {font-size:.77rem; font-weight:800; letter-spacing:.15em; color:#BCECE6;}
  .team {text-align:right; flex-shrink:0;}
  .team-name {font-size:1rem; line-height:1.2; color:#FFFFFF; font-weight:800; letter-spacing:.06em;}
  .team-slogan {font-size:.81rem; color:#80E3DA; font-weight:650; margin-top:.2rem;}
  .hero h1 {font-size:2rem; line-height:1.12; color:#FFFFFF !important; margin:0 0 .42rem 0;}
  .hero p {color:#D8E6EF; font-size:.98rem; margin:0;}
  .section-kicker {color:#0D9488; font-size:.77rem; font-weight:800; letter-spacing:.13em; text-transform:uppercase; margin:0 0 .18rem 0;}
  .section-head {border-top:1px solid #DCE6ED; padding-top:1.3rem; margin-top:1.5rem;}
  .status-line {background:#EAF4F3; border:1px solid #BEDFD9; border-radius:10px; padding:.75rem 1rem; color:#102B46; font-size:.92rem; margin:.55rem 0 1rem;}
  .empty-state {background:#FFFFFF; border:1px dashed #AFC6D1; border-radius:12px; padding:1.25rem 1.4rem; color:#435B6F; margin:.55rem 0 1rem;}
  .empty-state strong {display:block; color:#102B46; font-size:1rem; margin-bottom:.2rem;}
  .empty-state code {color:#0D746D; background:#EDF7F6; padding:.1rem .35rem; border-radius:4px;}
  .decision {border-radius:10px; padding:.8rem 1rem; margin:.35rem 0 .9rem; font-weight:700;}
  .decision.accept {background:#E5F5F1; color:#086F65; border-left:5px solid #0D9488;}
  .decision.escalate {background:#FFF3E3; color:#9A5605; border-left:5px solid #D97706;}
  .footer {border-top:1px solid #DCE6ED; margin-top:1.9rem; padding-top:1rem; color:#435B6F; font-size:.81rem;}
  @media(max-width:800px) {.hero {padding:1.3rem;} .hero h1 {font-size:1.5rem;} .hero-top {flex-direction:column; gap:.55rem;} .team {text-align:left;} .block-container {padding-left:1rem; padding-right:1rem;}}
</style>"""


@st.cache_data(show_spinner=False)
def _cached_bundle(folder: str, fingerprint: tuple[str, ...]):
    return load_demo(Path(folder))


def _percent(value) -> str:
    return "—" if pd.isna(value) else f"{value:.1%}"


def _usd(value) -> str:
    return "—" if pd.isna(value) else f"${value:,.0f}"


def _table(frame: pd.DataFrame, columns: dict[str, str]):
    shown = frame[list(columns)].rename(columns=columns).copy()
    shown = shown.astype(object).where(pd.notna(shown), "—")
    st.dataframe(shown, hide_index=True, width="stretch", height=min(42 + len(shown) * 35, 420))


def _section(number: str, title: str, subtitle: str) -> None:
    st.markdown(f'<div class="section-head"><div class="section-kicker">{number} / RESEARCH VIEW</div></div>', unsafe_allow_html=True)
    st.subheader(title)
    st.caption(subtitle)


def _empty(title: str, detail: str, artifact: str) -> None:
    st.markdown(f'<div class="empty-state"><strong>{title}</strong>{detail}<br><small>Nguồn đang chờ: <code>{artifact}</code></small></div>', unsafe_allow_html=True)


def _style_plot(fig: go.Figure, height: int = 340) -> go.Figure:
    fig.update_layout(template="plotly_white", paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF",
                      font=dict(color=NAVY, family="Arial, sans-serif", size=12),
                      margin=dict(l=20, r=20, t=30, b=25), height=height,
                      legend=dict(orientation="h", y=-.22, x=0),
                      xaxis=dict(showgrid=True, gridcolor="#E7EEF2", zeroline=False),
                      yaxis=dict(showgrid=True, gridcolor="#E7EEF2", zeroline=False))
    return fig


def render(demo_dir: Path = DEMO_DIR) -> None:
    st.set_page_config(page_title="Flood Insurance — Audit Explorer", layout="wide")
    st.markdown(PAGE_CSS, unsafe_allow_html=True)
    st.markdown('<div class="hero"><div class="hero-top"><div class="brand">HUTECH GOT IT TALENT · RESEARCH DEMO</div>'
                '<div class="team"><div class="team-name">NHÓM KMN</div>'
                '<div class="team-slogan">Kiến Tạo – Mạnh Mẽ – Nâng Tầm</div></div></div>'
                '<h1>Flood Insurance — Audit Explorer</h1>'
                '<p>Conditional Loss Prediction &amp; Model Reliability</p></div>', unsafe_allow_html=True)

    try:
        metadata, tables = _cached_bundle(str(demo_dir), bundle_fingerprint(demo_dir))
    except DemoDataError as exc:
        st.error(f"Bộ dữ liệu demo chưa hợp lệ: {exc}")
        st.info("Cần xuất lại bộ demo từ artifact đã xác minh. Không có kết quả nghiên cứu nào được hiển thị.")
        return

    claims = tables["claim_audit"]
    risk = tables["risk_coverage"]
    coverage = tables["conformal_coverage"]
    sources = metadata["sources"]
    release = metadata.get("release", {})
    formal = metadata["mode"] == "formal"
    dual_allowed = formal and release.get("rq2_resolved") is True and release.get("retain_shap_in_routing") is True
    split_names = sorted({str(v.get("split")) for v in sources.values() if v.get("split")})
    st.markdown(f'<div class="status-line"><strong>Trạng thái nghiên cứu: {escape(metadata["mode"].upper())}</strong>'
                f' &nbsp;·&nbsp; Split: {escape(", ".join(split_names) if split_names else "chưa có dữ liệu")}'
                f' &nbsp;·&nbsp; Nguồn xác minh: {len(sources)}'
                f' &nbsp;·&nbsp; Lấy mẫu: {escape(str(metadata.get("sampling", "không rõ")))}</div>', unsafe_allow_html=True)
    if not formal:
        st.warning("PRE-TEST · Test vẫn khóa. Gate 3 và artifact nghiên cứu chưa đủ điều kiện cho kết luận chính thức.")
    with st.expander("Provenance và phạm vi dữ liệu"):
        if sources:
            _table(pd.DataFrame([{"source": key, **value} for key, value in sources.items()]),
                   {"source": "Nguồn", "path": "Đường dẫn", "sha256": "SHA-256", "split": "Split", "evaluation_role": "Vai trò"})
        else:
            st.write("Chưa có artifact nguồn đã được xác minh.")
        st.caption("Bảng demo được đọc từ output/phase4_selective/demo_ready/; các file đã được đối chiếu hash và schema.")

    st.markdown('<div class="section-head"><div class="section-kicker">CONTROL / SELECTIVE TRIAGE</div></div>', unsafe_allow_html=True)
    st.subheader("Automation Rate")
    st.caption("Tỷ lệ hồ sơ mục tiêu được tự động phân luồng theo mức độ tin cậy đã xếp hạng trước.")
    rate_pct = st.slider("Automation Rate mục tiêu", min_value=60, max_value=85, value=80, step=5, format="%d%%")
    rate = rate_pct / 100
    visible_risk = available_risk(risk, dual_allowed=dual_allowed)
    strategies = [name for name in STRATEGIES if name in set(visible_risk.strategy)]
    strategy = st.selectbox("Chiến lược để xem KPI", strategies, index=0) if strategies else None
    claim_ranking = sources.get("claim_audit", {}).get("ranking_strategy") if not claims.empty else None
    counts = routing_counts(claims, rate)
    selected = risk_rows(visible_risk, rate, strategy, dual_allowed=dual_allowed) if strategy else visible_risk.iloc[0:0]
    metric_row = selected.iloc[0] if len(selected) == 1 else None
    if len(selected) > 1:
        st.error("Có nhiều metric cho cùng chiến lược/mức automation; cần sửa artifact S4.2.")
    kpis = st.columns(3)
    kpis[0].metric("Auto-accept · full population", f"{counts['auto_accept']:,}" if counts else "—")
    kpis[1].metric("Escalate · expert review", f"{counts['escalate']:,}" if counts else "—")
    kpis[2].metric("Actual automation rate", _percent(counts["actual_rate"]) if counts else "—")
    kpis = st.columns(3)
    kpis[0].metric("WAPE", _percent(metric_row.wape_ratio) if metric_row is not None else "—")
    kpis[1].metric("Serious Share Error", _percent(metric_row.serious_share_error_ratio) if metric_row is not None else "—")
    kpis[2].metric("SER", _percent(metric_row.ser_ratio) if metric_row is not None else "—")
    st.caption(f"Target rate: {rate_pct}%. Actual rate lấy từ số rank toàn tập; metric chỉ hiển thị khi có đúng mức đã lưu. Auto-accept là mô phỏng triage, không phải quyết định phê duyệt bảo hiểm hay chi trả.")
    if claim_ranking:
        st.caption(f"KPI routing và tra cứu hồ sơ dùng rank: {claim_ranking}."
                   + (f" Bảng risk đang chọn chiến lược {strategy}; không suy diễn quyết định hồ sơ theo chiến lược này." if strategy and strategy != claim_ranking else ""))
    if counts and counts["sampled_rows"] < counts["auto_accept"] + counts["escalate"]:
        st.caption(f"Bảng tra cứu chỉ chứa {counts['sampled_rows']:,} hồ sơ mẫu; KPI routing dùng {counts['auto_accept'] + counts['escalate']:,} rank toàn tập.")

    _section("01", "Risk–Coverage Analysis", "Sai số của nhóm Auto-accept tại từng mức automation; các đường chỉ xuất hiện khi có kết quả S4.2 hợp lệ.")
    if visible_risk.empty:
        _empty("Chưa có đường Risk–Coverage", "S4.2 chưa cung cấp bảng chiến lược và risk đã xác minh. Không vẽ đường khi thiếu dữ liệu.", "risk_coverage.parquet")
    else:
        y_label = st.selectbox("Risk metric", list(RISK_METRICS))
        metric = RISK_METRICS[y_label]
        plot_data = visible_risk.dropna(subset=[metric]).copy()
        if plot_data.empty:
            _empty("Chưa có risk metric hợp lệ", f"Bảng hiện tại chưa có {y_label} ở các mức automation đã lưu.", "risk_coverage.parquet")
        else:
            fig = px.line(plot_data, x="automation_rate", y=metric, color="strategy", markers=True,
                          category_orders={"strategy": list(STRATEGIES)},
                          color_discrete_sequence=PLOT_COLORS,
                          labels={"automation_rate": "Automation Rate / selective coverage", metric: y_label, "strategy": "Chiến lược"})
            fig.add_vline(x=rate, line_dash="dash", line_color=ORANGE, annotation_text=f"{rate_pct}%")
            fig.update_layout(legend_title_text="Chiến lược", yaxis_tickformat=".0%", xaxis_tickformat=".0%")
            st.plotly_chart(_style_plot(fig, 380), width="stretch")
            st.caption("Oracle-Error và Oracle-Serious là benchmark hậu nghiệm, không phải chiến lược triển khai. Automation coverage khác conformal coverage.")
            paurc = metadata.get("paurc")
            if formal and isinstance(paurc, dict) and paurc:
                st.write("pAURC đã phê duyệt:", paurc)

    _section("02", "Conformal Reliability", "Độ phủ thực nghiệm của khoảng dự báo; mục tiêu danh nghĩa 90%.")
    st.caption("Coverage dùng khoảng đã cắt hạn mức đúng quy tắc; ranking reliability dùng độ rộng USD chưa cắt.")
    if coverage.empty:
        _empty("Chưa có bảng độ phủ Conformal", "Đang chờ kết quả đánh giá đã xác minh. Diagnostic calibration không được trình bày như bằng chứng RQ1.", "conformal_coverage.parquet")
    else:
        shown = coverage.copy()
        shown["coverage_gap"] = shown.coverage_ratio - 0.90
        shown = shown.loc[shown.county_tier.isin(["ALL", "Dense", "Moderate", "Sparse"])]
        if shown.empty:
            _empty("Chưa có tier để hiển thị", "Bảng coverage không chứa ALL, Dense, Moderate hoặc Sparse.", "conformal_coverage.parquet")
        else:
            for col in ("coverage_ratio", "coverage_gap", "ci_lower_ratio", "ci_upper_ratio"):
                shown[col] = shown[col].map(_percent)
            for col in ("mean_width_usd_2020", "median_width_usd_2020"):
                shown[col] = shown[col].map(_usd)
            _table(shown, {"method": "Phương pháp", "county_tier": "Tier", "n": "N", "coverage_ratio": "Empirical coverage",
                           "coverage_gap": "Coverage gap", "mean_width_usd_2020": "Mean width (USD 2020)",
                           "median_width_usd_2020": "Median width (USD 2020)", "ci_lower_ratio": "CI lower", "ci_upper_ratio": "CI upper"})
        st.caption("CI chỉ hiển thị khi artifact cung cấp; bảng diagnostic không được diễn giải thành kết luận RQ1.")

    _section("03", "Ablation Study", "So sánh các cấp mô hình và bất định theo cấu trúc đã đăng ký; ô thiếu dữ liệu giữ nguyên dấu —.")
    st.markdown("#### Model Ladder · M0–M3")
    model = tables["model_ladder"]
    model_display = model.copy()
    model_display["wape_ratio"] = model_display.wape_ratio.map(_percent)
    model_display["serious_mae_usd_2020"] = model_display.serious_mae_usd_2020.map(_usd)
    model_display["ser_ratio"] = model_display.ser_ratio.map(_percent)
    _table(model_display, {"model": "Model", "name": "Cấu trúc", "status": "Trạng thái", "wape_ratio": "WAPE",
                           "serious_mae_usd_2020": "Serious MAE · USD 2020", "ser_ratio": "SER", "reason": "Ghi chú / lý do thiếu"})
    st.caption("WAPE đo tổng sai số tuyệt đối so với tổng loss; Serious MAE chỉ tính các hồ sơ có tổn thất thực tế ≥ Q90 Train. SER là tỷ lệ hồ sơ Serious có sai lệch tương đối >50% theo định nghĩa triển khai của dự án.")
    available = model.loc[model.wape_ratio.notna()]
    if len(available) >= 2:
        fig = px.bar(available, x="model", y="wape_ratio", color="model", color_discrete_sequence=PLOT_COLORS,
                     labels={"wape_ratio": "WAPE", "model": "Model"})
        fig.update_layout(showlegend=False, yaxis_tickformat=".0%")
        st.plotly_chart(_style_plot(fig, 290), width="stretch")
    st.markdown("#### Uncertainty Ladder · V0–V4")
    uncertainty = tables["uncertainty_ladder"]
    uncertainty_display = uncertainty.copy()
    uncertainty_display["coverage_ratio"] = uncertainty_display.coverage_ratio.map(_percent)
    uncertainty_display["mean_width_usd_2020"] = uncertainty_display.mean_width_usd_2020.map(_usd)
    _table(uncertainty_display, {"method": "Method", "name": "Cấu trúc", "status": "Trạng thái",
                                 "coverage_ratio": "Coverage", "mean_width_usd_2020": "Mean width · USD 2020", "reason": "Ghi chú / lý do thiếu"})
    available = uncertainty.loc[uncertainty.coverage_ratio.notna()]
    if len(available) >= 2:
        fig = px.bar(available, x="method", y="coverage_ratio", color="method", color_discrete_sequence=PLOT_COLORS,
                     labels={"coverage_ratio": "Coverage", "method": "Method"})
        fig.update_layout(showlegend=False, yaxis_tickformat=".0%")
        st.plotly_chart(_style_plot(fig, 290), width="stretch")

    _section("04", "Individual Claim Audit", "Tra cứu hồ sơ mẫu và kiểm tra quyết định routing theo rank của toàn bộ tập đánh giá.")
    if claims.empty:
        _empty("Chưa có hồ sơ để kiểm tra", "Tra cứu mở khi exporter nhận bảng claim với ID duy nhất và rank toàn tập hợp lệ.", "claim_audit.parquet")
    else:
        claim_id = st.selectbox("Claim ID", sorted(claims.id.astype(str).tolist()))
        row = claims.loc[claims.id.astype(str).eq(claim_id)].iloc[0]
        decision = claim_decision(row, rate)
        decision_class = "escalate" if decision == "Escalate" else "accept"
        st.markdown(f'<div class="decision {decision_class}">{decision} · Tier: {escape(str(row.county_tier))} · Rank toàn tập: {int(row.reliability_rank_full):,}/{int(row.n_ranked_full):,}</div>', unsafe_allow_html=True)
        st.write(f"Predicted conditional loss: **{_usd(row.y_pred_usd_2020)}** · Interval: **{_usd(row.lower_usd_2020)} – {_usd(row.upper_usd_2020)}** · Uncapped width: **{_usd(row.width_usd_uncapped)}**")
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=[row.lower_usd_2020, row.upper_usd_2020], y=["Khoảng dự báo"] * 2,
                                 mode="lines+markers", line=dict(color=TEAL, width=8), name="Interval"))
        fig.add_trace(go.Scatter(x=[row.y_pred_usd_2020], y=["Khoảng dự báo"], mode="markers",
                                 marker=dict(color=ORANGE, size=14), name="Point prediction"))
        fig.update_layout(xaxis_title="USD 2020", yaxis_title="", showlegend=True)
        st.plotly_chart(_style_plot(fig, 260), width="stretch")
        if decision == "Escalate":
            st.caption("Lý do routing: rank reliability toàn tập vượt ngưỡng Auto-accept ở mức automation đang chọn. Đây là mô phỏng phân luồng; không suy diễn nguyên nhân SHAP khi chưa có artifact hợp lệ.")
        else:
            st.caption("Rank reliability toàn tập nằm trong ngưỡng Auto-accept của mô phỏng phân luồng.")

    st.markdown('<div class="footer"><strong>NHÓM KMN</strong> · Kiến Tạo – Mạnh Mẽ – Nâng Tầm &nbsp;|&nbsp; Flood Insurance XAI &nbsp;|&nbsp; HUTECH GOT IT TALENT</div>', unsafe_allow_html=True)


if __name__ == "__main__":
    render()
