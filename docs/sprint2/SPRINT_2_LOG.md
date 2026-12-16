# Sprint 2 Log — Chạy 2 Mô hình (GLM vs. LightGBM), Chỉ số Tin cậy & Bóc tách Sai số

**Thời gian:** Tuần 2 | **Tham chiếu:** [`Kế hoạch đồng bộ v5.2`](../../document/Ke_hoach_Flood_Insurance_v4.2.docx) (Phần 11 — Sprint 2)  
**Status:** **S2.1–S2.5 implemented; Sprint 2 remains active pending team review**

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
| **S2.3** | Chạy LightGBM (`M1`, `M2`) & độ nhạy | TV2 (Model) | `[x]` M1/M2 và độ nhạy +ICC/DR hoàn thành | Huấn luyện `M1` (OpenFEMA only) & `M2` (+SVI +NOAA), tune & early stopping **chỉ trên Validation**, áp dụng Duan's smearing khi đảo log, chạy độ nhạy `+ICC` và `Building Damage Ratio` (tách riêng 1,946 ca $DR > 1$). |
| **S2.4** | Chấm điểm & bóc tách siêu bão | TV3 (Visual) | `[x]` Hoàn thành theo định nghĩa SER triển khai | Bảng so sánh `M0–M2` trên `Validation` theo `WAPE`, `Serious MAE (P90+)`, `Serious Error Rate` (tổng thể, 3 tầng, từng năm, từng `floodEvent` + Cliff's Delta). |
| **S2.5** | Thiết kế chỉ số tin cậy ($\hat{\sigma}(x)$ hoặc CQR) | TV2 (Model) | `[x]` OOF sigma log hoàn thành; conformal để Sprint 3 | Huấn luyện $\hat{\sigma}(x)$ out-of-fold theo khối năm trên `Train`, kiểm tra phân phối `Relative Width` theo tầng (không suy biến về hằng số) hoặc chuyển sang **CQR**. |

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

### S2.3 — M1/M2 chạy local (2026-12-16)

- Master SHA-256 `6F0D5B1929C08806AB0878BAEED9053534C4CD1B2E889C507C86E695376DE81F`, khớp file được tải trong Downloads. Chỉ đọc train, validation, calibration; Test vẫn khóa.
- LightGBM `objective=regression` trên `y_log_core_real`, seed 42, `deterministic=True`, một thread. M1 dùng 33 đặc trưng OpenFEMA; M2 dùng 50 đặc trưng từ `configs/config.yaml`. Tiền xử lý danh mục và Duan smearing fit từ train. Chỉ thử `num_leaves` 15 và 31, early stopping theo log-L2 validation. Chọn `num_leaves` và có/không smearing theo WAPE validation thấp nhất, với `WAPE = sum(abs(y_usd - pred_usd)) / sum(y_usd)`.
- M1 chọn `num_leaves=15`, `best_iteration=78`, không áp dụng smearing. Hệ số train tính được `1.723924918058343`, hệ số dùng `1.0`; WAPE validation `0.7880078012388702`.
- M2 chọn `num_leaves=15`, `best_iteration=111`, không áp dụng smearing. Hệ số train tính được `1.6856212254676521`, hệ số dùng `1.0`; WAPE validation `0.7872921388324378`.
- Mỗi mô hình lưu `24,406` dòng validation và `82,094` dòng calibration trong `output/phase2_models/predictions/{m1,m2}_{validation,calibration}.parquet`. Bundle gồm model và preprocessing ở `output/phase2_models/models/{m1,m2}_bundle.joblib`; cấu hình và kết quả lựa chọn ở `output/phase2_models/models/s2_3_run_config.json`.
- Đã kiểm tra ID duy nhất và khớp chính xác split tương ứng, không có Test, dự báo USD hữu hạn và không âm, bundle nạp lại cho dự báo nhất quán. Thời gian chạy `68.7861765` giây. Có cảnh báo LightGBM về `eval_set` đã deprecated; không có lỗi huấn luyện.
- Nhánh độ nhạy `+ICC` và Building Damage Ratio được thực hiện sau lần chạy M1/M2 chính, như ghi dưới đây.

### S2.3 bổ sung độ nhạy +ICC và Building Damage Ratio

- Đây là kết quả chạy sau M1/M2 chính; các model, predictions và metric lõi giữ nguyên. ETL định nghĩa `total_net_loss_real_2020 = (netBuildingPaymentAmount + netContentsPaymentAmount + netIccPaymentAmount) × cpi_factor_2020`; mô hình +ICC học `log1p(total_net_loss_real_2020)` và đảo về USD 2020 bằng `max(exp(pred_log) × smearing − 1, 0)`. DR là `netBuildingPaymentAmount / totalBuildingInsuranceCoverage` khi coverage building > 0, không đơn vị; học trực tiếp tỷ lệ, dự báo chặn dưới ở 0. Target và biến hậu sự cố không đi vào X.
- Chạy cả M1 (33 X OpenFEMA) và M2 (50 X OpenFEMA+SVI+NOAA) cho mỗi target, seed 42, LightGBM regression, `deterministic=True`, một thread. Chỉ thử `num_leaves` 15/31, early stopping log-L2 cho +ICC hoặc L2 cho DR trên validation. Chọn +ICC theo WAPE USD validation và lựa chọn smearing tính từ train; chọn DR theo MAE tỷ lệ validation. Preprocessing chỉ fit trên train. Calibration và Test không được đọc cho hai nhánh này.
- DR chỉ dùng target hữu hạn, không âm. Loại 3,144 hồ sơ train và 313 hồ sơ validation không có DR hợp lệ, không điền 0 thay target thiếu. Nhóm DR > 1 được báo riêng trên validation; có 58 hồ sơ thuộc nhóm này. Con số 1,946 trong kế hoạch là tổng phạm vi dữ liệu, không dùng để suy luận về Test.

| Nhánh | Model | N validation | Cấu hình chọn | Best iteration | Smearing dùng | MAE | WAPE ratio |
|---|---|---:|---:|---:|---|---:|---:|
| +ICC, USD 2020 | M1 | 24,406 | `num_leaves=15` | 97 | Không, hệ số train `1.7124125016521758` | 30,023.549181 USD | 0.789354718453111 |
| +ICC, USD 2020 | M2 | 24,406 | `num_leaves=15` | 130 | Không, hệ số train `1.6814612251535581` | 29,939.635961 USD | 0.7871485403910271 |
| DR, tỷ lệ | M1 | 24,093 | `num_leaves=31` | 4 | Không áp dụng | 0.23287193471434386 | NA |
| DR, tỷ lệ | M2 | 24,093 | `num_leaves=31` | 2 | Không áp dụng | 0.24165545914560685 | NA |

- Nhóm DR ≤ 1 có 24,035 hồ sơ, MAE tỷ lệ M1 `0.228781`, M2 `0.237486`. Nhóm DR > 1 có 58 hồ sơ, MAE tỷ lệ M1 `1.927971`, M2 `1.969400`. Không so MAE USD với MAE tỷ lệ. M2 có WAPE +ICC thấp hơn M1 một lượng nhỏ; với DR thì M1 có MAE thấp hơn M2. Không đổi cấu hình dựa trên phân nhóm.
- Artifacts riêng ở `output/phase2_models/sensitivity/` gồm bốn bundle, bốn file dự báo validation, `models/sensitivity_config.json` và `tables/sensitivity_validation.csv`. Đã kiểm tra ID duy nhất, tập ID đúng target đủ điều kiện trên validation, target khớp master theo ID, dự báo hữu hạn/không âm và bundle nạp lại cho dự báo nhất quán. Thời gian chạy `135.8568354` giây. Có cảnh báo LightGBM về `eval_set` deprecated, không có lỗi fit.

### S2.4 — So sánh validation (2026-12-16)

- Chỉ dùng validation 2020; join ba file dự báo M0/M1/M2 theo ID. Mỗi file có 24,406 ID duy nhất, cùng tập ID và cùng target USD theo ID; dự báo hữu hạn, không âm. Metadata `yearOfLoss`, `eval_flood_event` chỉ dùng đánh giá; tier lấy từ artifact S2.1, county chưa thấy trong train nhận `Sparse`. Q90 train khóa tại `189,467.39978383319` USD 2020.
- WAPE là `sum(abs(y-pred))/sum(y)` dạng tỷ lệ. MAE và Serious MAE có đơn vị USD 2020; Serious là `y >= Q90_train`. Có 666 ca Serious trên validation.

| Model | WAPE ratio | MAE (USD 2020) | Serious MAE (USD 2020) |
|---|---:|---:|---:|
| M0 | 1.362101 | 51,697.978330 | 205,417.669690 |
| M1 | 0.788008 | 29,908.518806 | 274,743.995148 |
| M2 | 0.787292 | 29,881.356127 | 273,721.462929 |

- Bảng theo tổng thể, 3 tier, năm và 9 nhóm sự kiện (gồm `Missing`) ở `output/phase2_models/tables/s2_4_validation_metrics.csv`; biểu đồ tổng thể ở `output/phase2_models/figures/s2_4_validation_overall.png`. Mỗi hàng có `n`, `n_serious`, cờ `below_n_min` (`N_min=200`); Serious MAE để NA nếu nhóm không có ca Serious. Validation chỉ có một năm 2020. Chênh lệch WAPE M1–M2 nhỏ, chưa đủ căn cứ kết luận M2 cải thiện rõ rệt.
- Ở lần đánh giá ban đầu, `Serious Error Rate` chưa có công thức trong SPEC/HANDOFF/log nên chưa tính; không dùng Serious Share Error thay thế. Định nghĩa triển khai và kết quả bổ sung nằm dưới đây. Test và calibration không được đọc để đánh giá.
- Bổ sung Cliff's Delta mô tả trong `output/phase2_models/tables/s2_4_cliffs_delta.csv` (42 hàng cho tổng thể, tier, năm, sự kiện). Đại lượng so sánh là sai số tuyệt đối USD 2020 của model A và B; `delta = P(error_A > error_B) - P(error_A < error_B)` trên mọi cặp giá trị giữa hai phân phối. Delta âm nghĩa là A thường có sai số thấp hơn. Vì hai mô hình dự báo cùng ID, đây chỉ là mô tả phân phối, không dùng giả định hai mẫu độc lập hay p-value để suy diễn. File còn có tỷ lệ hồ sơ cùng ID mà A có sai số thấp hơn B và tỷ lệ hòa.
- Tổng thể: M1 so M0 delta `-0.479869`, tỷ lệ thắng theo ID `0.713103`; M2 so M0 `-0.480994`, `0.709948`; M2 so M1 `-0.014542`, `0.513685`. M1/M2 có WAPE và MAE tổng thể thấp hơn M0; M0 có Serious MAE thấp hơn. Chênh lệch M1–M2 nhỏ, chưa khẳng định cải thiện rõ rệt. Không tune lại mô hình theo phân nhóm.
- Tại thời điểm phân tích Cliff's Delta, Serious Error Rate chưa được định nghĩa trong tài liệu và chưa tính. Định nghĩa triển khai sau đó được ghi dưới đây, không thay bằng Serious Share Error.

### S2.4 bổ sung SER theo định nghĩa triển khai

- Nhóm đã chốt SER cho triển khai sau kết quả trên. Đây **không phải công thức có sẵn trong SPEC FROZEN**. Serious là `y >= Q90_train` từ S2.1. Một ca Serious sai nghiêm trọng khi `abs(pred_usd - y_usd) / y_usd > 0.50`, xét cả dự báo thấp và cao; đúng 50% không tính. SER bằng số ca sai nghiêm trọng chia số ca Serious. Nhóm không có ca Serious nhận SER `NA`.
- Ngưỡng 50% được giữ cố định, không thử nhiều ngưỡng. CSV ghi `n_serious`, `n_serious_errors` và `ser_ratio` dạng tỷ lệ 0–1 ở tổng thể, tier, năm và sự kiện. Metadata định nghĩa nằm ở `output/phase2_models/tables/s2_4_ser_definition.json`.

| Model | Ca Serious sai nghiêm trọng | Ca Serious | SER ratio | SER percent |
|---|---:|---:|---:|---:|
| M0 | 504 | 666 | 0.756757 | 75.68% |
| M1 | 665 | 666 | 0.998498 | 99.85% |
| M2 | 665 | 666 | 0.998498 | 99.85% |

- Hai artifact cũ đã sao lưu và xác minh hash ở `output/phase2_models/backup/s2_4_before_ser_20261216/` trước khi thay `s2_4_validation_metrics.csv` và `s2_4_validation_overall.png`. Đối chiếu 42 hàng xác nhận tất cả metric cũ giữ nguyên chính xác. Biểu đồ mới thêm SER. Chỉ đọc validation và dùng dự báo đã lưu; không huấn luyện hoặc tune lại.

### Kế hoạch ban đầu S2.5 (ghi lại để đối chiếu triển khai)

- Theo SPEC/AGENTS/HANDOFF: fit độ bất định trên Train, dùng OOF sigma theo khối năm hoặc nhánh CQR; kiểm tra Relative Width theo tier. Calibration chỉ dành cho conformal ở Sprint 3, không dùng để chọn phương án. Ranking reliability sau này phải dùng độ rộng USD/log chưa cắt hạn mức; Relative Width sau cắt không dùng làm ranking.
- Đề xuất OOF sigma cho M2 với các fold mở rộng: train 2015 → dự báo 2016; train 2015–2016 → 2017; train 2015–2017 → 2018; train 2015–2018 → 2019. Mỗi fold tạo model điểm riêng theo cấu hình M2 đã chốt, fit lại preprocessing chỉ trên các năm trước fold, rồi dự báo năm holdout. Không có OOF cho 2015 vì không có năm train trước đó. Mỗi residual OOF đều đến từ model chưa học ID đó.
- Kế hoạch ban đầu định dùng sai số USD. Khi triển khai, SPEC không khóa thang sigma, nên đã chọn residual log theo target M2 như ghi ở kết quả bên dưới. Relative Width ở đây là chẩn đoán proxy, chưa phải khoảng conformal hay coverage.
- CQR là lựa chọn thay thế đã được SPEC nêu ở V2. Nếu chuyển sang CQR, fit hai quantile model trên Train, kiểm tra độ rộng chưa cắt theo tier trên validation; chưa tính phân vị conformal, chưa tạo khoảng cuối hoặc đọc calibration trong S2.5. Ngưỡng cụ thể để gọi một phân phối là suy biến và mẫu số Relative Width chưa được tài liệu khóa, cần ghi rõ lựa chọn trước khi chạy.

### S2.5 — OOF sigma log chạy local (2026-12-16)

- Master SHA-256 `6F0D5B1929C08806AB0878BAEED9053534C4CD1B2E889C507C86E695376DE81F`. Chỉ đọc train và validation. Bốn fold là 2015→2016, 2015–2016→2017, 2015–2017→2018 và 2015–2018→2019. Tiền xử lý fit riêng trên lịch sử từng fold. Không dùng holdout để early stopping hoặc tune. Năm 2015 không có residual OOF.
- Dùng cấu hình M2 đã chốt `objective=regression`, `num_leaves=15`, `learning_rate=0.05`, `best_iteration=111` làm số vòng cố định, seed 42, deterministic, một thread. Residual OOF là `abs(y_log_core_real - pred_log_oof)`, thu được 244,984 hàng 2016–2019. Mô hình sigma dùng đúng 50 đặc trưng và học `log1p(abs_log_residual_oof)` từ các hàng OOF này; đầu ra đảo bằng `expm1` và sàn ở `1e-4` đơn vị log để bảo đảm dương. Không dùng ID/năm/tier làm X.
- Cấu hình fold dùng lại cấu hình M2 đã được chọn trên validation 2020. OOF bảo đảm mỗi dòng train được dự báo bởi model chưa học chính dòng đó; nó không độc lập hoàn toàn với mọi quyết định chọn cấu hình. `sigma_log` là mô hình học quy mô sai số tuyệt đối trên thang log, không phải độ lệch chuẩn đã hiệu chỉnh.
- Đã lưu `output/phase2_models/predictions/s2_5_m2_oof_train.parquet`, `output/phase2_models/predictions/s2_5_sigma_validation.parquet`, `output/phase2_models/models/s2_5_sigma_bundle.joblib`, `output/phase2_models/models/s2_5_run_config.json` và `output/phase2_models/tables/s2_5_sigma_by_tier.csv`. JSON ghi seed, fold, cấu hình, hash và công thức. Validation có 24,406 ID duy nhất khớp master, sigma hữu hạn/dương và bundle nạp lại cho cùng dự báo.
- Relative Width proxy chưa hiệu chỉnh được định nghĩa `2*sigma_log/max(abs(pred_m2_log1p),1.0)`, không đơn vị. Đây chỉ là chẩn đoán, không phải khoảng có bảo đảm coverage. Không dùng proxy này thay độ rộng USD/log chưa cắt cho ranking reliability. Tiêu chí gần hằng số được chọn trước khi xem kết quả là `IQR(sigma) <= 0.01*max(median(sigma),1e-4)` trong từng tier.

| Tier | n | Min | P05 | Median | P95 | Max | IQR | Tỷ lệ chạm sàn | Gần hằng số |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Dense | 4,396 | 0.577992 | 0.794762 | 0.990964 | 1.315098 | 1.966316 | 0.178035 | 0 | Không |
| Moderate | 13,638 | 0.440618 | 0.771499 | 0.987578 | 1.161611 | 2.045109 | 0.129885 | 0 | Không |
| Sparse | 6,372 | 0.590332 | 0.770430 | 0.935716 | 1.046286 | 1.593163 | 0.092784 | 0 | Không |

- Cả ba tier có tỷ lệ sigma không hữu hạn hoặc không dương bằng 0. Chưa thấy dấu hiệu gần hằng số theo tiêu chí đã chốt; không chuyển CQR. Test giả S2.5 đạt 2/2, với cảnh báo pandas về categorical chưa thấy trong train; run thật hoàn tất trong `64.3259185` giây. Chưa fit conformal, tạo khoảng cuối hoặc dùng calibration; các bước đó thuộc Sprint 3.

### Kiểm tra nhất quán code và artifact

- Sau khi cập nhật preprocessing để ánh xạ mức categorical chưa thấy trong train thành missing, đã so sánh mã categorical của cách cũ và mới trên train/validation/calibration được phép. M1/M2 có 5,877 giá trị danh mục chưa thấy trong vocabulary train; mã categorical cũ và mới giống nhau cho mọi hàng trong môi trường pandas 3.1.2. Bundle M1/M2 đã lưu tái tạo đúng dự báo log và USD ở validation (24,406 dòng) và calibration (82,094 dòng), chỉ đối chiếu dự báo calibration, không đánh giá hoặc chọn mô hình trên đó.
- Sigma bundle có 1,450 giá trị danh mục validation chưa thấy khi fit; mã categorical cũ/mới vẫn giống nhau và bundle tái tạo đúng 24,406 sigma validation. Với từng fold OOF 2016/2017/2018/2019, số giá trị danh mục holdout chưa thấy lần lượt là 14,160/6,465/4,771/3,358; mã categorical cũ/mới giống nhau trên mọi holdout. Vì vậy không cần huấn luyện lại hoặc thay artifact đã chốt. Cảnh báo pandas từ cách cũ chỉ xuất hiện trong phép đối chiếu này; code hiện tại không còn cảnh báo đó.
- Manifest kích thước/SHA-256 ở [`ARTIFACT_MANIFEST.md`](./ARTIFACT_MANIFEST.md) và hướng dẫn tái lập ở [`RUNBOOK_S2_3_S2_5.md`](./RUNBOOK_S2_3_S2_5.md).

---

## 3. Definition of Done — Gate 2 (Cuối Tuần 2)
- `[ ]` Có bảng so sánh `M0 (GLM)` vs. `M1/M2 (LightGBM)` trên 3 thước đo khóa cứng tại `Validation` (theo 3 tầng & từng siêu bão).
- `[ ]` Predictions saved for Validation and Calibration only; Test remains locked until Sprint 4.
- `[ ]` Đã chốt cơ chế chỉ số tin cậy ($\hat{\sigma}(x)$ chuẩn hóa hoặc CQR) và kiểm tra độ rộng khung không suy biến.
- `[ ]` Khóa cứng ngưỡng tiêu chí thành công `RQ1–RQ3` trước khi sang Sprint 3.
- `[ ]` Hoàn thành bản nháp báo cáo Sprint 2 trong `docs/sprint2/`.
