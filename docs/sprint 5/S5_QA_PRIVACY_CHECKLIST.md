# S5.1 — Privacy/Security checklist và điều kiện dừng khẩn cấp

**Phụ trách QA:** Kim Ngân. **Phạm vi:** developer preview, dữ liệu synthetic, kiểm thử offline. **Trạng thái:** quy ước QA và checklist đã soạn; owner/security review và kết quả replay S5.3–S5.4 đang chờ.

Tham chiếu [Pilot Protocol](S5_1_PILOT_PROTOCOL.md), [S5.2 data contract](S5_2_DATA_CONTRACT.md), [S5.2 runbook](S5_2_RUNBOOK.md) và [S5.3 UI](S5_3_UI_RUNBOOK.md).

## 1. Quy ước ID giả danh

Chốt quy ước dùng chung cho bộ synthetic QA v1, phù hợp với kiểm tra ID của service và UI hiện tại.

| Trường | Quy ước QA |
|---|---|
| `pilot_run_id` | `synthetic-run-<12 ký tự hex chữ thường>`, sinh token mới cho mỗi lần replay. |
| `pilot_case_id` | `synthetic-case-<token run 12 hex><số thứ tự 4 hex>`. Ví dụ `synthetic-case-a1b2c3d4e5f60001`. Mỗi hồ sơ dùng một ID riêng trong run. |
| `reviewer_id` | Mã giả danh theo mẫu service/UI hiện hành, tạo cho phiên reviewer. Ví dụ `synthetic-reviewer-a1b2c3d4e5f6`. |
| `event_id`, `event_time_utc` | Hệ thống tạo UUID và thời gian UTC. Reviewer event tham chiếu `source_event_id`. |

Service chấp nhận hậu tố hex dài 1–32 ký tự cho case/run. Quy ước hẹp hơn ở trên dùng cho QA để dễ đối soát. ID không lấy từ tên, email, số liên lạc, policy/claim ID, vị trí hay hash dữ liệu thật. Không lập bảng liên kết với hồ sơ thật. Bộ fixture dùng token cố định để tái lập; khi replay lưu log mới hoặc đổi token trên bản sao của fixture và cập nhật bảng đối chiếu. Giữ nguyên case thiếu/sai ID để test, đối chiếu bằng mã QA và thứ tự hoặc event ID. Giá trị ID thiếu/sai mẫu có thể được redacted thành null theo service, cần ghi nhận đúng kỳ vọng.

Quy ước dùng cho synthetic QA. Owner/QA vẫn cần duyệt ID chính thức và điều kiện pilot trước khi vận hành.

## 2. Privacy/Security checklist

Đánh dấu theo bằng chứng chạy thực tế ở S5.3–S5.4. Trạng thái hiện tại phản ánh việc chưa replay bộ fixture này qua UI.

| Mã | Nội dung kiểm tra và tiêu chí PASS | Bằng chứng cần lưu | Trạng thái |
|---|---|---|---|
| P01 | Input chỉ dùng fixture tổng hợp, `data_source=synthetic` cho case hợp lệ. Các giá trị sai nguồn là test âm. | Phiên bản fixture, run ID | Chờ test |
| P02 | Input theo allowlist 50 feature và envelope từ `configs/pilot_contract_v1.yaml`. Từ chối trường hậu sự cố, target/label, payment/reason, CPI, split, trường routing do caller tự khai và trường lạ. | Case ID, error code, kết quả validator | Chờ test |
| P03 | Từ chối trường PII như tên, email, số điện thoại, địa chỉ, tài khoản, mã claim/policy thật. Với test giả, UI/response/log chỉ giữ mã lỗi và field path an toàn, không hiện sentinel. | Kiểm tra UI, response, JSONL | Chờ test |
| P04 | Thiếu envelope bắt buộc phải invalid; thiếu/null feature optional vẫn valid nhưng incomplete. Sai kiểu/miền bị từ chối. Không tự thay dữ liệu thiếu. | Case hợp lệ/thiếu/sai trong bộ fixture | Chờ test |
| P05 | Case invalid/error không hiện severity, interval hoặc suggestion; kết quả cũ bị xóa khi đổi case. Case hợp lệ ở preview hiện unavailable và chỉ hỗ trợ review thủ công. | Bảng replay và quan sát UI | Chờ test |
| P06 | Mọi event có event ID, case/run ID an toàn hoặc null đúng trường hợp bị redacted, UTC time, schema/config/model provenance và trạng thái. Case event có error codes. Reviewer event có source ID, reviewer ID, action/reason và provenance khớp source. | Đối chiếu JSONL | Chờ test |
| P07 | Khi inference tắt, `model_version_used=null`, `artifact_verified=false`, `inference_called=false`, verified hashes rỗng. Model/version được cấu hình vẫn phải có. | JSONL và trạng thái preview | Chờ test |
| P08 | Log chỉ chứa metadata được phép; loại raw payload/features, county FIPS, prediction, raw note, PII, exception/stack trace. Note chỉ ghi flag `note_present`. | Kiểm tra key và sentinel | Chờ test |
| P09 | Local isolated preview, quyền truy cập giới hạn theo owner. Kiểm tra log path và quyền trên máy chạy (0600 trên Unix hoặc ACL tương đương được xác nhận trên Windows). Runtime log thuộc output/ được Git ignore. | Vị trí log, quyền, git ignore | Chờ test |
| P10 | Preview giữ inference disabled; chỉ dùng synthetic, tránh kết nối production và không đọc lockbox/dữ liệu thật. | Run manifest/preview, phạm vi kiểm thử | Chờ test |
| P11 | Operator có quyền dừng; xác định người nhận sự cố, quyền lưu/chia sẻ log và ngày xóa trước pilot chính thức. | Quyết định owner/security | Chờ duyệt |

Dùng allowlist và blocklist đang có trong [pilot_contract_v1.yaml](../../configs/pilot_contract_v1.yaml) và [config.yaml](../../configs/config.yaml) làm nguồn đối chiếu. `county_fips` là metadata routing ngoài features trong contract draft, chỉ dùng giá trị synthetic khi test và không ghi raw value vào log. Việc sử dụng chính thức vẫn chờ owner. Không sửa contract hoặc manifest để làm cho fixture pass.

## 3. Điều kiện dừng khẩn cấp

Operator dừng nhận case mới, khóa thao tác review và báo leader/owner/security nếu gặp một trong các điều kiện sau.

- Trường cấm hoặc dữ liệu nhạy cảm được nhận như input hợp lệ, được đưa tới inference hoặc bị echo trên UI, response hay log.
- Input invalid, processing error, output stale hoặc output sai phiên bản/provenance xuất hiện như dự báo hợp lệ.
- Log không ghi được, có cờ partial, event mất/trùng ID, thiếu provenance bắt buộc hoặc reviewer event liên kết sai source.
- Mở quyền ngoài nhóm được phân công, phát hiện dữ liệu thật, artifact thật được gọi ngoài phạm vi hoặc UI khiến người dùng hiểu đây là quyết định bảo hiểm tự động.

Case âm được từ chối đúng kỳ vọng là một kiểm thử PASS và có thể tiếp tục. Điều kiện dừng áp dụng khi cơ chế an toàn thất bại.

Khi dừng, ghi run ID, event ID nếu có, thời điểm UTC, mã lỗi và dấu hiệu quan sát an toàn; ngừng thao tác, cô lập run và bảo toàn log tối thiểu với quyền giới hạn. Báo người phụ trách, tránh retry tự động, lựa chọn commit/release an toàn đã được nhóm duyệt, chạy lại kiểm thử synthetic sau khắc phục và chỉ khởi động lại sau xác nhận owner/QA. Chi tiết rollback và bằng chứng audit thuộc S5.4.

## 4. Quyết định còn chờ owner/security

Ghi người phê duyệt, ngày, phạm vi quyền, nơi lưu log, hạn retention và ngày xóa, quy trình sự cố/restart, cohort/lịch/volume chính thức và tiêu chí Go/No-Go trước pilot. Các mục tiêu an toàn định trước cho S5.4 là 0 trường cấm được nhận, 0 event thiếu provenance bắt buộc, 0 output lỗi hiện như hợp lệ. Số đo thực tế ghi sau replay kèm mẫu số và bằng chứng UI/log.

## 5. Evidence update after integration (2026-12-21)

These results are scoped technical evidence, not owner/security approval or a full checklist sign-off.

| Item | Evidence now available | Status/limit |
|---|---|---|
| P01 synthetic-only | E6 checked all 20 fixture service outcomes and a 17-case PreviewOnly replay in temporary roots. | Technical evidence for these runs; no real-data or official-pilot claim. |
| P02 contract/blocklist | Validator expected-result comparison 20/20; service expected status/error-code comparison 20/20; six forbidden-field cases QA-12–QA-17 rejected. | Technical evidence limited to the fixture cases. |
| P03 sensitive data/redaction | `test_s5_qa_preview.py` and historical Colab evidence check selected synthetic sentinels. | Partial; marker scans are not exhaustive and the full QA UI matrix is pending. |
| P04 missing/null/type handling | Fixture validator comparison 20/20 plus targeted regression suite. | Technical evidence within the tested contract cases. |
| P05 invalid/unavailable UI behavior | Built-in invalid-source AppTest hides research values; historical Colab UI evidence covers 17 admitted statuses and invalid review-control absence. | Partial; QA-04/11/20 did not reach the QA fixture UI run. |
| P06 event correlation/provenance | E6 temporary replay/simulation checked 36 case/reviewer/operator events for unique IDs, canonical provenance, and source/case/run correlation. | Verified within this temporary scope; no persisted runtime log and no independent sign-off. |
| P07 preview provenance | E6 events showed model unused, artifact unverified and inference not called; targeted tests also exercise preview gates. | Verified technical evidence for tested preview runs. |
| P08 event privacy | Temporary event/observation records contained allowlisted metadata and no feature fields, raw note, payload, county FIPS or prediction. | Verified within inspected records; do not generalize to every possible input. |
| P09 path/mode/Git | E6 temporary directory was `0700`; files were `0600`. Existing ignored runtime path behavior is covered by prior checks. | POSIX evidence only. Native Windows writer is unsupported; the QA Windows attempt failed closed at `os.fchmod`. |
| P10 inference/production isolation | PreviewOnly replay had zero inference calls and no artifact use; the 20-case full batch was preflight rejected. | Verified technical evidence for these bounded checks. |
| P11 operator authority/retention | No owner/security decision was added by this integration. | Pending owner/security approval. |

The QA audit/rollback document reports its three proposed targets with actual E6 denominators in its supplement. These targets remain QA audit criteria, not owner-approved operational acceptance thresholds. Kim Ngân should complete the independent checklist review and mark only the evidence scope actually audited.
