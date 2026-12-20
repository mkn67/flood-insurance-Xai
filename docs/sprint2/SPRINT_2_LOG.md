# Sprint 2 Log — GLM, LightGBM, Reliability & Validation Audit

**Thời gian:** Tuần 2
**Tham chiếu:** [`SPEC.md`](../../SPEC.md) v5.2 FROZEN và [`Kế hoạch đồng bộ v5.2`](../../document/Ke_hoach_Flood_Insurance_v4.2.docx), Phần 11
**Trạng thái:** **Hoàn tất triển khai và kiểm tra lại local ngày 2026-12-17; Gate 2 sẵn sàng review.**

## 1. Phạm vi và bảo vệ dữ liệu

- Nguồn dữ liệu là `output/data/flood_master_clean.parquet`, 477.632 dòng × 72 cột. SHA-256 trong lần chạy này: `7091513869F29318C3E995A72D725911286C757EF6E708FF9C1186B27B9DD282`.
- Mọi lần chạy Sprint 2 chỉ truy vấn `train` (270.938), `validation` (24.406) và `calibration` (82.094). Test lockbox không được truy vấn, fit, tune hay đánh giá.
- Feature allowlist khóa ở 33 cột cho M1 và 50 cột cho M2; preprocessing, tier và Q90 chỉ fit trên Train. Seed `42`, LightGBM deterministic, một thread.
- Calibration chỉ nhận dự báo từ M0/M1/M2; không dùng để tune. Các nhánh độ nhạy +ICC/DR chỉ dùng Train/Validation.

## 2. Theo dõi công việc

| Mã | Công việc | Trạng thái | Bằng chứng/đầu ra |
|---|---|---|---|
| S2.1 | Spatial tiers và split index | `[x]` Hoàn tất | `county_tier_train.parquet`, `split_index.parquet`, `s2_1_fit_constants.json` |
| S2.2 | Gamma GLM M0 và OLS phụ | `[x]` Hoàn tất | Dự báo Validation/Calibration, hệ số và metadata fit trong `output/phase2_models/` |
| S2.3 | LightGBM M1/M2 và độ nhạy +ICC/DR | `[x]` Hoàn tất | Model bundles, config/seed, dự báo; sensitivity bundles và bảng Validation |
| S2.4 | So sánh M0–M2 trên Validation | `[x]` Hoàn tất | WAPE, MAE, Serious MAE, SER theo tổng thể/tier/năm/event; Cliff's Delta và hình |
| S2.5 | OOF sigma và kiểm tra theo tier | `[x]` Hoàn tất | OOF residual, sigma Validation, bundle, config và chẩn đoán Relative Width |

## 3. Kết quả chạy lại ngày 2026-12-17

### S2.1 — Tiers và split index

- Chạy `run_s2_1()` thành công trên master hiện tại. `Q90_train = 189.467,39978383316` USD 2020.
- Ngưỡng density fit trên Train: P50 `0.00041182627794841874`, P95 `0.008267698118714275`. Tier map có Dense 113 county, Moderate 1.016, Sparse 1.150; county mới/thiếu proxy fallback về Sparse.
- Split index có 377.438 ID thuộc train/validation/calibration; không chứa Test.

### S2.2 — M0

- Gamma GLM log-link was fit with L-BFGS on real loss; auxiliary OLS was fit on `log(1+L)`. Model and preprocessing fit only on 270.938 Train claims. Each model has 61 coefficient terms including 9 missingness indicators.
- Train-only Duan smearing factor for the OLS branch is `2.13654151`. Earlier Validation diagnostics (not model-selection criteria) were Gamma WAPE `136.17%`, OLS direct inverse `85.12%`, and OLS smearing `131.21%`; both OLS transforms remain available.
- M0 dự báo và hệ số đã lưu trong workspace từ lần chạy trước: `m0_validation.parquet` (24.406 dòng), `m0_calibration.parquet` (82.094 dòng), `m0_coefficients.csv`, `m0_fit_metadata.json`.
- Trong lần chạy S2.4 hiện tại, M0 prediction IDs và targets đã khớp với master; dự báo hữu hạn và không âm. M0 không được fit lại trong lần chạy ngày 17/12.

### S2.3 — M1/M2 và độ nhạy

- Chạy `run_s2_3()` thành công trên master SHA-256 nêu trên. Grid `num_leaves={15,31}`, early stopping và lựa chọn inverse/smearing chỉ dựa trên Validation WAPE; preprocessing/model fit trên Train. M1 dùng 33 feature, M2 dùng 50.

| Model | Seed | num_leaves | Best iteration | Smearing dùng | WAPE Validation |
|---|---:|---:|---:|---:|---:|
| M1 | 42 | 15 | 78 | Không (`1.0`; train raw factor `1.7239249181`) | 0.7880078012 |
| M2 | 42 | 15 | 111 | Không (`1.0`; train raw factor `1.6856212255`) | 0.7872921388 |

- Mỗi bundle tái tạo dự báo Validation (24.406) và Calibration (82.094). Calibration chỉ được dự báo, không tham gia lựa chọn. Có cảnh báo LightGBM API `eval_set` deprecated; run hoàn tất không lỗi.
- Nhánh +ICC: M1 WAPE `0.7893547185`, MAE `$30,023.55`; M2 WAPE `0.7871485404`, MAE `$29,939.64` trên USD 2020.
- Nhánh Building Damage Ratio: 24.093 Validation đủ điều kiện; M1 MAE tỷ lệ `0.2328719347`, M2 `0.2416554591`. Trong đó 58 ca DR > 1 được báo riêng; MAE lần lượt `1.927971` và `1.969400`. Nhánh này là sensitivity, không thay model core.
- Artifact sensitivity ở `output/phase2_models/sensitivity/`; calibration và Test không được đọc cho các nhánh này.

### S2.4 — So sánh Validation 2020

- `run_s2_4()` xác nhận ba model có cùng 24.406 ID và cùng target; dùng `Q90_train = 189.467,39978383316` USD. Có 666 hồ sơ Serious. Bảng metrics bao gồm tổng thể, 3 tier, năm, và từng `eval_flood_event`; Serious MAE/SER là NA khi nhóm không có ca Serious.
- M0 dùng prediction đã lưu; M1/M2 dùng prediction sinh lại trên master hiện tại. M0 values dưới đây là kết quả chấm lại, không phải lần fit M0 mới.

| Model | WAPE | MAE (USD 2020) | Serious MAE (USD 2020) | Serious Error Rate |
|---|---:|---:|---:|---:|
| M0 | 1.361735 | 51,684.10 | 205,340.78 | 0.756757 (504/666) |
| M1 | 0.788008 | 29,908.52 | 274,743.99 | 0.998498 (665/666) |
| M2 | 0.787292 | 29,881.36 | 273,721.46 | 0.998498 (665/666) |

- SER là lựa chọn triển khai của dự án, không phải công thức trong SPEC frozen: Serious nếu `y >= Q90_train`; lỗi nghiêm trọng nếu `abs(pred-y)/y > 0.50` (strict, hai hướng). Không thay SER bằng Serious Share Error. Định nghĩa nằm trong `s2_4_ser_definition.json`.
- Cliff's Delta mô tả sai số tuyệt đối giữa các model trên cùng các nhóm; không diễn giải như p-value/kiểm định hai mẫu độc lập. M1/M2 giảm WAPE và MAE so với M0, nhưng Serious MAE/SER vẫn rất cao; khác biệt M1–M2 nhỏ. Đây là kết quả Validation, không được dùng để tune lại model.

### S2.5 — OOF sigma

- `run_s2_5()` hoàn tất: 244.984 residual OOF cho 2016–2019, 24.406 sigma Validation; cấu hình M2 khóa `num_leaves=15`, 111 vòng, seed 42. Preprocessing từng fold chỉ fit trên các năm trước holdout; năm 2015 không có OOF.
- Sigma hữu hạn/dương ở cả ba tier; không tier nào gần hằng số theo tiêu chí `IQR <= 0.01 × max(median, 1e-4)`.

| Tier | n | Sigma median | Sigma IQR | Near-constant |
|---|---:|---:|---:|---|
| Dense | 4.396 | 0.990964 | 0.178035 | Không |
| Moderate | 13.638 | 0.987578 | 0.129885 | Không |
| Sparse | 6.372 | 0.935716 | 0.092784 | Không |

- `sigma_log` ước lượng quy mô sai số tuyệt đối trên thang log, không phải độ lệch chuẩn đã hiệu chỉnh. `Relative Width` là proxy chẩn đoán chưa hiệu chỉnh, không bảo đảm coverage và không dùng làm ranking reliability. Cấu hình OOF tái sử dụng số vòng M2 được chọn trên Validation, nên lựa chọn cấu hình không hoàn toàn độc lập khỏi Validation.
- Không fit conformal hoặc tạo khoảng cuối; calibration/conformal thuộc Sprint 3.

## 4. Tiêu chí Gate 2 được khóa cho các sprint sau

Không thêm ngưỡng thành công định lượng mới ngoài SPEC v5.2. Các endpoint và quy tắc quyết định được khóa như sau:

- **RQ1:** Coverage danh nghĩa 90%; phép so sánh chính V4 vs V0 tại Sparse; báo độ lệch coverage trung bình theo ô `(year,tier)`, county-cluster bootstrap và fallback Mondrian. Nhánh khác là exploratory hoặc hiệu chỉnh Holm.
- **RQ2:** Giả thuyết âm tính đã đăng ký: bất ổn `SHAP_model` không thêm thông tin ngoài ensemble variance. SHAP chỉ được giữ trong routing nếu vượt ensemble control và cải thiện CQR-only ranking theo điều kiện SPEC; nếu không, loại khỏi score.
- **RQ3:** So sánh chính CQR USD-width với Predicted-Loss ở 80% automation bằng Serious Share Error; báo WAPE, SER, Serious Escalation Recall và AURC/pAURC theo SPEC. Oracle là cận lý thuyết, không phải feature.
- SPEC không nêu biên superiority/tolerance thực nghiệm riêng cho các RQ; không tự chọn biên sau khi xem kết quả. Mọi kiểm định chính và điều chỉnh so sánh phụ tuân thủ SPEC.

## 5. Definition of Done — Gate 2

- `[x]` Bảng M0–M2 có WAPE, Serious MAE và SER trên Validation, bao gồm tổng thể, tier và event; kết quả theo năm cũng được lưu.
- `[x]` Dự báo M0–M2 chỉ lưu cho Validation/Calibration; Test lockbox chưa mở. Sensitivity chỉ có train-fit/validation outputs.
- `[x]` Chọn OOF sigma log cho S2.5; phân phối theo tier không suy biến theo tiêu chí đã ghi. CQR/conformal được để Sprint 3.
- `[x]` Khóa endpoint, phép so sánh và quy tắc quyết định RQ1–RQ3 theo SPEC v5.2 trước khi bắt đầu Sprint 3; không tạo ngưỡng số ngoài SPEC.
- `[x]` Bản nháp báo cáo Sprint 2 nằm trong file log này; runbook và artifact manifest hỗ trợ tái lập.

## 6. Artifact và tái lập

- Danh sách path/kích thước/SHA-256 của artifact được sinh lại trong [`ARTIFACT_MANIFEST.md`](./ARTIFACT_MANIFEST.md).
- Lệnh tái lập Local/Colab và giới hạn split nằm trong [`RUNBOOK_S2_3_S2_5.md`](./RUNBOOK_S2_3_S2_5.md).
- Dữ liệu và model artifacts nằm trong `output/phase2_models/` (gitignored); không commit chúng. Master SHA-256 thực tế của lần chạy này thay hash ghi ở manifest cũ.
- Toàn bộ pipeline chạy trên Python 3.12.16, LightGBM 4.7.0, DuckDB 2.0.1, pandas 3.1.2, NumPy 2.1.3. LightGBM phát cảnh báo deprecation về `eval_set`; không có lỗi chạy.

**Gate 2: sẵn sàng chuyển Sprint 3 sau review của nhóm.** Test vẫn khóa đến Sprint 4.

## 7. Kiểm tra provenance sau ETL rerun (2026-12-20)

- Master được ETL tạo lại hai lần với cùng SHA-256 `329C3F15A2FAE149DD95823CD769C976089DAE3802A51FF433853AE7251A4D2D`, khác SHA `709151...` ghi ở phần 1. Do đó các khẳng định chạy Sprint 2 trên master `709151...` ở trên là historical run evidence, không phải bằng chứng S2.3–S2.5 đã được chạy lại trên master hiện tại.
- S2.1/S2.2 được gọi lại thành công. `run_s2_3()` không ghi đè artifacts và dừng với `FileExistsError: S2.3 outputs already exist`; S2.4/S2.5 không được tái sinh trong chuỗi rerun này.
- Kiểm tra bằng pandas trên artifacts cached: cả sáu prediction M0/M1/M2 × Validation/Calibration có đúng ID set và target bằng master mới; S2.5 OOF có 244.984 ID thuộc Train, target `y_log_core_real` khớp chính xác. Đây chỉ xác nhận ID/target alignment, không chứng minh prediction values, model bundle, metadata hay tất cả hashes bắt nguồn từ master mới.
- Trước khi gọi S2.3, phải so sánh manifest/hash/config, kiểm tra runbook và backup có kiểm soát nếu được phê duyệt. Không xóa artifact, không bỏ guard và không sửa manifest để hợp thức hóa provenance. Chỉ sau đó mới lập một rerun S2.3–S2.5 đầy đủ, ghi hash/master provenance mới, rồi tái kiểm tra S2.4/S2.5. Test vẫn không được dùng cho fit, tune hoặc evaluation.
- **Đối chiếu tiếp (2026-12-20, chỉ dùng row groups an toàn):** manifest cũ có 33 entries: 11 khớp hash/kích thước hiện tại, 22 khác, 0 thiếu. M1/M2 bundle hash vẫn khớp manifest; dự báo Validation tái tạo trực tiếp từ hai bundle trên 24.406 Validation rows hiện tại khớp cached predictions chính xác (max absolute difference 0). S2.4 metrics và paired Cliff's Delta tái tính trong bộ nhớ từ Validation-only rows khớp hoàn toàn với hai CSV hiện tại. Q90 tính lại từ 270.938 Train rows bằng `189467.39978383316`, khớp fit constant.
- S2.5 run config ghi master SHA hiện tại `329C3F...1A4D2D`; 244.984 OOF IDs thuộc Train và target log khớp chính xác khi xác minh bằng pre-Test reader. Sensitivity config cũng ghi SHA master hiện tại. Tuy nhiên, `s2_3_run_config.json` không chứa master SHA; 22 hash khác biệt bao gồm các file Calibration mà không thể xác minh lại an toàn vì row group Calibration/Test hỗn hợp. Không cập nhật manifest cũ để thay hash hoặc tuyên bố provenance Calibration đã được xác nhận.
- **Caveat truy cập lịch sử:** Một lần audit trước khi triển khai pre-Test reader dùng pandas `read_parquet(filters=split in non-Test)` để so sánh Calibration IDs/targets. Footer cho thấy row group chứa Calibration và Test hỗn hợp, nên filter có thể đã đọc vật lý row group đó trước khi lọc kết quả. Đây là truy cập ngoài ý muốn, được ghi nhận; từ sau khi phát hiện, mọi đọc master dùng reader bỏ row group hỗn hợp. Không chạy lại đối chiếu Calibration trên master và không chạy S2.3/S2.4/S2.5 qua code path có thể quét row group ấy.
- **Sprint 2 chưa đóng hoàn toàn:** S2.3 không thể tái tạo Calibration predictions một cách chứng minh được mà không đọc row group hỗn hợp. Giữ các artifacts cũ, không ghi đè. Cần handoff đã được review hoặc một bản dữ liệu pre-Test được tạo/duyệt độc lập không chứa Test rows để hoàn thiện provenance; không tự tạo bản đó bằng cách quét row group hỗn hợp.
- Repository search found no separate approved Calibration/pre-Test dataset. `output/data/` contains only the mixed master; current Calibration prediction files omit required M2 feature inputs and policy limits. No raw source files were opened.

## 8. Tách vật lý Pre-Test, tái lập sạch, M3 & Sensitivities (2026-12-20)

- Đã tách vật lý trực tiếp từ `dataset/`: `output/data/flood_master_pretest.parquet` (`377,438` dòng, SHA-256 `A857A5B47BC21BEF70E09E849CEB0239AA2545386C3A4E80358C6B60BF2E43C5`, 0 dòng Test) và `output/data/flood_test_lockbox.parquet` (`100,194` dòng Test, SHA-256 `1C3FA104D76065BD149BF2E534B83E1CFCC622D76980A694AD5EDF352AC4142F`, chưa mở).
- Đã backup bản cũ sang `output/phase2_models.archive_20261217/` và chạy lại trọn bộ `S2.1 → S2.5` trên Pre-Test sạch; cập nhật [`ARTIFACT_MANIFEST.md`](./ARTIFACT_MANIFEST.md) khớp **38/38** file.
- **M3 (Hybrid OLS `log1p` + LightGBM residual đúng thang Jensen, `SPEC.md` §4 Option 1):** Validation 2020 WAPE **`0.786548`**, MAE **`$29,853.10`**, Serious MAE **`$267,012.63`**, SER **`0.986486`** (`657/666`) — vượt M0 (`1.362386`), M1 (`0.788008`), M2 (`0.787292`).
- **SPEC §11 Sensitivities (`s2_m3_and_spec_sensitivities.csv`):**
  - Bỏ Hurricane Harvey khỏi Train → Validation WAPE `0.788502` (MAE `$29,927.26`).
  - RCBAP (`policyCount > 1`, `n=565`) WAPE `0.874426`, MAE `$68,500.92`, Serious MAE `$409,449.30`, SER `1.0000` so với single-policy (`n=23,841`): WAPE `0.782920`, MAE `$28,966.12`.
