# Báo Cáo Tổng Hợp Kết Quả Nghiên Cứu (RQ1 – RQ3)

**Đề tài:** Dự báo Mức độ Tổn thất Có điều kiện và Kiểm định Độ tin cậy Mô hình trong Thẩm định Bảo hiểm Lũ lụt *(Conditional Loss Severity Forecasting and Model Reliability Auditing for Flood Insurance Underwriting)*  
**Đặc tả:** `SPEC.md` v5.2 FROZEN · **Freeze tag:** `v1.0-pretest-freeze` (`393d574`) · **Ngày hoàn tất:** `2026-12-20`

---

## 1. Tóm Tắt Điều Hành (Executive Summary)

Nghiên cứu mô phỏng bài toán **phân luồng hồ sơ bồi thường tại thời điểm nhận hồ sơ (FNOL)** trên **477,632** hồ sơ tổn thất dương của bảo hiểm lũ lụt Mỹ (OpenFEMA NFIP `2015–2024-12-05`, kết hợp CDC/ATSDR SVI theo ngày phát hành và lịch sử thiên tai NOAA 5 năm trước tổn thất). Sau khi hoàn tất tách vật lý **Pre-Test (`377,438` dòng)** và **Test Lockbox (`100,194` dòng)**, kiểm toán toàn diện Sprint 1–4, khóa Pre-Registration (`120/120` kiểm thử tự động đạt) và mở Lockbox **đúng một lần**, ba câu hỏi nghiên cứu có kết quả như sau:

| Câu hỏi | Kết quả chính (từ artifact đã xác minh) | Kết luận khoa học |
|---|---|---|
| **RQ1 — Độ phủ dưới drift** | Trên **Final Test (`2023–2024`, `100,194` dòng)**, `V2 (Mondrian CQR)` đạt độ phủ tổng thể **91.87%** (Sparse **88.25%**); `V1 (Mondrian Split)` có sai lệch ô `(year, tier)` thấp nhất (**2.06pp**). Tương phản đăng ký trước `V4 (Delayed ACI) - V0 (Pooled Split)` tại **Sparse** (`9,846` dòng, `650` hạt): **-3.85pp** (95% CI `[-5.28, -2.67]pp`, Holm `p = 5.80e-09`). `V4` sụt độ phủ toàn cục xuống **81.72%** chủ yếu do độ trễ feedback 180 ngày trước bão **Helene** (`51,502` đơn); khi bỏ Helene, `V4` bật lại **90.84%**. | **Khác biệt rõ rệt, có điều kiện theo độ trễ bão:** Không có phương pháp bảo đảm độ phủ vạn năng dưới cú sốc cực đoan. `V2 CQR` là lựa chọn thực dụng cân bằng nhất (91.87% Test) cho phân luồng; `ACI` trễ 180 ngày nhạy với các cụm siêu bão đột ngột. |
| **RQ2 — Giá trị bất ổn SHAP** | Trên **Validation 2020 nhân quả (`Fold 2 Dev`, `24,406` dòng, `1,033` hạt)** đối chiếu với `V2 Mondrian CQR`: tương quan riêng phần Spearman với sai số log của `SHAP_model` là **-0.0765**, thua đối chứng `ensemble variance` (**+0.1409**). Kiểm định `GroupKFold` 5-fold theo hạt (xếp hạng nội bộ từng fold) chọn trọng số `w = 0.0` ở **cả 5/5 fold** (`pAURC_WAPE = 0.7675`, `pAURC_SSE = 0.1884`). | **Âm tính (Negative Result):** `SHAP_model` **không** mang thêm thông tin vượt phương sai ensemble và không cải thiện CQR width-only. **Loại SHAP khỏi điểm xếp hạng** (`retain_shap_in_routing = false`, `w = 0.0`). |
| **RQ3 — Phân luồng tự duyệt** | Trên **Final Test (`1,303` hạt)** tại **80% tự duyệt**, `CQR USD-width` giảm **`Serious Share Error`** từ **48.60%** (`Predicted-Loss`) xuống **35.22%**, tức giảm **-13.38pp** (95% CI **`[-19.15, -6.48]pp`**); đồng thời giảm WAPE **-2.55pp** (95% CI **`[-3.64, -1.48]pp`**). Hiệu quả ổn định qua mọi kịch bản LOEO (`drop_helene = -12.15pp`, `drop_milton = -15.16pp`, `drop_both = -13.50pp`). Ngưỡng cứng `fixed-tau` khóa trên Val 2020 (`$149,729`) tự động kéo tỷ lệ tự duyệt xuống **26.87%** trên 2023–2024 và bắt **97.48%** ca tổn thất nghiêm trọng. | **Dương tính mạnh & bền vững:** Xếp hạng bằng độ rộng tuyệt đối **chưa cắt trần** của `V2 Mondrian CQR` vượt trội đáng kể so với `Predicted-Loss` và `Random`. |

---

## 2. Thiết Kế Dữ Liệu, Chống Rò Rỉ & Thang Mô Hình (`M0–M3`)

### 2.1. Phân chia thời gian & cô lập vật lý Lockbox

Toàn bộ dữ liệu được tách thành hai tệp Parquet vật lý trực tiếp từ `dataset/` qua DuckDB (ngăn chặn hoàn toàn hiện tượng trộn row group Calibration/Test):

- **Pre-Test SSOT (`output/data/flood_master_pretest.parquet`):** `377,438` dòng, SHA-256 `A857A5B47BC21BEF70E09E849CEB0239AA2545386C3A4E80358C6B60BF2E43C5`.
  - `Train (2015–2019)`: `270,938` dòng — fit mô hình, `county_tier`, `Q90_train = $189,467.40` (USD 2020), imputer, OOF `sigma_log`.
  - `Validation (2020)`: `24,406` dòng — tinh chỉnh, đánh giá `M0–M3`, `S3.3/S3.4` (`RQ2`), khóa `fixed-tau`.
  - `Calibration (2021–2022)`: `82,094` dòng — fit phân vị Conformal (`V0–V3`) và khởi tạo hàng đợi `V4`.
- **Test Lockbox (`output/data/flood_test_lockbox.parquet`):** `100,194` dòng (`2023-01-01` → `2024-12-05`, gồm `51,502` đơn **Hurricane Helene** và `16,026` đơn **Hurricane Milton**), SHA-256 `1C3FA104D76065BD149BF2E534B83E1CFCC622D76980A694AD5EDF352AC4142F`.

> **Ghi nhận minh bạch về truy cập lịch sử:** Trước khi tách vật lý hai tệp ngày `2026-12-20`, một số lệnh đọc Parquet cũ có bộ lọc logic trên `flood_master_clean.parquet` (vốn có `RG 3` trộn Calibration và Test) có thể đã quét vật lý byte `RG 3`. Không có mô hình nào bị fit, tune hay chấm điểm trên Test trước Phase 5.

### 2.2. Thang mô hình dự báo điểm (`M0–M3`)

Toàn bộ mô hình chỉ dùng biến đầu vào trước `dateOfLoss` (50 đặc trưng allowlist: 33 OpenFEMA, 7 CDC SVI release-aligned kèm fallback CT 2022→2020, 10 NOAA cửa sổ `[yearOfLoss-5, yearOfLoss-1]`). **`M3`** được triển khai đúng thang Jensen theo `SPEC.md` §4 Phương án 1 (OLS trên `log(1+L)` làm `init_score`, LightGBM học phần dư trên `log(1+L)`).

| Mô hình | Val 2020 WAPE | Val 2020 MAE | Val 2020 SER (`666`) | Test 2023–24 WAPE | Test 2023–24 MAE | Test Serious MAE | Test SER (`7,899`) |
|---|---:|---:|---:|---:|---:|---:|---:|
| **M0** (Gamma GLM log-link) | 1.362386 | $51,708.79 | 0.7568 | 0.827545 | $61,152.37 | $249,778.52 | 0.9019 |
| **M1** (LightGBM OpenFEMA) | 0.788008 | $29,908.52 | 0.9985 | 0.815466 | $60,259.77 | $267,203.72 | 1.0000 |
| **M2** (LightGBM + NOAA + SVI) | 0.787292 | $29,881.36 | 0.9985 | 0.816521 | $60,337.75 | $266,363.62 | 0.9997 |
| **M3** (Hybrid OLS + LGBM residual) | **0.786548** | **$29,853.10** | **0.9865** | **0.810685** | **$59,906.48** | **$262,721.16** | **0.9947** |

*Kiểm tra độ nhạy `SPEC.md` §11 (Validation 2020):*
- Loại **Hurricane Harvey** khỏi Train → M2 WAPE thay đổi rất nhỏ (`0.7873 → 0.7885`).
- Nhóm hợp đồng nhiều đơn vị **RCBAP (`policyCount > 1`, `n = 565`)** có sai số lớn hơn hẳn nhóm đơn lẻ (`n = 23,841`): WAPE **`0.8744`** vs **`0.7829`**, MAE **`$68,500.92`** vs **`$28,966.12`**, Serious MAE **`$409,449.30`** vs **`$261,986.43`**.
- **Lưu ý Serious Error Rate (SER):** Mọi mô hình hồi quy trên trung bình `log(1+L)` đều dự báo thấp hơn thực tế ở nhóm tổn thất cực lớn (`y >= $189,467`), khiến SER tiệm cận 99–100%. Đây chính là lý do phải kết hợp **dự báo bất định Conformal** và **chuyển chuyên gia (selective triage)**.

---

## 3. RQ1 — Độ Phủ Conformal Dưới Dịch Chuyển Phân Phối (`V0–V4`)

### 3.1. Lựa chọn siêu tham số qua 3-Fold Rolling-Origin (Pre-Test, `135,521` dòng Dev)

Thực hiện đủ 3 fold nhân quả (`2015–17/2018/2019`, `2015–18/2019/2020`, `2015–19/2020/2021–22`). Kiểm định bắt buộc `SPEC.md` §11 đạt chính xác: **`ACI(gamma=0) == V2 Mondrian CQR`**. Siêu tham số khóa trước khi mở Test:
- **`V3` (`half_life_days`):** `730.0` ngày
- **`V4` (`gamma`):** `0.02` (cập nhật batch ngày theo tier, biên `[0.01, 0.30]`, độ trễ trưởng thành `180` ngày)
- **Tỷ lệ fallback Mondrian:** **`0.0%`** trên cả 3 fold và Final Test (`n_min_stratum = 200`).

| Phương pháp | 3-Fold Dev Overall Cov | 3-Fold Sparse Cov | 3-Fold Mean Width | Test Overall Cov | Test Sparse Cov | Test Mean `\|cell_dev\|` | Test Mean Width |
|---|---:|---:|---:|---:|---:|---:|---:|
| **V0** (Pooled Split) | 0.8890 | 0.9061 | $162,966 | 0.8644 | 0.9263 | 0.0279 | $169,262 |
| **V1** (Mondrian Split) | 0.8908 | 0.9037 | $164,084 | 0.8688 | 0.9109 | **0.0206** | $171,396 |
| **V2** (Mondrian CQR) | 0.8599 | 0.8963 | $147,373 | **0.9187** | 0.8825 | 0.0378 | $185,612 |
| **V3** (Time-Weighted, 730d) | 0.8592 | 0.8964 | $147,128 | **0.9222** | 0.8822 | 0.0381 | $188,556 |
| **V4** (Delayed ACI, 0.02) | **0.8914** | 0.8878 | $168,744 | 0.8172 | **0.8878** | 0.0523 | $140,726 |

### 3.2. Kiểm định chính & hiệu chỉnh Holm trên Final Test (`Sparse`, `n = 9,846`, `650` hạt)

| Phép so sánh | Vai trò | Chênh lệch Coverage | 95% CI (County Bootstrap) | `p_value_holm` |
|---|---|---:|---|---:|
| **`V4 - V0`** | **Primary (đăng ký trước)** | **-0.038493** | **`[-0.052803, -0.026675]`** | **`5.80e-09`** |
| `V1 - V0` | Secondary (Holm) | -0.015336 | `[-0.018398, -0.012307]` | `5.56e-21` |
| `V2 - V0` | Secondary (Holm) | -0.043774 | `[-0.055210, -0.033544]` | `3.35e-14` |
| `V3 - V0` | Secondary (Holm) | -0.044079 | `[-0.055577, -0.033898]` | `3.35e-14` |

### 3.3. Chi tiết ô `(year, tier)` & Lý giải hiện tượng `V4 ACI` trước siêu bão Helene

Trên Final Test, `V0` phủ thừa tầng `Sparse` (**93.70%** năm 2023, **91.48%** năm 2024) nhưng hụt tầng `Moderate` năm 2024 (**84.54%**). Trong khi đó `V4 ACI` đạt **92.32%** (Sparse 2023), **95.52%** (Moderate 2023), nhưng tụt mạnh xuống **77.99%** ở `Moderate` năm 2024 (`72,565` đơn — bị chi phối bởi Helene/Milton).

**Bằng chứng từ stress-test LOEO (mô tả):**
- `full_test` (`100,194` đơn): `V4 ACI` = **81.72%** | `V2 CQR` = **91.87%**
- **`drop_helene`** (`48,692` đơn): `V4 ACI` = **90.84%** | `V2 CQR` = **93.70%**
- `drop_milton` (`84,168` đơn): `V4 ACI` = **80.32%** | `V2 CQR` = **91.18%**
- **`drop_helene_and_milton`** (`32,666` đơn): `V4 ACI` = **91.72%** | `V2 CQR` = **92.84%**

**Diễn giải:** Trong năm 2023 và đầu 2024 tương đối yên ả, `V4` nhận feedback phủ cao nên chủ động thu hẹp độ rộng khoảng (`$140,726` so với `$185,612` của `V2`). Khi siêu bão Helene bất ngờ đổ bộ cuối tháng 9/2024 (`51,502` đơn, độ trễ trưởng thành 180 ngày chưa kịp cập nhật), khoảng đã thu hẹp không đủ bao phủ. **Khuyến nghị vận hành:** với bài toán có độ trễ bồi thường 180 ngày, nên dùng **`V2 Mondrian CQR`** (ổn định 91.87%) kèm cơ chế phanh an toàn `fixed-tau` thay vì chạy ACI thuần túy.

*Độ nhạy Calibration bỏ Hurricane Ian (`39,109` đơn):* quantile `V2` ở `Moderate` giảm từ `0.5183` xuống `0.1855`, xác nhận các siêu bão lịch sử đóng vai trò quyết định độ rộng bảo thủ cho tương lai.

---

## 4. RQ2 — Giá Trị Thông Tin Của Bất Ổn `SHAP_model` (Kiểm Định Âm Tính)

Kiểm định được thực hiện **trước khi mở Test** trên toàn bộ **`24,406`** hồ sơ `Validation 2020` (`1,033` hạt), dùng **20 seed retrain LightGBM** (`bagging_fraction=0.8`, `feature_fraction=0.8`, `seed 42–61`), đối chiếu với baseline nhân quả **`Fold 2 Dev (2020) V2 Mondrian CQR`** (triệt tiêu hoàn toàn temporal leakage từ Calibration tương lai):

- **Tương quan riêng phần Spearman với `|y_log - pred_log|` (kiểm soát `pred_log` và `county_tier`):**
  - `SHAP_model` local cosine instability: **`-0.0765`**
  - `ensemble_prediction_variance` (đối chứng bắt buộc): **`+0.1409`**
  - Chênh lệch `rho(SHAP) - rho(ensemble)` (county bootstrap 95% CI): **âm có ý nghĩa thống kê** (KHÔNG vượt đối chứng)
- **`SHAP_bg` (KernelSHAP nhạy tập nền, mẫu cân bằng 90 đơn, chỉ chẩn đoán phụ):** `-0.1643`
- **Cải thiện xếp hạng `pAURC` qua 5-fold `GroupKFold` theo hạt (xếp hạng nội bộ từng fold):**
  - Cả **5/5 fold** chọn trọng số **`w = 0.0`**.
  - `CQR width-only` vs `CQR width + SHAP`: `pAURC_WAPE` **0.7675** vs **0.7675**; `pAURC_SeriousShareError` **0.1884** vs **0.1884**.

**Kết luận chính thức RQ2:** **`negative_drop_shap_from_routing`** — bất ổn `SHAP_model` không bổ sung giá trị dự báo sai số vượt phương sai ensemble hay độ rộng CQR. Vì vậy `SHAP` được **loại khỏi điểm tin cậy phân luồng (`w = 0.0`)**; nếu dùng XAI trong sản phẩm chỉ dùng để giải thích lý do cảnh báo (reason code), không dùng làm bằng chứng RQ2.

---

## 5. RQ3 — Phân Luồng Tự Duyệt Risk–Coverage (`60% – 85%`)

### 5.1. So sánh chính tại 80% tự duyệt (`CQR USD-width` vs `Predicted-Loss`)

Độ rộng dùng xếp hạng là **`Upper_uncapped - Lower_uncapped` (USD 2020)** để loại bỏ cap-artifact. Thước đo chính là **`Serious Share Error` (SSE)** — tỷ lệ tổng sai số tuyệt đối của nhóm tổn thất nghiêm trọng lọt vào nhóm tự duyệt (càng thấp càng tốt).

| Tập đánh giá | Số hạt | `CQR USD-width` SSE@80% | `Predicted-Loss` SSE@80% | Chênh lệch SSE (95% CI) | Chênh lệch WAPE (95% CI) |
|---|---:|---:|---:|---|---|
| Validation 2020 (`Fold 2`) | 1,033 | — | — | **-0.1184** `[-0.2388, -0.0338]` | `[-0.0405, -0.0173]` |
| Calibration 2021–22 (`Fold 3`) | 1,255 | — | — | **-0.1226** `[-0.1542, -0.0839]` | `[-0.0362, -0.0213]` |
| **Final Test 2023–24** | **1,303** | **0.3522** | **0.4860** | **`-0.1338`** **`[-0.1915, -0.0648]`** | **`-0.0255`** **`[-0.0364, -0.0148]`** |

### 5.2. Đường cong `Risk–Coverage` & `pAURC` trên Final Test (`100,194` dòng)

| Chiến lược | `SSE@60%` | `SSE@70%` | `SSE@80%` | `SSE@85%` | `Recall@80%` | `pAURC_WAPE` | `pAURC_SSE` |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`CQR USD-width`** | **0.1197** | **0.2119** | **0.3522** | **0.4367** | **55.80%** | **0.7965** | **0.2566** |
| `Predicted-Loss` | 0.3546 | 0.4120 | 0.4860 | 0.5431 | 43.50% | 0.8398 | 0.4353 |
| `Random` | 0.5928 | 0.6945 | 0.7944 | 0.8457 | 20.60% | 0.8165 | 0.7199 |
| *`Oracle-Serious` (cận lý thuyết)* | *0.0000* | *0.0000* | *0.0000* | *0.0000* | *100.00%* | *0.7766* | *0.0000* |
| *`Oracle-Error` (cận lý thuyết)* | *0.0000* | *0.0000* | *0.0000* | *0.0004* | *100.00%* | *0.6995* | *0.0000* |

### 5.3. Stress-Test LOEO & Phanh An Toàn `Fixed-tau` trên Final Test

- **Độ bền vững `SSE@80%` (`CQR USD-width - Predicted-Loss`):**
  - `full_test` (`100,194`): **`-0.1338`**
  - `drop_helene` (`48,692`): **`-0.1215`**
  - `drop_milton` (`84,168`): **`-0.1516`**
  - `drop_helene_and_milton` (`32,666`): **`-0.1350`**
- **Chế độ `Fixed-tau` khóa trên Validation 2020 (mục tiêu 80% trên Val):**
  - `CQR USD-width` (`tau = $149,728.90`): tỷ lệ tự duyệt thực tế giảm từ 80% xuống **69.33%** (Calibration 2021–22) và **26.87%** (Test 2023–24, `26,923 / 100,194` đơn), tức **tự động chuyển chuyên gia 73.13% hồ sơ** trong giai đoạn siêu bão, chặn được **97.48%** ca nghiêm trọng (`SSE = 0.0194`, `WAPE = 0.7212`).
  - `Predicted-Loss` (`tau = $24,291.05`): tự duyệt **69.89%** trên Test nhưng bỏ lọt tới **41.15%** tổng sai số nghiêm trọng (`SSE = 0.4115`, `Recall = 52.46%`).

---

## 6. Kiểm Toán Công Bằng SVI & Hạn Mức Hợp Đồng (`SPEC.md` §9 & §11)

- **Kiểm toán 4 tứ phân vị `svi_rpl_themes`:**
  - Trên **Calibration 2021–22**, độ phủ dao động mạnh từ **75.29%** (`Q3_HighMid`) đến **89.23%** (`Q4_Highest`), tự duyệt **72.05%–84.61%**.
  - Trên **Final Test 2023–24**, độ phủ ổn định hơn quanh mục tiêu (`Q1 91.83%`, `Q2 93.97%`, `Q3 89.62%`, `Q4 92.05%`), tỷ lệ tự duyệt tại 80% dao động **76.87% (`Q3`) – 86.56% (`Q4`)**.
  - **Quy tắc áp dụng:** Giữ SVI **chỉ cho mục đích kiểm toán công bằng**, không đưa trực tiếp vào điểm xếp hạng tự duyệt.
- **Tỷ lệ chạm trần hạn mức (`>= 99% total_limit_real_2020`) trên Final Test:** năm 2023 **`1.55%`**, năm 2024 **`4.14%`**, bão Helene **`5.42%`**, bão Milton **`2.06%`**, tầng `Sparse` **`3.79%`**. (Lưu ý: không diễn giải toàn bộ dịch chuyển theo USD 2020 CPI-U là climate drift.)

---

## 7. Hạn Chế & Giới Hạn Tuyên Bố (`SPEC.md` §12)

1. Nghiên cứu đánh giá **severity có điều kiện (`L_core > 0`)**; triển khai thực tế bắt buộc thêm mô hình tầng một **hurdle `P(L > 0)`**.
2. **Không** tuyên bố phương pháp mới đảm bảo độ phủ tuyệt đối dưới cú sốc cực đoan ngoài phân phối (như đã thấy ở `V4 ACI` trước Helene).
3. **Không** tuyên bố `SHAP` chứng minh quan hệ nhân quả, không thay thế thẩm định viên con người, và không suy diễn áp dụng trực tiếp sang thị trường Việt Nam khi chưa có dữ liệu bồi thường nội bộ.
4. Các bảng gốc và bằng chứng tái lập nằm tại `output/phase2_models/`, `output/phase3_conformal_shap/`, `output/phase4_selective/final_test/` (đã khóa SHA-256 trong `final_test_lock_record.json`) và `docs/sprint1–4/`.
