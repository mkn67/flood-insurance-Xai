# HANDOFF.md — Tài liệu Bàn giao Dự án & Chuyển tiếp Phiên AI

> **Mục đích:** Tài liệu khởi động nhanh cho **AI coding agent / model mới** hoặc thành viên nhóm khi tiếp nhận dự án ở bất kỳ Sprint nào, đảm bảo không mất ngữ cảnh, không phá cấu trúc repo và không vi phạm các quy tắc anti-leakage trong [`SPEC.md`](./SPEC.md).

- **Cập nhật lần cuối:** `2026-12-11`
- **Repository:** `https://github.com/mkn67/flood-insurance-Xai.git` (nhánh `main`, commit gần nhất đã quan sát: `ee6885b`)
- **Đặc tả & Kế hoạch chuẩn:** [`SPEC.md`](./SPEC.md) (**FROZEN v5.2**) · [`AGENTS.md`](./AGENTS.md) · [`document/Ke_hoach_Flood_Insurance_v4.2.docx`](./document/Ke_hoach_Flood_Insurance_v4.2.docx)
- **Môi trường Python cục bộ:** `.venv/bin/python` (**Python 3.12**, `numpy < 2.2.0`). *Không dùng `python3` mặc định của hệ thống nếu là Python 3.15+.*

---

## 1. Quy trình Tiếp nhận Bắt buộc (Đọc trước khi sửa code)

Trước khi viết code hoặc chạy thí nghiệm mới, model/phiên mới cần đọc theo thứ tự:
1. [`AGENTS.md`](./AGENTS.md) — Luật cấu trúc thư mục, guardrails anti-leakage và vệ sinh Git.
2. [`SPEC.md`](./SPEC.md) — Đặc tả khoa học **FROZEN v5.2** (estimand, temporal split, rolling-origin, M0–M3, V0–V4, RQ1–RQ3, tests bắt buộc).
3. File **`HANDOFF.md`** này — Trạng thái thực tế, schema dữ liệu đầu vào đã khóa và backlog tiếp theo.
4. [`docs/PROJECT_LOG.md`](./docs/PROJECT_LOG.md) và file log của Sprint đang làm (`docs/sprint1/` .. `docs/sprint 5/`).

---

## 2. Trạng thái Hiện tại (Snapshot `2026-12-11`)

### Đã hoàn tất & Đã khóa (Sprint 1 — Gate 1)
- **Pipeline ETL & Audit:** [`scripts/phase1_gate1_etl.py`](./scripts/phase1_gate1_etl.py) và [`notebook/task1.ipynb`](./notebook/task1.ipynb) đã chạy thông cục bộ (không lỗi), xuất báo cáo kiểm toán [`docs/sprint1/01_STATE_AND_DATA_AUDIT.md`](./docs/sprint1/01_STATE_AND_DATA_AUDIT.md), 14 bảng CSV (`output/phase1_gate1/tables/`) và 3 hình (`output/phase1_gate1/figures/`).
- **Dữ liệu nguồn duy nhất cho Sprints 2–4:** [`output/data/flood_master_clean.parquet`](./output/data/flood_master_clean.parquet)
  - Kích thước: **477,632 dòng × 72 cột** (~39 MB, ZSTD), chỉ giữ hồ sơ positive severity (`L_core > 0`), cutoff trưởng thành $\Delta_{\text{mat}} = 180$ ngày (`loss_date <= 2024-12-05` đối chiếu `asOfDate = 2025-06-03`).
- **4-Way Temporal Split (`split_4way` — Phương án 1 đã khóa):**
  | Tập (`split_4way`) | Khoảng thời gian | Số dòng | Phạm vi được phép dùng |
  |---|---|---:|---|
  | `train` | `2015–2019` | `270,938` | Fit `M0–M3`, `county_tier`, `Q90_train`, imputers, OOF $\hat{\sigma}(x)$ |
  | `validation` | `2020` | `24,406` | Tune hyperparameters, early stopping, rolling-origin dev, **RQ2 SHAP (20+ seeds)**, chọn $\lambda, \gamma, \tau$ |
  | `calibration` | `2021–2022` | `82,094` | Fit phân vị Conformal (`V0–V4`). *Không tune model tại đây* |
  | `test` | `2023–2024-12-05` | `100,194` | **LOCKBOX — Cấm đọc/tune/đánh giá cho tới Sprint 4 (`run_final_test.py`)** |
- **Ghép 3 nguồn đã khóa:**
  - **CDC SVI:** Release-Aligned join theo 5-digit `county_fips` (chuẩn hóa `-999 -> NULL`, đồng bộ `R_PL_*` 2010 ↔ `RPL_*` 2014–2022), khớp **99.87%** (`476,992 / 477,632`).
  - **NOAA Storm Events (Phương án B):** Kết hợp `CZ_TYPE = 'C'` cấp hạt (khớp **99.87%**, `97.24%` có sự kiện hydro) + `CZ_TYPE = 'Z'` cấp bang qua `STATE_FIPS` cho bão nhiệt đới/ngập ven biển/nước dâng (khớp **99.89%**, `94.21%` có sự kiện), gom cửa sổ `[yearOfLoss - 5, yearOfLoss - 1]`.

### Chưa bắt đầu / Còn tồn đọng
- **Phần đóng gói còn lại của Sprint 1:** Tách `configs/config.yaml` (khóa cột đầu vào `X`) & `configs/svi_release.yaml` (xác minh ngày phát hành chính thức từ ATSDR cho SVI 2014/2016), viết bộ unit tests trong `tests/` (theo danh sách §11 của `SPEC.md`), và tùy chọn bổ sung 2 biểu đồ 300 DPI còn thiếu của `S1.4` cho slide.
- **Sprint 2 (`docs/sprint2/SPRINT_2_LOG.md`):** Chưa bắt đầu (`S2.1`–`S2.5`).
- **Sprint 3 (`docs/sprint3/SPRINT_3_LOG.md`):** Chưa bắt đầu (`S3.1`–`S3.4`).
- **Sprint 4 (`docs/sprint 4/SPRINT_4_LOG.md`):** Chưa bắt đầu (`S4.1`–`S4.4`).
- **Sprint 5 (`docs/sprint 5/SPRINT_5_LOG.md`):** Chưa bắt đầu (`S5.1`–`S5.4`).

---

## 3. Hợp đồng Schema của `flood_master_clean.parquet` (72 cột)

> Tuyệt đối không đoán tên cột hay đọc thử tập `test`. Dưới đây là danh sách chính xác 72 cột đã kiểm chứng trong file Parquet:

- **ID / Thời gian / Không gian / Chia tập (9 cột — KHÔNG đưa vào `X`):**
  `id`, `loss_date`, `yearOfLoss`, `loss_quarter`, `as_of_date`, `age_days_at_snap`, `county_fips`, `state`, `split_4way`
  *(Lưu ý: `as_of_date` và `age_days_at_snap` chỉ dùng cho audit độ trễ hồ sơ, tuyệt đối không làm feature.)*
- **Target & Biến kiểm định hậu quả/hạn mức (8 cột — KHÔNG đưa vào `X`):**
  `core_net_loss_nom`, `total_net_loss_nom`, `core_net_loss_real_2020`, `total_net_loss_real_2020`, `y_log_core_real`, `building_damage_ratio`, `flag_coverage_invalid`, `flag_at_policy_limit`
- **Metadata chỉ dùng hậu kiểm (1 cột — KHÔNG đưa vào `X`):**
  `eval_flood_event`
- **Đặc trưng Ex-ante OpenFEMA — Hợp đồng & Công trình trước `dateOfLoss` (33 cột):**
  `total_limit_real_2020`, `bldg_coverage_real_2020`, `cont_coverage_real_2020`, `ratedFloodZone`, `elevationDifference`, `baseFloodElevation`, `lowestFloorElevation`, `lowestAdjacentGrade`, `construction_year`, `building_age_at_loss`, `numberOfFloorsInTheInsuredBuilding`, `occupancyType`, `elevatedBuildingIndicator`, `postFIRMConstructionIndicator`, `basementEnclosureCrawlspaceType`, `floodproofedIndicator`, `obstructionType`, `locationOfContents`, `numberOfUnits`, `primaryResidenceIndicator`, `rentalPropertyIndicator`, `smallBusinessIndicatorBuilding`, `agricultureStructureIndicator`, `nonProfitIndicator`, `stateOwnedIndicator`, `policyCount`, `nfipRatedCommunityNumber`, `crsClassificationCode`, `rateMethod`, `buildingDeductibleCode`, `contentsDeductibleCode`, `latitude`, `longitude`
- **Đặc trưng Ex-ante CDC SVI (9 cột):**
  `svi_vintage`, `flag_svi_matched`, `svi_e_totpop`, `svi_e_hu`, `svi_rpl_theme1`, `svi_rpl_theme2`, `svi_rpl_theme3`, `svi_rpl_theme4`, `svi_rpl_themes`
- **Đặc trưng Ex-ante NOAA 5 năm trước `yearOfLoss` (12 cột):**
  `flag_noaa_county_in_hist`, `noaa_5yr_total_events`, `noaa_5yr_flood_events`, `noaa_5yr_heavy_rain_events`, `noaa_5yr_damage_property_usd`, `noaa_5yr_hydro_damage_usd`, `noaa_5yr_hydro_active_years`, `flag_noaa_state_in_hist`, `noaa_state_5yr_tropical_events`, `noaa_state_5yr_coastal_surge_events`, `noaa_state_5yr_zone_hydro_damage_usd`, `noaa_state_5yr_tropical_active_years`

---

## 4. Các Bẫy Kỹ thuật & Quy tắc Bất di bất dịch (`SPEC.md` v5.2)

1. **Zero Post-Loss Leakage & Cấm CPI-U trong `X`:** Các cột hậu sự cố đã bị cắt ở ETL; với 72 cột còn lại, vẫn tuyệt đối không đưa `as_of_date`, `age_days_at_snap`, `eval_flood_event`, `yearOfLoss` thô hoặc bất kỳ chỉ số CPI-U nào vào `X`. (`buildingDeductibleCode`, `contentsDeductibleCode` hợp lệ vì là điều khoản hợp đồng trước sự cố).
2. **Missingness tự nhiên (`52%–86%`) ở cao độ/CRS/obstruction:** Cho `M0 Gamma GLM`, **phải impute + thêm cột cờ `is_missing_*`**, tuyệt đối không `dropna()`.
3. **Bẫy thang đo Jensen cho `M3` (`SPEC.md` §4):** Không dùng `log(mu_glm)` làm `init_score` cho LightGBM học `log(1 + L)` trừ khi:
   - (Cách 1) Fit Gaussian/OLS trên `log(1 + L)`, **hoặc**
   - (Cách 2) Fit LightGBM `objective='gamma'` / `'tweedie'` trên thang USD thực và dùng `log(mu_glm)` làm `init_score`.
4. **Cắt trần hạn mức & Xếp hạng độ rộng (`SPEC.md` §5):**
   - Có **7 hồ sơ dương** (`6` ở `Train`, `1` ở `Calibration`) có `total_limit_real_2020 == 0`. Chỉ áp dụng cắt cận trên $\min(\text{Upper}_i, \text{Limit}_i)$ **khi `total_limit_real_2020 > 0`**.
   - **Coverage** tính trên cận sau cắt hạn mức; **Xếp hạng reliability (RQ3)** dùng độ rộng tuyệt đối USD chưa cắt (`Upper_uncapped - Lower_uncapped`) hoặc độ rộng log chưa cắt — không dùng Relative Width sau cắt để tránh cap-artifact.
5. **Rolling-origin cho siêu tham số Conformal (`SPEC.md` §3):** Chọn $\lambda, \gamma, \tau$ trên 3 fold rolling-origin (`2015–2017 -> 2018 -> 2019`, `2015–2018 -> 2019 -> 2020`, `2015–2019 -> 2020 -> 2021–2022`), không tune trên chính tập Calibration/Test cuối.
6. **Delayed-Feedback ACI `V4` (`SPEC.md` §5):** Cập nhật từng hồ sơ theo thứ tự `dateOfLoss`, chỉ nạp feedback sau `dateOfLoss + 180` ngày.
7. **RQ2 SHAP 20+ seeds (`SPEC.md` §6):** `bagging_fraction` và `feature_fraction` bắt buộc `< 1.0` khi retrain/bootstrap 20+ seed; đối chứng bắt buộc với ensemble prediction variance; chạy full dev set / đủ quota theo tier (không tự giới hạn 1,000 mẫu).
8. **Sensitivity bắt buộc (`SPEC.md` §11):** Tách/kiểm tra `RCBAP` hoặc `policyCount > 1`, bỏ từng siêu bão (`Harvey` ở Train, `Ian` ở Cal, `Helene`/`Milton` ở Test stress-test), `+ICC`, `building_damage_ratio` (tách riêng 1,946 ca $DR > 1$), và báo cáo công bằng theo tứ phân vị SVI.

---

## 5. Việc cần làm tiếp theo (Backlog ưu tiên)

1. **Chốt phần đóng gói Sprint 1 (nếu làm trước hoặc song song Sprint 2):**
   - Tạo `configs/config.yaml` (khóa danh sách cột `X`, target, metadata) và `configs/svi_release.yaml` (xác minh ngày phát hành ATSDR).
   - Tạo bộ tests nền trong `tests/` (ít nhất `test_no_leakage.py`, `test_temporal.py`, `test_split_integrity.py`, `test_svi_asof.py`).
2. **Triển khai Sprint 2 (`scripts/phase2_*.py` + `notebook/task2_*.ipynb`):**
   - `S2.1`: Khóa phân tầng mật độ `county_tier` (`Sparse < P50`, `Moderate P50–P95`, `Dense >= P95`) và `Q90_train` **chỉ trên `Train`**.
   - `S2.2`: Baseline `M0` (Gamma GLM log-link + OLS phụ trên `log(1+L)`), lưu dự báo trên `Validation` & `Calibration` (chưa đánh giá `Test`).
   - `S2.3–S2.4`: `M1` (OpenFEMA only), `M2` (+SVI +NOAA), và nhánh `M3` (tuân thủ quy tắc Jensen), chọn `Duan's smearing` nếu đảo log; chấm điểm trên `Validation` (`WAPE`, `Serious MAE (P90+)`, `Serious Error Rate`, `Cliff's Delta`).
   - `S2.5`: Xây chỉ số tin cậy OOF $\hat{\sigma}(x)$ và/hoặc quantile regression cho CQR (`V2`), kiểm tra không suy biến theo tier.
3. **Cập nhật Log:** Sau mỗi đầu việc hoàn thành, cập nhật `docs/sprint*/SPRINT_*_LOG.md`, `docs/PROJECT_LOG.md` và mục dưới đây của `HANDOFF.md` với **số liệu thật từ output chạy máy**.

---

## 6. Ghi chú Cải tiến Model & Chuyển giao Phiên mới

*(Điền trực tiếp các thay đổi kiến trúc, ý tưởng feature/model mới, kết quả vừa chạy và commit mới nhất vào đây trước khi chuyển sang AI model hoặc phiên mới.)*

- **Commit/nhánh làm việc gần nhất:** `ee6885b` (`main`)
- **Trọng tâm phiên tiếp theo:** Hoàn thiện `configs/` + `tests/` nền của Sprint 1 và bắt đầu Sprint 2 (`S2.1`–`S2.5`).
- **Ý tưởng cải tiến model đang đề xuất / cần kiểm tra anti-leakage:**
  - *(Chưa ghi — bổ sung mô tả cụ thể tại đây, ví dụ: feature engineering trước sự cố, chọn `objective='tweedie'`/`gamma'` cho `M3`, target encoding fit trên `Train` theo K-fold OOF, hoặc tách mô hình theo `occupancyType` / `policyCount > 1`.)*
