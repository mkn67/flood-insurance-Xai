# Sprint 3 Log — Khung dự đoán Conformal (RQ1) & Kiểm chứng SHAP 20 Seed (RQ2)

**Thời gian:** Tuần 3 | **Tham chiếu:** [`Kế hoạch đồng bộ v5.2`](../../document/Ke_hoach_Flood_Insurance_v4.2.docx) (Phần 11 — Sprint 3)  
**Trạng thái:** **S3.1/S3.2 đã chạy lại dưới dạng diagnostic; S3.3 chạy xong Validation; S3.4/RQ2 chính thức còn inconclusive vì thiếu baseline CQR; RQ1 rolling-origin chưa hoàn tất. Test vẫn khóa.**

---

## 1. Lưu ý đầu vào & Môi trường chạy
- **Môi trường chạy:** macOS Apple Silicon (M2), `.venv312` (Python `3.12.16`).
- **Phạm vi dữ liệu:** Chỉ sử dụng `train`, `validation` (`24,406` mẫu) và `calibration` (`82,094` mẫu). Khóa cứng chống rò rỉ, tuyệt đối không chạm `split_4way == 'test'`.
- **Bảo vệ khi cắt trần hạn mức (`SPEC.md` §7.1):** Trong `flood_master_clean.parquet` có **7 hồ sơ** (`6` ở `Train`, `1` ở `Calibration`) có `total_limit_real_2020 = 0` dù chi trả dương → khi áp dụng cắt cận trên $\min(\text{Upper}_i, \text{Limit}_i)$, **chỉ cắt khi `total_limit_real_2020 > 0`**.
- **Cỡ mẫu tầng `Sparse` ở `Calibration (2021–2022)`:** Có **17,695 mẫu** (đủ $\ge 200$ mẫu), vẫn giữ logic `fallback = true` nếu kiểm định ở cấp nhóm nhỏ hơn bị $< 200$.

---

## 2. Bảng theo dõi đầu việc (`S3.1` – `S3.4`)

| Mã | Tên việc | Phụ trách | Trạng thái | Đầu ra bắt buộc |
|---|---|---|---|---|
| **S3.1** | Pooled & Mondrian Conformal | TV2 (Model) | `[~]` Diagnostic mới | Dùng nhãn **Pooled_V0/Mondrian_V1**, cap theo điều kiện limit và xuất width chưa cap; coverage validation/calibration chưa phải đánh giá rolling-origin độc lập. |
| **S3.2** | Time-Weighted / Delayed-Feedback ACI & Cluster Bootstrap | TV1 + TV2 | `[~]` Diagnostic mới | V3 tier-specific, V4 alpha theo tier và feedback 180 ngày; chưa chốt RQ1 do ba rolling-origin folds chưa chạy. |
| **S3.3** | Chạy TreeSHAP lặp $\ge 20$ seed | Kỳ | `[x]` Validation run | 20 seed, toàn bộ 24.406 Validation rows cho SHAP_model; ensemble prediction variance làm control. SHAP_bg giữ M2 cố định, KernelSHAP do categorical split không hỗ trợ interventional TreeExplainer, trên sample cân bằng 30/tier. |
| **S3.4** | Stability & Chốt RQ2 | Kỳ | `[~]` Chưa chốt chính thức | Local cosine instability, partial Spearman, 5-fold county GroupKFold và county bootstrap. Thiếu registered V2 CQR nên chưa thể xác nhận giả thuyết RQ2 chính thức. |

---

## 3. Kết quả S3.1 — Pooled (V1) & Mondrian (V2)

> **CẢNH BÁO HIỆU LỰC:** Các bảng và số liệu S3.1/S3.2 bên dưới là kết quả của phiên bản trước. Coverage calibration được tính trên chính calibration đã fit quantile; các CI tương ứng không phải bằng chứng đánh giá độc lập RQ1. Không sử dụng để kết luận hay báo cáo. Tên phiên bản trong các bảng cũ cũng lệch SPEC v5.2.

### Tình trạng sửa code ngày 2026-12-18

- S3.1/S3.2 đổi nhãn theo SPEC: `Pooled_V0`, `Mondrian_V1`; S3.1 ghi rõ calibration coverage là fit diagnostic và validation là non-temporal diagnostic, không phải holdout độc lập cho mô hình đã fit sau đó.
- S3.2 hiện dùng train-only rolling OOF residual scores làm cold-start; từ đó feedback chỉ được đưa vào sau maturity date. V3 quantile được phân tầng theo tier và time-weighted; V4 alpha state được giữ riêng theo tier. Tier thiếu mẫu fallback về lịch sử pooled quá khứ.
- CI tương phản V4−V0 ở Sparse được xuất như **calibration online diagnostic**, không gắn nhãn là primary RQ1. Các bảng coverage calibration không thay cho đánh giá rolling-origin độc lập.
- Chưa triển khai/chạy trọn ba fold rolling-origin của SPEC. Cần tái tạo các dự báo fold cho (Train/Calibration/Dev eval) = (2015–2017/2018/2019), (2015–2018/2019/2020), (2015–2019/2020/2021–2022), rồi mới chọn `lambda/gamma` và báo RQ1 chính thức.
- Sprint 1/2 đã được người dùng yêu cầu chạy lại; artifacts master/M2/OOF hiện có. S3.1 và S3.2 đã chạy lại sau khi sửa `sigma_log` inference để truyền `split_4way` vào preprocessor; log này giữ các bảng lịch sử phía dưới làm archive, không phải kết quả mới.
- S3.3: `s3_3_shap_validation_by_claim.parquet` có 24.406 claim Validation, 20 mô hình retrain seed 42–61, 50 feature, 111 iteration; metadata lưu seed/config, tier counts, background IDs và hashes. SHAP_model local instability mean: Dense `0.00458`, Moderate `0.00467`, Sparse `0.00355`; ensemble log prediction variance mean lần lượt `0.00421`, `0.00374`, `0.00384`.
- SHAP_bg có 20 background samples (20 Train rows mỗi tier) và 90 Validation claims (30/tier); mean instability Dense `0.05697`, Moderate `0.06602`, Sparse `0.06221`. Đây là sensitivity diagnostic, không cùng sample scope với SHAP_model. KernelSHAP (`nsamples=100`, `num_features(10)`) được dùng cho nhánh này vì interventional TreeExplainer không hỗ trợ categorical splits của LightGBM; không dùng SHAP_bg làm trục quyết định RQ2.
- S3.4: partial Spearman kiểm soát predicted log severity và tier: SHAP_model `-0.0765`, ensemble variance `0.1409`; county bootstrap 500 lần/1.033 counties cho CI của chênh lệch SHAP−ensemble `[-0.2933, -0.0831]`. GroupCV pAURC-WAPE của conformal-width-only và width+SHAP đều `0.78977`; mỗi fold chọn `w=0`. Kết quả Validation không ủng hộ thêm SHAP so với ensemble control, nhưng **formal RQ2 = inconclusive** do chưa có registered V2 CQR baseline.
- S4.1 tạo ranking Validation-only với `width_usd_uncapped`; do gate RQ2 chưa qua, weight dùng cho ranking là `w=0`. Đây chưa phải khóa mở Test. S4.2 chưa chạy.
- Test không được chọn từ parquet ở S3.3/S3.4/S4.1; Test vẫn chưa mở trong các bước Sprint 3/4 này. Ba fold RQ1 rolling-origin và CQR baseline còn thiếu, nên chưa đạt release gate.

- **Cấu hình từ `s3_1_conformal_metadata.json`:** `score_mode = "absolute_log_residual_fallback"`, `alpha = 0.10`, `n_min_stratum = 200`, `q_pooled = 2.346181`, nghịch đảo thang `log1p` bằng `np.expm1`, chặn dưới `>= 0.0`, và chỉ cap cận trên tại `total_limit_real_2020` khi `total_limit_real_2020 > 0`.
- **Bảng tổng hợp từ `output/phase3_conformal_shap/tables/s3_1_conformal_summary.csv`:**

| Split | Method | Tier | n_samples | Coverage | Mean Width (USD 2020) | Median Width (USD 2020) | Quantile | Fallback |
|---|---|---|---:|---:|---:|---:|---:|---|
| calibration | Pooled_V1 | ALL | 82,094 | 0.8970 | $175,960.74 | $157,667.13 | 2.346181 | False |
| calibration | Pooled_V1 | Dense | 11,789 | 0.9284 | $206,012.63 | $197,857.82 | 2.346181 | False |
| calibration | Pooled_V1 | Moderate | 52,610 | 0.8833 | $181,180.24 | $168,236.59 | 2.346181 | False |
| calibration | Pooled_V1 | Sparse | 17,695 | 0.9168 | $140,420.77 | $107,005.36 | 2.346181 | False |
| calibration | Mondrian_V2 | Dense | 11,789 | 0.8984 | $181,230.62 | $168,900.16 | 2.085119 | False |
| calibration | Mondrian_V2 | Moderate | 52,610 | 0.8964 | $188,624.54 | $176,633.31 | 2.405799 | False |
| calibration | Mondrian_V2 | Sparse | 17,695 | 0.8977 | $127,627.60 | $96,277.89 | 2.234094 | False |
| validation | Pooled_V1 | ALL | 24,406 | 0.9070 | $151,208.52 | $126,115.89 | 2.346181 | False |
| validation | Pooled_V1 | Dense | 4,396 | 0.9197 | $172,460.93 | $156,967.29 | 2.346181 | False |
| validation | Pooled_V1 | Moderate | 13,638 | 0.9050 | $152,293.34 | $136,460.93 | 2.346181 | False |
| validation | Pooled_V1 | Sparse | 6,372 | 0.9025 | $134,224.80 | $102,966.93 | 2.346181 | False |
| validation | Mondrian_V2 | Dense | 4,396 | 0.8929 | $149,162.91 | $135,896.44 | 2.085119 | False |
| validation | Mondrian_V2 | Moderate | 13,638 | 0.9122 | $158,942.40 | $140,933.87 | 2.405799 | False |
| validation | Mondrian_V2 | Sparse | 6,372 | 0.8872 | $122,303.88 | $93,520.31 | 2.234094 | False |

---

## 4. Kết quả S3.2 — So sánh V1–V4, County-Cluster Bootstrap & Kết luận RQ1

- **Cấu hình:** Delayed feedback `maturity_days = 180`, `n_min_stratum = 200`, `half_life_days = 365.0` (V3), `gamma = 0.01` & biên `[0.01, 0.30]` cập nhật theo batch ngày (V4), county-cluster bootstrap `B = 500`, `seed = 42` trên tập `calibration` (`82,094` mẫu, `1,255` counties).
- **Bảng tổng hợp từ `s3_2_adaptive_summary.csv` & `s3_2_rq1_summary.csv`:**

| Method | Tier | n_samples | n_counties | Coverage | Gap vs 90% | 95% CI Coverage | Mean Width (USD 2020) | Meets 90% CI |
|---|---|---:|---:|---:|---:|---|---:|---|
| Pooled_V1 | ALL | 82,094 | 1,255 | 0.8970 | -0.0030 | [0.8767, 0.9264] | $175,960.74 | True |
| Pooled_V1 | Dense | 11,789 | 86 | 0.9284 | +0.0284 | [0.9140, 0.9394] | $206,012.63 | True |
| Pooled_V1 | Moderate | 52,610 | 533 | 0.8833 | -0.0167 | [0.8644, 0.9292] | $181,180.24 | True |
| Pooled_V1 | Sparse | 17,695 | 636 | 0.9168 | +0.0168 | [0.9003, 0.9333] | $140,420.77 | True |
| Mondrian_V2 | ALL | 82,094 | 1,255 | 0.8969 | -0.0031 | [0.8840, 0.9189] | $174,415.12 | True |
| Mondrian_V2 | Dense | 11,789 | 86 | 0.8984 | -0.0016 | [0.8834, 0.9092] | $181,230.62 | True |
| Mondrian_V2 | Moderate | 52,610 | 533 | 0.8964 | -0.0036 | [0.8798, 0.9384] | $188,624.54 | True |
| Mondrian_V2 | Sparse | 17,695 | 636 | 0.8977 | -0.0023 | [0.8772, 0.9183] | $127,627.60 | True |
| TimeWeighted_V3 | ALL | 82,094 | 1,255 | 0.8759 | -0.0241 | [0.8503, 0.9144] | $164,059.46 | True |
| TimeWeighted_V3 | Dense | 11,789 | 86 | 0.9198 | +0.0198 | [0.9037, 0.9312] | $198,245.81 | True |
| TimeWeighted_V3 | Moderate | 52,610 | 533 | 0.8572 | -0.0428 | [0.8339, 0.9156] | $167,665.12 | True |
| TimeWeighted_V3 | Sparse | 17,695 | 636 | 0.9022 | +0.0022 | [0.8833, 0.9215] | $130,563.19 | True |
| ACI_V4 | ALL | 82,094 | 1,255 | 0.8569 | -0.0431 | [0.8054, 0.9350] | $165,494.21 | True |
| ACI_V4 | Dense | 11,789 | 86 | 0.9265 | +0.0265 | [0.9040, 0.9414] | $203,296.43 | True |
| ACI_V4 | Moderate | 52,610 | 533 | 0.8131 | -0.0869 | [0.7687, 0.9302] | $154,223.03 | True |
| ACI_V4 | Sparse | 17,695 | 636 | 0.9409 | +0.0409 | [0.9165, 0.9576] | $173,820.11 | True |

---

## 5. Ghi chú lỗi đã phát hiện & cách xử lý (`ACI_V4`)
- **Sự cố lần chạy đầu:** `ACI_V4` bị sụp coverage xuống **49.46%** (`mean_width_usd` ~$72,300) do cập nhật `alpha_t` theo từng claim rời rạc với `gamma = 0.05` và biên `[0.001, 0.50]`. Khi có nhiều claim cover đúng liên tiếp trong cùng một đợt, `alpha_t` vọt chạm trần `0.50` khiến khoảng dự báo co lại thành khoảng 50%.
- **Cách đã sửa:** Chuyển sang cập nhật theo **batch ngày `t`** (`batch_err = 1.0 - mean(covered)` với các claim thỏa `loss_date + 180 days <= t`), giảm `gamma = 0.01` và thu hẹp biên an toàn về `[0.01, 0.30]`.
- **Kết quả sau sửa & lưu ý review:** `ACI_V4` đạt ALL **85.69%** (CI `[80.54%, 93.50%]`, `meets_90_target_ci = True`). Tuy nhiên, cần lưu ý nhóm trưởng xem thêm độ lệch giữa các nhóm: `Moderate` còn **81.31%** và `Sparse` hơi phủ thừa **94.09%** do độ trễ feedback 180 ngày.

---

## 6. Kiểm thử (Unit Tests) & Danh sách file đã tạo
- **Kết quả test:**
  - Sprint 1: `9/9 passed`
  - Sprint 2: `16/16 passed`
  - Sprint 3 (S3.1 & S3.2): `8/8 passed in 0.54s` (`tests/test_s3_1_conformal.py`, `tests/test_s3_2_aci_bootstrap.py`)
- **Code & Test đã tạo:**
  - `scripts/phase3_conformal_static.py`
  - `scripts/phase3_conformal_adaptive.py`
  - `tests/test_s3_1_conformal.py`
  - `tests/test_s3_2_aci_bootstrap.py`
- **Outputs đã sinh (`output/phase3_conformal_shap/`, gitignored):**
  - `predictions/s3_1_conformal_intervals.parquet`
  - `predictions/s3_2_adaptive_intervals.parquet`
  - `tables/s3_1_conformal_summary.csv`
  - `tables/s3_1_conformal_metadata.json`
  - `tables/s3_2_adaptive_summary.csv`
  - `tables/s3_2_rq1_summary.csv`

---

## 7. Definition of Done — Gate 3 (Cuối Tuần 3)
- `[x]` Hoàn tất bảng số liệu trả lời **RQ1** (V1–V4 kèm 95% CI county-cluster bootstrap và logic fallback).
- `[ ]` Chốt dứt khoát **RQ2** (dương tính hay âm tính) trên `Validation` **trước khi chạm `Test`**.
- `[ ]` Hoàn thành bản nháp báo cáo `RQ1–RQ2` trong `docs/sprint3/`.
