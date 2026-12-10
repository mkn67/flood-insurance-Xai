# Sprint 2 Log — Chạy 2 Mô hình (GLM vs. LightGBM), Chỉ số Tin cậy & Bóc tách Sai số

**Thời gian:** Tuần 2 | **Tham chiếu:** [`Kế hoạch đồng bộ v5.2`](../../document/Ke_hoach_Flood_Insurance_v4.2.docx) (Phần 11 — Sprint 2)  
**Trạng thái:** **Chưa bắt đầu**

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
| **S2.1** | Chia 4 tập & phân tầng không gian | TV1 (Data) | `[ ]` Chưa làm | `county_tier_train.parquet`, `split_index.parquet`, hằng số `Q90_train` khóa cứng (fit chỉ trên `Train`). |
| **S2.2** | Chạy Gamma GLM (`M0` Baseline) | TV3 (review: TV2) | `[ ]` Chưa làm | Huấn luyện Gamma GLM (link log) trên Real Loss + OLS phụ trên $\log(1+L)$; lưu `pred_glm_*.parquet` cho `Validation`, `Calibration`, `Test`. |
| **S2.3** | Chạy LightGBM (`M1`, `M2`) & độ nhạy | TV2 (Model) | `[ ]` Chưa làm | Huấn luyện `M1` (OpenFEMA only) & `M2` (+SVI +NOAA), tune & early stopping **chỉ trên Validation**, áp dụng Duan's smearing khi đảo log, chạy độ nhạy `+ICC` và `Building Damage Ratio` (tách riêng 1,946 ca $DR > 1$). |
| **S2.4** | Chấm điểm & bóc tách siêu bão | TV3 (Visual) | `[ ]` Chưa làm | Bảng so sánh `M0–M2` trên `Validation` theo `WAPE`, `Serious MAE (P90+)`, `Serious Error Rate` (tổng thể, 3 tầng, từng năm, từng `floodEvent` + Cliff's Delta). |
| **S2.5** | Thiết kế chỉ số tin cậy ($\hat{\sigma}(x)$ hoặc CQR) | TV2 (Model) | `[ ]` Chưa làm | Huấn luyện $\hat{\sigma}(x)$ out-of-fold theo khối năm trên `Train`, kiểm tra phân phối `Relative Width` theo tầng (không suy biến về hằng số) hoặc chuyển sang **CQR**. |

---

## 3. Definition of Done — Gate 2 (Cuối Tuần 2)
- `[ ]` Có bảng so sánh `M0 (GLM)` vs. `M1/M2 (LightGBM)` trên 3 thước đo khóa cứng tại `Validation` (theo 3 tầng & từng siêu bão).
- `[ ]` Đã lưu dự báo điểm trên `Validation`, `Calibration`, `Test`.
- `[ ]` Đã chốt cơ chế chỉ số tin cậy ($\hat{\sigma}(x)$ chuẩn hóa hoặc CQR) và kiểm tra độ rộng khung không suy biến.
- `[ ]` Khóa cứng ngưỡng tiêu chí thành công `RQ1–RQ3` trước khi sang Sprint 3.
- `[ ]` Hoàn thành bản nháp báo cáo Sprint 2 trong `docs/sprint2/`.
