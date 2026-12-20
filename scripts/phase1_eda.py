#!/usr/bin/env python3
"""
Phase 1 — Exploratory Data Analysis (EDA) trên dữ liệu sạch flood_master_clean.parquet
Tuân thủ nghiêm ngặt SPEC.md v5.2, AGENTS.md và configs/config.yaml:
- Chỉ đọc split_4way in ('train', 'validation') [2015–2020], khóa tuyệt đối tập 'test' (Lockbox).
- Chỉ kiểm tra danh sách 50 đặc trưng allowlist từ configs/config.yaml.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import yaml

if __package__:
    from .pretest_parquet import read_parquet_without_split
else:
    from pretest_parquet import read_parquet_without_split


def load_project_config(project_root: Path) -> Dict[str, Any]:
    """Đọc cấu hình khóa cứng từ configs/config.yaml."""
    cfg_path = project_root / "configs" / "config.yaml"
    with cfg_path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_allowed_features(cfg: Dict[str, Any]) -> List[str]:
    """Lấy đúng 50 cột đặc trưng X được phép dùng theo allowlist trong config.yaml."""
    feat_cfg = cfg["features"]
    return (
        list(feat_cfg["openfema_features"])
        + list(feat_cfg["svi_features"])
        + list(feat_cfg["noaa_features"])
    )


def prepare_eda_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """
    Lọc chỉ giữ tập train (2015-2019) và validation (2020) để bảo vệ Lockbox 'test'.
    Đồng thời gắn nhãn 3 tầng mật độ (Hotspot / Medium / Sparse) fit duy nhất trên train.
    """
    allowed_splits = ["train", "validation"]
    df_eda = df[df["split_4way"].isin(allowed_splits)].copy()

    # Đảm bảo tính nhất quán 3 tầng mật độ: fit ngưỡng P50/P95 CHỈ trên split_4way == 'train'
    if "density_tier" not in df_eda.columns:
        train_sub = df_eda[
            (df_eda["split_4way"] == "train")
            & df_eda["svi_e_hu"].notna()
            & (df_eda["svi_e_hu"] > 0)
        ]
        county_stats = (
            train_sub.groupby("county_fips", as_index=False)
            .agg(train_claims=("id", "count"), hu_train=("svi_e_hu", "max"))
        )
        county_stats["proxy_density"] = county_stats["train_claims"] / county_stats["hu_train"]
        p50 = float(county_stats["proxy_density"].quantile(0.50))
        p95 = float(county_stats["proxy_density"].quantile(0.95))

        density_map = dict(zip(county_stats["county_fips"], county_stats["proxy_density"]))

        def _assign_tier(fips: Any) -> str:
            val = density_map.get(fips, np.nan)
            if pd.isna(val):
                return "Sparse"
            if val >= p95:
                return "Hotspot"
            if val >= p50:
                return "Medium"
            return "Sparse"

        df_eda["density_tier"] = df_eda["county_fips"].map(_assign_tier)

    return df_eda


def run_phase1_eda(
    parquet_path: Path,
    project_root: Path,
    figures_dir: Path,
    tables_dir: Path,
) -> Dict[str, Any]:
    """Chạy toàn bộ 3 nhóm biểu đồ & bảng thống kê EDA, lưu vào output/phase1_gate1/."""
    figures_dir.mkdir(parents=True, exist_ok=True)
    tables_dir.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", font_scale=1.0)

    cfg = load_project_config(project_root)
    allowed_features = get_allowed_features(cfg)

    df_raw_clean = read_parquet_without_split(parquet_path)
    df_eda = prepare_eda_dataframe(df_raw_clean)

    # NHÓM 1: Phân phối mức độ tổn thất (USD 2020 & Log) qua các năm (2015–2020)
    yearly_loss = (
        df_eda.groupby(["yearOfLoss", "split_4way"], as_index=False)
        .agg(
            n_claims=("id", "count"),
            median_usd=("core_net_loss_real_2020", "median"),
            mean_usd=("core_net_loss_real_2020", "mean"),
            q90_usd=("core_net_loss_real_2020", lambda s: np.quantile(s, 0.90)),
            q95_usd=("core_net_loss_real_2020", lambda s: np.quantile(s, 0.95)),
            mean_log_y=("y_log_core_real", "mean"),
            std_log_y=("y_log_core_real", "std"),
        )
        .sort_values("yearOfLoss")
    )
    yearly_loss.to_csv(tables_dir / "eda_01_loss_summary_by_year.csv", index=False)

    fig1, axes1 = plt.subplots(1, 3, figsize=(17, 5))

    # 1a. Histogram tổn thất thực tế USD 2020 (cắt hiển thị tại P99 để rõ hình dạng lệch phải)
    p99_usd = df_eda["core_net_loss_real_2020"].quantile(0.99)
    sns.histplot(
        df_eda.loc[df_eda["core_net_loss_real_2020"] <= p99_usd, "core_net_loss_real_2020"],
        bins=50,
        color="#1E88E5",
        ax=axes1[0],
    )
    axes1[0].set_title("Phân phối tổn thất USD 2020 (<= P99)")
    axes1[0].set_xlabel("core_net_loss_real_2020 (USD)")
    axes1[0].set_ylabel("Số hồ sơ")

    # 1b. Histogram biến mục tiêu y = log(1 + L) giữa Train và Validation
    sns.histplot(
        data=df_eda,
        x="y_log_core_real",
        hue="split_4way",
        bins=50,
        stat="density",
        common_norm=False,
        palette={"train": "#1565C0", "validation": "#EF6C00"},
        ax=axes1[1],
    )
    axes1[1].set_title("Phân phối y_log_core_real (Train vs Validation)")
    axes1[1].set_xlabel("y = log(1 + L_core_real)")

    # 1c. Temporal Drift qua các năm (Q50, Q90, Q95)
    axes1[2].plot(yearly_loss["yearOfLoss"], yearly_loss["median_usd"], marker="o", label="Trung vị (Q50)", color="#2E7D32")
    axes1[2].plot(yearly_loss["yearOfLoss"], yearly_loss["q90_usd"], marker="s", label="Phân vị 90% (Q90)", color="#F57C00")
    axes1[2].plot(yearly_loss["yearOfLoss"], yearly_loss["q95_usd"], marker="^", label="Phân vị 95% (Q95)", color="#C62828")
    axes1[2].axvline(2019.5, color="gray", linestyle="--", label="Mốc Train | Val")
    axes1[2].set_title("Biến động phân vị tổn thất (2015–2020)")
    axes1[2].set_xlabel("Năm tổn thất (yearOfLoss)")
    axes1[2].set_ylabel("Tổn thất quy đổi USD 2020")
    axes1[2].legend(fontsize=8.5)

    plt.tight_layout()
    fig1_path = figures_dir / "eda_01_loss_distribution_by_year.png"
    fig1.savefig(fig1_path, dpi=300, bbox_inches="tight")
    plt.close(fig1)

    # NHÓM 2: Tỷ lệ chạm trần hạn mức hợp đồng & Ảnh hưởng siêu bão (2015–2020)
    df_eda["is_dr_gt_1"] = (df_eda["building_damage_ratio"] > 1.0).fillna(False)

    # Top 10 sự kiện bão/lũ lớn trong giai đoạn 2015–2020 (dùng cột eval_flood_event chỉ để EDA)
    event_series = df_eda["eval_flood_event"].fillna("(Không gắn tên sự kiện)")
    df_eda["event_clean"] = event_series
    top_events_df = (
        df_eda.groupby("event_clean", as_index=False)
        .agg(
            n_claims=("id", "count"),
            total_loss_musd=("core_net_loss_real_2020", lambda s: s.sum() / 1e6),
            median_loss_usd=("core_net_loss_real_2020", "median"),
            pct_at_limit=("flag_at_policy_limit", lambda s: 100.0 * s.mean()),
            pct_dr_gt_1=("is_dr_gt_1", lambda s: 100.0 * s.mean()),
        )
        .sort_values("n_claims", ascending=False)
        .head(10)
    )
    top_events_df.to_csv(tables_dir / "eda_02_top_events_and_limits.csv", index=False)

    fig2, axes2 = plt.subplots(1, 2, figsize=(15, 5.2))

    # 2a. Scatter mẫu 15,000 điểm chứng minh hiện tượng bị chặn trần tại Limit_i
    pos_lim = df_eda[df_eda["total_limit_real_2020"] > 0]
    sample_sc = pos_lim.sample(
        n=min(15000, len(pos_lim)), random_state=int(cfg["project"]["seed"])
    )
    axes2[0].scatter(
        sample_sc["total_limit_real_2020"] / 1e3,
        sample_sc["core_net_loss_real_2020"] / 1e3,
        c=np.where(sample_sc["flag_at_policy_limit"], "#D32F2F", "#1976D2"),
        alpha=0.25,
        s=10,
    )
    max_lim = min(sample_sc["total_limit_real_2020"].quantile(0.99) / 1e3, 600)
    axes2[0].plot([0, max_lim], [0, max_lim], color="black", linestyle="--", linewidth=1.2, label="Đường trần chi trả (Loss = Limit)")
    axes2[0].set_xlim(0, max_lim)
    axes2[0].set_ylim(0, max_lim * 1.05)
    axes2[0].set_title("Hiện tượng chặn trần chi trả tại Hạn mức hợp đồng")
    axes2[0].set_xlabel("Tổng hạn mức bảo hiểm (nghìn USD 2020)")
    axes2[0].set_ylabel("Tổn thất thực chi (nghìn USD 2020)")
    axes2[0].legend(fontsize=9)

    # 2b. Top sự kiện lớn (2015–2020) & Tỷ lệ chạm trần hợp đồng
    ev_plot = top_events_df[top_events_df["event_clean"] != "(Không gắn tên sự kiện)"].head(8).iloc[::-1]
    bars = axes2[1].barh(ev_plot["event_clean"], ev_plot["n_claims"], color="#00897B")
    for bar, pct_lim in zip(bars, ev_plot["pct_at_limit"]):
        w = bar.get_width()
        axes2[1].text(w + 300, bar.get_y() + bar.get_height() / 2, f"{int(w):,} đơn ({pct_lim:.1f}% chạm trần)", va="center", fontsize=8.5)
    axes2[1].set_xlim(0, ev_plot["n_claims"].max() * 1.38)
    axes2[1].set_title("Top sự kiện bão/lũ (2015–2020) & Tỷ lệ chạm trần")
    axes2[1].set_xlabel("Số lượng hồ sơ bồi thường")

    plt.tight_layout()
    fig2_path = figures_dir / "eda_02_policy_limit_and_storms.png"
    fig2.savefig(fig2_path, dpi=300, bbox_inches="tight")
    plt.close(fig2)

    # NHÓM 3: So sánh 3 tầng mật độ (Hotspot/Medium/Sparse) & Tứ phân vị SVI
    tier_order = ["Hotspot", "Medium", "Sparse"]
    df_eda["_row_null_pct"] = df_eda[allowed_features].isna().mean(axis=1) * 100.0
    tier_summary = (
        df_eda.groupby("density_tier", as_index=False)
        .agg(
            n_claims=("id", "count"),
            n_counties=("county_fips", "nunique"),
            median_usd=("core_net_loss_real_2020", "median"),
            q90_usd=("core_net_loss_real_2020", lambda s: np.quantile(s, 0.90)),
            pct_at_limit=("flag_at_policy_limit", lambda s: 100.0 * s.mean()),
            avg_feature_null_pct=("_row_null_pct", "mean"),
        )
    )
    tier_summary["density_tier"] = pd.Categorical(tier_summary["density_tier"], categories=tier_order, ordered=True)
    tier_summary = tier_summary.sort_values("density_tier")

    # Chia 4 tứ phân vị chỉ số dễ tổn thương xã hội svi_rpl_themes
    df_eda["svi_quartile"] = pd.qcut(
        df_eda["svi_rpl_themes"],
        q=4,
        labels=["Q1 (Thấp nhất)", "Q2 (Trung bình thấp)", "Q3 (Trung bình cao)", "Q4 (Cao nhất)"],
    )
    svi_summary = (
        df_eda.groupby("svi_quartile", observed=False, as_index=False)
        .agg(
            n_claims=("id", "count"),
            median_usd=("core_net_loss_real_2020", "median"),
            q90_usd=("core_net_loss_real_2020", lambda s: np.quantile(s, 0.90)),
            pct_at_limit=("flag_at_policy_limit", lambda s: 100.0 * s.mean()),
        )
    )

    tier_summary.to_csv(tables_dir / "eda_03_density_tier_summary.csv", index=False)
    svi_summary.to_csv(tables_dir / "eda_03_svi_quartile_summary.csv", index=False)

    # Tỷ lệ NULL của các cột allowlist có missing > 1% theo từng tầng mật độ
    null_by_tier = (
        df_eda[allowed_features].isna().groupby(df_eda["density_tier"]).mean().T * 100.0
    )
    null_by_tier = null_by_tier[null_by_tier.max(axis=1) > 1.0].sort_values(by="Sparse", ascending=False)
    null_by_tier.to_csv(tables_dir / "eda_03_null_rate_by_tier.csv")

    fig3, axes3 = plt.subplots(1, 3, figsize=(17, 5))

    # 3a. Boxplot y_log_core_real theo 3 tầng mật độ
    sns.boxplot(
        data=df_eda,
        x="density_tier",
        y="y_log_core_real",
        hue="density_tier",
        order=tier_order,
        hue_order=tier_order,
        palette=["#D32F2F", "#FFA000", "#1976D2"],
        legend=False,
        showfliers=False,
        ax=axes3[0],
    )
    axes3[0].set_title("Phân phối tổn thất log theo Tầng mật độ")
    axes3[0].set_xlabel("Tầng mật độ vùng (fit trên Train)")
    axes3[0].set_ylabel("y_log_core_real")

    # 3b. Heatmap tỷ lệ NULL (%) giữa 3 tầng mật độ cho các biến khuyết > 5%
    null_top = null_by_tier[null_by_tier.max(axis=1) > 5.0][tier_order]
    sns.heatmap(null_top, annot=True, fmt=".1f", cmap="YlOrRd", cbar=False, ax=axes3[1])
    axes3[1].set_title("Tỷ lệ thiếu dữ liệu NULL (%) theo Tầng")
    axes3[1].set_xlabel("")

    # 3c. Tổn thất & Tỷ lệ chạm trần theo tứ phân vị CDC SVI
    x_svi = np.arange(len(svi_summary))
    axes3[2].bar(x_svi, svi_summary["median_usd"], color="#5C6BC0", width=0.5, label="Trung vị tổn thất (USD)")
    axes3[2].set_xticks(x_svi)
    axes3[2].set_xticklabels(["Q1\n(SVI thấp)", "Q2", "Q3", "Q4\n(SVI cao)"])
    axes3[2].set_ylabel("Trung vị tổn thất (USD 2020)", color="#3949AB")
    ax3_twin = axes3[2].twinx()
    ax3_twin.plot(x_svi, svi_summary["pct_at_limit"], color="#C62828", marker="o", linewidth=2, label="% Chạm trần hợp đồng")
    ax3_twin.set_ylabel("Tỷ lệ chạm trần (%)", color="#C62828")
    handles1, labels1 = axes3[2].get_legend_handles_labels()
    handles2, labels2 = ax3_twin.get_legend_handles_labels()
    axes3[2].legend(handles1 + handles2, labels1 + labels2, loc="upper left", fontsize=8.5)
    axes3[2].set_title("Tổn thất & Chạm trần theo Tứ phân vị SVI")

    plt.tight_layout()
    fig3_path = figures_dir / "eda_03_tier_and_svi_analysis.png"
    fig3.savefig(fig3_path, dpi=300, bbox_inches="tight")
    plt.close(fig3)

    return {
        "n_eda_rows": len(df_eda),
        "n_allowed_features": len(allowed_features),
        "yearly_loss": yearly_loss,
        "top_events_df": top_events_df,
        "tier_summary": tier_summary,
        "svi_summary": svi_summary,
        "null_by_tier": null_by_tier,
        "figure_paths": [fig1_path, fig2_path, fig3_path],
    }


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    res = run_phase1_eda(
        parquet_path=root / "output" / "data" / "flood_master_clean.parquet",
        project_root=root,
        figures_dir=root / "output" / "phase1_gate1" / "figures",
        tables_dir=root / "output" / "phase1_gate1" / "tables",
    )
    print("=== PHASE 1 EDA COMPLETED (TRAIN 2015–2019 & VALIDATION 2020) ===")
    print(f"Rows analyzed     : {res['n_eda_rows']:,}")
    print(f"Allowed features  : {res['n_allowed_features']}")
    print("Generated figures :", ", ".join(p.name for p in res["figure_paths"]))
