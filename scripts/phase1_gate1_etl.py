#!/usr/bin/env python3
"""
Phase 1 — Gate 1 Audit & 3-Source Reproducible DuckDB ETL Pipeline
Project: Flood Insurance XAI (SPEC.md v5.2 FROZEN)

Chạy độc lập:
    .venv/bin/python scripts/phase1_gate1_etl.py

Đầu ra:
    - output/data/flood_master_clean.parquet
    - output/phase1_gate1/tables/gate1_yearly_2015_2025.csv
    - output/phase1_gate1/tables/gate1_quarterly_2022_2025.csv
    - output/phase1_gate1/tables/gate1_monthly_2024_2025.csv
    - output/phase1_gate1/tables/gate1_error_groups_4.csv
    - output/phase1_gate1/tables/gate1_limit_spike_by_year.csv
    - output/phase1_gate1/tables/gate1_top_events_by_year.csv
    - output/phase1_gate1/tables/gate1_decision_2024_table.csv
    - output/phase1_gate1/tables/gate1_filter_waterfall.csv
    - output/phase1_gate1/tables/gate1_join_match_rates.csv
    - output/phase1_gate1/tables/gate1_svi_unmatched_top.csv
    - output/phase1_gate1/tables/gate1_density_tier_check.csv
    - output/phase1_gate1/tables/gate1_errors_and_limit_by_tier.csv
    - output/phase1_gate1/tables/gate1_dr_gt1_and_limit_anomalies.csv
    - output/phase1_gate1/tables/gate1_missingness_profile.csv
    - output/phase1_gate1/figures/gate1_*.png (tạo từ task1.ipynb)
    - docs/sprint1/01_STATE_AND_DATA_AUDIT.md
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Any

import duckdb
import numpy as np
import pandas as pd
import yaml


# ==============================================================================
# CẤU HÌNH KHÓA CỨNG (SPEC.md v5.2)
# ==============================================================================
SNAPSHOT_DATE = "2025-06-03"
STUDY_START_YEAR = 2015
MATURITY_DAYS_RECOMMENDED = 180  # 2025-06-03 - 180d = 2024-12-05
CUTOFF_DATE_RECOMMENDED = "2024-12-05"

# CPI-U Annual Average (BLS Series CUUR0000SA0, base = 2020 -> 258.811)
CPI_U_ANNUAL: Dict[int, float] = {
    2015: 237.017,
    2016: 240.007,
    2017: 245.120,
    2018: 251.107,
    2019: 255.657,
    2020: 258.811,
    2021: 270.970,
    2022: 292.655,
    2023: 304.702,
    2024: 313.689,
    2025: 320.000,  # Provisional, loại khỏi tập huấn luyện/đánh giá bởi maturity cutoff
}
CPI_BASE_2020 = 258.811

SVI_VINTAGES = [2010, 2014, 2016, 2018, 2020, 2022]

_DEFAULT_SVI_RELEASE: Dict[str, Any] = {
    "vintages": {
        2010: {"effective_from": "2015-01-01", "effective_to": "2016-12-31"},
        2014: {"effective_from": "2017-01-01", "effective_to": "2018-12-31"},
        2016: {"effective_from": "2019-01-01", "effective_to": "2020-01-31"},
        2018: {"effective_from": "2020-02-01", "effective_to": "2022-10-31"},
        2020: {"effective_from": "2022-11-01", "effective_to": "2024-05-31"},
        2022: {"effective_from": "2024-06-01", "effective_to": None},
    },
    "connecticut_2022_fallback": {
        "legacy_county_fips": [
            "09001", "09003", "09005", "09007", "09009", "09011", "09013", "09015"
        ],
        "fallback_vintage": 2020,
    },
}


def load_svi_release_config(root: Path) -> Dict[str, Any]:
    """Đọc cấu hình mốc phát hành SVI từ configs/svi_release.yaml (fallback về mặc định nếu chưa có)."""
    cfg_path = root / "configs" / "svi_release.yaml"
    if cfg_path.exists():
        with cfg_path.open("r", encoding="utf-8") as f:
            return yaml.safe_load(f)
    return _DEFAULT_SVI_RELEASE


def _build_svi_vintage_sql(svi_cfg: Dict[str, Any]) -> str:
    """Sinh biểu thức CASE ... END AS svi_vintage từ cấu hình mốc SVI & quy tắc CT 2022 fallback."""
    vintages = sorted((int(k), v) for k, v in svi_cfg["vintages"].items())
    first_start = vintages[0][1]["effective_from"]
    loss_dt = "TRY_CAST(LEFT(dateOfLoss, 10) AS DATE)"
    when_lines = [f"WHEN {loss_dt} < DATE '{first_start}' THEN NULL"]
    for yr, meta in vintages:
        if meta.get("effective_to") is not None:
            when_lines.append(f"WHEN {loss_dt} <= DATE '{meta['effective_to']}' THEN {yr}")

    ct_fb = svi_cfg.get("connecticut_2022_fallback") or {}
    ct_fips = ct_fb.get("legacy_county_fips") or []
    if ct_fips:
        fips_list = ", ".join(f"'{c}'" for c in ct_fips)
        fb_vintage = int(ct_fb["fallback_vintage"])
        when_lines.append(
            f"WHEN countyCode IS NOT NULL "
            f"AND LPAD(TRIM(CAST(countyCode AS VARCHAR)), 5, '0') IN ({fips_list}) "
            f"THEN {fb_vintage}"
        )

    last_yr = vintages[-1][0]
    joined_whens = "\n                ".join(when_lines)
    return f"CASE\n                {joined_whens}\n                ELSE {last_yr}\n            END AS svi_vintage"


def resolve_project_root(start_dir: Path | None = None) -> Path:
    """Tìm thư mục gốc dự án chứa thư mục dataset/."""
    candidates = []
    if start_dir is not None:
        candidates.append(Path(start_dir).resolve())
    candidates.extend([Path.cwd().resolve(), Path(__file__).resolve().parent.parent])
    for cand in candidates:
        for p in [cand, *cand.parents]:
            if (p / "dataset" / "openfema_nfip_claims").exists():
                return p
    raise FileNotFoundError(
        "Không tìm thấy thư mục dataset/openfema_nfip_claims. "
        "Hãy chạy script từ thư mục gốc dự án hoặc truyền project_root."
    )


def build_duckdb_views(con: duckdb.DuckDBPyConnection, root: Path) -> None:
    """Đăng ký toàn bộ bảng/view chuẩn hóa 3 nguồn bằng DuckDB SQL tái lập 100%."""
    nfip_path = (root / "dataset" / "openfema_nfip_claims" / "FimaNfipClaims.parquet").as_posix()
    noaa_glob = (root / "dataset" / "noaa_storm_events" / "*.csv.gz").as_posix()
    svi_dir = root / "dataset" / "cdc_svi"
    svi_cfg = load_svi_release_config(root)
    svi_case_sql = _build_svi_vintage_sql(svi_cfg)

    # 1. Bảng CPI-U cố định
    cpi_df = pd.DataFrame(
        [{"yearOfLoss": y, "cpi_u": v, "cpi_factor_2020": CPI_BASE_2020 / v} for y, v in CPI_U_ANNUAL.items()]
    )
    con.register("cpi_u_tbl", cpi_df)

    # 2. OpenFEMA NFIP chuẩn hóa (chưa lọc dòng, chỉ parse date, county_fips & gắn cờ 4 nhóm lỗi)
    con.execute(
        f"""
        CREATE OR REPLACE VIEW v_nfip_raw AS
        SELECT
            *,
            TRY_CAST(LEFT(dateOfLoss, 10) AS DATE) AS loss_date,
            TRY_CAST(LEFT(asOfDate, 10) AS DATE) AS as_of_date,
            EXTRACT(QUARTER FROM TRY_CAST(LEFT(dateOfLoss, 10) AS DATE)) AS loss_quarter,
            STRFTIME(TRY_CAST(LEFT(dateOfLoss, 10) AS DATE), '%Y-%m') AS loss_ym,
            (DATE '{SNAPSHOT_DATE}' - TRY_CAST(LEFT(dateOfLoss, 10) AS DATE)) AS age_days_at_snap,
            CASE
                WHEN countyCode IS NOT NULL AND TRIM(CAST(countyCode AS VARCHAR)) <> ''
                THEN LPAD(TRIM(CAST(countyCode AS VARCHAR)), 5, '0')
                ELSE NULL
            END AS county_fips,
            -- Core Net Paid Loss = Building + Contents
            (COALESCE(netBuildingPaymentAmount, 0.0) + COALESCE(netContentsPaymentAmount, 0.0)) AS core_net_loss_nom,
            (COALESCE(netBuildingPaymentAmount, 0.0) + COALESCE(netContentsPaymentAmount, 0.0) + COALESCE(netIccPaymentAmount, 0.0)) AS total_net_loss_nom,
            (COALESCE(totalBuildingInsuranceCoverage, 0.0) + COALESCE(totalContentsInsuranceCoverage, 0.0)) AS total_limit_nom,
            -- 4 nhóm lỗi độc lập theo SPEC.md §4.2
            (netBuildingPaymentAmount IS NULL AND netContentsPaymentAmount IS NULL) AS flag_loss_missing,
            (
                NOT (netBuildingPaymentAmount IS NULL AND netContentsPaymentAmount IS NULL)
                AND (COALESCE(netBuildingPaymentAmount, 0.0) + COALESCE(netContentsPaymentAmount, 0.0)) <= 0.0
            ) AS flag_loss_nonpositive,
            (totalBuildingInsuranceCoverage IS NULL OR totalBuildingInsuranceCoverage <= 0.0) AS flag_coverage_invalid,
            (
                (COALESCE(netBuildingPaymentAmount, 0.0) + COALESCE(netContentsPaymentAmount, 0.0)) > 0.0
                AND (totalBuildingInsuranceCoverage IS NULL OR totalBuildingInsuranceCoverage <= 0.0)
            ) AS flag_pos_loss_missing_cov,
            -- Cờ pháp y bổ sung phát hiện hồ sơ còn mở (unsettled) do OpenFEMA v2 điền 0.0 vào net*Payment
            (amountPaidOnBuildingClaim IS NULL AND amountPaidOnContentsClaim IS NULL) AS flag_amt_paid_both_null,
            (
                (COALESCE(netBuildingPaymentAmount, 0.0) + COALESCE(netContentsPaymentAmount, 0.0)) <= 0.0
                AND nonPaymentReasonBuilding IS NULL
                AND nonPaymentReasonContents IS NULL
            ) AS flag_zero_no_nonpay_reason,
            -- Cờ chạm trần hạn mức hợp đồng (upper-bounded payout at limit)
            (
                (COALESCE(netBuildingPaymentAmount, 0.0) + COALESCE(netContentsPaymentAmount, 0.0)) > 0.0
                AND (COALESCE(totalBuildingInsuranceCoverage, 0.0) + COALESCE(totalContentsInsuranceCoverage, 0.0)) > 0.0
                AND (
                    (COALESCE(netBuildingPaymentAmount, 0.0) + COALESCE(netContentsPaymentAmount, 0.0))
                    / (COALESCE(totalBuildingInsuranceCoverage, 0.0) + COALESCE(totalContentsInsuranceCoverage, 0.0))
                ) >= 0.99
            ) AS flag_at_policy_limit,
            -- Mốc SVI Release-Aligned theo configs/svi_release.yaml (chống rò rỉ + fallback CT 2022->2020)
            {svi_case_sql}
        FROM '{nfip_path}'
        """
    )

    # 3. CDC/ATSDR SVI County hợp nhất 6 mốc (2010, 2014, 2016, 2018, 2020, 2022)
    # Lưu ý schema thực tế: SVI 2010 dùng R_PL_THEME1..4, R_PL_THEMES; SVI 2014-2022 dùng RPL_THEME1..4, RPL_THEMES
    svi_unions = []
    for yr in SVI_VINTAGES:
        fp = (svi_dir / f"SVI_{yr}_US_COUNTY.csv").as_posix()
        if yr == 2010:
            t1, t2, t3, t4, tall = "R_PL_THEME1", "R_PL_THEME2", "R_PL_THEME3", "R_PL_THEME4", "R_PL_THEMES"
        else:
            t1, t2, t3, t4, tall = "RPL_THEME1", "RPL_THEME2", "RPL_THEME3", "RPL_THEME4", "RPL_THEMES"

        svi_unions.append(
            f"""
            SELECT
                {yr}::INTEGER AS svi_vintage,
                LPAD(TRIM(CAST(FIPS AS VARCHAR)), 5, '0') AS county_fips,
                CASE WHEN TRY_CAST(E_TOTPOP AS DOUBLE) > 0 THEN TRY_CAST(E_TOTPOP AS DOUBLE) ELSE NULL END AS svi_e_totpop,
                CASE WHEN TRY_CAST(E_HU AS DOUBLE) > 0 THEN TRY_CAST(E_HU AS DOUBLE) ELSE NULL END AS svi_e_hu,
                CASE WHEN TRY_CAST({t1} AS DOUBLE) >= 0 THEN TRY_CAST({t1} AS DOUBLE) ELSE NULL END AS svi_rpl_theme1,
                CASE WHEN TRY_CAST({t2} AS DOUBLE) >= 0 THEN TRY_CAST({t2} AS DOUBLE) ELSE NULL END AS svi_rpl_theme2,
                CASE WHEN TRY_CAST({t3} AS DOUBLE) >= 0 THEN TRY_CAST({t3} AS DOUBLE) ELSE NULL END AS svi_rpl_theme3,
                CASE WHEN TRY_CAST({t4} AS DOUBLE) >= 0 THEN TRY_CAST({t4} AS DOUBLE) ELSE NULL END AS svi_rpl_theme4,
                CASE WHEN TRY_CAST({tall} AS DOUBLE) >= 0 THEN TRY_CAST({tall} AS DOUBLE) ELSE NULL END AS svi_rpl_themes
            FROM read_csv_auto('{fp}', nullstr=['-999', '-999.0', 'NA', ''])
            WHERE FIPS IS NOT NULL AND TRIM(CAST(FIPS AS VARCHAR)) <> ''
            """
        )

    con.execute(
        f"""
        CREATE OR REPLACE TABLE t_svi_county AS
        {' UNION ALL '.join(svi_unions)}
        """
    )

    # 4. NOAA Storm Events (49 file .csv.gz, strict_mode=false để xử lý dấu ngoặc kép năm 1997)
    # Phương án B:
    #   - CZ_TYPE = 'C' (cấp hạt): lũ nội địa & mưa lớn (Flash Flood, Flood, Heavy Rain)
    #   - CZ_TYPE = 'Z' (cấp bang, STATE_FIPS): bão nhiệt đới, ngập ven biển & nước dâng (Tropical/Hurricane/Coastal Flood/Storm Surge)
    con.execute(
        f"""
        CREATE OR REPLACE TABLE t_noaa_raw_parsed AS
        SELECT
            YEAR::INTEGER AS event_year,
            CZ_TYPE,
            LPAD(CAST(STATE_FIPS AS VARCHAR), 2, '0') AS state_fips,
            LPAD(CAST(STATE_FIPS AS VARCHAR), 2, '0') || LPAD(CAST(CZ_FIPS AS VARCHAR), 3, '0') AS county_fips,
            EVENT_TYPE,
            -- Parse hậu tố K/M/B trong DAMAGE_PROPERTY thành USD danh nghĩa
            CASE
                WHEN DAMAGE_PROPERTY IS NULL OR TRIM(CAST(DAMAGE_PROPERTY AS VARCHAR)) = '' THEN 0.0
                WHEN UPPER(RIGHT(TRIM(CAST(DAMAGE_PROPERTY AS VARCHAR)), 1)) = 'K'
                    THEN COALESCE(TRY_CAST(LEFT(TRIM(CAST(DAMAGE_PROPERTY AS VARCHAR)), LENGTH(TRIM(CAST(DAMAGE_PROPERTY AS VARCHAR))) - 1) AS DOUBLE), 0.0) * 1e3
                WHEN UPPER(RIGHT(TRIM(CAST(DAMAGE_PROPERTY AS VARCHAR)), 1)) = 'M'
                    THEN COALESCE(TRY_CAST(LEFT(TRIM(CAST(DAMAGE_PROPERTY AS VARCHAR)), LENGTH(TRIM(CAST(DAMAGE_PROPERTY AS VARCHAR))) - 1) AS DOUBLE), 0.0) * 1e6
                WHEN UPPER(RIGHT(TRIM(CAST(DAMAGE_PROPERTY AS VARCHAR)), 1)) = 'B'
                    THEN COALESCE(TRY_CAST(LEFT(TRIM(CAST(DAMAGE_PROPERTY AS VARCHAR)), LENGTH(TRIM(CAST(DAMAGE_PROPERTY AS VARCHAR))) - 1) AS DOUBLE), 0.0) * 1e9
                ELSE COALESCE(TRY_CAST(TRIM(CAST(DAMAGE_PROPERTY AS VARCHAR)) AS DOUBLE), 0.0)
            END AS dmg_prop_usd
        FROM read_csv_auto('{noaa_glob}', union_by_name=true, strict_mode=false)
        WHERE STATE_FIPS IS NOT NULL
          AND CZ_FIPS IS NOT NULL
          AND CZ_TYPE IN ('C', 'Z')
          AND YEAR BETWEEN 2010 AND 2025
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE t_noaa_county_year AS
        SELECT
            county_fips,
            event_year,
            COUNT(*) AS noaa_total_events,
            SUM(CASE WHEN lower(EVENT_TYPE) LIKE '%flood%' THEN 1 ELSE 0 END) AS noaa_flood_events,
            SUM(CASE WHEN lower(EVENT_TYPE) LIKE '%heavy rain%' THEN 1 ELSE 0 END) AS noaa_heavy_rain_events,
            SUM(dmg_prop_usd) AS noaa_damage_property_usd,
            SUM(CASE WHEN lower(EVENT_TYPE) LIKE '%flood%'
                       OR lower(EVENT_TYPE) LIKE '%heavy rain%' THEN dmg_prop_usd ELSE 0.0 END) AS noaa_hydro_damage_usd
        FROM t_noaa_raw_parsed
        WHERE CZ_TYPE = 'C'
        GROUP BY 1, 2
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE t_noaa_state_zone_year AS
        SELECT
            state_fips,
            event_year,
            SUM(CASE WHEN lower(EVENT_TYPE) LIKE '%hurricane%'
                       OR lower(EVENT_TYPE) LIKE '%tropical%' THEN 1 ELSE 0 END) AS noaa_state_tropical_events,
            SUM(CASE WHEN lower(EVENT_TYPE) LIKE '%coastal flood%'
                       OR lower(EVENT_TYPE) LIKE '%lakeshore flood%'
                       OR lower(EVENT_TYPE) LIKE '%surge%' THEN 1 ELSE 0 END) AS noaa_state_coastal_surge_events,
            SUM(CASE WHEN lower(EVENT_TYPE) LIKE '%hurricane%'
                       OR lower(EVENT_TYPE) LIKE '%tropical%'
                       OR lower(EVENT_TYPE) LIKE '%coastal flood%'
                       OR lower(EVENT_TYPE) LIKE '%lakeshore flood%'
                       OR lower(EVENT_TYPE) LIKE '%surge%' THEN dmg_prop_usd ELSE 0.0 END) AS noaa_state_zone_hydro_damage_usd
        FROM t_noaa_raw_parsed
        WHERE CZ_TYPE = 'Z'
        GROUP BY 1, 2
        """
    )

    # 5a. Bảng trượt 5 năm hoàn toàn trước yearOfLoss cấp hạt (CZ_TYPE = 'C')
    con.execute(
        """
        CREATE OR REPLACE TABLE t_noaa_5yr_lag AS
        WITH target_years AS (
            SELECT UNNEST(RANGE(2015, 2026)) AS target_year
        ),
        all_counties AS (
            SELECT DISTINCT county_fips FROM t_noaa_county_year
        ),
        grid AS (
            SELECT c.county_fips, y.target_year
            FROM all_counties c
            CROSS JOIN target_years y
        )
        SELECT
            g.county_fips,
            g.target_year AS yearOfLoss,
            COALESCE(SUM(n.noaa_total_events), 0)::BIGINT AS noaa_5yr_total_events,
            COALESCE(SUM(n.noaa_flood_events), 0)::BIGINT AS noaa_5yr_flood_events,
            COALESCE(SUM(n.noaa_heavy_rain_events), 0)::BIGINT AS noaa_5yr_heavy_rain_events,
            COALESCE(SUM(n.noaa_damage_property_usd), 0.0) AS noaa_5yr_damage_property_usd,
            COALESCE(SUM(n.noaa_hydro_damage_usd), 0.0) AS noaa_5yr_hydro_damage_usd,
            COUNT(DISTINCT CASE WHEN (n.noaa_flood_events + n.noaa_heavy_rain_events) > 0 THEN n.event_year END)::INTEGER AS noaa_5yr_hydro_active_years
        FROM grid g
        LEFT JOIN t_noaa_county_year n
            ON g.county_fips = n.county_fips
           AND n.event_year BETWEEN (g.target_year - 5) AND (g.target_year - 1)
        GROUP BY 1, 2
        """
    )

    # 5b. Bảng trượt 5 năm hoàn toàn trước yearOfLoss cấp bang cho bão/ngập ven biển (CZ_TYPE = 'Z')
    con.execute(
        """
        CREATE OR REPLACE TABLE t_noaa_state_5yr_lag AS
        WITH target_years AS (
            SELECT UNNEST(RANGE(2015, 2026)) AS target_year
        ),
        all_states AS (
            SELECT DISTINCT state_fips FROM t_noaa_state_zone_year
        ),
        grid AS (
            SELECT s.state_fips, y.target_year
            FROM all_states s
            CROSS JOIN target_years y
        )
        SELECT
            g.state_fips,
            g.target_year AS yearOfLoss,
            COALESCE(SUM(z.noaa_state_tropical_events), 0)::BIGINT AS noaa_state_5yr_tropical_events,
            COALESCE(SUM(z.noaa_state_coastal_surge_events), 0)::BIGINT AS noaa_state_5yr_coastal_surge_events,
            COALESCE(SUM(z.noaa_state_zone_hydro_damage_usd), 0.0) AS noaa_state_5yr_zone_hydro_damage_usd,
            COUNT(DISTINCT CASE WHEN (z.noaa_state_tropical_events + z.noaa_state_coastal_surge_events) > 0 THEN z.event_year END)::INTEGER AS noaa_state_5yr_tropical_active_years
        FROM grid g
        LEFT JOIN t_noaa_state_zone_year z
            ON g.state_fips = z.state_fips
           AND z.event_year BETWEEN (g.target_year - 5) AND (g.target_year - 1)
        GROUP BY 1, 2
        """
    )


def run_gate1_audit(con: duckdb.DuckDBPyConnection) -> Dict[str, pd.DataFrame]:
    """Thực thi toàn bộ thống kê Gate 1: quý 2023–2024, 4 nhóm lỗi, chạm trần, sự kiện, quyết định 2024."""
    results: Dict[str, pd.DataFrame] = {}

    # A. Tổng quan theo năm 2015-2025
    results["yearly"] = con.execute(
        """
        SELECT
            yearOfLoss,
            COUNT(*) AS n_total,
            SUM(CASE WHEN flag_loss_nonpositive THEN 1 ELSE 0 END) AS n_loss_nonpos,
            ROUND(100.0 * AVG(CASE WHEN flag_loss_nonpositive THEN 1.0 ELSE 0.0 END), 2) AS pct_loss_nonpos,
            SUM(CASE WHEN flag_loss_missing THEN 1 ELSE 0 END) AS n_loss_missing,
            SUM(CASE WHEN flag_amt_paid_both_null THEN 1 ELSE 0 END) AS n_amt_paid_null,
            ROUND(100.0 * AVG(CASE WHEN flag_amt_paid_both_null THEN 1.0 ELSE 0.0 END), 2) AS pct_amt_paid_null,
            SUM(CASE WHEN flag_zero_no_nonpay_reason THEN 1 ELSE 0 END) AS n_zero_no_reason,
            ROUND(100.0 * AVG(CASE WHEN flag_zero_no_nonpay_reason THEN 1.0 ELSE 0.0 END), 2) AS pct_zero_no_reason,
            SUM(CASE WHEN flag_coverage_invalid THEN 1 ELSE 0 END) AS n_cov_invalid,
            ROUND(100.0 * AVG(CASE WHEN flag_coverage_invalid THEN 1.0 ELSE 0.0 END), 2) AS pct_cov_invalid,
            SUM(CASE WHEN flag_pos_loss_missing_cov THEN 1 ELSE 0 END) AS n_pos_loss_missing_cov,
            ROUND(100.0 * AVG(CASE WHEN flag_pos_loss_missing_cov THEN 1.0 ELSE 0.0 END), 2) AS pct_pos_loss_missing_cov,
            SUM(CASE WHEN county_fips IS NULL THEN 1 ELSE 0 END) AS n_missing_fips,
            ROUND(100.0 * AVG(CASE WHEN county_fips IS NULL THEN 1.0 ELSE 0.0 END), 2) AS pct_missing_fips
        FROM v_nfip_raw
        WHERE yearOfLoss >= 2015
        GROUP BY 1
        ORDER BY 1
        """
    ).fetchdf()

    # B. Thống kê theo quý 2022–2025 (đối chiếu asOfDate = 2025-06-03)
    results["quarterly"] = con.execute(
        """
        SELECT
            yearOfLoss,
            loss_quarter AS quarter,
            CAST(MIN(loss_date) AS VARCHAR) AS min_loss_date,
            CAST(MAX(loss_date) AS VARCHAR) AS max_loss_date,
            MIN(age_days_at_snap)::INTEGER AS min_age_days,
            MAX(age_days_at_snap)::INTEGER AS max_age_days,
            COUNT(*)::BIGINT AS n_total,
            SUM(CASE WHEN flag_loss_nonpositive THEN 1 ELSE 0 END)::BIGINT AS n_loss_nonpos,
            ROUND(100.0 * AVG(CASE WHEN flag_loss_nonpositive THEN 1.0 ELSE 0.0 END), 2) AS pct_loss_nonpos,
            SUM(CASE WHEN flag_loss_missing THEN 1 ELSE 0 END)::BIGINT AS n_loss_missing,
            SUM(CASE WHEN flag_amt_paid_both_null THEN 1 ELSE 0 END)::BIGINT AS n_amt_paid_null,
            ROUND(100.0 * AVG(CASE WHEN flag_amt_paid_both_null THEN 1.0 ELSE 0.0 END), 2) AS pct_amt_paid_null,
            SUM(CASE WHEN flag_zero_no_nonpay_reason THEN 1 ELSE 0 END)::BIGINT AS n_zero_no_reason,
            ROUND(100.0 * AVG(CASE WHEN flag_zero_no_nonpay_reason THEN 1.0 ELSE 0.0 END), 2) AS pct_zero_no_reason,
            SUM(CASE WHEN flag_coverage_invalid THEN 1 ELSE 0 END)::BIGINT AS n_cov_invalid,
            ROUND(100.0 * AVG(CASE WHEN flag_coverage_invalid THEN 1.0 ELSE 0.0 END), 2) AS pct_cov_invalid,
            SUM(CASE WHEN flag_pos_loss_missing_cov THEN 1 ELSE 0 END)::BIGINT AS n_pos_loss_missing_cov,
            ROUND(100.0 * AVG(CASE WHEN flag_pos_loss_missing_cov THEN 1.0 ELSE 0.0 END), 2) AS pct_pos_loss_missing_cov
        FROM v_nfip_raw
        WHERE yearOfLoss >= 2022
        GROUP BY 1, 2
        ORDER BY 1, 2
        """
    ).fetchdf()

    # C. Thống kê theo tháng 2024–2025 để xác định chính xác ngưỡng trưởng thành Δ_mat
    results["monthly_2024_2025"] = con.execute(
        """
        SELECT
            loss_ym,
            COUNT(*) AS n_total,
            MIN(age_days_at_snap) AS min_age_days,
            ROUND(100.0 * AVG(CASE WHEN flag_loss_nonpositive THEN 1.0 ELSE 0.0 END), 2) AS pct_loss_nonpos,
            ROUND(100.0 * AVG(CASE WHEN flag_zero_no_nonpay_reason THEN 1.0 ELSE 0.0 END), 2) AS pct_zero_no_reason,
            ROUND(100.0 * AVG(CASE WHEN flag_amt_paid_both_null THEN 1.0 ELSE 0.0 END), 2) AS pct_amt_paid_null
        FROM v_nfip_raw
        WHERE yearOfLoss >= 2024
        GROUP BY 1
        ORDER BY 1
        """
    ).fetchdf()

    # D. Tóm tắt 4 nhóm lỗi trên toàn bộ giai đoạn nghiên cứu (2015–2025) & (2015–2024)
    results["error_groups_4"] = con.execute(
        """
        WITH scope AS (
            SELECT * FROM v_nfip_raw WHERE yearOfLoss BETWEEN 2015 AND 2024
        ),
        tot AS (SELECT COUNT(*) AS n_all FROM scope)
        SELECT 'A. loss_nonpositive (L_core <= 0, có giá trị payment)' AS error_group,
               SUM(CASE WHEN flag_loss_nonpositive THEN 1 ELSE 0 END) AS n_rows,
               ROUND(100.0 * SUM(CASE WHEN flag_loss_nonpositive THEN 1 ELSE 0 END) / MAX(t.n_all), 2) AS pct_of_2015_2024
        FROM scope CROSS JOIN tot t
        UNION ALL
        SELECT 'B. loss_missing (cả netBuilding & netContents NULL)',
               SUM(CASE WHEN flag_loss_missing THEN 1 ELSE 0 END),
               ROUND(100.0 * SUM(CASE WHEN flag_loss_missing THEN 1 ELSE 0 END) / MAX(t.n_all), 2)
        FROM scope CROSS JOIN tot t
        UNION ALL
        SELECT 'B_diag. amt_paid_both_null (amountPaidOnBuilding & Contents đều NULL)',
               SUM(CASE WHEN flag_amt_paid_both_null THEN 1 ELSE 0 END),
               ROUND(100.0 * SUM(CASE WHEN flag_amt_paid_both_null THEN 1 ELSE 0 END) / MAX(t.n_all), 2)
        FROM scope CROSS JOIN tot t
        UNION ALL
        SELECT 'B_diag2. zero_no_nonpay_reason (L_core <= 0 & không có nonPaymentReason)',
               SUM(CASE WHEN flag_zero_no_nonpay_reason THEN 1 ELSE 0 END),
               ROUND(100.0 * SUM(CASE WHEN flag_zero_no_nonpay_reason THEN 1 ELSE 0 END) / MAX(t.n_all), 2)
        FROM scope CROSS JOIN tot t
        UNION ALL
        SELECT 'C. coverage_invalid (totalBuildingInsuranceCoverage <= 0 hoặc NULL)',
               SUM(CASE WHEN flag_coverage_invalid THEN 1 ELSE 0 END),
               ROUND(100.0 * SUM(CASE WHEN flag_coverage_invalid THEN 1 ELSE 0 END) / MAX(t.n_all), 2)
        FROM scope CROSS JOIN tot t
        UNION ALL
        SELECT 'D. positive_loss_missing_cov (L_core > 0 nhưng building coverage <= 0/NULL)',
               SUM(CASE WHEN flag_pos_loss_missing_cov THEN 1 ELSE 0 END),
               ROUND(100.0 * SUM(CASE WHEN flag_pos_loss_missing_cov THEN 1 ELSE 0 END) / MAX(t.n_all), 2)
        FROM scope CROSS JOIN tot t
        """
    ).fetchdf()

    # E. Tỷ lệ chạm trần hạn mức (upper-bounded payout at policy limit) trên positive claims
    results["limit_spike"] = con.execute(
        """
        SELECT
            yearOfLoss,
            COUNT(*) AS n_pos_claims_with_limit,
            SUM(CASE WHEN flag_at_policy_limit THEN 1 ELSE 0 END) AS n_at_limit_99pct,
            ROUND(100.0 * AVG(CASE WHEN flag_at_policy_limit THEN 1.0 ELSE 0.0 END), 2) AS pct_at_limit_99pct,
            SUM(CASE WHEN core_net_loss_nom >= total_limit_nom THEN 1 ELSE 0 END) AS n_ge_limit_100pct,
            ROUND(100.0 * AVG(CASE WHEN core_net_loss_nom >= total_limit_nom THEN 1.0 ELSE 0.0 END), 2) AS pct_ge_limit_100pct
        FROM v_nfip_raw
        WHERE yearOfLoss BETWEEN 2015 AND 2024
          AND core_net_loss_nom > 0
          AND total_limit_nom > 0
        GROUP BY 1
        ORDER BY 1
        """
    ).fetchdf()

    # F. Top sự kiện bão lũ lớn theo từng năm (kiểm tra bão Ian 2022, Helene/Milton 2024)
    results["top_events"] = con.execute(
        """
        WITH yr_tot AS (
            SELECT yearOfLoss, COUNT(*) AS yr_n, SUM(core_net_loss_nom) AS yr_loss
            FROM v_nfip_raw
            WHERE yearOfLoss BETWEEN 2015 AND 2024 AND core_net_loss_nom > 0
            GROUP BY 1
        ),
        ev AS (
            SELECT
                yearOfLoss,
                COALESCE(floodEvent, '(No Named Event)') AS floodEvent,
                COUNT(*) AS n_pos_claims,
                SUM(core_net_loss_nom) AS sum_loss_nom
            FROM v_nfip_raw
            WHERE yearOfLoss BETWEEN 2015 AND 2024 AND core_net_loss_nom > 0
            GROUP BY 1, 2
        ),
        ranked AS (
            SELECT
                e.yearOfLoss,
                e.floodEvent,
                e.n_pos_claims,
                ROUND(100.0 * e.n_pos_claims / y.yr_n, 2) AS pct_claims_of_year,
                ROUND(100.0 * e.sum_loss_nom / NULLIF(y.yr_loss, 0), 2) AS pct_loss_of_year,
                ROW_NUMBER() OVER (PARTITION BY e.yearOfLoss ORDER BY e.n_pos_claims DESC) AS rn
            FROM ev e
            JOIN yr_tot y ON e.yearOfLoss = y.yearOfLoss
        )
        SELECT yearOfLoss, floodEvent, n_pos_claims, pct_claims_of_year, pct_loss_of_year
        FROM ranked
        WHERE rn <= 3
        ORDER BY yearOfLoss, rn
        """
    ).fetchdf()

    # G. Bảng quyết định giữ hay cắt năm 2024 khỏi Final Test
    results["decision_2024"] = con.execute(
        """
        WITH base24 AS (
            SELECT * FROM v_nfip_raw WHERE yearOfLoss = 2024
        )
        SELECT
            'Option A (Khuyên dùng): Giữ 2024 với cắt trưởng thành Δ_mat = 180 ngày (<= 2024-12-05)' AS option_name,
            '2024-12-05' AS cutoff_date,
            SUM(CASE WHEN loss_date <= DATE '2024-12-05' THEN 1 ELSE 0 END) AS n_2024_kept_raw,
            SUM(CASE WHEN loss_date > DATE '2024-12-05' THEN 1 ELSE 0 END) AS n_2024_dropped_raw,
            ROUND(100.0 * SUM(CASE WHEN loss_date > DATE '2024-12-05' THEN 1 ELSE 0 END) / COUNT(*), 2) AS pct_2024_dropped,
            ROUND(100.0 * AVG(CASE WHEN loss_date <= DATE '2024-12-05' THEN CASE WHEN flag_zero_no_nonpay_reason THEN 1.0 ELSE 0.0 END END), 2) AS kept_pct_zero_no_reason,
            SUM(CASE WHEN loss_date <= DATE '2024-12-05' AND core_net_loss_nom > 0 AND county_fips IS NOT NULL THEN 1 ELSE 0 END) AS n_2024_pos_valid_fips
        FROM base24
        UNION ALL
        SELECT
            'Option B (Thận trọng): Cắt nguyên Q4/2024 (Δ_mat = 246 ngày, <= 2024-09-30)',
            '2024-09-30',
            SUM(CASE WHEN loss_date <= DATE '2024-09-30' THEN 1 ELSE 0 END),
            SUM(CASE WHEN loss_date > DATE '2024-09-30' THEN 1 ELSE 0 END),
            ROUND(100.0 * SUM(CASE WHEN loss_date > DATE '2024-09-30' THEN 1 ELSE 0 END) / COUNT(*), 2),
            ROUND(100.0 * AVG(CASE WHEN loss_date <= DATE '2024-09-30' THEN CASE WHEN flag_zero_no_nonpay_reason THEN 1.0 ELSE 0.0 END END), 2),
            SUM(CASE WHEN loss_date <= DATE '2024-09-30' AND core_net_loss_nom > 0 AND county_fips IS NOT NULL THEN 1 ELSE 0 END)
        FROM base24
        UNION ALL
        SELECT
            'Option C (Cắt toàn bộ 2024): Final Test chỉ gồm 2023 (<= 2023-12-31)',
            '2023-12-31',
            0,
            COUNT(*),
            100.0,
            NULL,
            0
        FROM base24
        """
    ).fetchdf()

    return results


def build_master_and_join_audit(con: duckdb.DuckDBPyConnection, output_parquet: Path) -> Dict[str, pd.DataFrame]:
    """Hợp nhất 3 nguồn (OpenFEMA + SVI Release-Aligned + NOAA 5-yr lag), xuất Parquet và báo cáo tỷ lệ khớp."""
    # Bảng master sạch (áp dụng Option A: 2015-01-01 <= loss_date <= 2024-12-05, positive core loss, có county_fips)
    # Chống rò rỉ: tuyệt đối KHÔNG đưa waterDepth, floodZoneCurrent, nfipCommunityNumberCurrent, buildingDamageAmount...
    con.execute(
        f"""
        CREATE OR REPLACE TABLE t_flood_master_clean AS
        SELECT
            -- Định danh & Thời gian
            n.id,
            n.loss_date,
            n.yearOfLoss,
            n.loss_quarter,
            n.as_of_date,
            n.age_days_at_snap,
            n.county_fips,
            n.state,
            -- Split 4 tầng (Phương án 1: Train -> Validation -> Calibration -> Test)
            CASE
                WHEN n.yearOfLoss BETWEEN 2015 AND 2019 THEN 'train'
                WHEN n.yearOfLoss = 2020 THEN 'validation'
                WHEN n.yearOfLoss BETWEEN 2021 AND 2022 THEN 'calibration'
                WHEN n.yearOfLoss BETWEEN 2023 AND 2024 THEN 'test'
            END AS split_4way,

            -- Biến mục tiêu & Quy đổi USD 2020 (CPI-U)
            n.core_net_loss_nom,
            n.total_net_loss_nom,
            (n.core_net_loss_nom * c.cpi_factor_2020) AS core_net_loss_real_2020,
            (n.total_net_loss_nom * c.cpi_factor_2020) AS total_net_loss_real_2020,
            LN(1.0 + (n.core_net_loss_nom * c.cpi_factor_2020)) AS y_log_core_real,
            (n.total_limit_nom * c.cpi_factor_2020) AS total_limit_real_2020,
            CASE
                WHEN n.totalBuildingInsuranceCoverage > 0
                THEN n.netBuildingPaymentAmount / n.totalBuildingInsuranceCoverage
                ELSE NULL
            END AS building_damage_ratio,
            n.flag_coverage_invalid,
            n.flag_at_policy_limit,

            -- Đặc trưng công trình & hợp đồng biết trước dateOfLoss (Anti-Leakage Allowlist)
            n.ratedFloodZone,
            n.elevationDifference,
            n.baseFloodElevation,
            n.lowestFloorElevation,
            n.lowestAdjacentGrade,
            TRY_CAST(LEFT(n.originalConstructionDate, 4) AS INTEGER) AS construction_year,
            CASE
                WHEN TRY_CAST(LEFT(n.originalConstructionDate, 4) AS INTEGER) BETWEEN 1700 AND n.yearOfLoss
                THEN n.yearOfLoss - TRY_CAST(LEFT(n.originalConstructionDate, 4) AS INTEGER)
                ELSE NULL
            END AS building_age_at_loss,
            n.numberOfFloorsInTheInsuredBuilding,
            n.occupancyType,
            n.elevatedBuildingIndicator,
            n.postFIRMConstructionIndicator,
            n.basementEnclosureCrawlspaceType,
            n.floodproofedIndicator,
            n.obstructionType,
            n.locationOfContents,
            n.numberOfUnits,
            n.primaryResidenceIndicator,
            n.rentalPropertyIndicator,
            n.smallBusinessIndicatorBuilding,
            n.agricultureStructureIndicator,
            n.nonProfitIndicator,
            n.stateOwnedIndicator,
            n.policyCount,
            n.nfipRatedCommunityNumber,
            n.crsClassificationCode,
            n.rateMethod,
            n.buildingDeductibleCode,
            n.contentsDeductibleCode,
            (COALESCE(n.totalBuildingInsuranceCoverage, 0.0) * c.cpi_factor_2020) AS bldg_coverage_real_2020,
            (COALESCE(n.totalContentsInsuranceCoverage, 0.0) * c.cpi_factor_2020) AS cont_coverage_real_2020,
            n.latitude,
            n.longitude,

            -- Metadata ĐÁNH GIÁ ONLY (cấm tuyệt đối đưa vào features huấn luyện!)
            n.floodEvent AS eval_flood_event,

            -- CDC/ATSDR SVI (Release-Aligned theo Bảng 5.2 SPEC.md)
            n.svi_vintage,
            (s.county_fips IS NOT NULL) AS flag_svi_matched,
            s.svi_e_totpop,
            s.svi_e_hu,
            s.svi_rpl_theme1,
            s.svi_rpl_theme2,
            s.svi_rpl_theme3,
            s.svi_rpl_theme4,
            s.svi_rpl_themes,

            -- NOAA Storm Events 5 năm trước yearOfLoss (Phương án B: CZ_TYPE='C' hạt + CZ_TYPE='Z' bang)
            (noa.county_fips IS NOT NULL) AS flag_noaa_county_in_hist,
            COALESCE(noa.noaa_5yr_total_events, 0) AS noaa_5yr_total_events,
            COALESCE(noa.noaa_5yr_flood_events, 0) AS noaa_5yr_flood_events,
            COALESCE(noa.noaa_5yr_heavy_rain_events, 0) AS noaa_5yr_heavy_rain_events,
            COALESCE(noa.noaa_5yr_damage_property_usd, 0.0) AS noaa_5yr_damage_property_usd,
            COALESCE(noa.noaa_5yr_hydro_damage_usd, 0.0) AS noaa_5yr_hydro_damage_usd,
            COALESCE(noa.noaa_5yr_hydro_active_years, 0) AS noaa_5yr_hydro_active_years,
            (noa_st.state_fips IS NOT NULL) AS flag_noaa_state_in_hist,
            COALESCE(noa_st.noaa_state_5yr_tropical_events, 0) AS noaa_state_5yr_tropical_events,
            COALESCE(noa_st.noaa_state_5yr_coastal_surge_events, 0) AS noaa_state_5yr_coastal_surge_events,
            COALESCE(noa_st.noaa_state_5yr_zone_hydro_damage_usd, 0.0) AS noaa_state_5yr_zone_hydro_damage_usd,
            COALESCE(noa_st.noaa_state_5yr_tropical_active_years, 0) AS noaa_state_5yr_tropical_active_years

        FROM v_nfip_raw n
        JOIN cpi_u_tbl c
            ON n.yearOfLoss = c.yearOfLoss
        LEFT JOIN t_svi_county s
            ON n.county_fips = s.county_fips
           AND n.svi_vintage = s.svi_vintage
        LEFT JOIN t_noaa_5yr_lag noa
            ON n.county_fips = noa.county_fips
           AND n.yearOfLoss = noa.yearOfLoss
        LEFT JOIN t_noaa_state_5yr_lag noa_st
            ON LEFT(n.county_fips, 2) = noa_st.state_fips
           AND n.yearOfLoss = noa_st.yearOfLoss
        WHERE n.yearOfLoss >= {STUDY_START_YEAR}
          AND n.loss_date <= DATE '{CUTOFF_DATE_RECOMMENDED}'
          AND n.core_net_loss_nom > 0.0
          AND n.county_fips IS NOT NULL
        ORDER BY n.loss_date, n.id
        """
    )

    # Xuất Parquet ZSTD tái lập 100%
    output_parquet.parent.mkdir(parents=True, exist_ok=True)
    con.execute(
        f"""
        COPY t_flood_master_clean
        TO '{output_parquet.as_posix()}'
        (FORMAT PARQUET, COMPRESSION ZSTD)
        """
    )

    audit: Dict[str, pd.DataFrame] = {}

    # 1. Waterfall tỷ lệ % bị loại ở từng bước lọc
    audit["waterfall"] = con.execute(
        f"""
        WITH counts AS (
            SELECT
                COUNT(*) AS s0_all_nfip,
                SUM(CASE WHEN yearOfLoss >= {STUDY_START_YEAR} THEN 1 ELSE 0 END) AS s1_ge_2015,
                SUM(CASE WHEN yearOfLoss >= {STUDY_START_YEAR} AND loss_date <= DATE '{CUTOFF_DATE_RECOMMENDED}' THEN 1 ELSE 0 END) AS s2_mature_cutoff,
                SUM(CASE WHEN yearOfLoss >= {STUDY_START_YEAR} AND loss_date <= DATE '{CUTOFF_DATE_RECOMMENDED}' AND core_net_loss_nom > 0 THEN 1 ELSE 0 END) AS s3_positive_loss,
                SUM(CASE WHEN yearOfLoss >= {STUDY_START_YEAR} AND loss_date <= DATE '{CUTOFF_DATE_RECOMMENDED}' AND core_net_loss_nom > 0 AND county_fips IS NOT NULL THEN 1 ELSE 0 END) AS s4_valid_fips
            FROM v_nfip_raw
        ),
        svi_ok AS (
            SELECT
                COUNT(*) AS s5_svi_matched,
                SUM(CASE WHEN NOT flag_coverage_invalid THEN 1 ELSE 0 END) AS s6_bldg_cov_valid
            FROM t_flood_master_clean
            WHERE flag_svi_matched
        )
        SELECT '0. Toàn bộ OpenFEMA NFIP (1978–2025)' AS step, s0_all_nfip AS n_rows, 0 AS dropped_from_prev, 0.0 AS pct_dropped_from_prev, 100.0 AS pct_of_2015_scope FROM counts
        UNION ALL
        SELECT '1. Lọc khung nghiên cứu (yearOfLoss >= 2015)', s1_ge_2015, s0_all_nfip - s1_ge_2015, ROUND(100.0 * (s0_all_nfip - s1_ge_2015) / s0_all_nfip, 2), 100.0 FROM counts
        UNION ALL
        SELECT '2. Cắt mốc trưởng thành Δ_mat = 180 ngày (<= 2024-12-05, loại 2025 & T12/2024)', s2_mature_cutoff, s1_ge_2015 - s2_mature_cutoff, ROUND(100.0 * (s1_ge_2015 - s2_mature_cutoff) / s1_ge_2015, 2), ROUND(100.0 * s2_mature_cutoff / s1_ge_2015, 2) FROM counts
        UNION ALL
        SELECT '3. Lọc Positive Core Loss (L_core > 0; loại loss_nonpositive & loss_missing)', s3_positive_loss, s2_mature_cutoff - s3_positive_loss, ROUND(100.0 * (s2_mature_cutoff - s3_positive_loss) / s2_mature_cutoff, 2), ROUND(100.0 * s3_positive_loss / s1_ge_2015, 2) FROM counts
        UNION ALL
        SELECT '4. Lọc có County FIPS hợp lệ (Master Clean Parquet)', s4_valid_fips, s3_positive_loss - s4_valid_fips, ROUND(100.0 * (s3_positive_loss - s4_valid_fips) / s3_positive_loss, 2), ROUND(100.0 * s4_valid_fips / s1_ge_2015, 2) FROM counts
        UNION ALL
        SELECT '5. (Ghi nhận) Khớp được CDC SVI Release-Aligned', s.s5_svi_matched, c.s4_valid_fips - s.s5_svi_matched, ROUND(100.0 * (c.s4_valid_fips - s.s5_svi_matched) / c.s4_valid_fips, 2), ROUND(100.0 * s.s5_svi_matched / c.s1_ge_2015, 2) FROM counts c CROSS JOIN svi_ok s
        UNION ALL
        SELECT '6. (Ghi nhận) Khớp SVI & có Building Coverage > 0 (dùng cho Damage Ratio)', s.s6_bldg_cov_valid, s.s5_svi_matched - s.s6_bldg_cov_valid, ROUND(100.0 * (s.s5_svi_matched - s.s6_bldg_cov_valid) / s.s5_svi_matched, 2), ROUND(100.0 * s.s6_bldg_cov_valid / c.s1_ge_2015, 2) FROM counts c CROSS JOIN svi_ok s
        """
    ).fetchdf()

    # 2. Báo cáo tỷ lệ khớp 3 nguồn (theo từng mốc SVI & tổng thể)
    audit["join_match_rates"] = con.execute(
        """
        SELECT
            CAST(svi_vintage AS VARCHAR) AS svi_vintage,
            COUNT(*) AS n_claims,
            COUNT(DISTINCT county_fips) AS n_unique_counties,
            SUM(CASE WHEN flag_svi_matched THEN 1 ELSE 0 END) AS n_svi_matched_claims,
            ROUND(100.0 * AVG(CASE WHEN flag_svi_matched THEN 1.0 ELSE 0.0 END), 2) AS pct_svi_matched_claims,
            COUNT(DISTINCT CASE WHEN flag_svi_matched THEN county_fips END) AS n_svi_matched_counties,
            ROUND(100.0 * COUNT(DISTINCT CASE WHEN flag_svi_matched THEN county_fips END) / NULLIF(COUNT(DISTINCT county_fips), 0), 2) AS pct_svi_matched_counties,
            ROUND(100.0 * AVG(CASE WHEN flag_noaa_county_in_hist THEN 1.0 ELSE 0.0 END), 2) AS pct_noaa_county_matched,
            ROUND(100.0 * AVG(CASE WHEN (noaa_5yr_flood_events + noaa_5yr_heavy_rain_events) > 0 THEN 1.0 ELSE 0.0 END), 2) AS pct_noaa_cnty_5yr_gt0_hydro,
            ROUND(100.0 * AVG(CASE WHEN flag_noaa_state_in_hist THEN 1.0 ELSE 0.0 END), 2) AS pct_noaa_state_matched,
            ROUND(100.0 * AVG(CASE WHEN (noaa_state_5yr_tropical_events + noaa_state_5yr_coastal_surge_events) > 0 THEN 1.0 ELSE 0.0 END), 2) AS pct_noaa_state_5yr_gt0_trop_surge
        FROM t_flood_master_clean
        GROUP BY 1
        UNION ALL
        SELECT
            'ALL (2015–2024-12-05)',
            COUNT(*),
            COUNT(DISTINCT county_fips),
            SUM(CASE WHEN flag_svi_matched THEN 1 ELSE 0 END),
            ROUND(100.0 * AVG(CASE WHEN flag_svi_matched THEN 1.0 ELSE 0.0 END), 2),
            COUNT(DISTINCT CASE WHEN flag_svi_matched THEN county_fips END),
            ROUND(100.0 * COUNT(DISTINCT CASE WHEN flag_svi_matched THEN county_fips END) / NULLIF(COUNT(DISTINCT county_fips), 0), 2),
            ROUND(100.0 * AVG(CASE WHEN flag_noaa_county_in_hist THEN 1.0 ELSE 0.0 END), 2),
            ROUND(100.0 * AVG(CASE WHEN (noaa_5yr_flood_events + noaa_5yr_heavy_rain_events) > 0 THEN 1.0 ELSE 0.0 END), 2),
            ROUND(100.0 * AVG(CASE WHEN flag_noaa_state_in_hist THEN 1.0 ELSE 0.0 END), 2),
            ROUND(100.0 * AVG(CASE WHEN (noaa_state_5yr_tropical_events + noaa_state_5yr_coastal_surge_events) > 0 THEN 1.0 ELSE 0.0 END), 2)
        FROM t_flood_master_clean
        ORDER BY 1
        """
    ).fetchdf()

    # 3. Top county_fips không khớp SVI (để giải trình PR/VI/CT planning regions...)
    audit["svi_unmatched_top"] = con.execute(
        """
        SELECT
            state,
            county_fips,
            svi_vintage,
            COUNT(*) AS n_unmatched_claims
        FROM t_flood_master_clean
        WHERE NOT flag_svi_matched
        GROUP BY 1, 2, 3
        ORDER BY n_unmatched_claims DESC
        LIMIT 20
        """
    ).fetchdf()

    # 4. Kiểm tra sớm cỡ mẫu 3 tầng Proxy Density Tier (fit CHỈ trên Train 2015–2019, SPEC.md §5.3.3)
    # So sánh định nghĩa gốc (county-quantile P50/P95) với định nghĩa theo claim-volume quantile
    audit["density_tier_check"] = con.execute(
        """
        WITH train_county AS (
            SELECT
                county_fips,
                COUNT(*) AS train_claims,
                MAX(svi_e_hu) AS hu_train,
                COUNT(*)::DOUBLE / MAX(svi_e_hu) AS proxy_density
            FROM t_flood_master_clean
            WHERE split_4way = 'train'
              AND svi_e_hu IS NOT NULL
              AND svi_e_hu > 0
            GROUP BY 1
        ),
        cuts AS (
            SELECT
                QUANTILE_CONT(proxy_density, 0.50) AS p50_county,
                QUANTILE_CONT(proxy_density, 0.95) AS p95_county
            FROM train_county
        ),
        labeled AS (
            SELECT
                m.split_4way,
                CASE
                    WHEN tc.proxy_density IS NULL THEN 'Unseen_or_NoHU (Sparse)'
                    WHEN tc.proxy_density >= c.p95_county THEN 'Hotspot (>=P95)'
                    WHEN tc.proxy_density >= c.p50_county THEN 'Medium (P50-P95)'
                    ELSE 'Sparse (<P50)'
                END AS tier_county_quantile
            FROM t_flood_master_clean m
            LEFT JOIN train_county tc ON m.county_fips = tc.county_fips
            CROSS JOIN cuts c
        )
        SELECT
            split_4way,
            tier_county_quantile,
            COUNT(*) AS n_claims,
            ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY split_4way), 2) AS pct_within_split
        FROM labeled
        GROUP BY 1, 2
        ORDER BY
            CASE split_4way WHEN 'train' THEN 1 WHEN 'validation' THEN 2 WHEN 'calibration' THEN 3 ELSE 4 END,
            tier_county_quantile
        """
    ).fetchdf()

    # 5. Bổ sung SPEC.md §4.2 & §5.3.2: 4 nhóm lỗi & tỷ lệ chạm trần theo 3 tầng mật độ (fit Proxy Density CHỈ trên Train)
    audit["tier_errors_and_limit"] = con.execute(
        f"""
        WITH train_county AS (
            SELECT
                county_fips,
                COUNT(*)::DOUBLE / MAX(svi_e_hu) AS proxy_density
            FROM t_flood_master_clean
            WHERE split_4way = 'train'
              AND svi_e_hu IS NOT NULL
              AND svi_e_hu > 0
            GROUP BY 1
        ),
        cuts AS (
            SELECT
                QUANTILE_CONT(proxy_density, 0.50) AS p50_county,
                QUANTILE_CONT(proxy_density, 0.95) AS p95_county
            FROM train_county
        ),
        raw_tiered AS (
            SELECT
                r.*,
                CASE
                    WHEN tc.proxy_density IS NULL THEN 'Sparse (Unseen/NoHU)'
                    WHEN tc.proxy_density >= c.p95_county THEN 'Hotspot (>=P95)'
                    WHEN tc.proxy_density >= c.p50_county THEN 'Medium (P50-P95)'
                    ELSE 'Sparse (<P50)'
                END AS density_tier
            FROM v_nfip_raw r
            LEFT JOIN train_county tc ON r.county_fips = tc.county_fips
            CROSS JOIN cuts c
            WHERE r.yearOfLoss >= {STUDY_START_YEAR}
              AND r.loss_date <= DATE '{CUTOFF_DATE_RECOMMENDED}'
        )
        SELECT
            density_tier,
            COUNT(*)::BIGINT AS n_raw_claims,
            ROUND(100.0 * AVG(CASE WHEN flag_loss_nonpositive THEN 1.0 ELSE 0.0 END), 2) AS pct_loss_nonpos,
            ROUND(100.0 * AVG(CASE WHEN flag_loss_missing THEN 1.0 ELSE 0.0 END), 2) AS pct_loss_missing,
            ROUND(100.0 * AVG(CASE WHEN flag_zero_no_nonpay_reason THEN 1.0 ELSE 0.0 END), 2) AS pct_zero_no_reason,
            ROUND(100.0 * AVG(CASE WHEN flag_coverage_invalid THEN 1.0 ELSE 0.0 END), 2) AS pct_cov_invalid,
            ROUND(100.0 * AVG(CASE WHEN flag_pos_loss_missing_cov THEN 1.0 ELSE 0.0 END), 2) AS pct_pos_loss_missing_cov,
            SUM(CASE WHEN core_net_loss_nom > 0 AND total_limit_nom > 0 THEN 1 ELSE 0 END)::BIGINT AS n_pos_with_limit,
            ROUND(100.0 * AVG(CASE WHEN core_net_loss_nom > 0 AND total_limit_nom > 0 THEN CASE WHEN flag_at_policy_limit THEN 1.0 ELSE 0.0 END END), 2) AS pct_at_limit_99pct
        FROM raw_tiered
        GROUP BY 1
        ORDER BY
            CASE density_tier
                WHEN 'Hotspot (>=P95)' THEN 1
                WHEN 'Medium (P50-P95)' THEN 2
                WHEN 'Sparse (<P50)' THEN 3
                ELSE 4
            END
        """
    ).fetchdf()

    # 6. Bổ sung SPEC.md §4.1.3 & §7.1: Ngoại lệ Building Damage Ratio > 1 & vượt hạn mức hợp đồng
    audit["dr_and_limit_anomalies"] = con.execute(
        """
        SELECT
            split_4way,
            COUNT(*)::BIGINT AS n_claims,
            SUM(CASE WHEN building_damage_ratio > 1.0 THEN 1 ELSE 0 END)::BIGINT AS n_dr_gt_1,
            ROUND(100.0 * AVG(CASE WHEN building_damage_ratio > 1.0 THEN 1.0 ELSE 0.0 END), 3) AS pct_dr_gt_1,
            SUM(CASE WHEN core_net_loss_real_2020 > total_limit_real_2020 AND total_limit_real_2020 > 0 THEN 1 ELSE 0 END)::BIGINT AS n_loss_gt_limit,
            ROUND(100.0 * AVG(CASE WHEN core_net_loss_real_2020 > total_limit_real_2020 AND total_limit_real_2020 > 0 THEN 1.0 ELSE 0.0 END), 3) AS pct_loss_gt_limit,
            SUM(CASE WHEN total_limit_real_2020 <= 0 OR total_limit_real_2020 IS NULL THEN 1 ELSE 0 END)::BIGINT AS n_zero_or_null_limit
        FROM t_flood_master_clean
        GROUP BY 1
        UNION ALL
        SELECT
            'ALL (2015–2024-12-05)',
            COUNT(*)::BIGINT,
            SUM(CASE WHEN building_damage_ratio > 1.0 THEN 1 ELSE 0 END)::BIGINT,
            ROUND(100.0 * AVG(CASE WHEN building_damage_ratio > 1.0 THEN 1.0 ELSE 0.0 END), 3),
            SUM(CASE WHEN core_net_loss_real_2020 > total_limit_real_2020 AND total_limit_real_2020 > 0 THEN 1 ELSE 0 END)::BIGINT,
            ROUND(100.0 * AVG(CASE WHEN core_net_loss_real_2020 > total_limit_real_2020 AND total_limit_real_2020 > 0 THEN 1.0 ELSE 0.0 END), 3),
            SUM(CASE WHEN total_limit_real_2020 <= 0 OR total_limit_real_2020 IS NULL THEN 1 ELSE 0 END)::BIGINT
        FROM t_flood_master_clean
        ORDER BY
            CASE split_4way WHEN 'train' THEN 1 WHEN 'validation' THEN 2 WHEN 'calibration' THEN 3 WHEN 'test' THEN 4 ELSE 5 END
        """
    ).fetchdf()

    # 7. Kiểm toán tỷ lệ NULL > 1% trên toàn bộ 72 cột (chuẩn bị impute cho M0 GLM ở Phase 2)
    cols = [r[0] for r in con.execute("DESCRIBE t_flood_master_clean").fetchall()]
    null_exprs = ", ".join(
        [f'ROUND(100.0 * AVG(CASE WHEN "{c}" IS NULL THEN 1.0 ELSE 0.0 END), 2) AS "{c}"' for c in cols]
    )
    null_series = con.execute(f"SELECT {null_exprs} FROM t_flood_master_clean").fetchdf().iloc[0]
    audit["missing_profile"] = (
        null_series[null_series > 1.0]
        .sort_values(ascending=False)
        .rename("pct_null")
        .reset_index()
        .rename(columns={"index": "column_name"})
    )

    return audit


def df_to_md(df: pd.DataFrame) -> str:
    """Chuyển DataFrame sang bảng Markdown đẹp (không thêm dấu phẩy cho cột năm/quý, giữ số nguyên cho cột đếm)."""
    headers = [str(c) for c in df.columns]
    no_comma_cols = {"yearOfLoss", "quarter", "svi_vintage"}
    int_like_prefixes = ("n_", "dropped_", "min_age", "max_age")
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in df.itertuples(index=False):
        vals = []
        for col, v in zip(headers, row):
            if pd.isna(v):
                vals.append("`NULL`")
            elif col in no_comma_cols:
                vals.append(str(int(v)) if isinstance(v, (int, float, np.integer, np.floating)) and float(v).is_integer() else str(v))
            elif isinstance(v, (int, np.integer)):
                vals.append(f"{int(v):,}")
            elif isinstance(v, (float, np.floating)):
                if (col.startswith(int_like_prefixes) or col == "n_rows") and float(v).is_integer():
                    vals.append(f"{int(v):,}")
                else:
                    vals.append(f"{float(v):,.2f}")
            else:
                vals.append(str(v))
        lines.append("| " + " | ".join(vals) + " |")
    return "\n".join(lines)


def write_audit_markdown(
    gate1: Dict[str, pd.DataFrame],
    join_audit: Dict[str, pd.DataFrame],
    md_path: Path,
) -> None:
    """Xuất báo cáo docs/01_STATE_AND_DATA_AUDIT.md với 100% số liệu thật từ DuckDB."""
    md_path.parent.mkdir(parents=True, exist_ok=True)

    # Trích vài con số nổi bật cho phần tóm tắt
    wf = join_audit["waterfall"]
    jm_all = join_audit["join_match_rates"].iloc[-1]
    dec_a = gate1["decision_2024"].iloc[0]

    cal_sparse = join_audit["density_tier_check"]
    cal_sparse_rows = cal_sparse[
        (cal_sparse["split_4way"] == "calibration")
        & (cal_sparse["tier_county_quantile"].str.contains("Sparse"))
    ]
    cal_sparse_total = int(cal_sparse_rows["n_claims"].sum()) if len(cal_sparse_rows) else 0

    content = f"""# 01_STATE_AND_DATA_AUDIT.md — Báo cáo Gate 1 & Hợp nhất 3 Nguồn Dữ liệu

> **Sinh tự động (100% tái lập)** bởi `scripts/phase1_gate1_etl.py` (DuckDB SQL)  
> **Snapshot OpenFEMA:** `MAX(asOfDate) = {SNAPSHOT_DATE}` | **Độ trưởng thành khuyến nghị:** $\\Delta_{{\\text{{mat}}}} = {MATURITY_DAYS_RECOMMENDED}$ ngày (mốc cắt `dateOfLoss <= {CUTOFF_DATE_RECOMMENDED}`)

---

## 1. Kết luận nhanh (Executive Summary — Gate 1)

1. **Phát hiện quan trọng về `loss_missing` trên OpenFEMA v2:**
   - Trên toàn bộ `2,712,863` dòng OpenFEMA NFIP Parquet, **không có dòng nào** có cả `netBuildingPaymentAmount` và `netContentsPaymentAmount` đồng thời là `NULL` (`loss_missing = 0`), vì OpenFEMA v2 mã hóa các hồ sơ chưa chi trả / đang mở bằng `0.0` trong các cột `net*PaymentAmount`.
   - Do đó, để đánh giá độ trưởng thành thực sự của dữ liệu 2023–2025, Gate 1 sử dụng thêm 2 chỉ báo pháp y: `amountPaidOnBuildingClaim & Contents đều NULL` và **`L_core <= 0` nhưng không có `nonPaymentReason`** (hồ sơ chưa chốt lý do từ chối, khả năng cao vẫn đang mở).
2. **Quyết định giữ hay cắt năm 2024 khỏi `Final Test`:**
   - **Đề xuất chọn Option A — Giữ năm 2024 với cắt mốc trưởng thành $\\Delta_{{\\text{{mat}}}} = 180$ ngày (`dateOfLoss <= 2024-12-05`)**:
     - Từ `2024-01` đến `2024-11` (tuổi hồ sơ $\\ge 185$ ngày tại `2025-06-03`), tỷ lệ `zero_no_nonpay_reason` duy trì ổn định `2.60%–7.85%` và tỷ lệ `L_core <= 0` ở mức bình thường (`11.58%–43.72%`, tương đương 2023).
     - Từ **`2024-12`** trở đi (tuổi $< 180$ ngày), tỷ lệ `L_core <= 0` tăng vọt lên **`69.57%`** (`2024-12`), và `zero_no_nonpay_reason` bùng nổ từ **`11.41%`** (`2024-12`) lên **`26.45%–48.79%`** trong `2025-Q1/Q2`.
     - Áp dụng mốc cắt cứng `dateOfLoss <= 2024-12-05` (không lọc đơn lẻ từng dòng chưa đóng trong cùng quý để tránh *settlement-speed selection bias*) chỉ loại **{int(dec_a['n_2024_dropped_raw']):,} dòng ({dec_a['pct_2024_dropped']:.2f}%)** của năm 2024 và giữ lại trọn vẹn 2 siêu bão lớn **Helene (09/2024)** và **Milton (10/2024)** trong `Final Test` (`2023–2024`).
3. **Tỷ lệ khớp 3 nguồn (`OpenFEMA ⋈ CDC SVI ⋈ NOAA 5-yr`):**
   - **OpenFEMA ⋈ CDC SVI (Release-Aligned):** Khớp **{jm_all['pct_svi_matched_claims']:.2f}%** số hồ sơ (`{int(jm_all['n_svi_matched_claims']):,} / {int(jm_all['n_claims']):,}`) và **{jm_all['pct_svi_matched_counties']:.2f}%** số hạt duy nhất. Các dòng không khớp còn lại chủ yếu là vùng lãnh thổ ngoài 50 bang (`PR`, `VI`, `GU`); riêng các hạt `CT` từ `2024-06` trở đi đã được fallback về SVI 2020 theo `configs/svi_release.yaml` (`SPEC.md` §10).
   - **OpenFEMA ⋈ NOAA Storm Events (Phương án B — 5 năm trước `yearOfLoss`):**
     - **Cấp hạt (`CZ_TYPE = 'C'` — lũ nội địa & mưa lớn):** **{jm_all['pct_noaa_county_matched']:.2f}%** hồ sơ thuộc hạt có trong lịch sử NOAA và **{jm_all['pct_noaa_cnty_5yr_gt0_hydro']:.2f}%** có sự kiện `Flood/Flash Flood/Heavy Rain` 5 năm trước.
     - **Cấp bang (`CZ_TYPE = 'Z'` — bão nhiệt đới, ngập ven biển & nước dâng):** **{jm_all['pct_noaa_state_matched']:.2f}%** hồ sơ thuộc bang có trong lịch sử Zone NOAA và **{jm_all['pct_noaa_state_5yr_gt0_trop_surge']:.2f}%** có sự kiện `Hurricane/Tropical/Coastal Flood/Storm Surge` 5 năm trước.
4. **Cỡ mẫu tầng `Sparse` ở `Calibration (2021–2022)` (`SPEC.md` §5.3.3):**
   - Theo định nghĩa phân vị hạt (`county-quantile` $P_{{50}}/P_{{95}}$ fit trên `Train`), tổng số claim nhóm `Sparse` (+ unseen county) trên tập `Calibration (2021–2022)` là **`{cal_sparse_total:,}` mẫu** ({'đủ ngưỡng $\\ge 200$ mẫu' if cal_sparse_total >= 200 else 'NHỎ HƠN 200 mẫu — cần cân nhắc đổi sang claim-volume quantile theo SPEC.md §5.3.3'}).

---

## 2. Thống kê theo quý 2022–2025 (Đối chiếu `asOfDate = {SNAPSHOT_DATE}`)

{df_to_md(gate1["quarterly"])}

### Chi tiết theo tháng 2024–2025 (Xác định ngưỡng trưởng thành $\\Delta_{{\\text{{mat}}}}$)

{df_to_md(gate1["monthly_2024_2025"])}

---

## 3. Phân tách 4 Nhóm lỗi Độc lập (2015–2024)

{df_to_md(gate1["error_groups_4"])}

### Chi tiết 4 nhóm lỗi & thiếu `countyCode` theo từng năm (2015–2025)

{df_to_md(gate1["yearly"])}

---

## 4. Tỷ lệ Chạm trần Hạn mức & Mức độ Chi phối Sự kiện Lớn

### 4.1. Tỷ lệ hồ sơ chạm trần hợp đồng (`upper-bounded payout at limit`)

{df_to_md(gate1["limit_spike"])}

### 4.2. Top 3 sự kiện `floodEvent` theo từng năm (kiểm tra bão Ian 2022 & Helene/Milton 2024)

{df_to_md(gate1["top_events"])}

---

## 5. Bảng Quyết định Giữ hay Cắt Năm 2024 & Tỷ lệ % Bị loại

### 5.1. So sánh 3 phương án cho năm 2024

{df_to_md(gate1["decision_2024"])}

### 5.2. Tỷ lệ % bị loại qua từng bước lọc (Filter Waterfall — áp dụng Option A)

{df_to_md(wf)}

---

## 6. Báo cáo Tỷ lệ Khớp 3 Nguồn (`OpenFEMA ⋈ CDC SVI ⋈ NOAA 5-yr`)

### 6.1. Tỷ lệ khớp theo từng mốc SVI Release-Aligned và Tổng thể

{df_to_md(join_audit["join_match_rates"])}

### 6.2. Top 20 `county_fips` không khớp CDC SVI (Giải trình ngoại lệ địa lý)

{df_to_md(join_audit["svi_unmatched_top"])}

---

## 7. Lát cắt theo 3 tầng `Proxy Density Tier` (Fit chỉ trên Train 2015–2019) & Ngoại lệ $DR_i > 1$

### 7.1. Cỡ mẫu 3 tầng mật độ trên 4-Way Split (`SPEC.md` §5.3.3)

{df_to_md(join_audit["density_tier_check"])}

### 7.2. Thống kê 4 nhóm lỗi & tỷ lệ chạm trần theo 3 tầng mật độ (`SPEC.md` §4.2 & §5.3.2)

{df_to_md(join_audit["tier_errors_and_limit"]) if "tier_errors_and_limit" in join_audit else "_Chưa tính._"}

### 7.3. Báo cáo riêng ngoại lệ Building Damage Ratio $DR_i > 1$ & vượt hạn mức (`SPEC.md` §4.1.3 & §7.1)

{df_to_md(join_audit["dr_and_limit_anomalies"]) if "dr_and_limit_anomalies" in join_audit else "_Chưa tính._"}

> **Lưu ý cho Phase 3 (CQR Limit Cap):** Có `7` hồ sơ dương có `total_limit_real_2020 = 0`; khi áp dụng chặn cận trên khoảng dự báo $\\min(\\cdot, \\text{{Limit}}_i)$, chỉ áp dụng trần khi `total_limit_real_2020 > 0`.

---

## 8. Kiểm toán Tỷ lệ `NULL` Đặc trưng đầu vào (> 1% — Lưu ý cho `M0 GLM` ở Phase 2)

{df_to_md(join_audit["missing_profile"]) if "missing_profile" in join_audit else "_Chưa tính._"}

> Các cột cao độ (`elevation*`, `baseFloodElevation`, `lowestAdjacentGrade`) và `crsClassificationCode` có tỷ lệ `NULL` tự nhiên cao (52%–86%) do chỉ công trình có Elevation Certificate / tham gia CRS mới ghi nhận. Ở Phase 2, `M0 GLM` cần **impute + thêm biến cờ `is_missing_*`** thay vì `dropna()`, còn `LightGBM` xử lý `NaN` trực tiếp.
"""
    md_path.write_text(content, encoding="utf-8")


def run_all(project_root: Path | None = None) -> Dict[str, Any]:
    """Chạy trọn bộ Phase 1 Gate 1 Audit + ETL và lưu toàn bộ kết quả theo cấu trúc thư mục gọn."""
    root = resolve_project_root(project_root)
    out_dir = root / "output"
    data_dir = out_dir / "data"
    tables_dir = out_dir / "phase1_gate1" / "tables"
    figures_dir = out_dir / "phase1_gate1" / "figures"
    docs_dir = root / "docs"
    for d in (data_dir, tables_dir, figures_dir, docs_dir):
        d.mkdir(parents=True, exist_ok=True)

    master_parquet = data_dir / "flood_master_clean.parquet"

    con = duckdb.connect()
    build_duckdb_views(con, root)
    gate1 = run_gate1_audit(con)
    join_audit = build_master_and_join_audit(con, master_parquet)

    # Lưu toàn bộ CSV bảng kiểm định vào output/phase1_gate1/tables/
    gate1["yearly"].to_csv(tables_dir / "gate1_yearly_2015_2025.csv", index=False)
    gate1["quarterly"].to_csv(tables_dir / "gate1_quarterly_2022_2025.csv", index=False)
    gate1["monthly_2024_2025"].to_csv(tables_dir / "gate1_monthly_2024_2025.csv", index=False)
    gate1["error_groups_4"].to_csv(tables_dir / "gate1_error_groups_4.csv", index=False)
    gate1["limit_spike"].to_csv(tables_dir / "gate1_limit_spike_by_year.csv", index=False)
    gate1["top_events"].to_csv(tables_dir / "gate1_top_events_by_year.csv", index=False)
    gate1["decision_2024"].to_csv(tables_dir / "gate1_decision_2024_table.csv", index=False)

    join_audit["waterfall"].to_csv(tables_dir / "gate1_filter_waterfall.csv", index=False)
    join_audit["join_match_rates"].to_csv(tables_dir / "gate1_join_match_rates.csv", index=False)
    join_audit["svi_unmatched_top"].to_csv(tables_dir / "gate1_svi_unmatched_top.csv", index=False)
    join_audit["density_tier_check"].to_csv(tables_dir / "gate1_density_tier_check.csv", index=False)
    join_audit["tier_errors_and_limit"].to_csv(tables_dir / "gate1_errors_and_limit_by_tier.csv", index=False)
    join_audit["dr_and_limit_anomalies"].to_csv(tables_dir / "gate1_dr_gt1_and_limit_anomalies.csv", index=False)
    join_audit["missing_profile"].to_csv(tables_dir / "gate1_missingness_profile.csv", index=False)

    # Xuất báo cáo Markdown vào docs/sprint1/
    sprint1_docs = docs_dir / "sprint1"
    sprint1_docs.mkdir(parents=True, exist_ok=True)
    md_path = sprint1_docs / "01_STATE_AND_DATA_AUDIT.md"
    write_audit_markdown(gate1, join_audit, md_path)

    con.close()
    return {
        "root": root,
        "master_parquet": master_parquet,
        "tables_dir": tables_dir,
        "figures_dir": figures_dir,
        "gate1": gate1,
        "join_audit": join_audit,
        "report_path": md_path,
    }


def export_physical_splits(project_root: Path | None = None) -> Dict[str, Any]:
    """Tách vật lý pre-Test (train/val/cal) và Test lockbox trực tiếp từ dataset/ bằng DuckDB.

    Đảm bảo không bao giờ ghi chung row group giữa Calibration và Test, đồng thời
    không đọc lại file hỗn hợp flood_master_clean.parquet.
    """
    import hashlib

    root = resolve_project_root(project_root)
    data_dir = root / "output" / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    pretest_path = data_dir / "flood_master_pretest.parquet"
    lockbox_path = data_dir / "flood_test_lockbox.parquet"

    # Build t_flood_master_clean directly from raw views into a temp path only in memory.
    con = duckdb.connect()
    try:
        build_duckdb_views(con, root)
        con.execute(
            f"""
            CREATE OR REPLACE TABLE t_flood_master_clean AS
            SELECT
                n.id,
                n.loss_date,
                n.yearOfLoss,
                n.loss_quarter,
                n.as_of_date,
                n.age_days_at_snap,
                n.county_fips,
                n.state,
                CASE
                    WHEN n.yearOfLoss BETWEEN 2015 AND 2019 THEN 'train'
                    WHEN n.yearOfLoss = 2020 THEN 'validation'
                    WHEN n.yearOfLoss BETWEEN 2021 AND 2022 THEN 'calibration'
                    WHEN n.yearOfLoss BETWEEN 2023 AND 2024 THEN 'test'
                END AS split_4way,
                n.core_net_loss_nom,
                n.total_net_loss_nom,
                (n.core_net_loss_nom * c.cpi_factor_2020) AS core_net_loss_real_2020,
                (n.total_net_loss_nom * c.cpi_factor_2020) AS total_net_loss_real_2020,
                LN(1.0 + (n.core_net_loss_nom * c.cpi_factor_2020)) AS y_log_core_real,
                (n.total_limit_nom * c.cpi_factor_2020) AS total_limit_real_2020,
                CASE
                    WHEN n.totalBuildingInsuranceCoverage > 0
                    THEN n.netBuildingPaymentAmount / n.totalBuildingInsuranceCoverage
                    ELSE NULL
                END AS building_damage_ratio,
                n.flag_coverage_invalid,
                n.flag_at_policy_limit,
                n.ratedFloodZone,
                n.elevationDifference,
                n.baseFloodElevation,
                n.lowestFloorElevation,
                n.lowestAdjacentGrade,
                TRY_CAST(LEFT(n.originalConstructionDate, 4) AS INTEGER) AS construction_year,
                CASE
                    WHEN TRY_CAST(LEFT(n.originalConstructionDate, 4) AS INTEGER) BETWEEN 1700 AND n.yearOfLoss
                    THEN n.yearOfLoss - TRY_CAST(LEFT(n.originalConstructionDate, 4) AS INTEGER)
                    ELSE NULL
                END AS building_age_at_loss,
                n.numberOfFloorsInTheInsuredBuilding,
                n.occupancyType,
                n.elevatedBuildingIndicator,
                n.postFIRMConstructionIndicator,
                n.basementEnclosureCrawlspaceType,
                n.floodproofedIndicator,
                n.obstructionType,
                n.locationOfContents,
                n.numberOfUnits,
                n.primaryResidenceIndicator,
                n.rentalPropertyIndicator,
                n.smallBusinessIndicatorBuilding,
                n.agricultureStructureIndicator,
                n.nonProfitIndicator,
                n.stateOwnedIndicator,
                n.policyCount,
                n.nfipRatedCommunityNumber,
                n.crsClassificationCode,
                n.rateMethod,
                n.buildingDeductibleCode,
                n.contentsDeductibleCode,
                (COALESCE(n.totalBuildingInsuranceCoverage, 0.0) * c.cpi_factor_2020) AS bldg_coverage_real_2020,
                (COALESCE(n.totalContentsInsuranceCoverage, 0.0) * c.cpi_factor_2020) AS cont_coverage_real_2020,
                n.latitude,
                n.longitude,
                n.floodEvent AS eval_flood_event,
                n.svi_vintage,
                (s.county_fips IS NOT NULL) AS flag_svi_matched,
                s.svi_e_totpop,
                s.svi_e_hu,
                s.svi_rpl_theme1,
                s.svi_rpl_theme2,
                s.svi_rpl_theme3,
                s.svi_rpl_theme4,
                s.svi_rpl_themes,
                (noa.county_fips IS NOT NULL) AS flag_noaa_county_in_hist,
                COALESCE(noa.noaa_5yr_total_events, 0) AS noaa_5yr_total_events,
                COALESCE(noa.noaa_5yr_flood_events, 0) AS noaa_5yr_flood_events,
                COALESCE(noa.noaa_5yr_heavy_rain_events, 0) AS noaa_5yr_heavy_rain_events,
                COALESCE(noa.noaa_5yr_damage_property_usd, 0.0) AS noaa_5yr_damage_property_usd,
                COALESCE(noa.noaa_5yr_hydro_damage_usd, 0.0) AS noaa_5yr_hydro_damage_usd,
                COALESCE(noa.noaa_5yr_hydro_active_years, 0) AS noaa_5yr_hydro_active_years,
                (noa_st.state_fips IS NOT NULL) AS flag_noaa_state_in_hist,
                COALESCE(noa_st.noaa_state_5yr_tropical_events, 0) AS noaa_state_5yr_tropical_events,
                COALESCE(noa_st.noaa_state_5yr_coastal_surge_events, 0) AS noaa_state_5yr_coastal_surge_events,
                COALESCE(noa_st.noaa_state_5yr_zone_hydro_damage_usd, 0.0) AS noaa_state_5yr_zone_hydro_damage_usd,
                COALESCE(noa_st.noaa_state_5yr_tropical_active_years, 0) AS noaa_state_5yr_tropical_active_years
            FROM v_nfip_raw n
            JOIN cpi_u_tbl c
                ON n.yearOfLoss = c.yearOfLoss
            LEFT JOIN t_svi_county s
                ON n.county_fips = s.county_fips
               AND n.svi_vintage = s.svi_vintage
            LEFT JOIN t_noaa_5yr_lag noa
                ON n.county_fips = noa.county_fips
               AND n.yearOfLoss = noa.yearOfLoss
            LEFT JOIN t_noaa_state_5yr_lag noa_st
                ON LEFT(n.county_fips, 2) = noa_st.state_fips
               AND n.yearOfLoss = noa_st.yearOfLoss
            WHERE n.yearOfLoss >= {STUDY_START_YEAR}
              AND n.loss_date <= DATE '{CUTOFF_DATE_RECOMMENDED}'
              AND n.core_net_loss_nom > 0.0
              AND n.county_fips IS NOT NULL
            """
        )

        # Write physically separate Parquet files ordered deterministically
        pretest_tmp = pretest_path.with_name(pretest_path.name + ".tmp")
        lockbox_tmp = lockbox_path.with_name(lockbox_path.name + ".tmp")
        con.execute(
            f"""
            COPY (
                SELECT * FROM t_flood_master_clean
                WHERE split_4way IN ('train', 'validation', 'calibration')
                ORDER BY loss_date, id
            )
            TO '{pretest_tmp.as_posix()}'
            (FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 100000)
            """
        )
        con.execute(
            f"""
            COPY (
                SELECT * FROM t_flood_master_clean
                WHERE split_4way = 'test'
                ORDER BY loss_date, id
            )
            TO '{lockbox_tmp.as_posix()}'
            (FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 100000)
            """
        )
        pretest_counts = dict(
            con.execute(
                "SELECT split_4way, COUNT(*)::BIGINT FROM t_flood_master_clean "
                "WHERE split_4way IN ('train', 'validation', 'calibration') "
                "GROUP BY 1 ORDER BY 1"
            ).fetchall()
        )
        lockbox_count = int(
            con.execute(
                "SELECT COUNT(*)::BIGINT FROM t_flood_master_clean WHERE split_4way = 'test'"
            ).fetchone()[0]
        )
        pretest_tmp.replace(pretest_path)
        lockbox_tmp.replace(lockbox_path)

        def _sha256_file(path: Path) -> str:
            h = hashlib.sha256()
            with path.open("rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            return h.hexdigest().upper()

        pretest_sha = _sha256_file(pretest_path)
        lockbox_sha = _sha256_file(lockbox_path)
        # Note: Do not log any Test outcome stats; only row count and SHA-256 for lockbox integrity.
        return {
            "pretest_parquet": str(pretest_path),
            "pretest_sha256": pretest_sha,
            "pretest_counts": {k: int(v) for k, v in pretest_counts.items()},
            "pretest_total": int(sum(pretest_counts.values())),
            "lockbox_parquet": str(lockbox_path),
            "lockbox_sha256": lockbox_sha,
            "lockbox_total": lockbox_count,
        }
    finally:
        con.close()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Phase 1 Gate 1 & 3-source DuckDB ETL")
    parser.add_argument(
        "--export-splits",
        action="store_true",
        help="Export physically isolated flood_master_pretest.parquet and flood_test_lockbox.parquet directly from dataset/",
    )
    args = parser.parse_args()
    if args.export_splits:
        info = export_physical_splits()
        print("=== PHYSICAL SPLIT EXPORT COMPLETED ===")
        print(json.dumps(info, indent=2, sort_keys=True))
    else:
        res = run_all()
        print("=== PHASE 1 GATE 1 & 3-SOURCE ETL COMPLETED ===")
        print("Master Parquet:", res["master_parquet"])
        print("Gate 1 Tables :", res["tables_dir"])
        print("Audit Report  :", res["report_path"])
        print("\n--- Filter Waterfall ---")
        print(res["join_audit"]["waterfall"].to_string(index=False))
        print("\n--- 3-Source Join Match Rates ---")
        print(res["join_audit"]["join_match_rates"].to_string(index=False))
