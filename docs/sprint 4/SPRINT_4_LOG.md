# Sprint 4 Log — Phân luồng Tự duyệt Risk–Coverage (RQ3) & Demo Streamlit

**Thời gian:** Tuần 4 | **Tham chiếu:** [`Kế hoạch đồng bộ v5.2`](../../document/Ke_hoach_Flood_Insurance_v4.2.docx) (Phần 11 — Sprint 4)  
**Trạng thái:** **Chưa bắt đầu** *(phụ thuộc Gate 3 — chỉ mở khóa `Test` đúng 1 lần)*

---

## 1. Bảng theo dõi đầu việc (`S4.1` – `S4.4`)

| Mã | Tên việc | Phụ trách | Trạng thái | Đầu ra bắt buộc |
|---|---|---|---|---|
| **S4.1** | Xây chỉ số tin cậy tổng hợp | TV2 (Model) | `[ ]` Chưa làm | Ranking chính dùng độ rộng tuyệt đối USD chưa cắt hoặc độ rộng log chưa cắt. Chỉ cộng $w \times \text{SHAP instability}$ nếu RQ2 dương; $w$ khóa trước Test. |
| **S4.2** | Chạy Risk–Coverage (`60%–85%`) | TV1 + TV2 | `[ ]` Chưa làm | Mô phỏng Top `60/70/80/85%` bằng rank-based; fixed-tau chỉ báo tỷ lệ tự duyệt thực tế. Đo pAURC-WAPE/pAURC-SER rank-based, Serious Share Error, recall và Oracle. Đối chiếu 6 chiến lược trên `Test` đúng một lần. |
| **S4.3** | Chốt bảng Ablation `M0 → M3` & Data Demo | TV1 (Data) | `[ ]` Chưa làm | Tổng hợp Model Ladder `M0 → M3` và Uncertainty Ladder `V0 → V4`, sau đó xuất bảng nhẹ `< 10 MB` (`demo_ready/*.parquet`) cho Streamlit. |
| **S4.4** | Dựng Streamlit Audit Explorer (1 trang) | TV3 (Visual) | `[ ]` Chưa làm | App 1 trang (`app/streamlit_app.py`) + Plotly: thanh trượt Automation Rate `60–85%`, đường Risk–Coverage, bảng độ phủ Conformal, thẻ soi từng hồ sơ (kể cả case Escalate). |

---

## 2. Definition of Done — Gate 4 (Cuối Tuần 4)
- `[ ]` Trả lời xong **RQ3** bằng đường cong Risk–Coverage có đủ baseline và Oracle.
- `[ ]` Hoàn tất bảng Ablation `M0 → M3` và bảng Uncertainty `V0 → V4`.
- `[ ]` Ứng dụng Streamlit chạy mượt cục bộ, không lỗi dữ liệu.
- `[ ]` Hoàn thành bản nháp báo cáo `RQ3` & Ablation trong `docs/sprint 4/`.
