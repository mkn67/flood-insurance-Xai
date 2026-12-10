# Sprint 1 Log — Gom dữ liệu sạch, Chặn rò rỉ & Gate 1 Audit

**Thời gian:** Tuần 1 | **Tham chiếu:** [`Kế hoạch đồng bộ v5.2`](../../document/Ke_hoach_Flood_Insurance_v4.2.docx) (Phần 11 — Sprint 1)  
**Trạng thái:** **Cơ bản hoàn tất** *(đã chạy thành công toàn bộ ETL & Gate 1; còn phần đóng gói `configs/svi_release.yaml` và `tests/` nếu muốn tách riêng)*

---

## 1. Bảng theo dõi đầu việc (`S1.1` – `S1.5`)

| Mã | Tên việc | Phụ trách | Trạng thái | Kết quả / Ghi chú thực tế |
|---|---|---|---|---|
| **S1.1** | Soi dữ liệu lỗi & đề xuất mốc Test | TV1 (Data) | `[x]` Xong | Đã kiểm kê theo quý `2022–2025` & theo tháng `2024–2025` đối chiếu `asOfDate = 2025-06-03`. Chốt **Option A**: giữ 2024 với mốc cắt trưởng thành $\Delta_{\text{mat}} = 180$ ngày (`dateOfLoss <= 2024-12-05`, chỉ loại **170 dòng / 0.17%** của 2024). Tách 4 nhóm lỗi độc lập (2015–2024): `loss_nonpositive` (**21.09%**), `loss_missing` (**0.00%** do OpenFEMA v2 điền `0.0`, bổ sung chỉ báo pháp y `amt_paid_both_null` **14.93%** & `zero_no_nonpay_reason` **1.12%**), `coverage_invalid` (**1.87%**), `pos_loss_missing_cov` (**1.21%**). |
| **S1.2** | Ghép 3 nguồn trên DuckDB | TV1 + TV2 | `[x]` Xong (còn `svi_release.yaml`) | Chuẩn hóa `county_fips` 5 số, đổi `-999 -> NULL` ở CDC SVI (đồng bộ `R_PL_*` 2010 ↔ `RPL_*` 2014–2022); NOAA **Phương án B** (`CZ_TYPE='C'` cấp hạt cho lũ nội địa/mưa lớn + `CZ_TYPE='Z'` cấp bang cho bão nhiệt đới/ngập ven biển/nước dâng, thêm `strict_mode=false` cho file 1997) gom cửa sổ 5 năm trước `yearOfLoss`; ghép SVI Release-Aligned. Tỷ lệ khớp: CDC SVI **99.87%** (`476,992 / 477,632`), NOAA hạt **99.87%** (`97.24%` có sự kiện), NOAA bang **99.89%** (`94.21%` có bão/ngập ven biển). Logic mốc SVI hiện khóa trong [`phase1_gate1_etl.py`](../../scripts/phase1_gate1_etl.py) *(chưa tách ra `configs/svi_release.yaml`)*. |
| **S1.3** | Xóa cột rò rỉ & tạo Target | TV2 (Model) | `[x]` Xong | Loại sạch cột hậu sự cố (`waterDepth`, `buildingDamageAmount`, `net*`, `floodZoneCurrent`, `nfipCommunityNumberCurrent`, ...); tách `floodEvent` sang `eval_flood_event`; quy đổi USD 2020 theo CPI-U; tạo `y_log_core_real`, `total_net_loss_real_2020` (+ICC), `building_damage_ratio`. Xuất [`output/data/flood_master_clean.parquet`](../../output/data/flood_master_clean.parquet) (**477,632 dòng × 72 cột**, 40.5 MB ZSTD). |
| **S1.4** | Vẽ 3 ảnh EDA & dựng Git repo | TV3 (Visual) | `[x]` Git xong / `[~]` 3 ảnh | Đã dựng GitHub repo (`https://github.com/mkn67/flood-insurance-Xai.git`, `e15082a`, `90df68d`) và xuất 3 biểu đồ PNG (`gate1_maturity_2024_2025.png`, `gate1_errors_and_limit_by_tier.png`, `gate1_missingness_profile.png`) trong `output/phase1_gate1/figures/`. *(Lưu ý: nếu làm slide theo đúng S1.4, có thể bổ sung thêm 2 biểu đồ riêng cho phân phối tiền chạm trần & tỷ trọng siêu bão theo năm).* |
| **S1.5** | Bảng quyết định Gate 1 & Test tự động | TV1 + TV3 | `[~]` Bảng xong / `[ ]` pytest | Đã xuất đủ bảng quyết định & báo cáo tại [`01_STATE_AND_DATA_AUDIT.md`](./01_STATE_AND_DATA_AUDIT.md) + 14 file CSV trong `output/phase1_gate1/tables/`, và kiểm tra anti-leakage trực tiếp trong [`notebook/task1.ipynb`](../../notebook/task1.ipynb). **Còn thiếu:** xác minh ngày phát hành SVI 2014/2016 chính thức từ ATSDR vào `configs/svi_release.yaml` và viết file `tests/test_no_leakage.py`, `tests/test_svi_asof.py`. |

---

## 2. Checklist Gate 1 (Cuối Tuần 1)

- `[x]` **0% cột hậu sự cố** lọt vào dữ liệu sạch (`0` cột vi phạm trong check cuối `task1.ipynb`).
- `[x]` **Có bảng theo quý 2022–2025** & chốt mốc 4 tập theo **Phương án 1** (`Train: 2015–2019` | `Validation: 2020` | `Calibration: 2021–2022` | `Test: 2023–2024-12-05`).
- `[~]` **Mốc phát hành SVI:** Đã chạy Release-Aligned trong SQL, cần tách ra `configs/svi_release.yaml` + `tests/test_svi_asof.py` nếu chuẩn hóa repo thi đấu.
- `[x]` **Bảng claim theo tầng × tập:** Tầng `Sparse (<P50)` ở `Calibration (2021–2022)` đạt **17,432 mẫu** (+263 unseen = **17,695 mẫu**, vượt xa ngưỡng $\ge 200$).
- `[x]` **Bảng thành phần sự kiện từng tập:** Đã bóc tách top 3 `floodEvent` mỗi năm (`Ida 2021` & `Ian 2022` nằm trong `Calibration`; `Helene` & `Milton 2024` nằm trong `Test`).
- `[x]` **Tái lập đa máy:** Đã chạy thông toàn bộ `notebook/task1.ipynb` (11 cell code) và `scripts/phase1_gate1_etl.py` (~26s) trên `.venv` Python 3.12 (`477,632 × 72` cột).
