# PROJECT_LOG.md — Nhật ký Tổng hợp Dự án Flood Insurance XAI

**Repository:** `https://github.com/mkn67/flood-insurance-Xai.git` (`main`)  
**Kế hoạch & Đặc tả:** [`Ke_hoach_Flood_Insurance_v4.2.docx`](../document/Ke_hoach_Flood_Insurance_v4.2.docx) *(bản đồng bộ khoa học v5.2)* · [`SPEC.md`](../SPEC.md) · [`AGENTS.md`](../AGENTS.md)  
**Cập nhật lần cuối:** 2026-12-13

---

## Mục lục Log theo 5 Sprint

| Sprint | Trọng tâm & Gate | Trạng thái | File Log chi tiết |
|---|---|---|---|
| **Sprint 1 (Tuần 1)** | Gate 1 Audit, DuckDB ETL 3 nguồn, EDA, Anti-Leakage & Chốt mốc 4 tập | **Hoàn tất 100% (Locked)** *(9/9 pytest passed)* | [`docs/sprint1/SPRINT_1_LOG.md`](./sprint1/SPRINT_1_LOG.md) · [`01_STATE_AND_DATA_AUDIT.md`](./sprint1/01_STATE_AND_DATA_AUDIT.md) |
| **Sprint 2 (Tuần 2)** | Gate 2 — Chia 4 tập, Gamma GLM (`M0`) vs LightGBM (`M1/M2`), Chỉ số tin cậy | *Chưa bắt đầu* | [`docs/sprint2/SPRINT_2_LOG.md`](./sprint2/SPRINT_2_LOG.md) |
| **Sprint 3 (Tuần 3)** | Gate 3 — Conformal 3 nhánh (`RQ1`) & SHAP 20 seed (`RQ2`) | *Chưa bắt đầu* | [`docs/sprint3/SPRINT_3_LOG.md`](./sprint3/SPRINT_3_LOG.md) |
| **Sprint 4 (Tuần 4)** | Gate 4 — Risk–Coverage 60–85% (`RQ3`), Ablation & Streamlit Demo | *Chưa bắt đầu* | [`docs/sprint 4/SPRINT_4_LOG.md`](./sprint%204/SPRINT_4_LOG.md) |
| **Sprint 5 (Tuần 5)** | Gate 5 — Kiểm thử tái lập, Báo cáo PDF, Slide & Phản biện | *Chưa bắt đầu* | [`docs/sprint 5/SPRINT_5_LOG.md`](./sprint%205/SPRINT_5_LOG.md) |

---

## Mốc Git đã ghi nhận
- `e15082a` — `chore: initial project setup`
- `90df68d` — `docs: add README for Flood Insurance XAI project`
- `ee6885b` — `plan and spec.md changes` (đồng bộ kế hoạch `v4.2` & `SPEC.md` `v5.2 FROZEN`)
- `0f608dc` — `feat(sprint1): lock config.yaml, add anti-leakage pytest and update SPRINT_1_LOG`
- `b8e0dad` / `44530ac` — `scripts/phase1_eda.py` & `notebook/task1_eda.ipynb`
- **Mốc khóa sau Gate 1 (`v5.2`):** 4-way split Phương án 1 (`Train 2015–2019`: `270,938` | `Val 2020`: `24,406` | `Cal 2021–2022`: `82,094` | `Test 2023–2024-12-05`: `100,194`), CDC SVI Release-Aligned + CT 2022→2020 fallback (**99.89%**), NOAA Phương án B (`CZ_TYPE='C'` hạt `99.87%` + `CZ_TYPE='Z'` bang `99.89%`), Parquet `477,632 × 72` cột, `9/9` `pytest` passed.
