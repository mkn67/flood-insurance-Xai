# S5.2 — Bộ synthetic QA v1

Bộ fixture của Kim Ngân dành cho Yến Ngân và Ái Mỹ kiểm thử cùng một contract `pilot-input.v1`. Dữ liệu được dựng thủ công từ các miền giá trị trong YAML. Tất cả giá trị là giả, bao gồm sentinel ở các case tiêu cực. Không lấy hồ sơ thật, không dùng Test.

- `cases.json` là mảng 20 input payload, có đủ 50 feature cho case hoàn chỉnh. Các case còn lại thay đổi một điều kiện để dễ xác định nguyên nhân.
- `expected_results.json` là mảng kỳ vọng theo cùng thứ tự, `input_index` bắt đầu từ 0 và `qa_case_id` từ QA-01. Kỳ vọng được xác định từ contract trước khi chạy thử, không lấy từ kết quả động của validator.
- ID mẫu sử dụng token run cố định. `county_fips="00000"` và tọa độ mẫu là giá trị giả để kiểm tra schema, không yêu cầu artefact tìm được county thật. Các mã feature string cũng chỉ là mã minh họa. Email `example.invalid` và các sentinel là giá trị test âm, không có thông tin nhận dạng thật.

| QA | Nhóm | Trường hợp | Kỳ vọng validator | Mã lỗi validator |
|---|---|---|---|---|
| QA-01 | valid | Complete synthetic profile | valid / unavailable | — |
| QA-02 | missing_optional | Missing optional elevation | valid / unavailable | — |
| QA-03 | null_optional | Explicit null optional grade | valid / unavailable | — |
| QA-04 | missing_required | Missing required run ID | invalid_input | missing_required_field |
| QA-05 | missing_required | Missing required features object | invalid_input | missing_required_field |
| QA-06 | null_required | Null required features object | invalid_input | null_not_allowed |
| QA-07 | schema | Unsupported schema | invalid_input | unsupported_value |
| QA-08 | type | String instead of integer | invalid_input | invalid_type |
| QA-09 | domain | Latitude above maximum | invalid_input | out_of_domain |
| QA-10 | domain | SVI ratio above one | invalid_input | out_of_domain |
| QA-11 | source | Unsupported data source (negative synthetic fixture) | invalid_input | unsupported_value |
| QA-12 | forbidden | Forbidden post-loss field | invalid_input | forbidden_field |
| QA-13 | forbidden | Forbidden payment prefix | invalid_input | forbidden_payment_field |
| QA-14 | forbidden | Forbidden target | invalid_input | forbidden_target_field |
| QA-15 | forbidden | Forbidden split metadata | invalid_input | forbidden_split_field |
| QA-16 | forbidden | Fake sensitive email marker | invalid_input | sensitive_field_forbidden |
| QA-17 | forbidden | Caller supplied routing tier | invalid_input | forbidden_routing_metadata |
| QA-18 | unknown | Unknown feature | invalid_input | unknown_field |
| QA-19 | domain | Malformed optional county code | invalid_input | invalid_format |
| QA-20 | identifier | Malformed pseudonymous case ID | invalid_input | invalid_format |

Đưa từng phần tử của `cases.json` vào `validate_case` hoặc interface do Yến Ngân/Ái Mỹ cung cấp. Debug/preview UI dùng `PreviewOnlyWrapper` nên mọi case valid có `research_output_unavailable`, lỗi `inference_not_approved`. Case invalid chỉ hiện mã lỗi an toàn theo contract và không cho review. Wrapper khác có thể dùng mã unavailable khác; bảng `expected_preview` dành riêng cho preview hiện tại.

Có thể chạy cả 20 case trong một batch theo giới hạn kỹ thuật hiện có. Khi kiểm thử UI, dùng bộ fixture qua cơ chế nạp test do Ái Mỹ thống nhất, vì UI hiện có selector cho fixture nội bộ và chưa hỗ trợ file upload. Mỗi lần chạy lấy bằng chứng mới, không sử dụng log có sẵn như kết quả của bộ này. Với QA-04, `pilot_run_id` vắng và QA-20 có case ID sai format, event tương ứng dự kiến có ID null; ghi mã QA và event UUID riêng để đối chiếu. Kiểm tra ID, UTC time, provenance, trạng thái, mã lỗi và việc không echo sentinel vào UI/log. Kết quả UI, review action, event log và ba chỉ số an toàn được đo ở S5.3–S5.4.

Bộ này là dữ liệu đầu vào và kỳ vọng kiểm thử; kết quả nghiệm thu pilot, inference và quyền vận hành vẫn chờ owner/QA theo protocol. Checklist S5.1 nằm tại [S5_QA_PRIVACY_CHECKLIST.md](../../../docs/sprint%205/S5_QA_PRIVACY_CHECKLIST.md).

## Kiểm tra lại trước khi bàn giao

Từ root repo, dùng Python 3.12 có PyYAML và pytest. Đoạn sau có thể chạy trong Python hoặc notebook đang ở root để đối chiếu chính xác các trường validation.

```python
import json
from pathlib import Path
from scripts.phase5_pilot_contract import validate_case

folder = Path("tests/fixtures/s5_synthetic_qa")
cases = json.loads((folder / "cases.json").read_text(encoding="utf-8"))
expected = json.loads((folder / "expected_results.json").read_text(encoding="utf-8"))
for i, (case, record) in enumerate(zip(cases, expected, strict=True)):
    assert record["input_index"] == i
    result = json.loads(json.dumps(validate_case(case).as_dict()))
    assert result == record["expected_validation"], record["qa_case_id"]
print(f"{len(cases)}/{len(cases)} fixture expectations passed")
```

Kết quả kiểm thử ngày 2026-12-21 trên Windows/Python 3.12.16 với môi trường tạm:

- 20/20 input khớp toàn bộ kỳ vọng validator (3 valid, 17 invalid). Kiểm tra thêm 50 feature của case đầy đủ, ID an toàn/null theo mẫu của service và không trùng ID case an toàn trong fixture.
- `python -B -m pytest -p no:cacheprovider tests/test_s5_2_contract.py -q` → 18 passed.
- S5.3 replay UI với bộ fixture này và S5.4 audit log vẫn chờ thực hiện.
