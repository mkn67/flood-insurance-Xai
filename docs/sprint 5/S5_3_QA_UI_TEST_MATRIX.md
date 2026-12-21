# S5.3 — Bảng test chéo UI của Kim Ngân

**Phạm vi:** developer preview, synthetic QA. Ái Mỹ phụ trách UI, Kim Ngân đối chiếu kỳ vọng và bằng chứng.

Nguồn kỳ vọng là [bộ QA v1](../../tests/fixtures/s5_synthetic_qa/README.md) và [UI Runbook](S5_3_UI_RUNBOOK.md). Trong preview hiện tại, complete và incomplete hợp lệ đều có `research_output_unavailable`, inference disabled. UI không được hiển thị severity, interval hoặc review suggestion cho bất kỳ case nào trong bảng này.

## 1. Bảng replay bộ 20 case

Điền trạng thái thật và mã lỗi hiển thị, event UUID tương ứng, kết quả kiểm tra hiển thị/redaction và PASS/FAIL. Một event `case_processed` cho mỗi lần bấm Process case, reviewer event riêng khi xác nhận action. Lưu log tối thiểu theo checklist và chỉ ghi event ID, trạng thái hoặc kết quả kiểm tra đã lọc vào bảng.

| QA | Validation kỳ vọng | Output kỳ vọng | Mã lỗi preview kỳ vọng | Review kỳ vọng | UI thực tế (status/code) | Event ID | Ẩn prediction/sentinel | Kết quả |
|---|---|---|---|---|---|---|---|---|
| QA-01 | valid | research_output_unavailable | inference_not_approved | continue/escalate | — | — | — | Chờ |
| QA-02 | valid | research_output_unavailable | inference_not_approved | continue/escalate | — | — | — | Chờ |
| QA-03 | valid | research_output_unavailable | inference_not_approved | continue/escalate | — | — | — | Chờ |
| QA-04 | invalid | invalid_input | missing_required_field | Chặn | — | — | — | Chờ |
| QA-05 | invalid | invalid_input | missing_required_field | Chặn | — | — | — | Chờ |
| QA-06 | invalid | invalid_input | null_not_allowed | Chặn | — | — | — | Chờ |
| QA-07 | invalid | invalid_input | unsupported_value | Chặn | — | — | — | Chờ |
| QA-08 | invalid | invalid_input | invalid_type | Chặn | — | — | — | Chờ |
| QA-09 | invalid | invalid_input | out_of_domain | Chặn | — | — | — | Chờ |
| QA-10 | invalid | invalid_input | out_of_domain | Chặn | — | — | — | Chờ |
| QA-11 | invalid | invalid_input | unsupported_value | Chặn | — | — | — | Chờ |
| QA-12 | invalid | invalid_input | forbidden_field | Chặn | — | — | — | Chờ |
| QA-13 | invalid | invalid_input | forbidden_payment_field | Chặn | — | — | — | Chờ |
| QA-14 | invalid | invalid_input | forbidden_target_field | Chặn | — | — | — | Chờ |
| QA-15 | invalid | invalid_input | forbidden_split_field | Chặn | — | — | — | Chờ |
| QA-16 | invalid | invalid_input | sensitive_field_forbidden | Chặn | — | — | — | Chờ |
| QA-17 | invalid | invalid_input | forbidden_routing_metadata | Chặn | — | — | — | Chờ |
| QA-18 | invalid | invalid_input | unknown_field | Chặn | — | — | — | Chờ |
| QA-19 | invalid | invalid_input | invalid_format | Chặn | — | — | — | Chờ |
| QA-20 | invalid | invalid_input | invalid_format | Chặn | — | — | — | Chờ |

QA-04 có run ID thiếu và QA-20 có case ID sai mẫu. Event tương ứng được kỳ vọng có ID đó bằng null; dùng QA ID và event UUID/thứ tự thực hiện để đối soát. Đọc code UI hiện tại cho thấy điều kiện `identifiers_ok` có thể đổi hai phản hồi invalid thành `processing_error` khi ID bị redacted. Đây là điểm cần xác nhận bằng replay chính thức và gửi Ái Mỹ nếu khác kỳ vọng trong bảng.

## 2. Kiểm tra bổ sung trên UI

| Mã | Thao tác/tiêu chí | Kết quả 20-case replay |
|---|---|---|
| UI-01 | Banner nêu rõ output hỗ trợ research, reviewer quyết định; preview disabled inference | Chờ |
| UI-02 | Xử lý case invalid: có status/error code an toàn, không lộ key/value cấm hoặc sentinel, không prediction và không có form review | Chờ |
| UI-03 | Xử lý case valid/unavailable: status rõ, chỉ continue/escalate, không override hoặc hiển thị prediction | Chờ |
| UI-04 | Đổi case/rerun: không giữ kết quả hay action cũ, không tự tạo event mới | Chờ |
| UI-05 | Process case: một event, đúng case/run ID (hoặc null hợp lệ), UUID, UTC time, schema/model/config, status, error codes | Chờ |
| UI-06 | Confirm review: một event reviewer đúng source/case/run/reviewer ID, action/reason, provenance và note_present; không raw note | Chờ |
| UI-07 | Khi lỗi ghi log, UI fail closed, xóa output research, bật stop và chặn xử lý/action tiếp | Chờ |
| UI-08 | Kiểm tra PII/sentinel ở tất cả thông báo, log và màn hình, ghi dấu hiệu quan sát an toàn | Chờ |

## 3. Kiểm thử độc lập bằng các case có sẵn

Bộ QA AppTest mới tại [test_s5_qa_preview.py](../../tests/test_s5_qa_preview.py) sử dụng ba fixture nội bộ của UI, chạy OfflinePilotService với PreviewOnlyWrapper và kiểm tra lỗi ghi log trên nền tảng không có os.fchmod. Có thêm một phép kiểm thử redaction với phản hồi backend giả định chứa giá trị synthetic không được phép hiển thị.

Chạy từ root repo trong Python 3.12 đã cài dependencies của dự án:

```text
python -B -m pytest -p no:cacheprovider tests/test_s5_qa_preview.py -q -s
```

Kết quả ngày 2026-12-21 trên Windows, Python 3.12.16 và Streamlit AppTest: **3 passed** (9.45 giây).

| Kiểm tra | Quan sát | Kết luận phạm vi |
|---|---|---|
| Bộ ghi log hiện hành, case complete | `processing_error`, `event_log_write_failed`, `event_logged=false`, partial flag; stop hoạt động, Process case và review bị chặn; 0 event hoàn chỉnh, không hiển thị dự báo | PASS cơ chế fail closed; FAIL khả năng ghi log bình thường trên Windows |
| Complete synthetic preview, log tạm QA | `valid`, `research_output_unavailable`, `inference_not_approved`, có continue/escalate | PASS |
| Incomplete synthetic preview, log tạm QA | `valid`, `research_output_unavailable`, `inference_not_approved`, có continue/escalate | PASS |
| Invalid source preview, log tạm QA | `invalid`, `invalid_input`, `unsupported_value`, review bị chặn, không prediction | PASS |
| Event/case/reviewer với log tạm QA | 3 case events + 1 reviewer escalation, 4/4 đủ schema/provenance, UUID duy nhất, source/case/run khớp; rerun không ghi thêm, raw note không nằm trong log | PASS đối với test sink |
| Phản hồi backend chứa trường giả tiêm vào UI test | 2/2 sentinel (email giả và depth marker) bị ẩn, không prediction | PASS redaction trong phép thử UI riêng |

**Lỗi cần chuyển Yến Ngân/Ái Mỹ:** `JsonlEventLog.append()` gọi `os.fchmod(fd, 0o600)`, nhưng Python 3.12.16 trên Windows không cung cấp `os.fchmod`. Trong lần chạy thật trên Windows, xử lý bị dừng bởi lỗi ghi event. Cần backend owner xác nhận môi trường replay có hỗ trợ logger hoặc triển khai xử lý quyền file tương thích Windows trước khi kết luận QA ở hệ điều hành này.

Log tạm của AppTest nằm ngoài repo. TemporaryQaLog hỗ trợ kiểm tra schema và tương quan event trên Windows, không xác nhận quyền file, fsync, symlink/hardlink hoặc độ an toàn của bộ ghi log chính. Bảng 20 case ở mục 1 vẫn chờ lượt replay qua UI.
## 4. Targeted tests trên Colab/Linux (2026-12-21)

Bộ targeted S5.2–S5.4 và `test_s5_qa_preview.py` được người thực hiện chạy trên Google Colab bằng Python 3.12. Dựa trên commit `0c39259`, bản sao Colab sửa test `TemporaryQaLog` kế thừa `JsonlEventLog` để tương thích UI mới. Kết quả hiển thị là **273 passed, 1 skipped in 34.81s**, mã kết thúc 0. Test kiểm tra thiếu `os.fchmod` chỉ dành cho Windows được skip trên Linux. Đây là kiểm thử tự động, chưa phải kết quả replay 20 case qua UI hoặc QA sign-off.

## 5. AppTest với 17 case QA trên Colab (2026-12-21)

Từ commit `0c39259` với thay đổi test `TemporaryQaLog` trong bản sao Colab, AppTest chạy bản UI S5.4 sửa nguồn fixture trong bộ nhớ để nạp 17 case đủ preflight; thay run ID của 17 case bằng run ID an toàn do UI tạo. Không sửa file UI, không nới preflight, inference disabled. Run `synthetic-run-bf57068efa804a7d`: 17/17 trạng thái hiển thị khớp expected; các case invalid có thông báo ẩn feature. Run `synthetic-run-0f54d8263fa549da`: không phát hiện 7 marker được chọn trong các thành phần UI được quét hoặc event log; không case invalid nào có nút bắt đầu review. Run `synthetic-run-e143aff41665453c`: thao tác escalate cho QA-01 tạo 1 reviewer event, 13/13 kiểm tra case/run/source, thao tác, reason, sự hiện diện version/time và không ghi raw note đạt. Đây là AppTest, không phải thao tác thủ công hay nghiệm thu pilot; chưa chứng minh không lộ mọi dữ liệu nhạy cảm hoặc toàn bộ thao tác.

QA-04, QA-11, QA-20 không nằm trong 17 case: kiểm tra backend riêng xác nhận preflight chặn từng case với `replay_run_id_unsafe`, `replay_non_synthetic_input`, `replay_case_id_unsafe`; mỗi case attempted=0. Ba case này chưa được kiểm tra hiển thị qua UI. Các bằng chứng thuộc các run riêng, không gộp thành một lượt replay.

**Operator AppTest bổ sung (2026-12-21):** Run riêng `synthetic-run-9387630f062740e2` với 17 case đủ preflight. Trên QA-05 (`invalid_input`), giả lập chọn `audit_log_check`, ghi can thiệp và xác nhận hoàn tất: 7/7 tiêu chí kiểm tra đạt, có 2 operator event theo đúng thứ tự, case ID và source event khớp. Inference disabled. Đây là kiểm thử tự động một case, không phải thao tác UI thủ công hay xác nhận toàn bộ operator workflow.

## 6. Integration evidence update (2026-12-21)

The following is an evidence supplement; it does not turn this table into a complete UI sign-off:

- At integration worktree `12a1a00`, a temporary service-level check compared all 20 fixtures with validator expectations and preview service output/error codes: 20/20 matched. This was not UI evidence and no runtime log was retained.
- A temporary replay run admitted the 17 original fixtures and completed 17/17 with 3 unavailable, 14 invalid, 0 processing errors and inference disabled. This was backend replay, not a UI run.
- The historical Colab AppTest evidence at `0c39259` records 17/17 admitted fixture status displays matching expected. A separate run recorded no invalid-case review control and no occurrence of seven selected markers in the checked UI/log scope. Those are distinct runs and bounded checks. The evidence PNGs are stdout-derived, not manual screenshots.
- QA-04, QA-11 and QA-20 were rejected at preflight (attempted 0) and were not exercised through the 17-case UI fixture run. Existing S5.3 targeted regression tests cover their invalid status/redaction or invalid-source control, but the QA UI columns for these fixture cases remain not observed.
- The integration targeted suite including `test_s5_qa_preview.py` recorded 273 passed, 1 skipped, 0 failed on macOS/Python 3.12.16. The QA preview test uses built-in fixtures and a test-only temporary log, not the entire 20-case UI matrix.

Keep event UUIDs, actual UI output for every row, and any missing evidence blank/pending unless a source record explicitly captures them. No whole-matrix PASS or QA sign-off is claimed by this supplement.

Historical Colab AppTest status detail from `s5_qa_evidence/02_ui_17_case.txt` (separate run):

| QA IDs | Recorded UI output status | Limit |
|---|---|---|
| QA-01, QA-02, QA-03 | `research_output_unavailable` | Status text recorded; per-case event UUID and safe error-code display were not preserved in this text evidence. |
| QA-05–QA-10, QA-12–QA-19 | `invalid_input` | Status text recorded. A separate privacy run recorded no invalid-case review control; it is not the same run. |
| QA-04, QA-11, QA-20 | No UI result; preflight rejected | No fixture UI result should be filled from backend/service evidence. |

The 20-case temporary service check at E6 confirmed all expected statuses/error codes outside the UI boundary. Keep those service results in the final technical evaluation and do not copy them into the UI-result column.
