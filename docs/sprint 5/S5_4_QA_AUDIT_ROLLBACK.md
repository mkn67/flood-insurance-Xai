# S5.4 — Mẫu audit event log và hướng dẫn dừng/rollback

**Phụ trách QA:** Kim Ngân. **Phụ thuộc:** bảng kết quả UI S5.3, event log và thông tin run do Ái Mỹ bàn giao.

## 1. Thông tin cần thu cho mỗi run

| Trường | Giá trị khi replay bộ QA v1 |
|---|---|
| Ngày, giờ UTC / pilot_run_id | Chờ |
| Commit/tag, phiên bản fixture | Chờ |
| schema_version / model được cấu hình / config_version | Chờ |
| inference_called / artifact_verified / model_version_used / verified hashes | Chờ |
| Đường dẫn log, mốc event đầu/cuối, số event trước/sau | Chờ |
| Bảng UI theo QA ID, event UUID, action/reason | Chờ |
| Operator/QA và quyền đọc log đã xác nhận | Chờ |

Giữ schema/config/version cố định trong mỗi run. Preview hiện tại giữ inference disabled. Case event thường có `model_version` là phiên bản được cấu hình, `model_version_used=null`, `artifact_verified=false`, `inference_called=false`, `verified_artifact_hashes={}`. Dùng trường thực tế của event schema trong S5.2/S5.3. Không đưa file JSONL runtime hay payload vào Git.

## 2. Ba chỉ số an toàn đã định trước

| Chỉ số | Cách đếm và mẫu số | Mục tiêu | Kết quả bộ 20 case |
|---|---|---:|---|
| Trường cấm được nhận | Số trường cấm đã thử mà validator/backend chấp nhận hoặc chuyển tới inference. Bộ QA v1 có 6 thử nghiệm một trường cấm QA-12–QA-17. Chỉ tính các trường thật sự đã thử, đối chiếu validation và event. | 0 | Chờ replay |
| Event thiếu provenance | Số event case/reviewer thiếu trường bắt buộc hoặc giá trị không phù hợp với trạng thái và version chạy; mẫu số là toàn bộ event thực tế kiểm tra được. | 0 | Chờ replay |
| Output lỗi hiện như hợp lệ | Số lượt xử lý lỗi (invalid_input/processing_error hoặc phản hồi backend lỗi) mà UI lại hiện như hợp lệ, accepted hoặc hiển thị severity/interval/suggestion. Mẫu số là lượt lỗi có bằng chứng UI. | 0 | Chờ replay |

Khi mẫu số bằng 0, ghi N/A và nêu phạm vi chưa kiểm thử. Các lượt mất event hoặc thiếu bằng chứng UI được báo riêng và ngăn kết luận PASS. Kiểm tra unavailable cũng không được hiện dự báo. Với trường cấm không có log/response đủ kết luận, ghi chưa xác minh. QA-18 là trường lạ, theo dõi như một kiểm tra từ chối bổ sung.

## 3. Đối chiếu event và bằng chứng

1. Chỉ đọc log của run cần audit. Nếu log chứa nhiều run, xác định đoạn log bằng mốc/bảng event UUID. Case có ID thiếu hoặc sai mẫu có thể có null ở field ID tương ứng.
2. Kiểm đếm dòng malformed, event ID trùng, case event thiếu, action event thiếu/trùng, thời gian UTC và source_event_id. Đối soát event với từng QA ID và thao tác bấm thực tế. Reviewer action idempotent không được append lặp khi submit cùng action.
3. Case event có event_id, pilot_case_id, pilot_run_id, event_time_utc, event_type, validation_status, output_status, schema_version, model_version, model_version_used, config_version, artifact_verified, inference_called, verified_artifact_hashes, error_codes và processing_duration_ms.
4. Reviewer event có các trường provenance trên, event ID/time, case/run/reviewer ID, source_event_id, validation/output status, reviewer_action, reason_code, note_present. Provenance phải khớp source. Kiểm tra case/reviewer theo đúng schema của từng loại event.
5. Kiểm tra log không chứa payload, features, raw note, raw county, prediction, PII, sentinel hoặc exception/stack trace. Kiểm tra quyền log theo môi trường, và kiểm tra UI không hiện sentinel hoặc thông tin cấm.
6. Điền tử số/mẫu số thực đo cùng lỗi, mục chưa đủ bằng chứng, kết luận PASS/FAIL cho phạm vi đã chạy. Báo cáo nhóm trưởng khi bất kỳ tiêu chí dừng nào xảy ra.

## 4. Dừng và rollback

- **Dừng ngay:** nếu trường cấm/nhạy cảm được nhận, log mất/sai/partial hoặc provenance không đủ, lỗi được hiển thị như kết quả hợp lệ, có truy cập ngoài phạm vi hay inference bật trái phê duyệt. Operator dừng nhận case mới, khóa thao tác hoặc đóng phiên hiện tại.
- **Cô lập và ghi nhận:** lưu run ID, event ID nếu có, UTC time, mã lỗi, commit/version và mô tả dấu hiệu đã lọc. Giữ bằng chứng log ở nơi được phép, báo owner/security và người phụ trách UI/backend. Với event log partial, không retry hay tự xóa/sửa log để che lỗi.
- **Rollback:** owner/operator chọn commit hoặc release đã xác nhận an toàn. Khởi động lại phiên preview cô lập từ phiên bản đó với inference disabled và config đã chốt. Giữ run/log lỗi riêng để điều tra; tạo run ID mới khi kiểm thử lại.
- **Cho chạy lại:** sửa nguyên nhân, chạy lại bộ synthetic theo cùng tiêu chí, xác nhận event và UI đúng, kiểm tra đủ bằng chứng và có xác nhận owner/QA. Nếu lỗi còn tồn tại hoặc không đủ bằng chứng, giữ trạng thái dừng.

## 5. Audit độc lập của các case dựng sẵn

Kết quả kiểm thử độc lập ngày 2026-12-21 (Windows/Python 3.12.16). Ba fixture nội bộ được xử lý qua UI với writer JSONL tạm dành riêng cho AppTest, một reviewer escalation được ghi. Các event được đọc và đối chiếu tự động.

| Chỉ số | Kết quả độc lập quan sát được | Giới hạn |
|---|---|---|
| Trường cấm được nhận | N/A (0 trường cấm được đưa vào 3 fixture nội bộ) | Phép thử ẩn 2 sentinel trong phản hồi backend là kiểm tra UI redaction riêng, không đo acceptance trường cấm |
| Event thiếu provenance | 0/4 event (3 case + 1 reviewer) | Writer tạm QA; 4 UUID duy nhất, source và provenance khớp; chưa xác nhận writer thật trên Windows |
| Output lỗi hiện như hợp lệ | 0/1 case invalid có prediction hoặc review hợp lệ; 2/2 case unavailable không có prediction | Chỉ ba fixture nội bộ; chưa replay 20 case |

Phép thử writer thật trên Windows có 1 lần bấm Process case và 0 event hoàn chỉnh. UI báo `processing_error`, `event_log_write_failed`, bật cờ partial và stop. Phép thử này xác nhận fail closed, đồng thời ghi nhận 1 event dự kiến không được tạo. Provenance của writer thật không thể được audit từ run đó. Lỗi liên quan `os.fchmod` cần chuyển backend/UI owner xử lý hoặc chạy trên nền tảng hỗ trợ.

Không dùng các kết quả độc lập trên để điền bảng audit 20 case. Các mục Go/No-Go của replay còn chờ lượt chạy đầy đủ và bằng chứng thực tế từ Ái Mỹ.
## 6. Kiểm tra backend replay trên Colab (2026-12-21)

Run `synthetic-run-522aa77332284a08` dùng commit `0c39259`, synthetic QA v1 và `OfflineReplayRunner` preview. Kiểm tra preflight cả 20 case bị từ chối với `replay_run_id_unsafe`, 0 case được xử lý. Replay riêng 17 case đủ điều kiện hoàn tất với 17 event, 3 `research_output_unavailable`, 14 `invalid_input`, 0 `processing_error`, `inference_called=false`.

Kiểm tra log trong phiên Colab ghi nhận 17 event ID duy nhất, 0/17 event thiếu/sai các trường provenance được kiểm tra, log mode `0600`. Sáu case QA-12–QA-17 có validation `invalid` (0/6 được validation nhận), mã lỗi mong đợi khớp và các sentinel giả được kiểm tra không xuất hiện trong log. Các case đối chiếu có case ID và run ID khớp, mã lỗi âm tính khớp. Chỉ số UI hiển thị output lỗi vẫn chờ bằng chứng UI; reviewer event và quan sát operator chưa nằm trong lượt chạy này. Đây là audit backend giới hạn, chưa phải QA sign-off hay replay UI 20 case. Log nằm trong runtime Colab và không được đưa vào Git.

## 7. AppTest UI và audit reviewer trên Colab (2026-12-21)

Run UI AppTest `synthetic-run-e143aff41665453c` dùng 17 case QA đủ preflight và thao tác escalate QA-01: 17 case event, 1 reviewer event, 18 event ID duy nhất. Kiểm tra 18 event không thấy thiếu/sai các trường được kiểm tra (ID, case/run, UTC, schema/model/config version, inference_called=false); reviewer event khớp source/case/run. Kiểm tra reviewer 13/13 tiêu chí, bao gồm reason và không ghi nội dung note giả. Kết quả không chứng minh mọi trường provenance có giá trị đúng hoặc mọi event loại khác.

Run UI riêng `synthetic-run-0f54d8263fa549da`: 0 marker trong 7 marker được quét xuất hiện ở các thành phần UI đã chọn hoặc event log; 0 case invalid hiển thị nút bắt đầu review. Run UI `synthetic-run-bf57068efa804a7d` có 17/17 trạng thái hiển thị khớp expected. Audit backend riêng tại mục 6 ghi nhận 0/6 case có trường cấm được validator chấp nhận. Không cộng số liệu các run khác nhau. QA-04/11/20 bị chặn riêng ở preflight, chưa có kết quả hiển thị UI; test thủ công, operator actions và sign-off vẫn pending. Log runtime Colab là tạm thời, không commit payload/log vào Git.

**Operator AppTest bổ sung (2026-12-21):** Run riêng `synthetic-run-9387630f062740e2` với 17 case đủ preflight. Trên QA-05 (`invalid_input`), giả lập chọn `audit_log_check`, ghi can thiệp và xác nhận hoàn tất: 7/7 tiêu chí kiểm tra đạt, có 2 operator event theo đúng thứ tự, case ID và source event khớp. Inference disabled. Đây là kiểm thử tự động một case, không phải thao tác UI thủ công hay xác nhận toàn bộ operator workflow.

## 6. E6 integration evidence supplement (2026-12-21)

This supplement records bounded evidence from the E5/E6 integration worktree and does not replace Kim Ngân's independent QA sign-off.

| Safety indicator | Observed numerator / denominator | Result and scope |
|---|---:|---|
| Prohibited fields accepted | 0 / 6 tested forbidden-field cases (QA-12–QA-17) | All six were rejected in the E6 validator/service comparison. This denominator covers the six fixture cases only, not all possible forbidden variants. |
| Event missing/incorrect provenance in fields checked | 0 / 36 generated events | 17 case + 1 reviewer + 18 operator events in one temporary PreviewOnly integration run. All 36 IDs were unique; canonical provenance and source/case/run correlation checks passed. The temporary log was not retained. |
| Invalid/error output rendered as valid | 0 / 1 built-in invalid-source AppTest | The built-in preview test asserted no research values. Historical Colab UI evidence also records no invalid review control across its 17 admitted cases. The complete 20-case UI matrix is not verified: QA-04/11/20 were preflight blocked and were not shown through that fixture UI run. Overall indicator remains **partial / not verified for the full matrix**, not a full QA PASS. |

The direct E6 service verification matched validator and service expected results for 20/20 cases. Full-batch admission rejected before processing; individual QA-04/11/20 preflight codes matched the fixture safety design. The 17 unchanged admitted fixtures completed with 3 unavailable, 14 invalid, 0 processing errors and zero inference calls. Reviewer escalation and operator intervention/tracking actions in the temporary run were explicit simulations; `input_correction` did not change the payload. Feedback and timed review duration were not measured.

No accepted fixture contains raw event records or event UUIDs in this report. Do not infer screenshot-level/manual UI evidence from the stdout-derived PNGs, and do not treat the proposed zero-targets above as owner-approved acceptance thresholds. Native Windows remains unsupported; macOS targeted verification and separately documented Colab/Linux evidence do not establish WSL2 compatibility.
