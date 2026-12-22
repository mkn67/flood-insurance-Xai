# HANDOFF — Current Session Snapshot

- **Updated:** `2026-12-22`
- **Active milestone:** **Sprint 1–4 & Phase 5 Final Test COMPLETE (`v1.0-pretest-freeze`). Sprint 5 technical draft & synthetic preview complete — owner/QA approval and official pilot pending.**
- **Test lockbox:** `output/data/flood_test_lockbox.parquet` (`100,194` rows, `2023–2024-12-05`) is **OPENED & LOCKED** (one-shot completed; `run_final_test.py` refuses overwrite).

## Final Test Headlines (`2023–2024-12-05`, `100,194` rows, `Helene=51,502`, `Milton=16,026`)

- **Model Ladder:** `M0` WAPE `0.8275`, `M1` `0.8155`, `M2` `0.8165`, **`M3` `0.8107` (best, MAE `$59,906`, Serious MAE `$262,721`)**.
- **Uncertainty Ladder:** `V0` cov `0.8644` (Sparse `0.9263`), `V1` `0.8688` (best cell dev `0.0206`), **`V2 CQR` `0.9187`**, `V3` `0.9222`, `V4 ACI` `0.8172` (Sparse `0.8878`). Dropping Helene restores `V4 ACI` to **`90.84%`** (both dropped: **`91.72%`**).
- **RQ1 primary (`V4 - V0` Sparse, 650 counties):** **`-0.038493`**, 95% CI **`[-0.052803, -0.026675]`**, Holm `p = 5.80e-09`.
- **RQ2 (`SHAP_model`):** Closed negative pre-Test (`retain_shap_in_routing = false`, `w = 0.0`).
- **RQ3 primary (`CQR USD-width - Predicted-Loss` at 80%, `Serious Share Error`, 1,303 counties):** **`-0.133788`** (`0.3522` vs `0.4860`), 95% CI **`[-0.191523, -0.064808]`**; WAPE diff **`-0.025473`**, 95% CI **`[-0.036357, -0.014805]`**. Robust under LOEO: `drop_helene=-0.1215`, `drop_milton=-0.1516`, `drop_both=-0.1350`.
- **Fixed-`tau` safety brake (`tau_width_80 = $149,729`):** observed automation dropped to **`26.87%`** on 2023–2024 (escalating 73.13% of claims, Serious Escalation Recall **`97.48%`**, `SSE = 0.0194`).
- **SVI Fairness Audit:** Test coverage `Q1 91.83%`, `Q2 93.97%`, `Q3 89.62%`, `Q4 92.05%`.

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

## Sprint 5 (Pilot Underwriting-Assist)

- **Status:** S5.1–S5.4 technical implementation & synthetic-preview evaluation complete (`PreviewOnly`, inference **disabled**, `approval_status: pending`). Official pilot, independent QA sign-off, owner/security approvals, and acceptance thresholds remain **PENDING**.
- **Test evidence:** Latest full S5 suite on macOS/Python 3.12.16: **277 passed, 1 skipped, 0 failed** (S5.2 86, S5.3 81, S5.4 108, QA preview 2 passed + 1 skipped). Native Windows runtime now works via owner-only NTFS ACLs (`scripts/phase5_file_perms.py`, preserving POSIX `os.fchmod` unchanged); end-to-end Windows smoke test for S5.2/S5.3 log + S5.4 replay + `go_no_go_report.md` passed.
- **Cloud smoke URLs (synthetic-only):** S5.3 `https://flood-insurance-audit.streamlit.app`, S5.4 `https://flood-insurance-replay.streamlit.app` (minimal startup/smoke evidence only).
- **2026-12-22 audit fixes:** Fixed case-sensitive `forbidden_target_field` check in `scripts/phase5_pilot_contract.py` (+ regression test), removed 5 duplicate entries in `KNOWN_ERROR_CODES` in `scripts/phase5_pilot_service.py`, added cross-platform POSIX/Windows-ACL permission helper `scripts/phase5_file_perms.py`, and cleaned up Sprint 5 log structure/stale references.

## Next step

- Complete owner/QA sign-off (cohort, privacy/security/retention, acceptance thresholds, manifest approval) and run an isolated official S5.4 replay on a POSIX environment (macOS/Linux/WSL2) — or proceed to **Sprint 6** under separately approved scope. Do **not** open or reuse `flood_test_lockbox.parquet` in Sprint 5.
