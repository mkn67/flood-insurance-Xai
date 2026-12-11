# HANDOFF.md — Current Session Snapshot

- **Updated:** `2026-12-11`
- **Branch / HEAD:** `main` @ `ee6885b`
- **Active Sprint:** Sprint 1 wrap-up → **Sprint 2** ([`docs/sprint2/SPRINT_2_LOG.md`](./docs/sprint2/SPRINT_2_LOG.md))
- **Test Split (`2023–2024-12-05`):** **LOCKED** (Sprint 4 only — do not read or evaluate)

---

## Current State & Latest Verified Run

- **Sprint 1 ETL & Gate 1 (`scripts/phase1_gate1_etl.py`, `notebook/task1.ipynb`):** Passed locally on `.venv` (Python 3.12).
  - Clean SSOT dataset: `output/data/flood_master_clean.parquet` (**477,632 rows × 72 cols**, ~39 MB ZSTD).
  - Split counts (`split_4way`): `train` `270,938` | `validation` `24,406` | `calibration` `82,094` | `test` `100,194`.
  - Gate 1 outputs: `docs/sprint1/01_STATE_AND_DATA_AUDIT.md`, 14 CSVs (`output/phase1_gate1/tables/`), 3 PNGs (`output/phase1_gate1/figures/`).
- **Sprints 2–5:** Not started.

---

## Open Issues / Gaps

1. `configs/config.yaml` and `configs/svi_release.yaml` not extracted yet (SVI 2014/2016 ATSDR dates currently hardcoded in `scripts/phase1_gate1_etl.py`).
2. `tests/` suite not created yet (required tests listed in `SPEC.md` §11; `pytest` is also not installed in `.venv` yet).
3. `S1.4` optional: 2 extra 300-DPI slide charts (payment limit-cap distribution & annual hurricane share).

---

## Next Task (Start Here)

1. Finish Sprint 1 packaging (`configs/config.yaml`, `configs/svi_release.yaml`, and starter `tests/test_no_leakage.py`, `tests/test_split_integrity.py`, `tests/test_svi_asof.py`) **or** start **Sprint 2 (`S2.1`–`S2.2`)** in `scripts/phase2_models.py`:
   - Fit `county_tier` + `Q90_train` on `train` only.
   - Build `M0` (Gamma GLM log-link + `is_missing_*` flags) and log predictions on `validation` & `calibration`.
2. After completion, run smallest relevant verification, update `HANDOFF.md` + `docs/sprint2/SPRINT_2_LOG.md` (or `SPRINT_1_LOG.md`), and summarize changed files.

---

## Session Note (User Additions)

- *(Optional: note active model-improvement experiment or latest findings before switching sessions.)*
