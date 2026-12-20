# Sprint 6 Log — Hoàn tất Nghiên cứu & Lộ trình Scale

**Thời gian:** Sprint mở rộng sau pilot | **Mục tiêu:** đóng các cổng nghiên cứu còn thiếu, hoàn thiện gói bàn giao khoa học và quyết định điều kiện scale.  
**Trạng thái:** **Đề xuất; chưa bắt đầu.** Sprint này không mặc định rằng các gate trước đã đạt hoặc pilot đã được phép dùng dữ liệu khách hàng.

---

## 1. Bảng theo dõi đầu việc (`S6.1` – `S6.5`)

| Mã | Tên việc | Trạng thái | Đầu ra bắt buộc |
|---|---|---|---|
| **S6.1** | Khôi phục provenance và tái lập nghiên cứu | `[ ]` Chưa làm | Đối soát master hash, artifact manifest, cấu hình và nguồn bàn giao; replay các phần Sprint 2–3 được phép; ghi rõ phần nào tái lập được và phần nào còn bất định. |
| **S6.2** | Hoàn tất Gate 3/RQ1–RQ2 | `[ ]` Chưa làm | Chạy các rolling-origin folds và registered V2 CQR theo SPEC, đánh giá RQ2 trên baseline đúng; lưu cấu hình/seed/artifact và kết luận trung thực, kể cả inconclusive. |
| **S6.3** | Hoàn tất Gate 4 theo release protocol | `[ ]` Chưa làm | Chỉ sau review/ủy quyền rõ ràng mới đóng băng S4.2, score, metrics, code, schema và hash; đánh giá Test đúng quy trình một lần, công bố truy vết truy cập và không tuning sau khi mở. Nếu điều kiện không đạt, Test tiếp tục khóa. |
| **S6.4** | Hoàn thiện báo cáo khoa học và tái lập toàn pipeline | `[ ]` Chưa làm | Báo cáo khớp log/artifact, giới hạn và biên giới kết luận; kiểm thử sạch, hướng dẫn Local/Colab, dependencies và bundle bảng/hình có nguồn gốc. Không tạo số liệu chưa quan sát. |
| **S6.5** | Đánh giá khả năng scale và kế hoạch sản phẩm | `[ ]` Chưa làm | Tổng hợp kết quả pilot; đánh giá dữ liệu/quyền riêng tư, giám sát drift/coverage, độ trễ, chi phí, bảo mật, human oversight, rollback và yêu cầu pháp lý/thị trường; đề xuất scale, tiếp tục shadow, hoặc dừng. |

## 2. Cổng kiểm soát

- **Gate nghiên cứu:** S6.1–S6.2 phải có provenance kiểm chứng được; không dùng artifact không rõ nguồn để hợp thức hóa kết luận.
- **Gate Test:** việc mở Test cần phê duyệt riêng sau khi điều kiện nghiên cứu và release protocol được review. Nếu không có phê duyệt, không đọc Test và ghi rõ Gate 4 chưa hoàn thành.
- **Gate sản phẩm:** kết quả nghiên cứu hoặc pilot offline không tự động cho phép production. Cần phê duyệt nghiệp vụ, pháp lý, bảo mật, quyền dữ liệu và giám sát vận hành độc lập.
- **Scale:** chỉ xem xét sau bằng chứng pilot phù hợp; mở rộng theo từng nhóm/luồng có kiểm soát, giữ human-in-the-loop, theo dõi sai lệch theo phân khúc và có cơ chế dừng/rollback.

## 3. Definition of Done — Research & Scale Readiness

- `[ ]` Provenance và các giới hạn tái lập được ghi rõ, không còn tuyên bố vượt quá bằng chứng.
- `[ ]` RQ1/RQ2/RQ3 có kết luận theo SPEC hoặc được đánh dấu inconclusive/blocked với lý do cụ thể.
- `[ ]` Test chỉ được mở nếu có release approval và quy trình một lần; nếu chưa được duyệt, lockbox vẫn nguyên trạng.
- `[ ]` Báo cáo, bảng/hình và artifact khớp nhau; pipeline có hướng dẫn replay và kiểm thử phù hợp.
- `[ ]` Quyết định scale có tiêu chí định lượng được phê duyệt trước, kế hoạch giám sát/rollback và chủ sở hữu vận hành; không tự động hóa quyết định underwriting.
