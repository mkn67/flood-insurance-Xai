# Sprint 4 Log — Phân luồng Tự duyệt Risk–Coverage (RQ3) & Demo Streamlit

**Thời gian:** Tuần 4 | **Tham chiếu:** [`Ke_hoach_Flood_Insurance_v4.2.docx`](../Ke_hoach_Flood_Insurance_v4.2.docx) (Phần 4 — Sprint 4)  
**Trạng thái:** **Chưa bắt đầu** *(phụ thuộc Gate 3 — chỉ mở khóa `Test` đúng 1 lần)*

---

## 1. Bảng theo dõi đầu việc (`S4.1` – `S4.4`)

| Mã | Tên việc | Phụ trách | Trạng thái | Đầu ra bắt buộc |
|---|---|---|---|---|
| **S4.1** | Xây chỉ số tin cậy tổng hợp | TV2 (Model) | `[ ]` Chưa làm | Tính điểm tin cậy từ `Relative Width` (sau cắt trần, $\varepsilon = 100$ USD) + $w \times \text{SHAP instability}$ *(chỉ cộng nếu RQ2 dương tính; $w$ khóa từ Validation)* → `test_reliability_scored.parquet`. |
| **S4.2** | Chạy Risk–Coverage (`60%–85%`) | TV1 + TV2 | `[ ]` Chưa làm | Mô phỏng tự duyệt Top `60/70/80/85%`, đo `WAPE`, `Serious MAE`, `Serious Error Rate`, `Serious Escalation Recall`, tiền thật còn trong nhóm tự duyệt, `pAURC`. Đối chiếu Random, Predicted-Loss Threshold, và Oracle trên `Test` **đúng 1 lần**. Chốt **RQ3**. |
| **S4.3** | Chốt bảng Ablation `M0 → M4` & Data Demo | TV1 (Data) | `[ ]` Chưa làm | Tổng hợp kết quả `M0 → M4` nhất quán và xuất bảng nhẹ `< 10 MB` (`demo_ready/*.parquet`) để Streamlit tải dưới 1 giây. |
| **S4.4** | Dựng Streamlit Audit Explorer (1 trang) | TV3 (Visual) | `[ ]` Chưa làm | App 1 trang (`app/streamlit_app.py`) + Plotly: thanh trượt Automation Rate `60–85%`, đường Risk–Coverage, bảng độ phủ Conformal, thẻ soi từng hồ sơ (kể cả case Escalate). |

---

## 2. Definition of Done — Gate 4 (Cuối Tuần 4)
- `[ ]` Trả lời xong **RQ3** bằng đường cong Risk–Coverage có đủ baseline và Oracle.
- `[ ]` Hoàn tất bảng Ablation `M0 → M4`.
- `[ ]` Ứng dụng Streamlit chạy mượt cục bộ, không lỗi dữ liệu.
- `[ ]` Hoàn thành bản nháp báo cáo `RQ3` & Ablation trong `docs/sprint 4/`.
