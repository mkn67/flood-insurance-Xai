# Bằng chứng QA Sprint 5 — Colab

Các ảnh PNG được tạo từ text stdout trong notebook, không phải ảnh chụp màn hình. File TXT là bản text tương ứng; không bao gồm raw event log hoặc payload. Các giá trị là dữ liệu synthetic. Các kết quả được người thực hiện chạy trên Colab/Linux Python 3.12 từ commit `0c39259`, với sửa đổi test `TemporaryQaLog` kế thừa `JsonlEventLog` trong bản chạy.

- 01: targeted tests, 273 passed, 1 skipped.
- 02: AppTest UI 17 case, nạp fixture trong bộ nhớ và thay run ID cho phù hợp preview; không chỉnh file UI.
- 03: kiểm tra 7 marker trên các thành phần UI được chọn và log; không phải kiểm tra toàn diện mọi dữ liệu nhạy cảm.
- 04–05: một reviewer action và audit 17 case event + 1 reviewer event cùng run.
- 06: QA-04, QA-11, QA-20 bị preflight chặn riêng; chưa có bằng chứng hiển thị UI cho ba case.
- 07: một thao tác operator giả lập trên QA-05.

Các kết quả có thể thuộc các run khác nhau, không gộp thành một lượt replay; không phải pilot, kiểm thử thủ công, QA sign-off hoặc kết quả model. Xem [UI test matrix](../S5_3_QA_UI_TEST_MATRIX.md) và [audit/rollback](../S5_4_QA_AUDIT_ROLLBACK.md) để biết phạm vi, giới hạn và hướng dẫn dừng.
