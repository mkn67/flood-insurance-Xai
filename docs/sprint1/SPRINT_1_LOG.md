# Sprint 1 Log — Gom dữ liệu sạch, Chặn rò rỉ & Gate 1 Audit

**Thời gian:** Tuần 1 | **Tham chiếu:** [`Kế hoạch đồng bộ v5.2`](../../document/Ke_hoach_Flood_Insurance_v4.2.docx) (Phần 11 — Sprint 1)  
**Trạng thái:** **Hoàn tất 100% (Sprint 1 Locked)** *(đã chạy thành công toàn bộ ETL, Gate 1 Audit, EDA 300 DPI, khóa cấu hình `configs/config.yaml` + `configs/svi_release.yaml` và pass 100% `9/9` `pytest` trong `tests/`)*

---

## 1. Bảng theo dõi đầu việc (`S1.1` – `S1.5`)

| Mã | Tên việc | Phụ trách | Trạng thái | Kết quả / Ghi chú thực tế |
|---|---|---|---|---|
| **S1.1** | Soi dữ liệu lỗi & đề xuất mốc Test | TV1 (Data) | `[x]` Xong | Đã kiểm kê theo quý `2022–2025` & theo tháng `2024–2025` đối chiếu `asOfDate = 2025-06-03`. Chốt **Option A**: giữ 2024 với mốc cắt trưởng thành $\Delta_{\text{mat}} = 180$ ngày (`dateOfLoss <= 2024-12-05`, chỉ loại **170 dòng / 0.17%** của 2024). Tách 4 nhóm lỗi độc lập (2015–2024): `loss_nonpositive` (**21.09%**), `loss_missing` (**0.00%** do OpenFEMA v2 điền `0.0`, bổ sung chỉ báo pháp y `amt_paid_both_null` **14.93%** & `zero_no_nonpay_reason` **1.12%**), `coverage_invalid` (**1.87%**), `pos_loss_missing_cov` (**1.21%**). |
| **S1.2** | Ghép 3 nguồn trên DuckDB | TV1 + TV2 | `[x]` Xong | Chuẩn hóa `county_fips` 5 số, đổi `-999 -> NULL` ở CDC SVI (đồng bộ `R_PL_*` 2010 ↔ `RPL_*` 2014–2022); NOAA **Phương án B** (`CZ_TYPE='C'` cấp hạt cho lũ nội địa/mưa lớn + `CZ_TYPE='Z'` cấp bang cho bão nhiệt đới/ngập ven biển/nước dâng, thêm `strict_mode=false` cho file 1997) gom cửa sổ 5 năm trước `yearOfLoss`; ghép SVI Release-Aligned theo `configs/svi_release.yaml` kèm fallback CT 2022→2020 (`SPEC.md` §10). Tỷ lệ khớp: CDC SVI **99.89%** (`477,101 / 477,632`, `0` hồ sơ CT bị unmatched), NOAA hạt **99.87%** (`97.24%` có sự kiện), NOAA bang **99.89%** (`94.21%` có bão/ngập ven biển). |
| **S1.3** | Xóa cột rò rỉ & tạo Target | TV2 (Model) | `[x]` Xong | Loại sạch cột hậu sự cố (`waterDepth`, `buildingDamageAmount`, `net*`, `floodZoneCurrent`, `nfipCommunityNumberCurrent`, ...); tách `floodEvent` sang `eval_flood_event`; quy đổi USD 2020 theo CPI-U; tạo `y_log_core_real`, `total_net_loss_real_2020` (+ICC), `building_damage_ratio`. Xuất [`output/data/flood_master_clean.parquet`](../../output/data/flood_master_clean.parquet) (**477,632 dòng × 72 cột**, ~40.5 MB ZSTD). |
| **S1.4** | Vẽ ảnh EDA & dựng Git repo | TV3 (Visual) | `[x]` Xong | Đã dựng GitHub repo (`https://github.com/mkn67/flood-insurance-Xai.git`), xuất 3 biểu đồ Gate 1 (`gate1_*.png`) và 3 biểu đồ EDA 300 DPI (`eda_01_*.png`, `eda_02_*.png`, `eda_03_*.png`) trong `output/phase1_gate1/figures/` qua [`phase1_eda.py`](../../scripts/phase1_eda.py) & [`task1_eda.ipynb`](../../notebook/task1_eda.ipynb) (0 cảnh báo). |
| **S1.5** | Khóa cấu hình & Test tự động | TV4 (QA / Audit) | `[x]` Xong | Đã khóa [`configs/config.yaml`](../../configs/config.yaml) (50 biến `X`, blocklist, split 4-way, CPI-U, `SEED = 42`, `N_min = 200`) và [`configs/svi_release.yaml`](../../configs/svi_release.yaml) (mốc ATSDR + CT 2022 fallback). Chạy `.venv/bin/python -m pytest tests/ -v -W error::FutureWarning` đạt **`9 passed in 0.55s`** (`test_no_leakage.py`, `test_temporal.py`, `test_split_integrity.py`, `test_svi_asof.py`, `test_limit_touch_and_dr.py`). |

---

## 2. Checklist Gate 1 (Cuối Tuần 1)

- `[x]` **0% cột hậu sự cố** lọt vào dữ liệu sạch (`0` cột vi phạm trong `pytest tests/`).
- `[x]` **Khóa cứng cấu hình (`configs/config.yaml` & `configs/svi_release.yaml`)**: Khóa allowlist 50 biến đầu vào `X` (`33` OpenFEMA + `7` SVI + `10` NOAA), blocklist biến hậu sự cố/metadata, lịch phát hành CDC/ATSDR SVI kèm fallback CT 2022→2020, `SEED = 42`, `N_min = 200`, bảng CPI-U (base 2020 = `258.811`) và mốc 4 tập theo **Phương án 1** (`Train: 2015–2019` [270,938] | `Validation: 2020` [24,406] | `Calibration: 2021–2022` [82,094] | `Test: 2023–2024-12-05` [100,194]).
- `[x]` **Kiểm thử tự động (`tests/`):** Chạy `.venv/bin/python -m pytest tests/ -v -W error::FutureWarning` đạt **`9 passed in 0.55s`** across `test_no_leakage.py`, `test_temporal.py`, `test_split_integrity.py`, `test_svi_asof.py`, `test_limit_touch_and_dr.py`.
- `[x]` **Bảng claim theo tầng × tập:** Tầng `Sparse (<P50)` ở `Calibration (2021–2022)` đạt **17,432 mẫu** (+263 unseen = **17,695 mẫu**, vượt xa ngưỡng $\ge 200$).
- `[x]` **Bảng thành phần sự kiện từng tập:** Đã bóc tách top 3 `floodEvent` mỗi năm (`Ida 2021` & `Ian 2022` nằm trong `Calibration`; `Helene` & `Milton 2024` nằm trong `Test`).
- `[x]` **Tái lập đa máy:** Đã chạy thông toàn bộ `scripts/phase1_gate1_etl.py`, `notebook/task1.ipynb`, `scripts/phase1_eda.py` (300 DPI, 0 warning), `notebook/task1_eda.ipynb` và `pytest tests/` trên `.venv` Python 3.12 (`477,632 × 72` cột).
- **Verified rerun (2026-12-13):** `notebook/task1.ipynb` (11/11 code cells) and `notebook/task1_eda.ipynb` (3/3) executed with no cell errors on Python 3.12.10, DuckDB 2.0.1, pandas 3.1.2, and NumPy 2.1.3. Rebuilt the 477,632 × 72 master parquet with split counts matching Gate 1, plus 3 EDA figures verified at approximately 300 DPI and 5 EDA CSV tables. Nbconvert emitted startup-only notebook-ID and Windows Proactor/pyzmq warnings; notebook cells produced no stderr.
---

## 3. Bổ sung Phân tích Khám phá Chuyên sâu (EDA — Train 2015–2019 & Validation 2020)

- **Phạm vi & Tuân thủ Anti-Leakage:** Chạy [`scripts/phase1_eda.py`](../../scripts/phase1_eda.py) qua [`notebook/task1_eda.ipynb`](../../notebook/task1_eda.ipynb) trên **295,344 hồ sơ** (`Train 2015–2019`: 270,938 dòng; `Validation 2020`: 24,406 dòng; giữ khóa tuyệt đối Lockbox `Test 2023–2024`), kiểm tra đúng **50 đặc trưng allowlist** trong `configs/config.yaml`. Xuất 3 biểu đồ 300 DPI (`eda_01_loss_distribution_by_year.png`, `eda_02_policy_limit_and_storms.png`, `eda_03_tier_and_svi_analysis.png`) và 5 bảng CSV (`eda_01_*` – `eda_03_*`) vào `output/phase1_gate1/` (0 cảnh báo).
- **Biến động tổn thất theo năm (`eda_01_loss_summary_by_year.csv`):**
  - Năm 2017 (`train`, 112,178 đơn) đạt đỉnh tổn thất với trung vị **$64,749.97**, trung bình **$99,677.90**, Q90 **$254,888.00**, Q95 **$333,428.01** (`mean_log_y = 10.7220`).
  - Năm 2020 (`validation`, 24,406 đơn) giảm về mức trung vị **$15,306.66**, trung bình **$37,954.60**, Q90 **$96,090.87**, Q95 **$139,903.71** (`mean_log_y = 9.5748`), xác nhận hiện tượng dịch chuyển phân phối theo thời gian (*temporal drift*).
- **Chặn trần hợp đồng & Siêu bão (`eda_02_top_events_and_limits.csv`):**
  - **Hurricane Harvey** dẫn đầu với **76,605 đơn** (tổng tổn thất **$9,531.74M**, trung vị **$95,153.20**), tỷ lệ chạm trần hạn mức đạt **7.55%** (`DR > 1`: **0.42%**); tiếp theo là **Mid-summer severe storms** (**27,328 đơn**, tổng **$2,712.06M**, chạm trần **6.49%**, `DR > 1`: **1.11%**).
- **3 tầng mật độ & Chỉ số SVI (`eda_03_density_tier_summary.csv`, `eda_03_svi_quartile_summary.csv`, `eda_03_null_rate_by_tier.csv`):**
  - `Hotspot` (113 hạt, **198,572 đơn**): trung vị **$56,768.58**, Q90 **$213,599.23**, chạm trần **5.03%**, tỷ lệ NULL trung bình **10.21%**.
  - `Medium` (1,016 hạt, **77,395 đơn**): trung vị **$18,523.01**, Q90 **$102,890.70**, chạm trần **3.28%**, tỷ lệ NULL trung bình **10.82%**.
  - `Sparse` (1,214 hạt, **19,377 đơn**): trung vị **$11,887.58**, Q90 **$76,126.41**, chạm trần **1.51%**, tỷ lệ NULL trung bình **12.02%**.
  - Nhóm tứ phân vị **SVI Q3 (Trung bình cao)** ghi nhận mức tổn thất và tỷ lệ chạm trần cao nhất (**73,549 đơn**, trung vị **$73,423.32**, Q90 **$263,963.57**, chạm trần **7.07%**).
  - Các biến cao độ & hạng cộng đồng giữ mức khuyết tự nhiên cao nhất ở tầng `Sparse` (`crsClassificationCode` **87.18%**, `lowestAdjacentGrade` **82.07%**, `lowestFloorElevation` **81.69%**, `baseFloodElevation` **81.26%**, `elevationDifference` **80.73%**), khẳng định yêu cầu bắt buộc giữ cơ chế *impute + missing indicator flags* cho `M0 GLM`.
