# Sprint 4 Log — Phân luồng Tự duyệt Risk–Coverage (RQ3) & Demo Streamlit

**Thời gian:** Tuần 4 | **Tham chiếu:** [`Kế hoạch đồng bộ v5.2`](../../document/Ke_hoach_Flood_Insurance_v4.2.docx) (Phần 11 — Sprint 4)  
**Trạng thái:** **S4.1 Validation-only prototype; S4.3 exporter và S4.4 app partial/pre-Test đã triển khai; S4.2 chưa chạy và Test vẫn khóa do Gate 3 chưa đạt.**

---

## 1. Bảng theo dõi đầu việc (`S4.1` – `S4.4`)

| Mã | Tên việc | Phụ trách | Trạng thái | Đầu ra bắt buộc |
|---|---|---|---|---|
| **S4.1** | Xây chỉ số tin cậy tổng hợp | TV2 (Model) | `[~]` Validation prototype | Ranking prototype dùng `width_usd_uncapped`; SHAP không cộng (`w=0`) do RQ2 inconclusive. Chưa phải khóa Test. |
| **S4.2** | Chạy Risk–Coverage (`60%–85%`) | TV1 + TV2 | `[~]` Core đã implement/test bằng synthetic; chưa có dữ liệu nghiên cứu | Mô phỏng Top `60/65/70/75/80/85%` rank-based; fixed-tau báo automation thực tế. Đo pAURC-WAPE/pAURC-SER, Serious Share Error, recall, Oracle và county bootstrap. Test chỉ sau release gate/phê duyệt. |
| **S4.3** | Chốt bảng Ablation `M0 → M3` & Data Demo | TV1 (Data) | `[~]` Exporter và schema pre-Test; số liệu chính thức còn thiếu | Tổng hợp Model Ladder `M0 → M3` và Uncertainty Ladder `V0 → V4`, sau đó xuất bảng nhẹ `< 10 MB` (`demo_ready/*.parquet`) cho Streamlit. |
| **S4.4** | Dựng Streamlit Audit Explorer (1 trang) | TV3 (Visual) | `[~]` App triển khai; chờ artifacts để hiển thị nghiên cứu đầy đủ | App 1 trang (`app/streamlit_app.py`) + Plotly: thanh trượt Automation Rate `60–85%`, đường Risk–Coverage, bảng độ phủ Conformal, thẻ soi từng hồ sơ (kể cả case Escalate). |

## 2.1. Ranh giới Test và đầu ra tiền kiểm

- Validation-only ranking nằm tại `output/phase4_selective/tables/s4_1_validation_ranking.parquet`; cấu hình tại `s4_1_locked_ranking_config.json` ghi `test_accessed=false`, `test_unlock=false`, width USD 2020 chưa cap và `w=0`.
- Không chạy S4.2 trên Test trong lượt này. Gate 3 chưa hoàn tất: ba fold RQ1 rolling-origin chưa chạy và formal RQ2 còn thiếu baseline V2 CQR.
- Trước khi mở Test, cần hoàn thành CQR baseline/RQ2, RQ1 folds, khóa score/seed/metrics/script/schema, và tạo pre-registration release config. Sau đó chỉ một lần đọc Test.

## 2.2. S4.3 — exporter và demo contract pre-Test (2026-12-19)

- Tạo `scripts/phase4_demo_export.py`, `tests/test_s4_3_demo_export.py` và [data contract](./S4_3_DATA_CONTRACT.md). Năm bảng ở `output/phase4_selective/demo_ready/`: `model_ladder.parquet`, `uncertainty_ladder.parquet`, `risk_coverage.parquet`, `conformal_coverage.parquet`, `claim_audit.parquet`, kèm `metadata.json`. Exporter kiểm tra SHA-256 nguồn theo registry, split, schema, ID/rank toàn tập, giá trị hữu hạn, nhãn diagnostic/formal, giới hạn tổng 10.000.000 bytes và không ghi đè mặc định.
- Đối chiếu manifest Sprint 2 tại máy này: 11 artifact khớp hash; không có CSV metric S2.4 nào khớp. Không dùng 21 file sai hash hoặc một file thiếu để dựng metric; các file đó cần được bàn giao/đăng ký lại bằng provenance được nhóm chấp thuận, không sửa manifest để hợp thức hóa. M3 chưa có model/kết quả phù hợp Jensen; V2 CQR chưa có; S4.2 chưa chạy. Các bảng coverage calibration diagnostic cũ không phải bằng chứng formal RQ1.
- Smoke test pre-Test không có registry hợp lệ tạo 4 dòng ladder M0–M3 và 5 dòng V0–V4 đều `unavailable`/metric null; `risk_coverage`, `conformal_coverage`, `claim_audit` có schema và 0 dòng. Tổng năm Parquet **26.202 bytes**, dưới 10 MB. Đây là dữ liệu trạng thái, không phải kết quả ablation. Metadata ghi rõ nguồn rỗng, lý do thiếu và `test_accessed=false`.
- Kiểm thử bằng fixture giả: `pytest tests/test_s4_3_demo_export.py tests/test_s3_3_s4_1.py -q` → **20 passed**. Không chạy ETL, training, inference hoặc đọc Test. S4.3 chưa hoàn thành phần bảng nghiên cứu cho đến khi có artifact M3/V2, Gate 3 và S4.2 được phê duyệt.

## 2.3. S4.4 — Streamlit Audit Explorer partial/pre-Test (2026-12-19)

- Tạo `app/streamlit_app.py`, `app/audit_data.py`, `tests/test_s4_4_app_data.py` và [hướng dẫn chạy](./S4_4_APP_RUNBOOK.md). App một trang dùng Streamlit/Plotly, wide layout: trạng thái/provenance, slider 60–85% mặc định 80%, KPI routing/metric theo đúng mức có artifact, Risk–Coverage, Conformal Coverage, hai ladder và tra cứu hồ sơ kèm Auto-accept/Escalate. Oracle ghi rõ benchmark hậu nghiệm; Dual-confidence bị ẩn khi chưa có quyết định RQ2 formal giữ SHAP.
- Để app kiểm chứng bộ demo, exporter S4.3 bổ sung SHA-256 của năm Parquet trong `metadata.json`; bảng Conformal Coverage có thêm median width và CI tùy chọn (NA nếu nguồn không cung cấp). Bộ partial được xuất lại có lưu bản trước tại `output/phase4_selective/demo_ready.previous/`. Bản hiện tại: model ladder 4 dòng; uncertainty ladder 5; ba bảng còn lại 0 dòng; tổng Parquet **27.676 bytes**. Không có metric nghiên cứu được suy diễn.
- Unit/regression fixture giả `pytest tests/test_s4_3_demo_export.py tests/test_s4_4_app_data.py tests/test_s3_3_s4_1.py -q` → **31 passed**, gồm fixture đủ năm bảng và case Escalate. Streamlit AppTest trên bộ partial hiện tại: 0 exception, 1 slider (80% mặc định và đổi được sang 60%), các empty state render. Server local health trả HTTP 200 tại `http://localhost:8501`. Các bảng Risk–Coverage, coverage và hồ sơ chờ artifact được xác minh; S4.3/S4.4 chưa hoàn thành nghiệm thu đầy đủ.
- Nâng cấp giao diện S4.4 để trình bày Got It Talent — Bảng C: palette navy/teal/cam, header nhận diện nghiên cứu, KPI cards thống nhất, bốn khu vực đánh số, empty state ghi artifact đang chờ, bảng ladder toàn chiều ngang, bảng null hiển thị `—`, Plotly cùng theme, footer và nhãn chữ Auto-accept/Escalate. Không đổi data contract, metric hoặc routing. Unit/regression và AppTest synthetic/partial → **32 passed**; Streamlit khởi động lại tại `http://localhost:8501`, health HTTP 200. Gate 3 và artifact chính thức vẫn còn thiếu.

---

## 2. Definition of Done — Gate 4 (Cuối Tuần 4)
- `[ ]` Trả lời xong **RQ3** bằng đường cong Risk–Coverage có đủ baseline và Oracle.
- `[ ]` Hoàn tất bảng Ablation `M0 → M3` và bảng Uncertainty `V0 → V4`.
- `[ ]` Ứng dụng Streamlit chạy mượt cục bộ, không lỗi dữ liệu.
- `[ ]` Hoàn thành bản nháp báo cáo `RQ3` & Ablation trong `docs/sprint 4/`.

## 2.4. Final code audit S4.3/S4.4 (2026-12-19)

- Added Parquet split-statistics preflight before reading rows. The app preflights all five files before loading any table. Synthetic regression confirms Test-split rejection without row reads. Added Ladder metric ranges, deterministic seed-42 sampling after ID sort, full-rank validation, and explicit ranking-strategy provenance.
- Safe suite: 59 passed, 0 failed, 0 skipped across six files (S2.4, S3.1, S3.2, S3.3/S4.1, S4.3, S4.4). Eight other test files were not run because they read local master/Test or fit/infer models. AppTest covered empty and complete synthetic bundles. Temporary-directory exporter smoke: 4 M and 5 V unavailable rows, three empty data tables, 27,676 total Parquet bytes. No real Test, ETL, training, or model inference was accessed.
- Technical pre-Test contract is ready; research ablation and formal evaluation are blocked by Gate 3, M3, V2 CQR, S4.2 and approved artifacts. Registry hashes prove byte integrity relative to a supplied registry, not independent team approval. Native S2.4 CSV has no split column and needs trusted handoff verification. Raw S3/S4.2 outputs need adapters once approved schemas are delivered. The exporter accepts validation/calibration only; final Test publication requires a separate controlled process.
- Final split preflight review found and fixed a min/max gap: a mixed row group could contain Test between calibration and validation. A synthetic regression was added. The initial rerun was blocked by automatic approval review, then formal execution approval was granted; the current result is recorded in section 2.5.

## 2.5. Technical blocker resolution (2026-12-19)

- `.venv/Scripts/python.exe` is Python 3.12.8. The base executable is outside the sandbox-readable workspace; previous sandboxed pytest could not resolve it. Formal execution approval was granted in this session, without reinstalling or changing Python.
- Reviewed split row-group preflight and added synthetic regressions for Test between calibration/validation, mixed allowed splits, null/invalid split, and missing row-group statistics. Exporter and app reject these before any pandas row read. Six safe test files on the current S4.3/S4.4 code: **67 passed, 0 failed, 0 skipped**. Eight test files that read master/Test or fit/infer models remain excluded.
- Added `notebook/task4.ipynb` as a clean local/Colab entry point importing the exporter. Export is disabled by default and requires an explicitly reviewed registry; the Streamlit server remains a script command. No notebook outputs were saved.
- Expanded the data contract with source paths where known, required schema/split/hash/approval evidence, implemented adapters and adapters awaiting approved native schemas. Gate 3, M3, V2 CQR, S4.2 and trusted research artifacts remain open.

## 2.6. Repository-wide rerun audit (2026-12-20)

- S4.2 remains absent/unrun. No final Test runner was invoked and no Test risk–coverage/model-performance result was produced. S4.1 remains a Validation prototype with uncapped width and `w=0`; it is not a final S4.2 score/configuration.
- Full pytest reported 88 passed and 20 LightGBM `eval_set` deprecation warnings. This does not imply Test remained unread: `tests/test_limit_touch_and_dr.py` reads policy-limit and `core_net_loss_real_2020` columns from the full master without filtering `split_4way`, thereby loading Test outcomes for a data-integrity assertion. It must use predicate pushdown to non-Test partitions, with a test asserting excluded splits, before the repository can claim the lockbox was not read by the full safe suite. No model was fit/tuned/scored on Test in this rerun.
- Rebuilt master SHA is `329C3F15A2FAE149DD95823CD769C976089DAE3802A51FF433853AE7251A4D2D`, different from the previous Sprint 2 provenance. Cached M0–M2 prediction IDs/targets and S2.5 OOF IDs/targets align with the rebuilt master, but the S2.3 overwrite guard prevented full current-master regeneration; resolve artifact provenance before final evaluation.
- Required order before opening Test: fix Test-reading checks/EDA pushdown; reconcile or regenerate Sprint 2 artifacts through the documented no-overwrite process; complete registered V2 CQR and three RQ1 rolling-origin folds; rerun S3.4 against the registered CQR baseline and document Gate 3; freeze S4.2 code, metrics, config, schemas, hashes and approvals; then perform one controlled Test evaluation.
- Sprint 1 lockbox isolation was corrected later the same day: a footer-guarded reader now skips the mixed Calibration/Test row group and all ambiguous groups. Updated master-backed tests and EDA use this reader; post-fix focused tests passed 10/10 and full suite passed 89/89. This does not erase the earlier accidental Test read; S4.2 remains unrun and no model performance was evaluated on Test.
- Safe-source comparison with the 377,438-ID non-Test split index found 8,798 absent rows, all Calibration 2022. This blocks complete rolling Fold 3, final CQR Calibration and trustworthy S4.2 input generation. Stop before formal S4.2; resume only with an independently reviewed physically Test-free source. Prior S3.1/S3.2 filters may have physically scanned the mixed row group; this is disclosed as inadvertent access, not final Test evaluation.
- Repository search found no approved separate source: `output/data/` contains only the mixed master; cached Calibration prediction files lack M2 features and policy limits. No raw source data was opened. S4.2 remains unrun.

## 2.7. S4.2 pre-Test calculation core (2026-12-20)

- Added `scripts/phase4_risk_coverage.py` as a pure in-memory metric module; it has no file-loading entry point. It accepts only an explicitly declared Validation or Calibration frame and rejects Test before scoring.
- Implements all six SPEC strategies, deterministic ID-stable random ranking, rank-top-k at 60/65/70/75/80/85%, WAPE, Serious Error Rate, Serious Share Error and Serious Escalation Recall. Partial AURC requires the complete SPEC grid. Fixed-tau uses separately supplied raw-score thresholds and reports observed automation, not a target rate. The primary CQR USD-width vs Predicted-Loss contrast has deterministic county-cluster bootstrap support.
- Added `tests/test_s4_2_risk_coverage.py` with synthetic-only checks for strategy/grid coverage, deterministic ranking, fixed-tau behavior, RQ2/SHAP guard, Test-split rejection, incomplete-grid rejection and county bootstrap reproducibility. Focused tests: `7 passed`. Full suite: `96 passed`, 20 LightGBM `eval_set` deprecation warnings.
- This closes only the calculation-core implementation and synthetic regression layer. No real Calibration/Validation risk–coverage result was computed because registered CQR inputs/Gate 3 remain blocked. No Test data was loaded. The module has no final Test runner; S4.2 research evaluation remains unrun pending pre-registration, release approval and approved artifacts.
- `scripts/phase3_cqr.py` now contains synthetic-tested V2 CQR primitives and guards, but no real CQR baseline or rolling-origin output. S4.2 core cannot be connected to a registered CQR-width artifact until the Calibration handoff/Gate 3 blocker is resolved.
- After adding CQR synthetic tests, focused `tests/test_s3_cqr.py tests/test_s4_2_risk_coverage.py` passed **17/17** and full safe `pytest tests/ -q` passed **106/106**, with 20 LightGBM `eval_set` deprecation warnings. No research rows or Test rows were loaded by these synthetic CQR/S4.2 additions.
- Calibration handoff validation/builder is implemented but not run without an approved source. It checks row-group split/year stats before any artifact row read and refuses mixed Calibration/Test groups. Synthetic handoff/builder suite: `4 passed`. S4.2 real-data metrics remain blocked.
- Final safe full suite after handoff tooling: `110 passed`, 20 LightGBM deprecation warnings. `git diff --check` passes after the four audit-table whitespace fixes. This remains synthetic and technical verification only.

## 2.8. Hoàn tất Pre-Test `S4.1–S4.4`, SVI Fairness Audit & Bộ Test SPEC §11 (2026-12-20)

- **Sửa lỗi `scripts/phase4_risk_coverage.py`:** bổ sung **`serious_share_error_ratio`** (endpoint chính RQ3) vào `county_bootstrap_primary_contrast()` và `pAURC_SeriousShareError` vào `summarize_partial_aurc()`, thêm `reset_index(drop=True)` tránh lỗi lệch index `.index` vs `.iloc`.
- **`S4.1`:** nâng cấp sang `fold2_dev_2020_cqr_intervals.parquet` (`V2 Mondrian CQR` nhân quả, `w = 0.0`, `24,406` dòng).
- **`S4.2` Pre-Test (`scripts/phase4_run_pretest.py`, 0 dòng Test):**
  - Tương phản chính `CQR USD-width - Predicted-Loss` tại 80% (**`Serious Share Error`**):
    - Validation 2020 (`1,033` counties): **`-0.118403`**, 95% CI **`[-0.238847, -0.033842]`** (WAPE CI `[-0.040496, -0.017301]`).
    - Calibration 2021–2022 (`1,255` counties): **`-0.122609`**, 95% CI **`[-0.154214, -0.083933]`** (WAPE CI `[-0.036168, -0.021297]`).
  - `pAURC` (60–85%): Validation `CQR USD-width` (`WAPE=0.7697`, `SSE=0.2100`) vs `Predicted-Loss` (`0.8027`, `0.3012`) vs `Random` (`0.7820`, `0.7228`); Calibration `CQR USD-width` (`0.7917`, `0.2329`) vs `Predicted-Loss` (`0.8282`, `0.3589`) vs `Random` (`0.8253`, `0.7189`).
  - Fixed-`tau` khóa trên Validation 2020 (`tau_width_80 = $149,728.90`) đạt tỷ lệ tự duyệt thực tế **`69.33%`** trên Calibration 2021–2022 (`SSE = 0.2000`, `Serious Escalation Recall = 69.95%`).
- **SVI Quartile Fairness Audit (`SPEC.md` §11):** Coverage trên Calibration dao động `75.29%` (`Q3_HighMid`) – `89.23%` (`Q4_Highest`), automation rate `72.05%` – `84.61%` → giữ SVI chỉ để kiểm toán công bằng, không đưa vào routing score.
- **`S4.3` & `S4.4`:** xuất bộ demo pre-Test `output/phase4_selective/demo_ready/` (`166,678 bytes`, đủ `M0–M3`, `V0–V4`, 36 dòng Risk–Coverage, 20 dòng Conformal Coverage, 2,000 hồ sơ mẫu). Streamlit `AppTest` pass không lỗi.
- **Test suite đầy đủ:** **`120 passed, 20 warnings in 16.71s`** (bổ sung đủ 4 test bắt buộc của `SPEC.md` §11: `test_fit_scope.py`, `test_coverage_sanity.py`, `test_rank_no_cap_artifact.py`, `test_fair_routing_svi.py`).
- **Trạng thái:** Toàn bộ Pre-Test Phase 0–4 hoàn tất; **Test Lockbox `output/data/flood_test_lockbox.parquet` chưa mở**, chờ pre-registration và ký duyệt Phase 5.

## 3. Kết Quả Final Test Lockbox (Phase 5 — `v1.0-pretest-freeze`, 2026-12-20)

> **Ghi nhận kỹ thuật trước khi xuất file:** Lần chạy đầu dừng ở lỗi kỹ thuật broadcast tại bước LOEO (`unc_all` gồm 5 phương pháp × 100,194 dòng khi ghép mặt nạ `mask` dài 100,194); chưa có kết quả hay file nào bị xuất/chỉnh sửa. Đã sửa 1 dòng lọc `method == "V4"` trước mặt nạ, giữ nguyên 100% mô hình/hash/siêu tham số đã khóa, rồi hoàn tất bản xuất duy nhất vào `output/phase4_selective/final_test/`.

- **Lockbox:** `output/data/flood_test_lockbox.parquet` (`100,194` dòng, `2023-01-01` → `2024-12-05`; `Helene = 51,502`, `Milton = 16,026`). Toàn bộ 11 SHA-256 pre-registration khớp 100%.

### Model Ladder `M0–M3` trên Final Test (Overall)

| Model | n | WAPE | MAE (USD 2020) | Serious MAE | SER (`7,899` Serious) |
|---|---:|---:|---:|---:|---:|
| M0 (Gamma GLM) | 100,194 | 0.827545 | $61,152.37 | $249,778.52 | 0.901886 |
| M1 (LightGBM OpenFEMA) | 100,194 | 0.815466 | $60,259.77 | $267,203.72 | 1.000000 |
| M2 (LightGBM + NOAA + SVI) | 100,194 | 0.816521 | $60,337.75 | $266,363.62 | 0.999747 |
| **M3 (OLS `log1p` + LGBM residual)** | **100,194** | **0.810685** | **$59,906.48** | **$262,721.16** | **0.994683** |

### Uncertainty Ladder `V0–V4` & RQ1 trên Final Test

| Method | Overall Cov | Sparse Cov | Mean `\|cell_dev\|` | Mean Width (USD) | Fallback |
|---|---:|---:|---:|---:|---:|
| V0 (Pooled Split) | 0.8644 | 0.9263 | 0.0279 | $169,261.90 | 0.0% |
| V1 (Mondrian Split) | 0.8688 | 0.9109 | **0.0206** | $171,396.06 | 0.0% |
| **V2 (Mondrian CQR)** | **0.9187** | 0.8825 | 0.0378 | $185,612.48 | 0.0% |
| V3 (Time-Weighted, 730d) | 0.9222 | 0.8822 | 0.0381 | $188,555.92 | 0.0% |
| V4 (Delayed ACI, 0.02) | 0.8172 | **0.8878** | 0.0523 | $140,726.26 | 0.0% |

- **Primary RQ1 contrast (`V4 - V0` tại `Sparse`, `9,846` dòng, `650` counties):** **`-0.038493`**, 95% CI **`[-0.052803, -0.026675]`**, Holm `p = 5.80e-09` (`V0` phủ thừa 92.63%, `V4` gần 90% hơn ở 88.78%).
- **Giải thích bằng LOEO stress-test:** Khi bỏ **Hurricane Helene** (`51,502` dòng), coverage của `V4 ACI` bật lại **`90.84%`** (bỏ cả Helene & Milton: **`91.72%`**). Độ trễ feedback 180 ngày khiến ACI co khoảng trong năm 2023 yên ả rồi chưa kịp phản ứng khi siêu bão Helene ập tới tháng 9/2024 (tỷ lệ chạm trần Helene = **5.42%**).

### RQ3 Selective Triage trên Final Test (Đánh Giá Chính)

- **Primary RQ3 contrast tại 80% (`CQR USD-width - Predicted-Loss`, `1,303` counties):**
  - `Serious Share Error`: `0.352243` vs `0.486031` → chênh lệch **`-0.133788`** (**-13.38pp**), 95% CI **`[-0.191523, -0.064808]`**.
  - `WAPE`: chênh lệch **`-0.025473`**, 95% CI **`[-0.036357, -0.014805]`**.
- **`pAURC` (60–85% grid):** `CQR USD-width` (`WAPE=0.7965`, `SSE=0.2566`) vs `Predicted-Loss` (`0.8398`, `0.4353`) vs `Random` (`0.8165`, `0.7199`).
- **LOEO (mô tả):** Hiệu quả giảm `Serious Share Error` giữ vững trên mọi kịch bản: `drop_helene = -0.1215`, `drop_milton = -0.1516`, `drop_both = -0.1350`.
- **Fixed-`tau` (`tau_width_80 = $149,728.90` khóa trên Val 2020):** tỷ lệ tự duyệt thực tế tụt xuống **`26.87%`** (tự động chuyển chuyên gia 73.13% hồ sơ dưới dịch chuyển bão lớn, bắt **`97.48%`** ca Serious với `SSE = 0.0194`).
- **SVI Quartile Fairness Audit (`Test`):** Coverage ổn định ở `Q1 91.83%`, `Q2 93.97%`, `Q3 89.62%`, `Q4 92.05%`; automation rate `76.87%` (`Q3`) – `86.56%` (`Q4`).
