# Sprint 2 Log — Chạy 2 Mô hình (GLM vs. LightGBM), Chỉ số Tin cậy & Bóc tách Sai số

**Thời gian:** Tuần 2 | **Tham chiếu:** [`Kế hoạch đồng bộ v5.2`](../../document/Ke_hoach_Flood_Insurance_v4.2.docx) (Phần 11 — Sprint 2)  
**Status:** **In progress - S2.1 and S2.2 complete**

---

## 1. Dữ liệu & Tham số đầu vào kế thừa từ Sprint 1
- **Dữ liệu đầu vào:** `output/data/flood_master_clean.parquet` (**477,632 dòng × 72 cột**).
- **Mốc chia 4 tập đã khóa ở Gate 1 (Phương án 1):**
  - `Train (2015–2019)`: **270,938** dòng
  - `Validation (2020)`: **24,406** dòng
  - `Calibration (2021–2022)`: **82,094** dòng
  - `Test (2023–2024-12-01)`: **100,194** dòng *(giữ lockbox, chỉ mở ở Sprint 4)*
- **Lưu ý tiền xử lý từ Gate 1:** Nhóm cột cao độ (`elevation*`, `lowestAdjacentGrade`, `baseFloodElevation`) và `crsClassificationCode`, `obstructionType` thiếu tự nhiên `52%–86%` → `M0 GLM` phải **impute + thêm biến cờ `is_missing_*`**, tuyệt đối không `dropna()`.

---

## 2. Bảng theo dõi đầu việc (`S2.1` – `S2.5`)

| Mã | Tên việc | Phụ trách | Trạng thái | Đầu ra bắt buộc |
|---|---|---|---|---|
| **S2.1** | Spatial tiers and split index | TV1 (Data) | `[x]` Complete | `county_tier_train.parquet`, `split_index.parquet` (train/validation/calibration only), and `s2_1_fit_constants.json`; county tiers, P50/P95 and `Q90_train` fit on train only. |
| **S2.2** | Gamma GLM (`M0` baseline) | TV3 (review: TV2) | `[x]` Complete (Colab run verified) | Fit Gamma GLM log-link on real loss plus OLS on `log(1+L)`; save validation and calibration predictions. Do not open Test in Sprint 2/3. |
| **S2.3** | Chạy LightGBM (`M1`, `M2`) & độ nhạy | TV2 (Model) | `[ ]` Chưa làm | Huấn luyện `M1` (OpenFEMA only) & `M2` (+SVI +NOAA), tune & early stopping **chỉ trên Validation**, áp dụng Duan's smearing khi đảo log, chạy độ nhạy `+ICC` và `Building Damage Ratio` (tách riêng 1,946 ca $DR > 1$). |
| **S2.4** | Chấm điểm & bóc tách siêu bão | TV3 (Visual) | `[ ]` Chưa làm | Bảng so sánh `M0–M2` trên `Validation` theo `WAPE`, `Serious MAE (P90+)`, `Serious Error Rate` (tổng thể, 3 tầng, từng năm, từng `floodEvent` + Cliff's Delta). |
| **S2.5** | Thiết kế chỉ số tin cậy ($\hat{\sigma}(x)$ hoặc CQR) | TV2 (Model) | `[ ]` Chưa làm | Huấn luyện $\hat{\sigma}(x)$ out-of-fold theo khối năm trên `Train`, kiểm tra phân phối `Relative Width` theo tầng (không suy biến về hằng số) hoặc chuyển sang **CQR**. |

### S2.1 - Verified run (2026-12-13)
- Ran `scripts/phase2_models.py` and `notebook/task2.ipynb` on Python 3.12.10; notebook 2/2 code cells completed without cell errors.
- `Q90_train = 189,467.40` USD 2020, computed from 270,938 positive train rows (`core_net_loss_real_2020`, quantile 0.90).
- Proxy density is train claims with positive `svi_e_hu` divided by the county maximum `svi_e_hu` in train. Train-only cutoffs: P50 `0.00041182627794841874`, P95 `0.008267698118714275`, from 2,257 counties with a valid proxy.
- Tier map: Dense 113 counties / 194,176 train claims; Moderate 1,016 / 63,757; Sparse 1,150 / 13,005. Counties without a valid housing-unit proxy and unseen counties both fall back to Sparse.
- `split_index.parquet` contains 377,438 unique IDs: train 270,938; validation 24,406; calibration 82,094. The Test lockbox was not selected, counted, fitted, or exported.
- Artifacts are under `output/phase2_models/tables/`: `county_tier_train.parquet`, `split_index.parquet`, and `s2_1_fit_constants.json`.

### S2.2 — Kết quả chạy Colab (2026-12-15)

- Chạy `run_s2_2()` từ `notebook/task2.ipynb` trên Google Colab, dùng commit `bbba0c5` của nhánh `feat/s2-2-m0`.
- Fit Gamma GLM log-link bằng L-BFGS và OLS phụ trên `log(1+L)`. Bộ tiền xử lý và cả hai mô hình chỉ fit trên 270.938 hồ sơ Train.
- `m0_validation.parquet` có 24.406 dòng dự báo và `m0_calibration.parquet` có 82.094 dòng dự báo. Đã kiểm tra ID duy nhất trong từng tệp và giá trị `split_4way` khớp với tập tương ứng.
- `m0_coefficients.csv` có 61 hệ số cho Gamma GLM và 61 hệ số cho OLS. Bảng hệ số fit trên Train được dùng chung cho Validation và Calibration.
- Tập Test vẫn giữ khóa đến Sprint 4. Ba tệp kết quả đã được lưu tại [Drive chung — s2_2_m0_results](https://drive.google.com/drive/folders/1VkH0wmExxfR9akMLiKtaR85JF8dSO9T7).

---

## 3. Definition of Done — Gate 2 (Cuối Tuần 2)
- `[ ]` Có bảng so sánh `M0 (GLM)` vs. `M1/M2 (LightGBM)` trên 3 thước đo khóa cứng tại `Validation` (theo 3 tầng & từng siêu bão).
- `[ ]` Predictions saved for Validation and Calibration only; Test remains locked until Sprint 4.
- `[ ]` Đã chốt cơ chế chỉ số tin cậy ($\hat{\sigma}(x)$ chuẩn hóa hoặc CQR) và kiểm tra độ rộng khung không suy biến.
- `[ ]` Khóa cứng ngưỡng tiêu chí thành công `RQ1–RQ3` trước khi sang Sprint 3.
- `[ ]` Hoàn thành bản nháp báo cáo Sprint 2 trong `docs/sprint2/`.
