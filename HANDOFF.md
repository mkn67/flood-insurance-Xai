# HANDOFF — Current Session Snapshot

- **Updated:** `2026-12-18`
- **Active milestone:** S3.3 SHAP 20-seed Validation run and S3.4 audit completed; S4.1 Validation-only ranking prototype generated. Formal RQ2 is inconclusive because registered CQR baseline is absent; RQ1 rolling-origin is incomplete.
- **Next:** Implement registered V2 CQR and three RQ1 rolling-origin folds; rerun S3.4 against CQR. Keep Test locked until all Gate 3 release conditions are documented.
- **Test lockbox:** Still locked. Do not read, fit, tune, or evaluate Test until Sprint 4.

## Current verified state

- Master: `output/data/flood_master_clean.parquet`, 477,632 × 72; current SHA-256 `7091513869F29318C3E995A72D725911286C757EF6E708FF9C1186B27B9DD282`.
- Non-test split counts: Train 270,938; Validation 24,406; Calibration 82,094. Current local reruns used only these allowed splits.
- S2.1: train-only `Q90_train = $189,467.40` and county tiers/index generated.
- S2.2: saved M0 predictions/coefficients remain in `output/phase2_models/`; current S2.4 rerun verified M0 IDs and target values against the current master. M0 was not refit on 2026-12-17.
- S2.3: M1/M2 retrained; seed 42, `num_leaves=15`, best iterations 78/111, validation WAPE 0.788008/0.787292. Separate +ICC/DR sensitivity branches completed.
- S2.4: validation comparison regenerated for M0–M2, including WAPE, Serious MAE, implementation-defined SER, tier/year/event groups and Cliff's Delta. Full metrics and interpretation are in [`Sprint 2 Log`](./docs/sprint2/SPRINT_2_LOG.md).
- S2.5: 244,984 year-block OOF residuals and 24,406 finite positive validation sigma predictions generated. Relative Width remains an uncalibrated diagnostic; no conformal interval was fitted.
- Sprint 2 artifacts are gitignored under `output/phase2_models/`; hashes and sizes are in [`artifact manifest`](./docs/sprint2/ARTIFACT_MANIFEST.md). Replay steps are in [`runbook`](./docs/sprint2/RUNBOOK_S2_3_S2_5.md).

## Important interpretation

- Serious Error Rate is a project implementation choice, not a metric formula in frozen SPEC v5.2: among `y >= Q90_train`, count `abs(pred-y)/y > 0.50`. Do not call it Serious Share Error.
- OOF sigma estimates absolute log-error scale and is not calibrated uncertainty. OOF fold settings reuse M2 iteration count chosen on Validation, so configuration selection is not fully independent.
- The frozen SPEC does not specify numeric superiority margins for RQ1–RQ3. Gate 2 locks the endpoints and decision rules from SPEC without inventing post-result margins.
- Sprint 3 prior calibration coverage/CI results remain invalid as independent RQ1 evidence. S3.3 ran on all 24,406 Validation rows with 20 seeds; SHAP_bg used a balanced 90-row Validation sample because the M2 model has categorical splits. S3.4 did not support retaining SHAP; formal RQ2 remains inconclusive without V2 CQR. See Sprint 3 log for metrics and artifacts.
- S4.1 created an uncapped-width-only Validation ranking (`w=0`) as a prototype; this is not the Test lock configuration. S4.2 did not run. Test remains unopened.
