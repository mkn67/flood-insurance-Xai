# Sprint 2 local run guide

Run from the repository root with Python 3.12. The verified environment used Python 3.12.8, NumPy 2.1.3, pandas 3.1.2, PyArrow 26.0.1, DuckDB 2.0.1, PyYAML 6.0.5, SciPy 1.18.1, scikit-learn 1.10.0, LightGBM 4.7.0, statsmodels 0.15.0, matplotlib 3.11.2, seaborn 0.13.2, joblib 1.6.0 and pytest 9.2.0. Install from the repository `requirements.txt` in a separate `.venv` and use its Python executable directly.

Place the verified master at `output/data/flood_master_clean.parquet`. The master SHA-256 for the 2026-12-17 local rerun is `7091513869F29318C3E995A72D725911286C757EF6E708FF9C1186B27B9DD282`. S2.1 artifacts belong in `output/phase2_models/tables/`. Place the M0 validation and calibration predictions in `output/phase2_models/predictions/` for S2.4. Master and generated data/model files are gitignored; the artifact manifest records the local run outputs. See [artifact manifest](./ARTIFACT_MANIFEST.md).

PowerShell commands for a fresh output directory follow. Each runner refuses to overwrite its own existing outputs. Keep the existing frozen models and outputs when verifying a completed run.

The 2026-12-17 local Linux rerun used `.venv/bin/python` and ran these steps in order from the repository root:

```bash
.venv/bin/python -B -c 'from scripts.phase2_models import run_s2_1; print(run_s2_1())'
.venv/bin/python -B -c 'from scripts.phase2_models import run_s2_3; print(run_s2_3())'
.venv/bin/python -B -c 'from scripts.phase2_sensitivity import run_s2_3_sensitivity; print(run_s2_3_sensitivity())'
.venv/bin/python -B -c 'from scripts.phase2_validation_audit import run_s2_4, run_s2_4_cliffs; print(run_s2_4()); print(run_s2_4_cliffs())'
.venv/bin/python -B -c 'from scripts.phase2_sigma_oof import run_s2_5; print(run_s2_5())'
```

```powershell
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
& .\.venv\Scripts\python.exe -B -c 'from scripts.phase2_models import run_s2_1; print(run_s2_1())'
& .\.venv\Scripts\python.exe -B -c 'from scripts.phase2_models import run_s2_3; print(run_s2_3())'
& .\.venv\Scripts\python.exe -B -c 'from scripts.phase2_sensitivity import run_s2_3_sensitivity; print(run_s2_3_sensitivity())'
& .\.venv\Scripts\python.exe -B -c 'from scripts.phase2_validation_audit import run_s2_4; print(run_s2_4())'
& .\.venv\Scripts\python.exe -B -c 'from scripts.phase2_validation_audit import run_s2_4_cliffs; print(run_s2_4_cliffs())'
& .\.venv\Scripts\python.exe -B -c 'from scripts.phase2_sigma_oof import run_s2_5; print(run_s2_5())'
```

S2.3 reads train, validation and calibration, fits M1/M2 on train, selects the fixed search grid and early stopping on validation, then predicts calibration. S2.4 reads validation only. S2.5 reads train and validation only. Test stays locked until Sprint 4. S2.5 uses the M2 settings selected on validation and creates year-block OOF residuals for train rows from 2016–2019. Each row is predicted by a model that has not fitted that row, while configuration selection is not fully independent of validation.

S2.3 sensitivity runs separately in `output/phase2_models/sensitivity/`, reads only train and validation, and fits both M1 (33 features) and M2 (50 features) for each auxiliary target. +ICC is `total_net_loss_real_2020 = (netBuildingPaymentAmount + netContentsPaymentAmount + netIccPaymentAmount) * cpi_factor_2020` in USD 2020. It fits `log1p(target)` and inverts by `max(exp(pred_log) * train_smearing - 1, 0)` when validation selects smearing, or with factor 1 otherwise. It selects `num_leaves` 15/31 and smearing by validation WAPE. Building Damage Ratio is `netBuildingPaymentAmount / totalBuildingInsuranceCoverage` where building coverage is positive; missing target rows are excluded, and predictions are bounded below at zero. It selects `num_leaves` 15/31 by validation MAE on the ratio scale. Both branches use regression objective, seed 42, train-only preprocessing and validation-only early stopping. DR > 1 is reported separately; ICC USD error and DR ratio error are on different scales. Calibration is not read or predicted for these auxiliary branches. These choices fill details not fixed in the frozen SPEC; no auxiliary target or post-event field is a model feature.

The S2.5 `sigma_log` estimates the scale of absolute log residuals and is not a calibrated standard deviation. Relative Width is an uncalibrated diagnostic proxy, not a coverage-guaranteed interval or the ranking score. Conformal calibration and final intervals belong to Sprint 3.

S2.4 Serious Error Rate uses a **project implementation choice made after the frozen SPEC**. Serious means `y_usd >= Q90_train` from S2.1. An error counts when `abs(pred_usd-y_usd)/y_usd > 0.50`, in either direction. Exactly 50% does not count. SER is the error count divided by the Serious count; groups with no Serious claims have `NA`. The CSV column `ser_ratio` is a ratio from 0 to 1, with `n_serious_errors` and `n_serious` as numerator and denominator. The threshold is fixed and was not selected by comparing model outcomes. Metadata is saved at `output/phase2_models/tables/s2_4_ser_definition.json`.

To refresh an existing S2.4 table and figure, first copy both old files to a new directory under `output/phase2_models/backup/` and verify their hashes. Then pass that directory as `backup_dir` with `replace_existing=True` to `run_s2_4()`. The runner checks byte equality before replacing either file. On a fresh output directory, the default call above applies.

Four synthetic test files can be run together without reading the master or Test.

```powershell
& .\.venv\Scripts\python.exe -m pytest tests/test_s2_3_scaffold.py tests/test_s2_3_sensitivity.py tests/test_s2_4_validation_audit.py tests/test_s2_5_sigma_oof.py -q
```
