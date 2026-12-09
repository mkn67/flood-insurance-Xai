# Sprint 3 Log — Khung dự đoán Conformal (RQ1) & Kiểm chứng SHAP 20 Seed (RQ2)

**Thời gian:** Tuần 3 | **Tham chiếu:** [`Ke_hoach_Flood_Insurance_v4.2.docx`](../Ke_hoach_Flood_Insurance_v4.2.docx) (Phần 4 — Sprint 3)  
**Trạng thái:** **Chưa bắt đầu** *(phụ thuộc Gate 2)*

---

## 1. Lưu ý đầu vào kế thừa từ Gate 1
- **Bảo vệ khi cắt trần hạn mức (`SPEC.md` §7.1):** Trong `flood_master_clean.parquet` có **7 hồ sơ** (`6` ở `Train`, `1` ở `Calibration`) có `total_limit_real_2020 = 0` dù chi trả dương → khi áp dụng cắt cận trên $\min(\text{Upper}_i, \text{Limit}_i)$, **chỉ cắt khi `total_limit_real_2020 > 0`**.
- **Cỡ mẫu tầng `Sparse` ở `Calibration (2021–2022)`:** Có **17,695 mẫu** (đủ $\ge 200$ mẫu), vẫn giữ logic `fallback = true` nếu kiểm định ở cấp nhóm nhỏ hơn bị $< 200$.

---

## 2. Bảng theo dõi đầu việc (`S3.1` – `S3.4`)

| Mã | Tên việc | Phụ trách | Trạng thái | Đầu ra bắt buộc |
|---|---|---|---|---|
| **S3.1** | Pooled & Mondrian Conformal | TV2 (Model) | `[ ]` Chưa làm | Cài đặt Nhánh 1 (**Pooled**) & Nhánh 2 (**Mondrian 3 tầng** có fallback `< 200` mẫu), quy đổi khung 90% về USD 2020 và cắt cận trên tại `total_limit_real_2020 > 0`. |
| **S3.2** | Time-Weighted / ACI & Cluster Bootstrap | TV1 + TV2 | `[ ]` Chưa làm | Cài đặt Nhánh 3 (**Time-Weighted / ACI** theo lô quý/tháng), chạy cluster bootstrap (theo trận bão, năm, hạt) tính 95% CI cho độ phủ thực nghiệm 3 nhánh. Chốt **RQ1**. |
| **S3.3** | Chạy TreeSHAP lặp $\ge 20$ seed | TV1 (chạy) + TV2 | `[ ]` Chưa làm | Lấy $\ge 1,000$ hồ sơ `Validation` chia đều 3 tầng, chạy `TreeSHAP (interventional)` $\ge 20$ lần với tập nền toàn cục vs. phân tầng → `shap_audit_20seeds.parquet`. |
| **S3.4** | Faithfulness, Stability & Chốt RQ2 | TV3 + TV2 | `[ ]` Chưa làm | Tính `Comprehensiveness`, `Sufficiency`, `Spearman Rank`, `Top-k Jaccard`, `Local Cosine Instability`; kiểm định tương quan riêng phần với $\lvert \text{sai số log} \rvert$ & cải thiện `AURC` trên `Validation`. Chốt **giữ hay loại SHAP** khỏi chỉ số phân luồng. |

---

## 3. Definition of Done — Gate 3 (Cuối Tuần 3)
- `[ ]` Hoàn tất bảng số liệu & biểu đồ trả lời **RQ1** (3 nhánh Conformal kèm 95% CI và tỷ lệ fallback).
- `[ ]` Chốt dứt khoát **RQ2** (dương tính hay âm tính) trên `Validation` **trước khi chạm `Test`**.
- `[ ]` Hoàn thành bản nháp báo cáo `RQ1–RQ2` trong `docs/sprint3/`.
