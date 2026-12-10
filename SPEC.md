# SPEC.md — Conditional Loss Severity Forecasting and Model Reliability Auditing for Flood Insurance

**Tên tiếng Việt:** Dự báo Mức độ Tổn thất Có điều kiện và Kiểm định Độ tin cậy Mô hình trong Thẩm định Bảo hiểm Lũ lụt

- Phiên bản: `v5.2 (Reconciled Scientific Revision)`
- Trạng thái: FROZEN v5.2
- Kế thừa: v4.2 -> v5.0 -> v5.1 -> v5.2
- Phạm vi: 5-6 tuần

## 1. Khái niệm và estimand

Đề tài mô phỏng **claims triage tại thời điểm nhận hồ sơ (FNOL)**, tức tại thời điểm hệ thống biết các biến trước sự cố nhưng chưa biết kết quả thanh toán cuối cùng. Đây là kịch bản bảo thủ: chỉ sử dụng thông tin có trước `dateOfLoss` và không dùng biến hậu sự cố, trạng thái thanh toán hoặc snapshot hiện tại.

`RQ3` được đánh giá trên hồ sơ đã biết chi dương vì severity được định nghĩa có điều kiện. Triển khai thật cần thêm một bước hurdle `P(L > 0)` trước severity/risk triage.

### Estimand

Core Net Paid Loss:

```text
L_core = netBuildingPaymentAmount + netContentsPaymentAmount
```

Đây là **Insured Net Paid Loss**, không phải thiệt hại vật chất ground-up và không phải target kiểm duyệt Tobit. Tại thời điểm đánh giá, quy đổi USD theo CPI-U năm xảy ra tổn thất về USD 2020, nhưng CPI-U không được đưa vào `X`.

Chỉ tính positive severity:

```text
L_core > 0
```

Ước lượng áp dụng cho hồ sơ positive. Hồ sơ zero/missing không được thay thế bằng 0 trong mô hình và phải được báo cáo riêng.

### Nhóm ngoại lệ

| Nhóm | Quy ước |
|---|---|
| `loss_nonpositive` | `L_core <= 0`, loại khỏi positive severity |
| `loss_missing` | cả hai `netBuildingPaymentAmount` và `netContentsPaymentAmount` đều NULL |
| `amt_paid_both_null` | chẩn đoán riêng: cả `amountPaidOnBuilding` và `amountPaidOnContents` đều NULL |
| `coverage_invalid` | building/contents coverage thiếu hoặc <= 0 |
| `positive_loss_missing_cov` | `L_core > 0` nhưng coverage thiếu hoặc <= 0 |

Không ghi `loss_missing = 22.88%`. Tỷ lệ này là nhóm dữ liệu lỗ hổng trong các phiên bản trước; trên snapshot OpenFEMA v2, net payment được mã hóa bằng 0.0 nên dùng `loss_missing = 0%` và báo `amt_paid_both_null=14.93%` là chẩn đoán độc lập.

Tỷ lệ thiếu `countyCode` dùng mẫu 2015-2024; không trộn với tỷ lệ thiếu trên toàn snapshot 2025. Báo rõ mẫu số trong mọi bảng.

## 2. Câu hỏi nghiên cứu và tiêu chí chính

### RQ1 - Độ phủ dưới drift

So sánh V0-V4 theo out-of-time split. Tiêu chí chính là:

- V4 vs. V0 tại tier Sparse làm phép so sánh chính;
- độ lệch coverage trung bình của ô `(year, tier)`, sau kiểm định cluster theo county;
- tỷ lệ fallback Mondrian.

Các so sánh V0-V4 × tier × năm/event là khám phá. Báo cáo đúng một kết quả chính đã đăng ký trước hoặc áp Holm cho họ so sánh phụ.

### RQ2 - Giá trị thông tin của bất ổn SHAP

Kiểm định âm tính có kiểm soát:

- `SHAP_model` là độ bất ổn do retraining/bootstrapping 20+ seed;
- phương sai ensemble cùng retraining là đối chứng bắt buộc;
- partial Spearman kiểm soát density tier và predicted loss;
- cải thiện normalized partial AURC hoặc rank-quality so với baseline chỉ dùng độ rộng CQR.

Giả thuyết chính được ghi trước là `SHAP_model` không mang thông tin vượt phương sai ensemble. Chỉ giữ SHAP trong selective routing nếu nó vượt đối chứng cả hai điều kiện.

### RQ3 - Selective claims triage

Xếp hạng Top 60/70/80/85% hồ sơ đáng tin để tự động duyệt; phần còn lại chuyển chuyên gia.

Thước đo chính:

```text
Serious Share Error =
sum(|L - Lhat| với i trong Serious A) / sum(|L - Lhat| với tất cả Serious)
```

Tỷ số này không điều kiện trên kích thước nhỏ của nhóm tự duyệt. Các thước đo phụ gồm WAPE, Serious MAE, Serious Error Rate, Serious Escalation Recall và AURC/pAURC.

## 3. Temporal split và rolling-origin backtest

### Lockbox final

| Split | Kỳ | Chỉ dùng để |
|---|---|---|
| Train | 2015-2019, 270,938 dòng | Fit mô hình, tier, Q90, imputer, OOF sigma |
| Validation | 2020, 24,406 dòng | Tune mô hình, early stopping, rolling-origin, RQ2, lambda/gamma/tau |
| Calibration | 2021-2022, 82,094 dòng | Fit phân vị conformal |
| Test | 2023-2024-12-05, 100,194 dòng | Lockbox; mở một lần ở Sprint 4 |

Không mở Test để tune, so kết quả hoặc thay đổi giả thuyết.

### Rolling-origin cho hyperparameters conformal

Mọi siêu tham số conformal, gamma, lambda và tau được chọn bằng:

| Fold | Train | Cal | Dev eval |
|---|---|---|---|
| 1 | 2015-2017 | 2018 | 2019 |
| 2 | 2015-2018 | 2019 | 2020 |
| 3 | 2015-2019 | 2020 | 2021-2022 |

Không dùng Validation để hiệu chỉnh conformal trong khi tham số được tune trên chính Validation. Kết quả cuối chọn trung bình ba fold; chỉ sau đó mới fit cấu hình cuối từ Train/Calibration theo luật đăng ký.

## 4. Model ladder

Hai cấu trúc độc lập phải không bị trộn tên:

### Model ladder

| Mã | Mô hình |
|---|---|
| M0 | Gamma GLM log-link |
| M1 | LightGBM chỉ OpenFEMA |
| M2 | LightGBM + NOAA + SVI |
| M3 | Hybrid hoặc GLM residual; chỉ kích hoạt nếu xử lý đúng thang Jensen |

M3 không được dùng GLM log mean làm init_score cho LightGBM học `log(1+L)` trừ khi một trong hai cách sau được thực hiện:

1. Fit Gaussian/OLS trên `log(1+L)`; hoặc
2. Fit LightGBM `objective='gamma'`/`'tweedie'` trên USD và dùng `log(mu_glm)` làm init_score.

M4 hoặc nhánh Two-Head bị cắt khỏi core nghiệm thu trừ khi Gate 1 xác nhận điểm khối chạm trần đủ lớn.

### Uncertainty ladder

| Mã | Conformal |
|---|---|
| V0 | Pooled Split |
| V1 | Mondrian Split |
| V2 | Mondrian CQR |
| V3 | Mondrian Time-Weighted |
| V4 | Mondrian Delayed-Feedback ACI |

## 5. Conformal

Coverage danh nghĩa là 90%.

- V0: pooled conformal residual.
- V1: quantile riêng theo 3 tier density.
- V2: quantile loss

```text
s_CQR = max(q_lo - y, y - q_hi)
```

- V3: weighted quantile theo λ trên dữ liệu Calibration; không tune trên Calibration/Test.
- V4: ACI cập nhật theo từng hồ sơ, không theo tháng trống. Mỗi hồ sơ chỉ tham gia feedback sau `dateOfLoss + 180 ngày`.

Tham số $\gamma$ được tune trên rolling-origin dev folds. Hàng đợi feedback duy trì thứ tự `dateOfLoss`.

### Hạn mức

Chỉ cắt upper bound nếu `total_limit_real_2020 > 0`. Không cắt dựa trên mẫu có limit zero.

Hai cách độ rộng phải tách bạch:

- Độ phủ và báo cáo: dùng cận sau khi cắt hạn mức.
- Xếp hạng reliability: dùng độ rộng tuyệt đối USD `Upper_uncapped - Lower_uncapped` hoặc độ rộng log chưa cắt. Không dùng Relative Width sau cắt để tránh cap-artifact.

Tính coverage trên một hồ sơ ngay cả khi limit hợp đồng nhỏ hơn loss đã quan sát: phần chạm trần tạo point mass và không làm sai về coverage.

## 6. RQ2 và đối chứng ensemble

SHAP được chia thành:

- `SHAP_bg`: thay tập nền giữ mô hình cố định.
- `SHAP_model`: retrain/bootstrap mô hình trên Train.
- `SHAP_alg`: loại khỏi kiểm định chính vì tree_path_dependent là deterministic cho một mô hình cố định.

Bagging/feature fraction không được đặt bằng 1 khi tạo các seed khác nhau; seed-only LightGBM với cấu hình hạt nhân không có randomness thì không tạo ensemble.

Chạy SHAP_model trên toàn bộ tập dev hoặc quota đầy đủ theo tier, không giới hạn 1,000 nếu tập lớn. Bộ 1,000 chỉ là cấu hình tối thiểu phụ trợ và không có đủ power khi cluster.

Tính:

- local cosine instability;
- partial Spearman với error;
- Spearman giữa SHAP instability và ensemble prediction variance;
- improvement over CQR-only ranking.

XAI trong sản phẩm có thể chuyển sang SHAP của độ rộng CQR để tạo reason code cho escalate, nhưng không coi đó là bằng chứng RQ2.

## 7. RQ3 và ranking

Sáu chiến lược:

1. Random
2. Predicted-Loss
3. CQR USD-width
4. Dual-confidence: CQR width + SHAP nếu RQ2 dương
5. Oracle-Error
6. Oracle-Serious

Oracle-Error và Oracle-Serious là cận lý thuyết riêng; không dùng sai số thực làm feature.

Fixed-tau và rank-top-k là hai chế đo. Fixed-tau được khóa trên rolling/Validation và tỷ lệ tự duyệt thực tế trên Test được báo riêng.

Normalized Partial AURC chỉ tính cho rank-top-k trên grid 60/65/70/75/80/85%:

```text
pAURC = (1/0.25) integral_0.60^0.85 Risk(c) dc
```

Tính pAURC-WAPE và pAURC-SER bằng trapezoid. Đường cong toàn dải đưa vào phụ lục.

Fixed-tau không tạo grid 60–85% ổn định trên Test; báo tỷ lệ tự duyệt thực tế và độ lệch so với mục tiêu thay cho pAURC fixed-tau.

Phép so sánh chính là CQR USD-width vs. Predicted-Loss tại 80% automation. Các chiến lược/mức còn lại được xem là exploratory hoặc hiệu chỉnh Holm.

## 8. Thống kê suy diễn

### Coverage và ranking

County-cluster bootstrap là mức chính vì G cỡ hàng trăm. Báo cáo G. Không tuyên bố CI cho Test event-year bằng 2 cụm năm.

Leave-one-event-out được dùng mô tả:

- bỏ Helene;
- bỏ Milton;
- có thể bỏ Ida/Ian.

Không gọi đây là 95% CI chính.

### Sự khác biệt hiệu ứng

Cliff's Delta được dùng thay p-value để báo magnitude. CI cluster bootstrap qua county hoặc repeated claim cluster để kiểm soát tự tương quan.

## 9. CPI và policy-limit sensitivity

Quy đổi CPI/U có thể tạo drift nhân tạo ở limit danh nghĩa:

- báo cáo tỷ lệ chạm trần theo năm;
- thêm `limit_ratio = L_cap / total_limit_real_2020`;
- phân tích Helene/Milton và các county có tier Sparse;
- không diễn giải mọi thay đổi theo giá trị CPI là climate drift.

## 10. Anti-leakage

Tuyệt đối loại khỏi `X`:

- `waterDepth`, `buildingDamageAmount`, `contentsDamageAmount`, `causeOfDamage`, `floodWaterDuration`;
- `netBuildingPaymentAmount`, `netContentsPaymentAmount`, `netIccPaymentAmount`, `amountPaidOn*`, `nonPaymentReason*`;
- `asOfDate`, `floodZoneCurrent`, `nfipCommunityNumberCurrent`;
- `floodEvent` trừ khi dùng sau dự báo làm evaluation metadata;
- mọi CPI-U.
- các điều chỉnh, khấu trừ hoặc ghi nhận mới phát sinh sau claim.

`buildingDeductibleCode` và `contentsDeductibleCode` là điều khoản hợp đồng biết trước dateOfLoss và có thể là feature; không gộp chúng với post-loss adjustments.

NOAA chỉ aggregate trong cửa sổ năm hoàn toàn trước `yearOfLoss`: `[yearOfLoss-5, yearOfLoss-1]`.

SVI dùng release date, không dùng bảng năm cố định. Ngày phát hành lưu trong `configs/svi_release.yaml`.

Với SVI 2022, Connecticut chuyển 8 county cũ sang 9 planning regions; NFIP `countyCode` cũ có thể không ghép thành công. Báo match rate theo năm x bản SVI, dùng crosswalk được xác thực hoặc giữ Connecticut ở SVI 2020 nếu chưa có mapping. Kiểm tra thay đổi FIPS nhỏ tương tự ở Alaska và Virginia.

NOAA `CZ_TYPE=Z` ghép theo bang có thể tạo fixed-effect bang x năm. Nếu zone-county correlation có sẵn, ưu tiên ghép về county; thay vào đó chuẩn hóa count theo benchmark toàn quốc hoặc dùng rank trong năm để giảm xu hướng quan sát giả.

## 11. Audit và tests

Bắt buộc tests:

- `test_no_leakage`
- `test_temporal`
- `test_split_integrity`
- `test_fit_scope`
- `test_coverage_sanity`
- `test_rank_no_cap_artifact`
- `test_svi_asof`
- `test_limit_touch_and_dr`
- `test_fair_routing_svi`

Coverage synthetic exchangeable phải khoảng `0.90 +/- 0.01`. ACI gamma=0 phải trùng V2 trong thiết lập có đủ mẫu.

Mọi LightGBM khóa `deterministic=True`, fixed `num_threads`, seed và train config. Fit separate sensitivity:

- bỏ Harvey khỏi Train;
- bỏ Ian khỏi Calibration;
- bỏ Helene/Milton khỏi Test chỉ để mô tả stress-test, không dùng để tune.

RCBAP hoặc hồ sơ có `policyCount > 1` được báo riêng; kiểm tra sensitivity loại hoặc tách theo `occupancyType` để tránh hợp đồng chung cư làm méo đuôi phân phối.

Báo coverage, automation rate và Serious Error Rate theo tứ phân vị SVI. Nếu chênh lệch SVI đáng kể, SVI chỉ được giữ cho audit và không đưa vào routing score.

Streamlit What-If chỉ là mô phỏng hành vi mô hình; không hiển thị như confidence-calibrated prediction cho đầu vào ngoài phân phối.

## 12. Scope và vai trò

Vai trò đề xuất:

- TV1: Data/ETL;
- TV2: Modeling/Reliability;
- TV3: EDA/Visualization/Demo;
- TV4: Auditor/QA, release gate, provenance check.

Không claim:

- phương pháp mới bảo đảm coverage;
- SHAP chứng minh nhân quả;
- tăng doanh thu hoặc thay thế thẩm định viên;
- khả năng áp dụng trực tiếp cho Việt Nam mà không có dữ liệu nội bộ.

Final Test chỉ được mở sau pre-registration, git tag và chạy một script duy nhất `run_final_test.py`.
