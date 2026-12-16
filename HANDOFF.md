# HANDOFF.md — Current Session Snapshot

- **Updated:** `2026-12-16`
- **Verified M0 commit:** `feat/s2-2-m0` @ `bbba0c5`
- **Active Sprint:** Sprint 2. S2.1/S2.2, S2.3 M1/M2 and +ICC/Building Damage Ratio sensitivity, S2.4 metrics including the implementation-defined Serious Error Rate, and S2.5 OOF sigma are implemented. Team review remains ([Sprint 2 Log](./docs/sprint2/SPRINT_2_LOG.md)).
- **Test Split (`2023–2024-12-05`):** **LOCKED** (Sprint 4 only — do not read or evaluate)

---

## Current State & Latest Verified Run

- **Sprint 1 ETL, Audit, EDA & Tests:** Latest local rerun on `.venv` Python 3.12.10 (`DuckDB 2.0.1`, `pandas 3.1.2`, `NumPy 2.1.3`): `notebook/task1.ipynb` executed 11/11 code cells and `notebook/task1_eda.ipynb` 3/3, with no cell errors. Nbconvert emitted startup-only notebook-ID and Windows Proactor/pyzmq warnings; notebook cells produced no stderr.
  - Clean SSOT dataset: `output/data/flood_master_clean.parquet` (**477,632 rows × 72 cols**, ~40.5 MB ZSTD).
  - Configs locked: [`configs/config.yaml`](./configs/config.yaml) (`50` allowed `X` features, `16` metadata/IDs, `6` targets, `SEED = 42`, `N_min = 200`) & [`configs/svi_release.yaml`](./configs/svi_release.yaml) (ATSDR dates + CT 2022→2020 fallback; overall SVI match **99.89%**, 0 unmatched CT claims).
  - Split counts (`split_4way`): `train` `270,938` | `validation` `24,406` | `calibration` `82,094` | `test` `100,194`.
  - EDA (`train` + `validation`, `295,344` rows): [`scripts/phase1_eda.py`](./scripts/phase1_eda.py) & [`notebook/task1_eda.ipynb`](./notebook/task1_eda.ipynb) passed with 0 `FutureWarning`s; 3 `eda_*.png` figures at **300 DPI** + 5 CSVs in `output/phase1_gate1/`.
  - S2.1 verified: `Q90_train = 189,467.40` USD 2020; train-only density cutoffs P50 `0.00041182627794841874` and P95 `0.008267698118714275`; county tiers Dense `113`, Moderate `1,016`, Sparse `1,150`; unseen counties fall back to Sparse. `split_index.parquet` has train/validation/calibration only (`377,438` IDs); Test remains unopened. Artifacts: `output/phase2_models/tables/`.
  - Latest generated outputs: 14 Gate 1 CSVs, 5 EDA CSVs, 3 Gate 1 PNGs, 3 EDA PNGs (verified at approximately 300 DPI), and the 40.5 MB clean parquet.
  - Tests: `.venv/bin/python -m pytest tests/ -v -W error::FutureWarning` → **`9 passed in 0.55s`** (`test_no_leakage.py`, `test_temporal.py`, `test_split_integrity.py`, `test_svi_asof.py`, `test_limit_touch_and_dr.py`).
- **S2.2 verified on Colab (2026-12-15).** Fitted Gamma GLM with a log link using L-BFGS and auxiliary OLS on `log(1+L)`, both on Train only. Saved 24,406 Validation predictions, 82,094 Calibration predictions, and one coefficient table with 61 terms per model in the [team Drive folder](https://drive.google.com/drive/folders/1VkH0wmExxfR9akMLiKtaR85JF8dSO9T7).
- **S2.5 OOF sigma log verified locally (2026-12-16).** Four expanding-year M2 folds produced 244,984 train OOF residuals for 2016–2019; 2015 has no OOF residual. Sigma was fit on these log-scale residuals and predicted for 24,406 validation IDs. All three county tiers have finite positive sigma with nonzero IQR. Artifacts and exact diagnostics are in [Sprint 2 Log](./docs/sprint2/SPRINT_2_LOG.md). Master SHA-256 `6F0D5B1929C08806AB0878BAEED9053534C4CD1B2E889C507C86E695376DE81F`. No conformal interval was fitted.
- **S2.3 sensitivity verified locally (2026-12-16).** Separate +ICC and Building Damage Ratio branches ran for M1/M2 with train fit and validation selection only. +ICC WAPE ratios: M1 `0.789354718453111`, M2 `0.7871485403910271`; DR MAE ratios: M1 `0.23287193471434386`, M2 `0.24165545914560685` on 24,093 eligible validation rows. Outputs are under `output/phase2_models/sensitivity/`; calibration and Test were not read. Main S2.3–S2.5 artifacts remain unchanged.
- The OOF fold configuration reuses M2 settings selected on validation; each train-row residual is out of fold, while configuration selection is not fully independent. Sigma estimates log-error scale and is not a calibrated standard deviation. Relative Width is an uncalibrated diagnostic proxy.
- Sprint 2 remains active. Sprints 3–5 have not started.

---

## Open Issues / Gaps

1. Review the verified S2.2 changes on `feat/s2-2-m0` before merging into `main`.
2. `S1.4` slide extras: `eda_02` covers policy-limit scatter & top storms (`2015–2020`) and `eda_03` covers tier loss/SVI, which may already suffice; only split into standalone charts if presentation slides require separate panels.
3. Colab sync: `output/data/flood_master_clean.parquet` is gitignored, so Sprint 2 Colab runs must copy it from Google Drive (`flood insurance` or `flood` folder) as done in `task1_eda.ipynb`.

---

## Next Task (Start Here)

1. Complete the open Sprint 2 items without changing frozen M1/M2 models:
   - `S2.3`: Sensitivity branches `+ICC` and Building Damage Ratio are implemented; share their separate artifacts through Drive and review results.
   - `S2.4`: Serious Error Rate is complete under the later project implementation choice `abs(pred-y)/y > 0.50` among `y >= Q90_train`. This definition was not in the frozen SPEC and is not Serious Share Error.
   - `S2.5`: OOF sigma is complete. Conformal calibration and final intervals belong to Sprint 3.
   - Keep Test unopened until Sprint 4.
2. After each task, run its script/notebook, update `HANDOFF.md` and the Sprint 2 log, and record only observed outputs.
