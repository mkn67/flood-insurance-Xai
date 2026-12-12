# AGENTS.md — Repository Rules for AI Coding Agents (Codex, Claude Code, Antigravity, Cursor)

> **Read this file and `HANDOFF.md` (+ the active `docs/sprint*/SPRINT_*_LOG.md`) BEFORE editing or running anything. Read `SPEC.md` when the task involves modeling, conformal, SHAP, metrics, or scientific design, and `docs/PROJECT_LOG.md` when historical decisions are needed.**
> This repository implements **Conditional Loss Severity Forecasting and Model Reliability Auditing for Flood Insurance Underwriting** (`SPEC.md` v5.2 FROZEN, 5-Sprint plan in `document/Ke_hoach_Flood_Insurance_v4.2.docx`).

---

## 1. Repository Layout — DO NOT Break or Reorganize

```text
flood/
├── AGENTS.md                   # Canonical rules for all AI coding assistants (this file)
├── CLAUDE.md                   # Short Claude entry point (imports AGENTS.md + env commands)
├── HANDOFF.md                  # Current session snapshot, latest results, issues & next task
├── SPEC.md                     # FROZEN v5.2 technical specification (do not alter without team sign-off)
├── README.md                   # Project overview & Local/Colab quickstart
├── requirements.txt            # Locked Python dependencies (numpy<2.2.0)
├── .gitignore                  # Ignores dataset/, output/, .venv/, *.parquet, *.csv, *.pkl, *.joblib
├── dataset/                    # READ-ONLY raw data (~1.7 GB). NEVER modify, move, or commit.
├── document/                   # Reference kickoff docs (.docx/.pptx). Do not overwrite.
├── docs/                       # Sprint logs & audit reports (tracked in Git)
│   ├── PROJECT_LOG.md          # Master index across Sprints 1–5
│   ├── Ke_hoach_Flood_Insurance_v4.2.docx
│   ├── Ke_hoach_Flood_Insurance_v4.1.docx
│   ├── sprint1/                # Sprint 1 COMPLETE (01_STATE_AND_DATA_AUDIT.md, SPRINT_1_LOG.md)
│   ├── sprint2/                # SPRINT_2_LOG.md (update as Sprint 2 progresses)
│   ├── sprint3/                # SPRINT_3_LOG.md
│   ├── sprint 4/               # SPRINT_4_LOG.md (note existing folder name has a space)
│   └── sprint 5/               # SPRINT_5_LOG.md (note existing folder name has a space)
├── notebook/                   # Jupyter notebooks (must work on BOTH Local & Google Colab)
│   └── task1.ipynb             # Sprint 1 Gate 1 & 3-source DuckDB ETL
├── scripts/                    # Reproducible Python modules (imported by notebooks or CLI)
│   └── phase1_gate1_etl.py     # Sprint 1 DuckDB ETL (LOCKED — do not break its outputs)
└── output/                     # Generated artifacts (ignored by Git) — MUST stay organized by phase:
    ├── data/                   # Clean datasets (e.g., flood_master_clean.parquet)
    ├── phase1_gate1/{tables,figures}/
    ├── phase2_models/{models,predictions,tables,figures}/
    ├── phase3_conformal_shap/{tables,figures}/
    └── phase4_selective/{demo_ready,tables,figures}/
```

### Strict Structural Rules
1. **Never rename or merge existing folders** (including `docs/sprint 4/` and `docs/sprint 5/`), and never dump loose scripts, `.csv`, `.parquet`, or `.png` files into the repo root or directly into `output/`.
2. **Sprint 1 is DONE & LOCKED:** Reuse `output/data/flood_master_clean.parquet` (477,632 rows × 72 cols) as the single source of truth for Sprints 2–4. Do not re-invent another ETL or alter `scripts/phase1_gate1_etl.py` unless fixing a verified bug.
3. **Script + Notebook Parity:** Put reusable, deterministic logic in `scripts/` (e.g., `scripts/phase2_models.py`) and keep `notebook/task*.ipynb` clean, importing from `scripts/` and supporting both Local and Google Colab (`"google.colab" in sys.modules`).
4. **Update Sprint Logs:** After completing a task in Sprint $k$, update the corresponding `docs/sprint*/SPRINT_*_LOG.md` and `docs/PROJECT_LOG.md`. Never fabricate metrics—only write numbers observed from actual script output.

---

## 2. Scientific & Anti-Leakage Guardrails (CRITICAL)

Violating any rule below invalidates the entire study:

1. **Zero Post-Loss Leakage:**
   - NEVER use post-event or current-snapshot columns as model features `X`: `waterDepth`, `buildingDamageAmount`, `contentsDamageAmount`, `causeOfDamage`, `floodWaterDuration`, `netBuildingPaymentAmount`, `netContentsPaymentAmount`, `netIccPaymentAmount`, `amountPaidOn*`, `asOfDate`, `floodZoneCurrent`, `nfipCommunityNumberCurrent`, `nonPaymentReason*`.
   - `eval_flood_event` (`floodEvent`) is **evaluation-only metadata** — NEVER pass it into training features `X`.
   - Never pass CPI-U values as a model feature.
2. **4-Way Temporal Split (`split_4way` column in `flood_master_clean.parquet` — Phương án 1):**
   - `train` (`2015–2019`, 270,938 rows): Fit `M0 GLM`, `M1/M2/M3 LightGBM`, `Proxy Density Tier`, `Q90_train`, imputers, and OOF $\hat{\sigma}(x)$ **ONLY on `train`**.
   - `validation` (`2020`, 24,406 rows): Tune LightGBM, early stopping, Duan's smearing check, select $\lambda, \gamma, \tau$, and run **RQ2 SHAP audit (20+ seeds)** ONLY here.
   - `calibration` (`2021–2022`, 82,094 rows): Fit Conformal quantiles (`Pooled`, `Mondrian`, `Time-Weighted`) ONLY here. Never tune model hyperparameters on `calibration`.
   - `test` (`2023–2024-12-01`, 100,194 rows): **LOCKBOX.** Do NOT read, tune on, or evaluate `split_4way == 'test'` during Sprint 2 or Sprint 3. `test` is opened **exactly once** in Sprint 4.
3. **Known Data Quirks (already verified in Gate 1):**
   - **Elevation / CRS missingness (`52%–86%` `NULL`):** Natural NFIP behavior. For `M0 GLM`, **impute + add `is_missing_*` indicator flags** — NEVER `dropna()`.
   - **Zero-limit edge case:** `7` positive claims (`6` train, `1` calibration) have `total_limit_real_2020 == 0`. When capping Conformal upper bounds at policy limit, apply the cap **only when `total_limit_real_2020 > 0`**.
   - **NOAA CSV parsing:** If reading `dataset/noaa_storm_events/*.csv.gz` via DuckDB, always pass `union_by_name=true, strict_mode=false` (1997 file has unescaped quotes).
   - **OpenFEMA `net*PaymentAmount`:** Uses `0.0` instead of `NULL`; maturity cutoff `dateOfLoss <= 2024-12-05` ($\Delta_{\text{mat}} = 180$ days) is already applied in `flood_master_clean.parquet`.

---

## 3. Environment, Commands & Git Hygiene

- **Python Environment:** Use Python `3.10–3.12` (`.venv/bin/python` locally). Avoid Python `3.15+` due to `numpy<2.2.0` constraints in `requirements.txt`.
- **Reproducibility:** Pin random seeds (e.g., `SEED = 42`), sort DataFrames/Parquet deterministically, and never depend on unordered dict/file iteration.
- **Git Safety:** Never `git add -f` anything inside `dataset/`, `output/`, `.venv/`, or `.github/modernize/.runtime/`. Never commit tokens or credentials.
- **Before Reporting Done:** Run the modified script/notebook or `pytest` check locally and report only verified outputs and file paths.
