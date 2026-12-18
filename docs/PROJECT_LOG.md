# PROJECT_LOG.md — Nhật ký Tổng hợp Dự án Flood Insurance XAI

**Repository:** `https://github.com/mkn67/flood-insurance-Xai.git`
**Kế hoạch & đặc tả:** [`SPEC.md`](../SPEC.md) v5.2 FROZEN · [`AGENTS.md`](../AGENTS.md)
**Cập nhật lần cuối:** 2026-12-17

## Mục lục Sprint

| Sprint | Trọng tâm & Gate | Trạng thái | Log |
|---|---|---|---|
| Sprint 1 | Gate 1 — audit dữ liệu, ETL, EDA, anti-leakage | Hoàn tất, khóa | [`SPRINT_1_LOG.md`](./sprint1/SPRINT_1_LOG.md) |
| Sprint 2 | Gate 2 — split, M0/M1/M2, reliability, validation audit | **Hoàn tất triển khai và tái lập local; sẵn sàng review nhóm** | [`SPRINT_2_LOG.md`](./sprint2/SPRINT_2_LOG.md) |
| Sprint 3 | Gate 3 — conformal (RQ1) và SHAP (RQ2) | S3.3 chạy 20 seeds trên Validation; S3.4 chưa kết luận chính thức do thiếu CQR baseline; RQ1 rolling-origin còn thiếu | [`SPRINT_3_LOG.md`](./sprint3/SPRINT_3_LOG.md) |
| Sprint 4 | Gate 4 — risk–coverage (RQ3), ablation, demo | S4.1 Validation prototype only; Test chưa mở, S4.2 bị chặn bởi Gate 3 | [`SPRINT_4_LOG.md`](<./sprint 4/SPRINT_4_LOG.md>) |
| Sprint 5 | Gate 5 — tái lập, báo cáo, slide, phản biện | Chưa bắt đầu | [`SPRINT_5_LOG.md`](<./sprint 5/SPRINT_5_LOG.md>) |

## Mốc Git đã ghi nhận

- `e15082a` — `chore: initial project setup`
- `90df68d` — `docs: add README for Flood Insurance XAI project`
- `ee6885b` — đồng bộ kế hoạch v4.2 và SPEC v5.2 FROZEN
- `0f608dc` — khóa config và thêm kiểm tra anti-leakage
- `b8e0dad` / `44530ac` — EDA script và notebook Sprint 1
- `bbba0c5` — baseline M0 Sprint 2
- `2cab198`, `60b0220`, `304b367` — M1/M2, validation SER, sensitivity +ICC/DR

## Kết quả đã xác minh

- Gate 1 khóa master 477.632 × 72 và split 4 chiều: Train 270.938, Validation 24.406, Calibration 82.094, Test 100.194. Test chỉ được mở ở Sprint 4.
- Sprint 1 notebook rerun hoàn tất: 11/11 và 3/3 code cells; Gate 1 audit và EDA artifacts được sinh.
- Sprint 2 được chạy lại local ngày 2026-12-17 trên Python 3.12.16. Current master SHA-256: `7091513869F29318C3E995A72D725911286C757EF6E708FF9C1186B27B9DD282`.
- S2.1: `Q90_train = $189,467.40`, county tiers và split index chỉ dùng Train/non-test splits.
- S2.3: M1/M2 validation WAPE lần lượt `0.7880078012` và `0.7872921388`; sensitivity +ICC/DR chạy riêng, giữ nguyên model lõi.
- S2.4: M0–M2 metrics được tái tạo trên 24.406 validation IDs, kèm nhóm tier/năm/event, Serious Error Rate theo định nghĩa triển khai và Cliff's Delta. Xem log Sprint 2 để biết định nghĩa và giới hạn diễn giải.
- S2.5: 244.984 OOF residuals cho 2016–2019; 24.406 validation sigma dương/hữu hạn; cả ba tier không gần hằng số theo tiêu chí ghi trước.
- Gate 2 endpoint/decision rules cho RQ1–RQ3 được khóa theo SPEC v5.2. Không có numeric superiority margin trong SPEC nên không tự thêm margin sau khi xem kết quả.
- Manifest artifact local: [`ARTIFACT_MANIFEST.md`](./sprint2/ARTIFACT_MANIFEST.md). Hướng dẫn replay: [`RUNBOOK_S2_3_S2_5.md`](./sprint2/RUNBOOK_S2_3_S2_5.md).

**Test lockbox vẫn chưa được mở.**
