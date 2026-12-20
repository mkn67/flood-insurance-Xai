# PROJECT_LOG.md — Nhật ký Tổng hợp Dự án Flood Insurance XAI

**Repository:** `https://github.com/mkn67/flood-insurance-Xai.git`
**Kế hoạch & đặc tả:** [`SPEC.md`](../SPEC.md) v5.2 FROZEN · [`AGENTS.md`](../AGENTS.md)
**Cập nhật lần cuối:** 2026-12-20

## Mục lục Sprint

| Sprint | Trọng tâm & Gate | Trạng thái | Log |
|---|---|---|---|
| Sprint 1 | Gate 1 — audit dữ liệu, ETL, EDA, anti-leakage | Hoàn tất, khóa; đã tách vật lý Pre-Test/Lockbox | [`SPRINT_1_LOG.md`](./sprint1/SPRINT_1_LOG.md) |
| Sprint 2 | Gate 2 — split, M0/M1/M2/M3, reliability, validation audit | Hoàn tất trên Pre-Test sạch; manifest 38/38 khớp | [`SPRINT_2_LOG.md`](./sprint2/SPRINT_2_LOG.md) |
| Sprint 3 | Gate 3 — rolling-origin V0–V4 (RQ1) và SHAP nhân quả (RQ2) | Hoàn tất: RQ1 3-fold + V2 CQR; RQ2 chốt âm tính (`w=0`) | [`SPRINT_3_LOG.md`](./sprint3/SPRINT_3_LOG.md) |
| Sprint 4 | Gate 4 — risk–coverage (RQ3), SVI audit, demo & Final Test | **Hoàn tất Phase 5 (`v1.0-pretest-freeze`)** trên Lockbox `100,194` dòng; xem kết quả chính thức | [`SPRINT_4_LOG.md`](<./sprint 4/SPRINT_4_LOG.md>) |
| Sprint 5 | Pilot ứng dụng có kiểm soát, human-in-the-loop | Chưa bắt đầu; không thay thế Gate 3–4, không mở Test | [`SPRINT_5_LOG.md`](<./sprint 5/SPRINT_5_LOG.md>) |
| Sprint 6 | Hoàn tất nghiên cứu, báo cáo và lộ trình scale | Đề xuất; chưa bắt đầu, phụ thuộc gate/provenance và phê duyệt riêng | [`SPRINT_6_LOG.md`](<./sprint 6/SPRINT_6_LOG.md>) |

## Mốc Git đã ghi nhận

- `e15082a` — `chore: initial project setup`
- `90df68d` — `docs: add README for Flood Insurance XAI project`
- `ee6885b` — đồng bộ kế hoạch v4.2 và SPEC v5.2 FROZEN
- `0f608dc` — khóa config và thêm kiểm tra anti-leakage
- `b8e0dad` / `44530ac` — EDA script và notebook Sprint 1
- `bbba0c5` — baseline M0 Sprint 2
- `2cab198`, `60b0220`, `304b367` — M1/M2, validation SER, sensitivity +ICC/DR

## Kết quả đã xác minh

- Gate 1 khóa master 477.632 × 72 và split 4 chiều: Train 270.938, Validation 24.406, Calibration 82.094, Test 100.194. Test chỉ được mở ở Sprint 4.
- Sprint 1 notebook rerun hoàn tất: 11/11 và 3/3 code cells; Gate 1 audit và EDA artifacts được sinh.
- Sprint 1 ETL được chạy lại hai lần ngày 2026-12-20, cùng SHA-256 `329C3F15A2FAE149DD95823CD769C976089DAE3802A51FF433853AE7251A4D2D` và 477.632 × 72. Hash này khác giá trị `709151...` được ghi trong log Sprint 2 cũ; cần reconcile manifest/provenance trước khi tuyên bố Sprint 2 tái lập hoàn toàn trên master mới.
- Sprint 2.1/2.2 chạy lại ngày 2026-12-20; `run_s2_3()` dừng an toàn do artifact đã tồn tại. Kiểm tra cached prediction M0–M2 Validation/Calibration: ID và target khớp master mới; cached OOF có 244.984 ID thuộc Train và target khớp chính xác. Đây chưa phải xác minh đầy đủ hash/model config/prediction provenance, và S2.4/S2.5 không được tái sinh trong lần này.
- S2.1: `Q90_train = $189,467.40`, county tiers và split index chỉ dùng Train/non-test splits.
- S2.3: M1/M2 validation WAPE lần lượt `0.7880078012` và `0.7872921388`; sensitivity +ICC/DR chạy riêng, giữ nguyên model lõi.
- S2.4: M0–M2 metrics được tái tạo trên 24.406 validation IDs, kèm nhóm tier/năm/event, Serious Error Rate theo định nghĩa triển khai và Cliff's Delta. Xem log Sprint 2 để biết định nghĩa và giới hạn diễn giải.
- S2.5: 244.984 OOF residuals cho 2016–2019; 24.406 validation sigma dương/hữu hạn; cả ba tier không gần hằng số theo tiêu chí ghi trước.
- Gate 2 endpoint/decision rules cho RQ1–RQ3 được khóa theo SPEC v5.2. Không có numeric superiority margin trong SPEC nên không tự thêm margin sau khi xem kết quả.
- Manifest artifact local: [`ARTIFACT_MANIFEST.md`](./sprint2/ARTIFACT_MANIFEST.md). Hướng dẫn replay: [`RUNBOOK_S2_3_S2_5.md`](./sprint2/RUNBOOK_S2_3_S2_5.md).
- S4.3 pre-Test (2026-12-19): đã triển khai exporter và data contract cho năm bảng `demo_ready/*.parquet`; smoke test chỉ xuất schema/trạng thái unavailable, tổng 26.202 bytes. Không có metric CSV khớp manifest local để dùng; M3, V2 CQR và S4.2 còn thiếu. Chi tiết trong [Sprint 4 Log](<./sprint 4/SPRINT_4_LOG.md>).
- S4.4 partial/pre-Test (2026-12-19): đã triển khai Streamlit Audit Explorer một trang và kiểm tra AppTest. Bộ demo được xuất lại kèm hash, tổng năm Parquet 27.676 bytes; app hiển thị rõ trạng thái thiếu dữ liệu, chưa có kết quả RQ3/coverage formal. Xem [runbook](<./sprint 4/S4_4_APP_RUNBOOK.md>).
- S4.4 UI review (2026-12-19): nâng dashboard theo nhận diện HUTECH Got It Talent — Bảng C, giữ nguyên logic dữ liệu; 32 test liên quan đạt và Streamlit local health HTTP 200. Chưa có kết quả formal do Gate 3/S4.2 và các artifact còn thiếu.

**Không chạy đánh giá hiệu năng model trên Test trong rerun này; tuy nhiên test suite có một test đọc toàn bộ master, bao gồm Test target/limit, nên không thể khẳng định lockbox chưa từng được đọc theo nghĩa nghiêm ngặt.**

- S4.3/S4.4 final code audit (2026-12-19): 59 safe tests passed; synthetic AppTest and temporary-directory exporter smoke passed (27,676 Parquet bytes). Added pre-read split metadata checks, metric ranges, deterministic sampling, and ranking provenance. Technical pre-Test flow is ready; formal research remains blocked by Gate 3, M3, V2 CQR, S4.2, independently approved source artifacts, and final Test release process. No real Test, ETL, training, or inference was run.

- S4.3/S4.4 technical blocker resolution (2026-12-19): .venv Python 3.12.8 execution was approved; latest six-file safe synthetic suite passed 67/67. Split preflight now has regression tests for Test between allowed min/max, mixed/null/invalid splits and missing statistics. Added clean local/Colab notebook/task4.ipynb and an artifact integration checklist. Formal research still awaits Gate 3, M3, V2 CQR, S4.2 and independently approved source handoffs.
- Rerun audit (2026-12-20): complete pytest suite reported 88 passed, 20 LightGBM `eval_set` deprecation warnings. `tests/test_limit_touch_and_dr.py` reads `core_net_loss_real_2020` and policy-limit columns for all master rows without a split filter; this reads Test outcomes even though it does not score a model. Fix with parquet predicate pushdown and add a regression that Test rows are excluded before further “Test unopened” claims. Sprint 1 EDA also loads the full master before filtering and was not rerun. See the updated HANDOFF and Sprint 1 log.
- Resolution later on 2026-12-20: the Parquet has a row group mixing Calibration/Test, so predicate pushdown alone is insufficient. Added a footer-statistics-guarded pre-Test reader that skips the mixed Test row group and any ambiguous group. Updated all master-backed Sprint 1 tests and EDA to use it; regenerated EDA without loading Test rows. Focused Sprint 1 checks passed 10/10 and full suite passed 89/89 (20 LightGBM deprecation warnings). Historical access from the earlier suite remains disclosed; no final Test model evaluation has run.
- Safe-source comparison against the 377,438-ID non-Test split index found 8,798 absent rows, all Calibration 2022. The safe master reader yields 368,640 rows; the mixed group is required for complete Fold 3 and final Calibration. Sprint 2 Calibration provenance and Sprint 3/S4 formal completion are blocked pending an independently reviewed physical Test-free source with the required features. No later master reads touched the mixed group.
- Historical lockbox caveat expanded: prior S3.1/S3.2 and filtered Calibration audit queries may have physically scanned mixed Calibration/Test row-group bytes although Test rows were excluded from returned data. This was inadvertent access, not final Test evaluation; earlier literal no-access claims are withdrawn.
- Repository search found no separate Calibration/pre-Test source: `output/data/` contains only the mixed master, and cached Calibration predictions lack M2 features and policy limits. Raw source directories were not opened. Sprint 2–4 remain blocked pending a trusted external handoff with the missing 8,798 Calibration 2022 rows and required fields.
- User confirmed to preserve the strict lockbox and not scan the mixed row group, even with a Calibration-only logical filter. Continue only when an independently produced, physically Test-free upstream artifact is handed off and reviewed.
- S4.2 pre-Test calculation core added 2026-12-20 (`scripts/phase4_risk_coverage.py`): six strategies, SPEC automation grid, risk metrics, pAURC, fixed-tau actual automation and primary county-cluster bootstrap. Pure in-memory API rejects Test; no data file entry point. Synthetic tests 7/7 and full test suite 96/96 (20 LightGBM warnings). Real S4.2 remains unrun; CQR/Gate 3 and trusted Calibration artifact are still missing.
- Added `scripts/phase3_cqr.py` synthetic-tested primitives for CQR scores/quantiles, Mondrian fallback, zero-safe positive-limit cap, fold selection guards and Train-only quantile-model fitting. No real-data CQR or fold metrics were generated. Sprint 3 and the research portion of S4 remain blocked by the missing physically Test-free Calibration 2022 artifact.
- New focused CQR/S4.2 synthetic tests passed 17/17; full suite passed 106/106 (20 LightGBM deprecation warnings). This verifies implementation and guards only, not CQR or Risk–Coverage research results.
- Added a fail-closed Calibration handoff validator/builder (`scripts/pretest_calibration_handoff.py`): reviewer metadata/hash and Parquet footer preflight happen before row reads; exact IDs are derived only from the safe master and non-Test split index; output refuses overwrite and writes provenance. Synthetic safe/unsafe assembly tests passed 4/4. No upstream handoff exists yet, so the builder was not run and no Pre-Test dataset was generated.
- After adding the handoff validator/builder and CLI import fix, the full suite passed `110/110` (20 LightGBM deprecation warnings); `git diff --check` is clean. No external handoff was present, so no Pre-Test dataset or research metrics were produced.
