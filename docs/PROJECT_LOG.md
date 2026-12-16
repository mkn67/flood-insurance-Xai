# PROJECT_LOG.md — Nhật ký Tổng hợp Dự án Flood Insurance XAI

**Repository:** `https://github.com/mkn67/flood-insurance-Xai.git` (`main`)  
**Kế hoạch & Đặc tả:** [`Ke_hoach_Flood_Insurance_v4.2.docx`](../document/Ke_hoach_Flood_Insurance_v4.2.docx) *(bản đồng bộ khoa học v5.2)* · [`SPEC.md`](../SPEC.md) · [`AGENTS.md`](../AGENTS.md)  
**Cập nhật lần cuối:** 2026-12-15

---

## Mục lục Log theo 5 Sprint

| Sprint | Trọng tâm & Gate | Trạng thái | File Log chi tiết |
|---|---|---|---|
| **Sprint 1 (Tuần 1)** | Gate 1 Audit, DuckDB ETL 3 nguồn, EDA, Anti-Leakage & Chốt mốc 4 tập | **Hoàn tất 100% (Locked)** *(9/9 pytest passed)* | [`docs/sprint1/SPRINT_1_LOG.md`](./sprint1/SPRINT_1_LOG.md) · [`01_STATE_AND_DATA_AUDIT.md`](./sprint1/01_STATE_AND_DATA_AUDIT.md) |
| **Sprint 2 (Week 2)** | Gate 2 - split, Gamma GLM (`M0`), LightGBM (`M1/M2`), reliability | **In progress - S2.1–S2.5 implemented; team review pending** | [`docs/sprint2/SPRINT_2_LOG.md`](./sprint2/SPRINT_2_LOG.md) |
| **Sprint 3 (Tuần 3)** | Gate 3 — Conformal 3 nhánh (`RQ1`) & SHAP 20 seed (`RQ2`) | *Chưa bắt đầu* | [`docs/sprint3/SPRINT_3_LOG.md`](./sprint3/SPRINT_3_LOG.md) |
| **Sprint 4 (Tuần 4)** | Gate 4 — Risk–Coverage 60–85% (`RQ3`), Ablation & Streamlit Demo | *Chưa bắt đầu* | [`docs/sprint 4/SPRINT_4_LOG.md`](./sprint%204/SPRINT_4_LOG.md) |
| **Sprint 5 (Tuần 5)** | Gate 5 — Kiểm thử tái lập, Báo cáo PDF, Slide & Phản biện | *Chưa bắt đầu* | [`docs/sprint 5/SPRINT_5_LOG.md`](./sprint%205/SPRINT_5_LOG.md) |

---

## Mốc Git đã ghi nhận
- `e15082a` — `chore: initial project setup`
- `90df68d` — `docs: add README for Flood Insurance XAI project`
- `ee6885b` — `plan and spec.md changes` (đồng bộ kế hoạch `v4.2` & `SPEC.md` `v5.2 FROZEN`)
- `0f608dc` — `feat(sprint1): lock config.yaml, add anti-leakage pytest and update SPRINT_1_LOG`
- `b8e0dad` / `44530ac` — `scripts/phase1_eda.py` & `notebook/task1_eda.ipynb`
- **Mốc khóa sau Gate 1 (`v5.2`):** 4-way split Phương án 1 (`Train 2015–2019`: `270,938` | `Val 2020`: `24,406` | `Cal 2021–2022`: `82,094` | `Test 2023–2024-12-05`: `100,194`), CDC SVI Release-Aligned + CT 2022→2020 fallback (**99.89%**), NOAA Phương án B (`CZ_TYPE='C'` hạt `99.87%` + `CZ_TYPE='Z'` bang `99.89%`), Parquet `477,632 × 72` cột, `9/9` `pytest` passed.
- **Task 1 rerun (2026-12-13):** Executed all code cells in `notebook/task1.ipynb` (11/11) and `notebook/task1_eda.ipynb` (3/3) on Python 3.12.10; no cell errors. Recreated the 40.5 MB master parquet, 14 Gate 1 CSV tables, 5 EDA CSV tables, 3 Gate 1 PNGs, and 3 EDA PNGs verified at approximately 300 DPI. Full split counts and schema matched Gate 1 (`477,632 × 72`).
- **Sprint 2 S2.1 (2026-12-13):** Ran `scripts/phase2_models.py` and `notebook/task2.ipynb`. Locked `Q90_train = $189,467.40` (USD 2020) and train-only county density cutoffs; created a 377,438-row index for train/validation/calibration. The Test lockbox was excluded.
- **Sprint 2 S2.2 (2026-12-15)** — Chạy thành công M0 Gamma GLM và OLS phụ trên Colab từ commit `bbba0c5`. Đã lưu 24.406 dự báo Validation, 82.094 dự báo Calibration và một bảng hệ số fit trên Train. Xem kết quả bàn giao trong [Sprint 2 Log](./sprint2/SPRINT_2_LOG.md).
- **Sprint 2 S2.3 M1/M2 (2026-12-16):** Chạy local trên master SHA-256 `6F0D5B1929C08806AB0878BAEED9053534C4CD1B2E889C507C86E695376DE81F`. M1/M2 chọn `num_leaves=15`, không dùng smearing; WAPE validation lần lượt `0.7880078012388702` và `0.7872921388324378`. Đã lưu và kiểm tra dự báo validation/calibration cùng bundle nạp lại. Xem [Sprint 2 Log](./sprint2/SPRINT_2_LOG.md).
- **Sprint 2 S2.3 độ nhạy (2026-12-16):** Chạy riêng +ICC và Building Damage Ratio cho cả M1/M2 trên train/validation, không thay model chính. +ICC WAPE validation M1 `0.789354718453111`, M2 `0.7871485403910271` (USD 2020); DR MAE tỷ lệ M1 `0.23287193471434386`, M2 `0.24165545914560685` trên 24,093 hồ sơ đủ điều kiện. Đã kiểm tra ID, target, dự báo và nạp lại bundle. Chi tiết trong [Sprint 2 Log](./sprint2/SPRINT_2_LOG.md).
- **Sprint 2 S2.4 phần metric đã định nghĩa (2026-12-16):** Đã xác nhận ID và target ba mô hình khớp trên 24,406 hồ sơ validation; có 666 ca Serious theo Q90 train. Xuất WAPE, MAE, Serious MAE tổng thể và theo tier/năm/sự kiện trong `output/phase2_models/`. Serious Error Rate còn thiếu công thức; xem [Sprint 2 Log](./sprint2/SPRINT_2_LOG.md).
- **Sprint 2 S2.4 bổ sung Cliff's Delta (2026-12-16):** Xuất `output/phase2_models/tables/s2_4_cliffs_delta.csv` cho sai số tuyệt đối USD 2020 giữa các cặp mô hình, kèm tỷ lệ thắng trên cùng ID. Chỉ diễn giải mô tả, không dùng kiểm định hai mẫu độc lập.
- **Sprint 2 S2.5 (2026-12-16):** Đã chạy OOF M2 bốn fold theo năm trên Train, tạo 244,984 residual log và mô hình sigma; validation có 24,406 sigma hữu hạn/dương. Cả ba tier không gần hằng số theo tiêu chí IQR đã ghi. Cấu hình, hash master, artifact và giới hạn của Relative Width proxy trong [Sprint 2 Log](./sprint2/SPRINT_2_LOG.md). Calibration/conformal để Sprint 3.
- **Sprint 2 S2.4 SER bổ sung (2026-12-16):** Theo định nghĩa triển khai được chốt sau SPEC, ngưỡng sai lệch tương đối nghiêm ngặt `>50%` trên ca Serious. Validation có 666 ca Serious; M0 sai nghiêm trọng 504, M1 665, M2 665. CSV lưu SER dạng tỷ lệ; metric S2.4 cũ giữ nguyên. Xem [Sprint 2 Log](./sprint2/SPRINT_2_LOG.md) và metadata `output/phase2_models/tables/s2_4_ser_definition.json`.
