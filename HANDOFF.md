# HANDOFF.md — Current Session Snapshot

- **Updated:** `2026-12-13`
- **Branch / HEAD:** `main` @ `44530ac` *(plus verified Sprint 1 fixes pending commit)*
- **Active Sprint:** Sprint 1 **LOCKED (100% Verified)** → **Sprint 2** ([`docs/sprint2/SPRINT_2_LOG.md`](./docs/sprint2/SPRINT_2_LOG.md))
- **Test Split (`2023–2024-12-05`):** **LOCKED** (Sprint 4 only — do not read or evaluate)

---

## Current State & Latest Verified Run

- **Sprint 1 ETL, Audit, EDA & Tests:** Verified end-to-end on `.venv` (Python 3.12) with zero warnings.
  - Clean SSOT dataset: `output/data/flood_master_clean.parquet` (**477,632 rows × 72 cols**, ~40.5 MB ZSTD).
  - Configs locked: [`configs/config.yaml`](./configs/config.yaml) (`50` allowed `X` features, `16` metadata/IDs, `6` targets, `SEED = 42`, `N_min = 200`) & [`configs/svi_release.yaml`](./configs/svi_release.yaml) (ATSDR dates + CT 2022→2020 fallback; overall SVI match **99.89%**, 0 unmatched CT claims).
  - Split counts (`split_4way`): `train` `270,938` | `validation` `24,406` | `calibration` `82,094` | `test` `100,194`.
  - EDA (`train` + `validation`, `295,344` rows): [`scripts/phase1_eda.py`](./scripts/phase1_eda.py) & [`notebook/task1_eda.ipynb`](./notebook/task1_eda.ipynb) passed with 0 `FutureWarning`s; 3 `eda_*.png` figures at **300 DPI** + 5 CSVs in `output/phase1_gate1/`.
  - Tests: `.venv/bin/python -m pytest tests/ -v -W error::FutureWarning` → **`9 passed in 0.55s`** (`test_no_leakage.py`, `test_temporal.py`, `test_split_integrity.py`, `test_svi_asof.py`, `test_limit_touch_and_dr.py`).
- **Sprints 2–5:** Not started.

---

## Open Issues / Gaps

1. Commit local Sprint 1 audit fixes (`configs/svi_release.yaml`, `scripts/`, `notebook/`, `tests/`, `docs/`, `AGENTS.md`, `CLAUDE.md`, `HANDOFF.md`, `requirements.txt`, `.gitignore`).
2. `S1.4` slide extras: `eda_02` covers policy-limit scatter & top storms (`2015–2020`) and `eda_03` covers tier loss/SVI, which may already suffice; only split into standalone charts if presentation slides require separate panels.
3. Colab sync: `output/data/flood_master_clean.parquet` is gitignored, so Sprint 2 Colab runs must copy it from Google Drive (`flood insurance` or `flood` folder) as done in `task1_eda.ipynb`.

---

## Next Task (Start Here)

1. Start **Sprint 2 (`S2.1`–`S2.5`)** in `scripts/phase2_models.py` + Colab/Local `notebook/task2.ipynb`:
   - `S2.1`: Fit `county_tier` (`Sparse/Moderate/Dense`) & `Q90_train` on `train` only.
   - `S2.2`: Train `M0` (Gamma GLM log-link + `is_missing_*` flags; + OLS `log(1+L)` aux) and save `validation` & `calibration` predictions.
   - `S2.3–S2.5`: Train `M1`/`M2` LightGBM (tune/early-stop on `validation` only), score `WAPE` / `Serious MAE` / `Serious Error Rate`, and build OOF $\hat{\sigma}(x)$ / CQR reliability score.
2. After completion, run smallest relevant verification, update `HANDOFF.md` + `docs/sprint2/SPRINT_2_LOG.md`, and summarize changed files.
