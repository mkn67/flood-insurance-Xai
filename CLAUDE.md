@AGENTS.md

# Claude Code Instructions

If `@AGENTS.md` was not automatically expanded by your client, read `AGENTS.md` first.

## Session Boot Order
1. Read `AGENTS.md` (invariant rules) and `HANDOFF.md` (current snapshot & next task).
2. Read the active sprint log (`docs/sprint*/SPRINT_*_LOG.md`).
3. Read `SPEC.md` **only** when the task involves modeling, conformal, SHAP, metrics, or scientific design.

## Environment & Commands
- Python: `.venv/bin/python` (Python 3.12, `numpy < 2.2.0`; do not use system `python3` if >= 3.15).
- Verify ETL (only if modifying ETL; Sprint 1 output is locked): `.venv/bin/python scripts/phase1_gate1_etl.py`
- Run tests (once `tests/` is added): `.venv/bin/python -m pytest -q` *(install `pytest` into `.venv` first, or use `.venv/bin/python -m unittest`)*.
