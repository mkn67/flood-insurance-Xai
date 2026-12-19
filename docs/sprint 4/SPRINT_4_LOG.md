# Sprint 4 Log — Phân luồng Tự duyệt Risk–Coverage (RQ3) & Demo Streamlit

**Thời gian:** Tuần 4 | **Tham chiếu:** [`Kế hoạch đồng bộ v5.2`](../../document/Ke_hoach_Flood_Insurance_v4.2.docx) (Phần 11 — Sprint 4)  
**Trạng thái:** **S4.1 Validation-only prototype; S4.3 exporter và S4.4 app partial/pre-Test đã triển khai; S4.2 chưa chạy và Test vẫn khóa do Gate 3 chưa đạt.**

---

## 1. Bảng theo dõi đầu việc (`S4.1` – `S4.4`)

| Mã | Tên việc | Phụ trách | Trạng thái | Đầu ra bắt buộc |
|---|---|---|---|---|
| **S4.1** | Xây chỉ số tin cậy tổng hợp | TV2 (Model) | `[~]` Validation prototype | Ranking prototype dùng `width_usd_uncapped`; SHAP không cộng (`w=0`) do RQ2 inconclusive. Chưa phải khóa Test. |
| **S4.2** | Chạy Risk–Coverage (`60%–85%`) | TV1 + TV2 | `[ ]` Chưa làm | Mô phỏng Top `60/70/80/85%` bằng rank-based; fixed-tau chỉ báo tỷ lệ tự duyệt thực tế. Đo pAURC-WAPE/pAURC-SER rank-based, Serious Share Error, recall và Oracle. Đối chiếu 6 chiến lược trên `Test` đúng một lần. |
| **S4.3** | Chốt bảng Ablation `M0 → M3` & Data Demo | TV1 (Data) | `[~]` Exporter và schema pre-Test; số liệu chính thức còn thiếu | Tổng hợp Model Ladder `M0 → M3` và Uncertainty Ladder `V0 → V4`, sau đó xuất bảng nhẹ `< 10 MB` (`demo_ready/*.parquet`) cho Streamlit. |
| **S4.4** | Dựng Streamlit Audit Explorer (1 trang) | TV3 (Visual) | `[~]` App triển khai; chờ artifacts để hiển thị nghiên cứu đầy đủ | App 1 trang (`app/streamlit_app.py`) + Plotly: thanh trượt Automation Rate `60–85%`, đường Risk–Coverage, bảng độ phủ Conformal, thẻ soi từng hồ sơ (kể cả case Escalate). |

## 2.1. Ranh giới Test và đầu ra tiền kiểm

- Validation-only ranking nằm tại `output/phase4_selective/tables/s4_1_validation_ranking.parquet`; cấu hình tại `s4_1_locked_ranking_config.json` ghi `test_accessed=false`, `test_unlock=false`, width USD 2020 chưa cap và `w=0`.
- Không chạy S4.2 trên Test trong lượt này. Gate 3 chưa hoàn tất: ba fold RQ1 rolling-origin chưa chạy và formal RQ2 còn thiếu baseline V2 CQR.
- Trước khi mở Test, cần hoàn thành CQR baseline/RQ2, RQ1 folds, khóa score/seed/metrics/script/schema, và tạo pre-registration release config. Sau đó chỉ một lần đọc Test.

## 2.2. S4.3 — exporter và demo contract pre-Test (2026-12-19)

- Tạo `scripts/phase4_demo_export.py`, `tests/test_s4_3_demo_export.py` và [data contract](./S4_3_DATA_CONTRACT.md). Năm bảng ở `output/phase4_selective/demo_ready/`: `model_ladder.parquet`, `uncertainty_ladder.parquet`, `risk_coverage.parquet`, `conformal_coverage.parquet`, `claim_audit.parquet`, kèm `metadata.json`. Exporter kiểm tra SHA-256 nguồn theo registry, split, schema, ID/rank toàn tập, giá trị hữu hạn, nhãn diagnostic/formal, giới hạn tổng 10.000.000 bytes và không ghi đè mặc định.
- Đối chiếu manifest Sprint 2 tại máy này: 11 artifact khớp hash; không có CSV metric S2.4 nào khớp. Không dùng 21 file sai hash hoặc một file thiếu để dựng metric; các file đó cần được bàn giao/đăng ký lại bằng provenance được nhóm chấp thuận, không sửa manifest để hợp thức hóa. M3 chưa có model/kết quả phù hợp Jensen; V2 CQR chưa có; S4.2 chưa chạy. Các bảng coverage calibration diagnostic cũ không phải bằng chứng formal RQ1.
- Smoke test pre-Test không có registry hợp lệ tạo 4 dòng ladder M0–M3 và 5 dòng V0–V4 đều `unavailable`/metric null; `risk_coverage`, `conformal_coverage`, `claim_audit` có schema và 0 dòng. Tổng năm Parquet **26.202 bytes**, dưới 10 MB. Đây là dữ liệu trạng thái, không phải kết quả ablation. Metadata ghi rõ nguồn rỗng, lý do thiếu và `test_accessed=false`.
- Kiểm thử bằng fixture giả: `pytest tests/test_s4_3_demo_export.py tests/test_s3_3_s4_1.py -q` → **20 passed**. Không chạy ETL, training, inference hoặc đọc Test. S4.3 chưa hoàn thành phần bảng nghiên cứu cho đến khi có artifact M3/V2, Gate 3 và S4.2 được phê duyệt.

## 2.3. S4.4 — Streamlit Audit Explorer partial/pre-Test (2026-12-19)

- Tạo `app/streamlit_app.py`, `app/audit_data.py`, `tests/test_s4_4_app_data.py` và [hướng dẫn chạy](./S4_4_APP_RUNBOOK.md). App một trang dùng Streamlit/Plotly, wide layout: trạng thái/provenance, slider 60–85% mặc định 80%, KPI routing/metric theo đúng mức có artifact, Risk–Coverage, Conformal Coverage, hai ladder và tra cứu hồ sơ kèm Auto-accept/Escalate. Oracle ghi rõ benchmark hậu nghiệm; Dual-confidence bị ẩn khi chưa có quyết định RQ2 formal giữ SHAP.
- Để app kiểm chứng bộ demo, exporter S4.3 bổ sung SHA-256 của năm Parquet trong `metadata.json`; bảng Conformal Coverage có thêm median width và CI tùy chọn (NA nếu nguồn không cung cấp). Bộ partial được xuất lại có lưu bản trước tại `output/phase4_selective/demo_ready.previous/`. Bản hiện tại: model ladder 4 dòng; uncertainty ladder 5; ba bảng còn lại 0 dòng; tổng Parquet **27.676 bytes**. Không có metric nghiên cứu được suy diễn.
- Unit/regression fixture giả `pytest tests/test_s4_3_demo_export.py tests/test_s4_4_app_data.py tests/test_s3_3_s4_1.py -q` → **31 passed**, gồm fixture đủ năm bảng và case Escalate. Streamlit AppTest trên bộ partial hiện tại: 0 exception, 1 slider (80% mặc định và đổi được sang 60%), các empty state render. Server local health trả HTTP 200 tại `http://localhost:8501`. Các bảng Risk–Coverage, coverage và hồ sơ chờ artifact được xác minh; S4.3/S4.4 chưa hoàn thành nghiệm thu đầy đủ.
- Nâng cấp giao diện S4.4 để trình bày Got It Talent — Bảng C: palette navy/teal/cam, header nhận diện nghiên cứu, KPI cards thống nhất, bốn khu vực đánh số, empty state ghi artifact đang chờ, bảng ladder toàn chiều ngang, bảng null hiển thị `—`, Plotly cùng theme, footer và nhãn chữ Auto-accept/Escalate. Không đổi data contract, metric hoặc routing. Unit/regression và AppTest synthetic/partial → **32 passed**; Streamlit khởi động lại tại `http://localhost:8501`, health HTTP 200. Gate 3 và artifact chính thức vẫn còn thiếu.

---

## 2. Definition of Done — Gate 4 (Cuối Tuần 4)
- `[ ]` Trả lời xong **RQ3** bằng đường cong Risk–Coverage có đủ baseline và Oracle.
- `[ ]` Hoàn tất bảng Ablation `M0 → M3` và bảng Uncertainty `V0 → V4`.
- `[ ]` Ứng dụng Streamlit chạy mượt cục bộ, không lỗi dữ liệu.
- `[ ]` Hoàn thành bản nháp báo cáo `RQ3` & Ablation trong `docs/sprint 4/`.

## 2.4. Final code audit S4.3/S4.4 (2026-12-19)

- Added Parquet split-statistics preflight before reading rows. The app preflights all five files before loading any table. Synthetic regression confirms Test-split rejection without row reads. Added Ladder metric ranges, deterministic seed-42 sampling after ID sort, full-rank validation, and explicit ranking-strategy provenance.
- Safe suite: 59 passed, 0 failed, 0 skipped across six files (S2.4, S3.1, S3.2, S3.3/S4.1, S4.3, S4.4). Eight other test files were not run because they read local master/Test or fit/infer models. AppTest covered empty and complete synthetic bundles. Temporary-directory exporter smoke: 4 M and 5 V unavailable rows, three empty data tables, 27,676 total Parquet bytes. No real Test, ETL, training, or model inference was accessed.
- Technical pre-Test contract is ready; research ablation and formal evaluation are blocked by Gate 3, M3, V2 CQR, S4.2 and approved artifacts. Registry hashes prove byte integrity relative to a supplied registry, not independent team approval. Native S2.4 CSV has no split column and needs trusted handoff verification. Raw S3/S4.2 outputs need adapters once approved schemas are delivered. The exporter accepts validation/calibration only; final Test publication requires a separate controlled process.
- Final split preflight review found and fixed a min/max gap: a mixed row group could contain Test between calibration and validation. A synthetic regression was added. The initial rerun was blocked by automatic approval review, then formal execution approval was granted; the current result is recorded in section 2.5.

## 2.5. Technical blocker resolution (2026-12-19)

- `.venv/Scripts/python.exe` is Python 3.12.8. The base executable is outside the sandbox-readable workspace; previous sandboxed pytest could not resolve it. Formal execution approval was granted in this session, without reinstalling or changing Python.
- Reviewed split row-group preflight and added synthetic regressions for Test between calibration/validation, mixed allowed splits, null/invalid split, and missing row-group statistics. Exporter and app reject these before any pandas row read. Six safe test files on the current S4.3/S4.4 code: **67 passed, 0 failed, 0 skipped**. Eight test files that read master/Test or fit/infer models remain excluded.
- Added `notebook/task4.ipynb` as a clean local/Colab entry point importing the exporter. Export is disabled by default and requires an explicitly reviewed registry; the Streamlit server remains a script command. No notebook outputs were saved.
- Expanded the data contract with source paths where known, required schema/split/hash/approval evidence, implemented adapters and adapters awaiting approved native schemas. Gate 3, M3, V2 CQR, S4.2 and trusted research artifacts remain open.
