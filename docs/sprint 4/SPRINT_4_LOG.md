# Sprint 4 Log — Phân luồng Tự duyệt Risk–Coverage (RQ3) & Demo Streamlit

**Thời gian:** Tuần 4 | **Tham chiếu:** [`Kế hoạch đồng bộ v5.2`](../../document/Ke_hoach_Flood_Insurance_v4.2.docx) (Phần 11 — Sprint 4)  
**Trạng thái:** **S4.1 Validation-only prototype đã sinh; chưa khóa cho Test. S4.2 chưa chạy, Test vẫn khóa do Gate 3 chưa đạt.**

---

## 1. Bảng theo dõi đầu việc (`S4.1` – `S4.4`)

| Mã | Tên việc | Phụ trách | Trạng thái | Đầu ra bắt buộc |
|---|---|---|---|---|
| **S4.1** | Xây chỉ số tin cậy tổng hợp | TV2 (Model) | `[~]` Validation prototype | Ranking prototype dùng `width_usd_uncapped`; SHAP không cộng (`w=0`) do RQ2 inconclusive. Chưa phải khóa Test. |
| **S4.2** | Chạy Risk–Coverage (`60%–85%`) | TV1 + TV2 | `[ ]` Chưa làm | Mô phỏng Top `60/70/80/85%` bằng rank-based; fixed-tau chỉ báo tỷ lệ tự duyệt thực tế. Đo pAURC-WAPE/pAURC-SER rank-based, Serious Share Error, recall và Oracle. Đối chiếu 6 chiến lược trên `Test` đúng một lần. |
| **S4.3** | Chốt bảng Ablation `M0 → M3` & Data Demo | TV1 (Data) | `[ ]` Chưa làm | Tổng hợp Model Ladder `M0 → M3` và Uncertainty Ladder `V0 → V4`, sau đó xuất bảng nhẹ `< 10 MB` (`demo_ready/*.parquet`) cho Streamlit. |
| **S4.4** | Dựng Streamlit Audit Explorer (1 trang) | TV3 (Visual) | `[ ]` Chưa làm | App 1 trang (`app/streamlit_app.py`) + Plotly: thanh trượt Automation Rate `60–85%`, đường Risk–Coverage, bảng độ phủ Conformal, thẻ soi từng hồ sơ (kể cả case Escalate). |

## 2.1. Ranh giới Test và đầu ra tiền kiểm

- Validation-only ranking nằm tại `output/phase4_selective/tables/s4_1_validation_ranking.parquet`; cấu hình tại `s4_1_locked_ranking_config.json` ghi `test_accessed=false`, `test_unlock=false`, width USD 2020 chưa cap và `w=0`.
- Không chạy S4.2 trên Test trong lượt này. Gate 3 chưa hoàn tất: ba fold RQ1 rolling-origin chưa chạy và formal RQ2 còn thiếu baseline V2 CQR.
- Trước khi mở Test, cần hoàn thành CQR baseline/RQ2, RQ1 folds, khóa score/seed/metrics/script/schema, và tạo pre-registration release config. Sau đó chỉ một lần đọc Test.

---

## 2. Definition of Done — Gate 4 (Cuối Tuần 4)
- `[ ]` Trả lời xong **RQ3** bằng đường cong Risk–Coverage có đủ baseline và Oracle.
- `[ ]` Hoàn tất bảng Ablation `M0 → M3` và bảng Uncertainty `V0 → V4`.
- `[ ]` Ứng dụng Streamlit chạy mượt cục bộ, không lỗi dữ liệu.
- `[ ]` Hoàn thành bản nháp báo cáo `RQ3` & Ablation trong `docs/sprint 4/`.
