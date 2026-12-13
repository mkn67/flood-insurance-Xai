# 01_STATE_AND_DATA_AUDIT.md — Báo cáo Gate 1 & Hợp nhất 3 Nguồn Dữ liệu

> **Sinh tự động (100% tái lập)** bởi `scripts/phase1_gate1_etl.py` (DuckDB SQL)  
> **Snapshot OpenFEMA:** `MAX(asOfDate) = 2025-06-03` | **Độ trưởng thành khuyến nghị:** $\Delta_{\text{mat}} = 180$ ngày (mốc cắt `dateOfLoss <= 2024-12-05`)

---

## 1. Kết luận nhanh (Executive Summary — Gate 1)

1. **Phát hiện quan trọng về `loss_missing` trên OpenFEMA v2:**
   - Trên toàn bộ `2,712,863` dòng OpenFEMA NFIP Parquet, **không có dòng nào** có cả `netBuildingPaymentAmount` và `netContentsPaymentAmount` đồng thời là `NULL` (`loss_missing = 0`), vì OpenFEMA v2 mã hóa các hồ sơ chưa chi trả / đang mở bằng `0.0` trong các cột `net*PaymentAmount`.
   - Do đó, để đánh giá độ trưởng thành thực sự của dữ liệu 2023–2025, Gate 1 sử dụng thêm 2 chỉ báo pháp y: `amountPaidOnBuildingClaim & Contents đều NULL` và **`L_core <= 0` nhưng không có `nonPaymentReason`** (hồ sơ chưa chốt lý do từ chối, khả năng cao vẫn đang mở).
2. **Quyết định giữ hay cắt năm 2024 khỏi `Final Test`:**
   - **Đề xuất chọn Option A — Giữ năm 2024 với cắt mốc trưởng thành $\Delta_{\text{mat}} = 180$ ngày (`dateOfLoss <= 2024-12-05`)**:
     - Từ `2024-01` đến `2024-11` (tuổi hồ sơ $\ge 185$ ngày tại `2025-06-03`), tỷ lệ `zero_no_nonpay_reason` duy trì ổn định `2.60%–7.85%` và tỷ lệ `L_core <= 0` ở mức bình thường (`11.58%–43.72%`, tương đương 2023).
     - Từ **`2024-12`** trở đi (tuổi $< 180$ ngày), tỷ lệ `L_core <= 0` tăng vọt lên **`69.57%`** (`2024-12`), và `zero_no_nonpay_reason` bùng nổ từ **`11.41%`** (`2024-12`) lên **`26.45%–48.79%`** trong `2025-Q1/Q2`.
     - Áp dụng mốc cắt cứng `dateOfLoss <= 2024-12-05` (không lọc đơn lẻ từng dòng chưa đóng trong cùng quý để tránh *settlement-speed selection bias*) chỉ loại **170 dòng (0.17%)** của năm 2024 và giữ lại trọn vẹn 2 siêu bão lớn **Helene (09/2024)** và **Milton (10/2024)** trong `Final Test` (`2023–2024`).
3. **Tỷ lệ khớp 3 nguồn (`OpenFEMA ⋈ CDC SVI ⋈ NOAA 5-yr`):**
   - **OpenFEMA ⋈ CDC SVI (Release-Aligned):** Khớp **99.89%** số hồ sơ (`477,101 / 477,632`) và **98.99%** số hạt duy nhất. Các dòng không khớp còn lại chủ yếu là vùng lãnh thổ ngoài 50 bang (`PR`, `VI`, `GU`); riêng các hạt `CT` từ `2024-06` trở đi đã được fallback về SVI 2020 theo `configs/svi_release.yaml` (`SPEC.md` §10).
   - **OpenFEMA ⋈ NOAA Storm Events (Phương án B — 5 năm trước `yearOfLoss`):**
     - **Cấp hạt (`CZ_TYPE = 'C'` — lũ nội địa & mưa lớn):** **99.87%** hồ sơ thuộc hạt có trong lịch sử NOAA và **97.24%** có sự kiện `Flood/Flash Flood/Heavy Rain` 5 năm trước.
     - **Cấp bang (`CZ_TYPE = 'Z'` — bão nhiệt đới, ngập ven biển & nước dâng):** **99.89%** hồ sơ thuộc bang có trong lịch sử Zone NOAA và **94.21%** có sự kiện `Hurricane/Tropical/Coastal Flood/Storm Surge` 5 năm trước.
4. **Cỡ mẫu tầng `Sparse` ở `Calibration (2021–2022)` (`SPEC.md` §5.3.3):**
   - Theo định nghĩa phân vị hạt (`county-quantile` $P_{50}/P_{95}$ fit trên `Train`), tổng số claim nhóm `Sparse` (+ unseen county) trên tập `Calibration (2021–2022)` là **`17,695` mẫu** (đủ ngưỡng $\ge 200$ mẫu).

---

## 2. Thống kê theo quý 2022–2025 (Đối chiếu `asOfDate = 2025-06-03`)

| yearOfLoss | quarter | min_loss_date | max_loss_date | min_age_days | max_age_days | n_total | n_loss_nonpos | pct_loss_nonpos | n_loss_missing | n_amt_paid_null | pct_amt_paid_null | n_zero_no_reason | pct_zero_no_reason | n_cov_invalid | pct_cov_invalid | n_pos_loss_missing_cov | pct_pos_loss_missing_cov |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2022 | 1 | 2022-01-01 | 2022-03-31 | 1,160 | 1,249 | 1,302 | 475 | 36.48 | 0 | 225 | 17.28 | 17 | 1.31 | 20 | 1.54 | 8 | 0.61 |
| 2022 | 2 | 2022-04-01 | 2022-06-30 | 1,069 | 1,159 | 1,814 | 630 | 34.73 | 0 | 282 | 15.55 | 33 | 1.82 | 28 | 1.54 | 14 | 0.77 |
| 2022 | 3 | 2022-07-01 | 2022-09-30 | 977 | 1,068 | 51,753 | 10,504 | 20.30 | 0 | 4,596 | 8.88 | 785 | 1.52 | 1,807 | 3.49 | 1,301 | 2.51 |
| 2022 | 4 | 2022-10-01 | 2022-12-31 | 885 | 976 | 5,317 | 1,667 | 31.35 | 0 | 691 | 13.00 | 142 | 2.67 | 121 | 2.28 | 84 | 1.58 |
| 2023 | 1 | 2023-01-01 | 2023-03-31 | 795 | 884 | 2,595 | 1,035 | 39.88 | 0 | 456 | 17.57 | 94 | 3.62 | 28 | 1.08 | 13 | 0.50 |
| 2023 | 2 | 2023-04-01 | 2023-06-30 | 704 | 794 | 5,344 | 1,223 | 22.89 | 0 | 387 | 7.24 | 78 | 1.46 | 71 | 1.33 | 44 | 0.82 |
| 2023 | 3 | 2023-07-01 | 2023-09-30 | 612 | 703 | 10,589 | 1,941 | 18.33 | 0 | 624 | 5.89 | 140 | 1.32 | 248 | 2.34 | 161 | 1.52 |
| 2023 | 4 | 2023-10-01 | 2023-12-31 | 520 | 611 | 3,135 | 882 | 28.13 | 0 | 343 | 10.94 | 121 | 3.86 | 76 | 2.42 | 43 | 1.37 |
| 2024 | 1 | 2024-01-01 | 2024-03-31 | 429 | 519 | 4,546 | 1,234 | 27.14 | 0 | 469 | 10.32 | 139 | 3.06 | 64 | 1.41 | 40 | 0.88 |
| 2024 | 2 | 2024-04-01 | 2024-06-30 | 338 | 428 | 5,802 | 1,336 | 23.03 | 0 | 424 | 7.31 | 176 | 3.03 | 133 | 2.29 | 88 | 1.52 |
| 2024 | 3 | 2024-07-01 | 2024-09-30 | 246 | 337 | 68,465 | 9,239 | 13.49 | 0 | 3,056 | 4.46 | 1,933 | 2.82 | 1,738 | 2.54 | 1,306 | 1.91 |
| 2024 | 4 | 2024-10-01 | 2024-12-31 | 154 | 245 | 22,702 | 5,999 | 26.42 | 0 | 1,695 | 7.47 | 1,142 | 5.03 | 490 | 2.16 | 258 | 1.14 |
| 2025 | 1 | 2025-01-01 | 2025-03-31 | 64 | 153 | 3,804 | 1,420 | 37.33 | 0 | 835 | 21.95 | 1,006 | 26.45 | 39 | 1.03 | 15 | 0.39 |
| 2025 | 2 | 2025-04-01 | 2025-06-02 | 1 | 63 | 3,027 | 1,733 | 57.25 | 0 | 1,231 | 40.67 | 1,477 | 48.79 | 23 | 0.76 | 4 | 0.13 |

### Chi tiết theo tháng 2024–2025 (Xác định ngưỡng trưởng thành $\Delta_{\text{mat}}$)

| loss_ym | n_total | min_age_days | pct_loss_nonpos | pct_zero_no_reason | pct_amt_paid_null |
| --- | --- | --- | --- | --- | --- |
| 2024-01 | 3,560 | 489 | 22.98 | 2.87 | 9.30 |
| 2024-02 | 446 | 460 | 43.72 | 4.93 | 15.02 |
| 2024-03 | 540 | 429 | 40.93 | 2.78 | 13.15 |
| 2024-04 | 1,670 | 399 | 22.63 | 2.63 | 7.72 |
| 2024-05 | 1,635 | 368 | 26.12 | 3.79 | 10.03 |
| 2024-06 | 2,497 | 338 | 21.27 | 2.80 | 5.25 |
| 2024-07 | 3,653 | 307 | 36.55 | 6.54 | 12.78 |
| 2024-08 | 3,470 | 276 | 23.00 | 2.85 | 7.23 |
| 2024-09 | 61,342 | 246 | 11.58 | 2.60 | 3.81 |
| 2024-10 | 21,932 | 215 | 25.95 | 4.90 | 7.29 |
| 2024-11 | 586 | 185 | 30.72 | 7.85 | 9.90 |
| 2024-12 | 184 | 154 | 69.57 | 11.41 | 20.65 |
| 2025-01 | 154 | 123 | 70.13 | 18.83 | 22.08 |
| 2025-02 | 1,745 | 95 | 35.76 | 23.38 | 14.10 |
| 2025-03 | 1,905 | 64 | 36.12 | 29.87 | 29.13 |
| 2025-04 | 2,588 | 34 | 52.09 | 44.09 | 36.32 |
| 2025-05 | 436 | 3 | 87.61 | 76.38 | 66.06 |
| 2025-06 | 3 | 1 | 100.00 | 100.00 | 100.00 |

---

## 3. Phân tách 4 Nhóm lỗi Độc lập (2015–2024)

| error_group | n_rows | pct_of_2015_2024 |
| --- | --- | --- |
| A. loss_nonpositive (L_core <= 0, có giá trị payment) | 127,987 | 21.09 |
| B. loss_missing (cả netBuilding & netContents NULL) | 0 | 0.00 |
| B_diag. amt_paid_both_null (amountPaidOnBuilding & Contents đều NULL) | 90,614 | 14.93 |
| B_diag2. zero_no_nonpay_reason (L_core <= 0 & không có nonPaymentReason) | 6,823 | 1.12 |
| C. coverage_invalid (totalBuildingInsuranceCoverage <= 0 hoặc NULL) | 11,351 | 1.87 |
| D. positive_loss_missing_cov (L_core > 0 nhưng building coverage <= 0/NULL) | 7,332 | 1.21 |

### Chi tiết 4 nhóm lỗi & thiếu `countyCode` theo từng năm (2015–2025)

| yearOfLoss | n_total | n_loss_nonpos | pct_loss_nonpos | n_loss_missing | n_amt_paid_null | pct_amt_paid_null | n_zero_no_reason | pct_zero_no_reason | n_cov_invalid | pct_cov_invalid | n_pos_loss_missing_cov | pct_pos_loss_missing_cov | n_missing_fips | pct_missing_fips |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2015 | 34,581 | 8,578 | 24.81 | 0 | 8,504 | 24.59 | 21 | 0.06 | 413 | 1.19 | 283 | 0.82 | 67 | 0.19 |
| 2016 | 85,496 | 15,106 | 17.67 | 0 | 14,887 | 17.41 | 63 | 0.07 | 820 | 0.96 | 554 | 0.65 | 133 | 0.16 |
| 2017 | 145,679 | 33,022 | 22.67 | 0 | 32,276 | 22.16 | 239 | 0.16 | 2,886 | 1.98 | 1,662 | 1.14 | 663 | 0.46 |
| 2018 | 42,623 | 9,037 | 21.20 | 0 | 8,843 | 20.75 | 112 | 0.26 | 515 | 1.21 | 322 | 0.76 | 117 | 0.27 |
| 2019 | 35,311 | 6,096 | 17.26 | 0 | 4,662 | 13.20 | 749 | 2.12 | 518 | 1.47 | 357 | 1.01 | 232 | 0.66 |
| 2020 | 33,183 | 8,645 | 26.05 | 0 | 3,356 | 10.11 | 568 | 1.71 | 578 | 1.74 | 322 | 0.97 | 175 | 0.53 |
| 2021 | 46,692 | 11,338 | 24.28 | 0 | 4,838 | 10.36 | 271 | 0.58 | 797 | 1.71 | 472 | 1.01 | 82 | 0.18 |
| 2022 | 60,186 | 13,276 | 22.06 | 0 | 5,794 | 9.63 | 977 | 1.62 | 1,976 | 3.28 | 1,407 | 2.34 | 126 | 0.21 |
| 2023 | 21,663 | 5,081 | 23.45 | 0 | 1,810 | 8.36 | 433 | 2.00 | 423 | 1.95 | 261 | 1.20 | 23 | 0.11 |
| 2024 | 101,515 | 17,808 | 17.54 | 0 | 5,644 | 5.56 | 3,390 | 3.34 | 2,425 | 2.39 | 1,692 | 1.67 | 36 | 0.04 |
| 2025 | 6,831 | 3,153 | 46.16 | 0 | 2,066 | 30.24 | 2,483 | 36.35 | 62 | 0.91 | 19 | 0.28 | 5 | 0.07 |

---

## 4. Tỷ lệ Chạm trần Hạn mức & Mức độ Chi phối Sự kiện Lớn

### 4.1. Tỷ lệ hồ sơ chạm trần hợp đồng (`upper-bounded payout at limit`)

| yearOfLoss | n_pos_claims_with_limit | n_at_limit_99pct | pct_at_limit_99pct | n_ge_limit_100pct | pct_ge_limit_100pct |
| --- | --- | --- | --- | --- | --- |
| 2015 | 26,003 | 793 | 3.05 | 768 | 2.95 |
| 2016 | 70,389 | 2,899 | 4.12 | 2,773 | 3.94 |
| 2017 | 112,652 | 6,620 | 5.88 | 6,307 | 5.60 |
| 2018 | 33,586 | 1,117 | 3.33 | 1,063 | 3.17 |
| 2019 | 29,215 | 999 | 3.42 | 970 | 3.32 |
| 2020 | 24,538 | 480 | 1.96 | 469 | 1.91 |
| 2021 | 35,353 | 919 | 2.60 | 861 | 2.44 |
| 2022 | 46,910 | 2,634 | 5.62 | 2,470 | 5.27 |
| 2023 | 16,582 | 256 | 1.54 | 254 | 1.53 |
| 2024 | 83,707 | 3,464 | 4.14 | 3,315 | 3.96 |

### 4.2. Top 3 sự kiện `floodEvent` theo từng năm (kiểm tra bão Ian 2022 & Helene/Milton 2024)

| yearOfLoss | floodEvent | n_pos_claims | pct_claims_of_year | pct_loss_of_year |
| --- | --- | --- | --- | --- |
| 2015 | (No Named Event) | 9,972 | 38.35 | 21.63 |
| 2015 | Early summer storms | 7,091 | 27.27 | 46.77 |
| 2015 | October severe storms | 4,524 | 17.40 | 14.45 |
| 2016 | Mid-summer severe storms | 27,361 | 38.87 | 56.73 |
| 2016 | Hurricane Matthew | 16,658 | 23.67 | 14.78 |
| 2016 | Spring severe storms | 7,450 | 10.58 | 10.62 |
| 2017 | Hurricane Harvey | 76,663 | 68.05 | 85.04 |
| 2017 | Hurricane Irma | 22,307 | 19.80 | 10.42 |
| 2017 | (No Named Event) | 10,544 | 9.36 | 2.97 |
| 2018 | (No Named Event) | 14,573 | 43.39 | 32.15 |
| 2018 | Hurricane Florence | 14,459 | 43.05 | 47.68 |
| 2018 | Hurricane Michael | 3,746 | 11.15 | 16.36 |
| 2019 | (No Named Event) | 16,594 | 56.80 | 42.53 |
| 2019 | Tropical Storm Imelda | 10,121 | 34.64 | 49.83 |
| 2019 | March 2019 Midwest Flooding | 1,477 | 5.06 | 4.51 |
| 2020 | (No Named Event) | 8,572 | 34.93 | 31.84 |
| 2020 | Hurricane Sally | 6,281 | 25.60 | 30.38 |
| 2020 | Hurricane Eta | 2,889 | 11.77 | 11.79 |
| 2021 | Hurricane Ida | 22,049 | 62.37 | 68.90 |
| 2021 | (No Named Event) | 8,488 | 24.01 | 15.13 |
| 2021 | 2021 Mid-Spring Severe Storms | 3,129 | 8.85 | 11.79 |
| 2022 | Hurricane Ian | 39,112 | 83.38 | 93.35 |
| 2022 | (No Named Event) | 4,593 | 9.79 | 3.05 |
| 2022 | Hurricane Nicole | 1,230 | 2.62 | 1.25 |
| 2023 | Hurricane Idalia | 4,885 | 29.46 | 39.46 |
| 2023 | (No Named Event) | 3,810 | 22.98 | 14.35 |
| 2023 | April Florida Flooding | 3,021 | 18.22 | 25.06 |
| 2024 | Hurricane Helene | 51,507 | 61.53 | 76.55 |
| 2024 | Hurricane Milton | 16,027 | 19.15 | 13.42 |
| 2024 | (No Named Event) | 7,475 | 8.93 | 3.81 |

---

## 5. Bảng Quyết định Giữ hay Cắt Năm 2024 & Tỷ lệ % Bị loại

### 5.1. So sánh 3 phương án cho năm 2024

| option_name | cutoff_date | n_2024_kept_raw | n_2024_dropped_raw | pct_2024_dropped | kept_pct_zero_no_reason | n_2024_pos_valid_fips |
| --- | --- | --- | --- | --- | --- | --- |
| Option A (Khuyên dùng): Giữ 2024 với cắt trưởng thành Δ_mat = 180 ngày (<= 2024-12-05) | 2024-12-05 | 101,345 | 170 | 0.17 | 3.33 | 83,629 |
| Option B (Thận trọng): Cắt nguyên Q4/2024 (Δ_mat = 246 ngày, <= 2024-09-30) | 2024-09-30 | 78,813 | 22,702 | 22.36 | 2.85 | 66,985 |
| Option C (Cắt toàn bộ 2024): Final Test chỉ gồm 2023 (<= 2023-12-31) | 2023-12-31 | 0 | 101,515 | 100.00 | `NULL` | 0 |

### 5.2. Tỷ lệ % bị loại qua từng bước lọc (Filter Waterfall — áp dụng Option A)

| step | n_rows | dropped_from_prev | pct_dropped_from_prev | pct_of_2015_scope |
| --- | --- | --- | --- | --- |
| 0. Toàn bộ OpenFEMA NFIP (1978–2025) | 2,712,863 | 0 | 0.00 | 100.00 |
| 1. Lọc khung nghiên cứu (yearOfLoss >= 2015) | 613,760 | 2,099,103 | 77.38 | 100.00 |
| 2. Cắt mốc trưởng thành Δ_mat = 180 ngày (<= 2024-12-05, loại 2025 & T12/2024) | 606,759 | 7,001 | 1.14 | 98.86 |
| 3. Lọc Positive Core Loss (L_core > 0; loại loss_nonpositive & loss_missing) | 478,887 | 127,872 | 21.07 | 78.03 |
| 4. Lọc có County FIPS hợp lệ (Master Clean Parquet) | 477,632 | 1,255 | 0.26 | 77.82 |
| 5. (Ghi nhận) Khớp được CDC SVI Release-Aligned | 477,101 | 531 | 0.11 | 77.73 |
| 6. (Ghi nhận) Khớp SVI & có Building Coverage > 0 (dùng cho Damage Ratio) | 469,911 | 7,190 | 1.51 | 76.56 |

---

## 6. Báo cáo Tỷ lệ Khớp 3 Nguồn (`OpenFEMA ⋈ CDC SVI ⋈ NOAA 5-yr`)

### 6.1. Tỷ lệ khớp theo từng mốc SVI Release-Aligned và Tổng thể

| svi_vintage | n_claims | n_unique_counties | n_svi_matched_claims | pct_svi_matched_claims | n_svi_matched_counties | pct_svi_matched_counties | pct_noaa_county_matched | pct_noaa_cnty_5yr_gt0_hydro | pct_noaa_state_matched | pct_noaa_state_5yr_gt0_trop_surge |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2010 | 96,238 | 1,616 | 96,234 | 100.00 | 1,612 | 99.75 | 99.99 | 99.20 | 100.00 | 92.08 |
| 2014 | 145,679 | 1,653 | 145,256 | 99.71 | 1,631 | 98.67 | 99.71 | 99.42 | 99.71 | 95.47 |
| 2016 | 29,232 | 1,363 | 29,230 | 99.99 | 1,362 | 99.93 | 99.98 | 98.98 | 99.99 | 78.49 |
| 2018 | 103,077 | 1,562 | 102,996 | 99.92 | 1,546 | 98.98 | 99.89 | 94.95 | 99.92 | 95.08 |
| 2020 | 25,691 | 1,070 | 25,675 | 99.94 | 1,066 | 99.63 | 99.88 | 97.50 | 99.94 | 96.33 |
| 2022 | 77,715 | 651 | 77,710 | 99.99 | 648 | 99.54 | 99.94 | 93.00 | 99.99 | 98.54 |
| ALL (2015–2024-12-05) | 477,632 | 2,469 | 477,101 | 99.89 | 2,444 | 98.99 | 99.87 | 97.24 | 99.89 | 94.21 |

### 6.2. Top 20 `county_fips` không khớp CDC SVI (Giải trình ngoại lệ địa lý)

| state | county_fips | svi_vintage | n_unmatched_claims |
| --- | --- | --- | --- |
| VI | 78030 | 2014 | 101 |
| VI | 78010 | 2014 | 90 |
| PR | 72137 | 2014 | 49 |
| PR | 72013 | 2014 | 34 |
| PR | 72031 | 2014 | 28 |
| PR | 72013 | 2018 | 27 |
| PR | 72069 | 2014 | 25 |
| PR | 72137 | 2018 | 24 |
| PR | 72011 | 2014 | 14 |
| PR | 72113 | 2014 | 11 |
| PR | 72021 | 2014 | 10 |
| PR | 72059 | 2014 | 10 |
| GU | 66010 | 2020 | 9 |
| PR | 72153 | 2014 | 8 |
| PR | 72061 | 2014 | 8 |
| PR | 72003 | 2014 | 8 |
| PR | 72011 | 2018 | 6 |
| PR | 72087 | 2014 | 6 |
| GU | 66010 | 2014 | 5 |
| VI | 78010 | 2020 | 5 |

---

## 7. Lát cắt theo 3 tầng `Proxy Density Tier` (Fit chỉ trên Train 2015–2019) & Ngoại lệ $DR_i > 1$

### 7.1. Cỡ mẫu 3 tầng mật độ trên 4-Way Split (`SPEC.md` §5.3.3)

| split_4way | tier_county_quantile | n_claims | pct_within_split |
| --- | --- | --- | --- |
| train | Hotspot (>=P95) | 194,176 | 71.67 |
| train | Medium (P50-P95) | 63,757 | 23.53 |
| train | Sparse (<P50) | 12,576 | 4.64 |
| train | Unseen_or_NoHU (Sparse) | 429 | 0.16 |
| validation | Hotspot (>=P95) | 4,396 | 18.01 |
| validation | Medium (P50-P95) | 13,638 | 55.88 |
| validation | Sparse (<P50) | 6,246 | 25.59 |
| validation | Unseen_or_NoHU (Sparse) | 126 | 0.52 |
| calibration | Hotspot (>=P95) | 11,789 | 14.36 |
| calibration | Medium (P50-P95) | 52,610 | 64.09 |
| calibration | Sparse (<P50) | 17,432 | 21.23 |
| calibration | Unseen_or_NoHU (Sparse) | 263 | 0.32 |
| test | Hotspot (>=P95) | 8,164 | 8.15 |
| test | Medium (P50-P95) | 82,184 | 82.02 |
| test | Sparse (<P50) | 9,479 | 9.46 |
| test | Unseen_or_NoHU (Sparse) | 367 | 0.37 |

### 7.2. Thống kê 4 nhóm lỗi & tỷ lệ chạm trần theo 3 tầng mật độ (`SPEC.md` §4.2 & §5.3.2)

| density_tier | n_raw_claims | pct_loss_nonpos | pct_loss_missing | pct_zero_no_reason | pct_cov_invalid | pct_pos_loss_missing_cov | n_pos_with_limit | pct_at_limit_99pct |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Hotspot (>=P95) | 267,792 | 18.40 | 0.00 | 0.51 | 1.48 | 0.94 | 218,519 | 4.72 |
| Medium (P50-P95) | 271,592 | 21.87 | 0.00 | 1.66 | 2.21 | 1.47 | 212,189 | 4.05 |
| Sparse (<P50) | 63,866 | 28.39 | 0.00 | 1.38 | 1.86 | 1.06 | 45,732 | 2.30 |
| Sparse (Unseen/NoHU) | 3,509 | 30.46 | 0.00 | 1.37 | 5.67 | 4.08 | 2,440 | 8.93 |

### 7.3. Báo cáo riêng ngoại lệ Building Damage Ratio $DR_i > 1$ & vượt hạn mức (`SPEC.md` §4.1.3 & §7.1)

| split_4way | n_claims | n_dr_gt_1 | pct_dr_gt_1 | n_loss_gt_limit | pct_loss_gt_limit | n_zero_or_null_limit |
| --- | --- | --- | --- | --- | --- | --- |
| train | 270,938 | 1,424 | 0.53 | 1,745 | 0.64 | 6 |
| validation | 24,406 | 58 | 0.24 | 65 | 0.27 | 0 |
| calibration | 82,094 | 362 | 0.44 | 443 | 0.54 | 1 |
| test | 100,194 | 102 | 0.10 | 201 | 0.20 | 0 |
| ALL (2015–2024-12-05) | 477,632 | 1,946 | 0.41 | 2,454 | 0.51 | 7 |

> **Lưu ý cho Phase 3 (CQR Limit Cap):** Có `7` hồ sơ dương có `total_limit_real_2020 = 0`; khi áp dụng chặn cận trên khoảng dự báo $\min(\cdot, \text{Limit}_i)$, chỉ áp dụng trần khi `total_limit_real_2020 > 0`.

---

## 8. Kiểm toán Tỷ lệ `NULL` Đặc trưng đầu vào (> 1% — Lưu ý cho `M0 GLM` ở Phase 2)

| column_name | pct_null |
| --- | --- |
| crsClassificationCode | 86.34 |
| obstructionType | 75.29 |
| lowestAdjacentGrade | 66.07 |
| baseFloodElevation | 65.81 |
| elevationDifference | 65.60 |
| lowestFloorElevation | 65.55 |
| basementEnclosureCrawlspaceType | 52.78 |
| locationOfContents | 34.56 |
| contentsDeductibleCode | 22.56 |
| eval_flood_event | 18.96 |
| buildingDeductibleCode | 1.93 |
| building_damage_ratio | 1.52 |

> Các cột cao độ (`elevation*`, `baseFloodElevation`, `lowestAdjacentGrade`) và `crsClassificationCode` có tỷ lệ `NULL` tự nhiên cao (52%–86%) do chỉ công trình có Elevation Certificate / tham gia CRS mới ghi nhận. Ở Phase 2, `M0 GLM` cần **impute + thêm biến cờ `is_missing_*`** thay vì `dropna()`, còn `LightGBM` xử lý `NaN` trực tiếp.
