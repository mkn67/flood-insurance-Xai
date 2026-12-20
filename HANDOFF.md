# HANDOFF — Current Session Snapshot

- **Updated:** `2026-12-20`
- **Active milestone:** **Phase 0–4 COMPLETE (Pre-Test)**. The Calibration 2022 mixed row-group blocker and all 6 Sprint 3–4 bugs are fixed. Gate 2 & Gate 3 are complete on physically Test-free Pre-Test data (`377,438` rows). **Phase 5 (Final Test Lockbox) remains UNOPENED awaiting pre-registration & team sign-off.**
- **Test lockbox:** `output/data/flood_test_lockbox.parquet` (`100,194` rows, SHA-256 `1C3FA104D76065BD149BF2E534B83E1CFCC622D76980A694AD5EDF352AC4142F`) has **never been opened** since physical separation. Historical inadvertent access from prior mixed-master reads remains disclosed in Sprint 1–3 logs.

## Current verified state (all from `output/data/flood_master_pretest.parquet`)

- **Pre-Test SSOT:** `output/data/flood_master_pretest.parquet`, `377,438` rows (`train=270,938`, `validation=24,406`, `calibration=82,094`), SHA-256 `A857A5B47BC21BEF70E09E849CEB0239AA2545386C3A4E80358C6B60BF2E43C5`, 0 Test rows in footer metadata.
- **Sprint 2 (Gate 2 COMPLETE, manifest 38/38 matched):**
  - Old `output/phase2_models/` archived at `output/phase2_models.archive_20261217/`.
  - `S2.1`: `Q90_train = $189,467.40`; Dense 113, Moderate 1,016, Sparse 1,150 counties.
  - `S2.2`: M0 Gamma GLM + OLS log1p (`smearing=2.13654151`); Validation WAPE `1.362386`, MAE `$51,708.79`, Serious MAE `$205,561.14`, SER `0.756757` (`504/666`).
  - `S2.3`: M1 WAPE `0.788008` (`num_leaves=15`, `iter=78`); M2 WAPE `0.787292` (`num_leaves=15`, `iter=111`); +ICC and DR sensitivities verified.
  - **`M3` (Jensen-safe OLS `log1p` + LightGBM residual, SPEC §4 Option 1):** Validation WAPE **`0.786548`**, MAE **`$29,853.10`**, Serious MAE **`$267,012.63`**, SER **`0.986486`** (`657/666`) — best model on Validation!
  - **SPEC §11 Sensitivities:** Drop Harvey from Train → Validation WAPE `0.788502`; RCBAP (`policyCount > 1`, `n=565`) WAPE `0.874426` vs single-policy (`n=23,841`) `0.782920`.
  - `S2.5`: `244,984` OOF residuals, `24,406` finite positive Validation `sigma_log`, 0 near-constant tiers.
- **Sprint 3 (Gate 3 COMPLETE):**
  - Fixed **BUG #1** (`np.expm1()` missing in `_predict_sigma_log`), **BUG #2** (`"Pooled_V1"` typo in `_summarize_intervals`), **BUG #3** (per-claim ACI update → daily batch update per tier; legacy `S3.2` ACI `V4` jumped from `80.11%` to `87.75%`, Sparse `90.88%`).
  - **3-Fold Rolling-Origin `V0–V4` (`135,521` causal dev rows, `scripts/phase3_rolling_origin.py`):**
    - Locked `V3 half_life_days = 730.0`, `V4 gamma = 0.02`; **`ACI(gamma=0) == V2` verified identically**.
    - Overall / Sparse / mean `|cell_dev|` / mean width: `V0` `0.8890 / 0.9061 / 0.0174 / $162,966`; `V1` `0.8908 / 0.9037 / 0.0214 / $164,084`; `V2 (CQR)` `0.8599 / 0.8963 / 0.0293 / $147,373`; `V3` `0.8592 / 0.8964 / 0.0299 / $147,128`; `V4` `0.8914 / 0.8878 / 0.0279 / $168,744` (fallback `0.0%`).
    - Primary RQ1 contrast (`V4 - V0` at Sparse, `28,813` rows, `1,256` counties): **`-0.018290`**, 95% CI **`[-0.024995, -0.012523]`**, Holm `p = 1.25e-09`.
    - Final pre-Test Conformal bundle fit on full Train + Calibration (`82,094` rows) + drop-Hurricane-Ian Calibration sensitivity saved in `output/phase3_conformal_shap/models/final_conformal_bundle_pretest.joblib`.
  - **Causal `S3.4` Formal RQ2 (`Fold 2 Dev 2020 V2 Mondrian CQR`, zero future leakage):**
    - `SHAP_model` partial Spearman `-0.0765` vs ensemble variance `+0.1409`.
    - 5-fold GroupKFold (within-fold ranking) chose `w = 0.0` on all 5 folds (`pAURC_WAPE = 0.7675`, `pAURC_SeriousShareError = 0.1884`).
    - **Formal RQ2 conclusion:** **`negative_drop_shap_from_routing`** (`retain_shap_in_routing = false`, `locked_w_for_s4_1 = 0.0`).
- **Sprint 4 Pre-Test (`S4.1–S4.4` COMPLETE on Pre-Test):**
  - Fixed **BUG #6** (`Serious Share Error` added to `county_bootstrap_primary_contrast` & `pAURC_SeriousShareError` + index reset safety).
  - Primary RQ3 contrast at 80% (`CQR USD-width - Predicted-Loss`, **`Serious Share Error`**):
    - Validation 2020 (`1,033` counties): **`-0.118403`**, 95% CI **`[-0.238847, -0.033842]`** (WAPE CI `[-0.040496, -0.017301]`).
    - Calibration 2021–2022 (`1,255` counties): **`-0.122609`**, 95% CI **`[-0.154214, -0.083933]`** (WAPE CI `[-0.036168, -0.021297]`).
  - Fixed-`tau` locked on Validation 2020 (`tau_width_80 = $149,728.90`) observed **`69.33%`** automation on Calibration 2021–2022 (`Serious Share Error = 0.2000`, `Serious Escalation Recall = 69.95%`).
  - SVI quartile fairness audit (`SPEC.md` §11): Calibration coverage ranges `75.29%` (`Q3_HighMid`) to `89.23%` (`Q4_Highest`) → keep SVI strictly for audit, NOT routing.
  - S4.3 demo bundle exported: `output/phase4_selective/demo_ready/` (`166,678` bytes << 10 MB; `M0–M3`, `V0–V4`, 36 Risk–Coverage rows, 20 Conformal Coverage rows, 2,000 sampled claims). Streamlit `AppTest` PASSED.
- **Verification:** **`pytest tests/` = `120 passed, 20 warnings in 16.71s`** (includes all 4 newly added mandatory `SPEC.md` §11 tests: `test_fit_scope.py`, `test_coverage_sanity.py`, `test_rank_no_cap_artifact.py`, `test_fair_routing_svi.py`).

## Next step

- **Phase 5 (only after explicit team sign-off):** Write pre-registration freeze (`docs/sprint 4/PRE_REGISTRATION_FINAL_TEST.md`), create git tag `v1.0-pretest-freeze`, and run single script `scripts/run_final_test.py` exactly once on `output/data/flood_test_lockbox.parquet` (including Leave-One-Event-Out for Helene and Milton).
