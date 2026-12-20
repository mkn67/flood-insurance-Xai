# S5.1 — Controlled Pilot Protocol (Draft for Owner Review)

**Trạng thái:** `PENDING OWNER APPROVAL` · **Phạm vi:** offline FNOL/claims review bằng synthetic data · **Dữ liệu:** không dùng dữ liệu thật trong vòng S5.1
**Mốc nghiên cứu tham chiếu:** release `v1.0-pretest-freeze`; SPEC v5.2 FROZEN và cấu hình frozen hiện hành.

> Đây là đề xuất để owner xem xét, chưa phải phê duyệt chạy pilot. Công cụ hỗ trợ review, không tự động chấp nhận/từ chối bảo hiểm, định giá, quyết định bồi thường hoặc thay reviewer.

## 1. Mục đích và giới hạn

Kiểm tra quy trình nhập FNOL, validation, trạng thái, provenance, hiển thị và thao tác của reviewer trong môi trường cô lập. Chỉ dùng synthetic data do QA quản lý. Không train, refit, calibrate, chạy inference hay đọc Test lockbox/master/Final Test artifacts trong S5.1. Kết quả vận hành không phải bằng chứng về chất lượng mô hình hoặc hiệu quả nghiệp vụ.

Phân biệt hai cổng: **S5.2 technical implementation** có thể dùng synthetic fixtures để triển khai/kiểm thử parser, validator, state machine và provenance; fixtures không đại diện model output và không được gọi inference. **Bật inference hoặc chạy pilot chính thức** là cổng riêng, chỉ sau khi owner phê duyệt artifact, hash, missing policy, privacy/security, cohort/lịch/cap và Go/No-Go. Hoàn thành kỹ thuật bằng fixtures không tự động cấp phép inference hay pilot.

Pilot đề xuất gồm một loại hồ sơ, một luồng nhập offline và một hàng đợi review. UI luôn ghi “Research support only — reviewer quyết định độc lập”. Không có nút approve/deny, quyết định underwriting hoặc premium.

## 2. Cấu hình nghiên cứu được tham chiếu

- Release: `v1.0-pretest-freeze`.
- Phương án được đề xuất cho một tích hợp S5.2+ sau phê duyệt: V2 Mondrian CQR, nominal coverage `90%`, `tau_width_80 ≈ 149728.90 USD 2020`, `SHAP weight = 0`.
- Đề xuất dùng `point_model` bên trong `final_conformal_bundle_pretest.joblib` để point prediction nhất quán với V2 CQR. Đây là đề xuất, **PENDING OWNER APPROVAL**; không mở artifact hoặc chạy suy luận trong S5.1. Nếu chưa phê duyệt/đủ provenance, pilot chỉ trình bày trạng thái `research_output_unavailable`.
- `tau_width_80` là ngưỡng tham chiếu nghiên cứu, không phải quyết định nghiệp vụ hay ngưỡng đã được duyệt để dùng trong pilot.

## 3. Đề xuất contract trường dữ liệu

### 3.1 Model features được phép

Allowlist dưới đây lấy từ `configs/config.yaml`. Đây là ranh giới feature; không có nghĩa mọi trường đều bắt buộc hoặc đã được xác nhận nullable. Với synthetic exercise, trường có thể vắng/NULL để kiểm thử validator. Không tự điền, nội suy, gán zero, suy diễn hoặc âm thầm loại hồ sơ. Quy tắc xử lý thiếu cụ thể cho model phải được owner và contract S5.2 xác nhận trước khi tích hợp.

| Nhóm | Trường được phép làm feature `X` |
|---|---|
| OpenFEMA | `ratedFloodZone`, `elevationDifference`, `baseFloodElevation`, `lowestFloorElevation`, `lowestAdjacentGrade`, `construction_year`, `building_age_at_loss`, `numberOfFloorsInTheInsuredBuilding`, `occupancyType`, `elevatedBuildingIndicator`, `postFIRMConstructionIndicator`, `basementEnclosureCrawlspaceType`, `floodproofedIndicator`, `obstructionType`, `locationOfContents`, `numberOfUnits`, `primaryResidenceIndicator`, `rentalPropertyIndicator`, `smallBusinessIndicatorBuilding`, `agricultureStructureIndicator`, `nonProfitIndicator`, `stateOwnedIndicator`, `policyCount`, `nfipRatedCommunityNumber`, `crsClassificationCode`, `rateMethod`, `buildingDeductibleCode`, `contentsDeductibleCode`, `bldg_coverage_real_2020`, `cont_coverage_real_2020`, `total_limit_real_2020`, `latitude`, `longitude` |
| SVI | `svi_e_totpop`, `svi_e_hu`, `svi_rpl_theme1`, `svi_rpl_theme2`, `svi_rpl_theme3`, `svi_rpl_theme4`, `svi_rpl_themes` |
| NOAA | `noaa_5yr_total_events`, `noaa_5yr_flood_events`, `noaa_5yr_heavy_rain_events`, `noaa_5yr_damage_property_usd`, `noaa_5yr_hydro_damage_usd`, `noaa_5yr_hydro_active_years`, `noaa_state_5yr_tropical_events`, `noaa_state_5yr_coastal_surge_events`, `noaa_state_5yr_zone_hydro_damage_usd`, `noaa_state_5yr_tropical_active_years` |

Coordinate fields are allowed by frozen feature config but are location-sensitive: S5.1 synthetic only. Any non-synthetic use requires data/privacy owner approval and minimization controls. SVI/NOAA are feature values only when already generated under their frozen as-of/window rules; pilot must not derive them from future information.

### 3.2 Pilot metadata và envelope

**Envelope bắt buộc trên mọi input:** `pilot_case_id` (synthetic/pseudonymous, duy nhất trong run), `pilot_run_id`, `schema_version`, `data_source` với giá trị duy nhất `synthetic`. Caller cung cấp các trường này; thiếu, sai kiểu/format hoặc `data_source` khác `synthetic` là `invalid_input`. `created_at_utc` **do hệ thống tạo** khi tiếp nhận, không phải input caller; `event_time_utc` cũng do hệ thống ghi cho event. `reviewer_id` (mã giả danh), action và reason code là bắt buộc trên event reviewer tương ứng, không phải input case.

**Pilot metadata** (không bao giờ đưa vào `X`): `pilot_case_id`, `pilot_run_id`, `schema_version`, `data_source`, `created_at_utc`, `reviewer_id`, `event_type`, `event_time_utc`, `output_status`, `reason_code`, `error_code`, `config_version`, `model_version`, `artifact_verified` và artifact provenance. Caller không được gửi `split_4way` để khai báo nguồn/ngữ cảnh nghiên cứu hoặc ảnh hưởng routing; field này bị từ chối như trường cấm. Nguồn `synthetic` đến từ envelope pilot, không suy ra từ split nghiên cứu.

**Metadata nghiên cứu cũ** là các cột nguồn/đánh giá và không thuộc pilot contract: `id`, `loss_date`, `yearOfLoss`, `loss_quarter`, `as_of_date`, `age_days_at_snap`, `county_fips`, `state`, `split_4way`, `flag_coverage_invalid`, `flag_at_policy_limit`, `eval_flood_event`, `svi_vintage`, `flag_svi_matched`, `flag_noaa_county_in_hist`, `flag_noaa_state_in_hist`. Không nhận các cột này từ caller, không ghi chúng thành pilot metadata và không đưa vào `X`. Đặc biệt không nhận ID thật.

`county_fips` nếu sau này cần để tra Mondrian tier là **ngữ cảnh routing riêng**, không phải model feature hay pilot identifier: không nhận trực tiếp từ caller trong S5.1; nếu owner duyệt dùng ở bước sau, phải lấy từ synthetic fixture, tách schema, kiểm tra đúng chuỗi 5 chữ số trước khi tra tier và không ghi raw value vào event log. Việc này **PENDING OWNER APPROVAL**.

**Phân loại missing:** thiếu envelope bắt buộc hoặc feature được owner xác định là bắt buộc → `invalid_input`. Field feature được xác định optional nhưng thiếu/NULL hoặc không đủ điều kiện artifact để suy luận → input vẫn hợp lệ và `research_output_unavailable`; vẫn có thể review thủ công. Không tự điền/impute. Không chuyển dữ liệu sai kiểu/miền thành NULL: trả `invalid_input` với field/error code, không echo giá trị nhạy cảm. Config không chốt required/nullability/domain từng feature; danh sách này phải được owner duyệt trước khi inference, hiện **PENDING OWNER APPROVAL**.

**Cấm tuyệt đối trong input và `X`:** toàn bộ `forbidden_columns` từ config: `waterDepth`, `buildingDamageAmount`, `contentsDamageAmount`, `causeOfDamage`, `floodWaterDuration`, `netBuildingPaymentAmount`, `netContentsPaymentAmount`, `netIccPaymentAmount`, `amountPaidOnBuildingClaim`, `amountPaidOnContentsClaim`, `amountPaidOnIncreasedCostOfComplianceClaim`, `nonPaymentReasonBuilding`, `nonPaymentReasonContents`, `asOfDate`, `as_of_date`, `floodZoneCurrent`, `nfipCommunityNumberCurrent`, `floodEvent`, `eval_flood_event`, `core_net_loss_nom`, `total_net_loss_nom`, `core_net_loss_real_2020`, `total_net_loss_real_2020`, `y_log_core_real`, `building_damage_ratio`, `flag_at_policy_limit`, `cpi_u`, `cpi_factor_2020`; đồng thời cấm pilot nhận metadata nghiên cứu `id`, `split_4way`, `county_fips`, `as_of_date` và các cờ audit/target. Không nhận tên, điện thoại, email, số policy/claim thật, địa chỉ đường phố, tài khoản thanh toán hoặc ghi chú tự do có thông tin cá nhân. `id` gốc cũng không được dùng làm pilot identifier.

## 4. Luồng offline cho một hồ sơ

1. Operator nạp một synthetic record vào run đã đăng ký; phát sinh `pilot_case_id` không chứa dữ liệu nhận dạng.
2. Validator kiểm tra version, envelope, allowlist/blocklist, kiểu và miền đã được định nghĩa. Trường cấm hoặc dữ liệu nhạy cảm bị từ chối; không gửi hồ sơ lỗi sang model.
3. Hệ thống phát đúng một trạng thái đầu ra theo §5. Chỉ synthetic và chỉ output có provenance/được phê duyệt mới có thể hiển thị ước lượng/khoảng; S5.1 mặc định không chạy model.
4. Reviewer đọc nội dung hỗ trợ và giới hạn, rồi chọn một trong ba thao tác ở §6. Reviewer tự chịu trách nhiệm review; công cụ không quyết định.
5. Event log ghi metadata tối thiểu, trạng thái và thao tác. Không ghi raw payload, giá trị feature nhạy cảm hoặc free text vào log.
6. Operator đối soát log và phiếu phản hồi; báo cáo chỉ số vận hành tách khỏi metric nghiên cứu.

## 5. Trạng thái hệ thống

Mỗi case response có đúng một `output_status` trong enum dưới đây; các giá trị loại trừ lẫn nhau. Không dùng `accepted_for_review` như trạng thái bao trùm cho hồ sơ unavailable. Mọi event lưu `output_status` tương ứng với event/response của nó và cùng provenance contract dưới đây.

| Trạng thái | Ý nghĩa và hành vi |
|---|---|
| `invalid_input` | Vi phạm schema, thiếu trường bắt buộc, sai kiểu/miền hoặc chứa trường cấm. Không chạy model; trả mã lỗi không echo giá trị nhạy cảm. |
| `research_output_unavailable` | Input hợp lệ nhưng thiếu điều kiện suy luận (ví dụ optional feature thiếu theo policy artifact), hoặc artifact thiếu, chưa được phê duyệt, sai hash/không xác minh được. Có thể đưa cho review thủ công với đúng status này; không đồng thời mang `accepted_for_review`. Không tạo output giả. |
| `processing_error` | Lỗi nội bộ trong xử lý sau validation; fail closed, không hiện output cũ như hiện tại; ghi error code. |
| `accepted_for_review` | Input hợp lệ, artifact được phê duyệt và xác minh, inference hoàn tất và research output hợp lệ được tạo. Chỉ khi đó mới cho phép trạng thái này; không phải chấp thuận bảo hiểm. |

Mọi response và event phải có provenance envelope: `schema_version`, `model_version` (version cụ thể; nếu inference chưa chạy ghi `not_used`), `config_version`, `artifact_verified` (boolean). Khi artifact đã được xác minh, thêm `artifact_id`/tên release và `artifact_sha256` thực tế đã kiểm tra. Khi chưa xác minh, `artifact_verified=false`, hash/ID thực tế là null hoặc absent theo schema được duyệt; không được ghi như đã dùng model. `accepted_for_review` bắt buộc `artifact_verified=true`, `model_version` cụ thể và provenance output; các status khác vẫn ghi rõ provenance, không bịa version/hash. Quy tắc biểu diễn null/absent còn **PENDING OWNER APPROVAL**.

## 6. Hành động reviewer và lý do

Ba thao tác: `continue review` (tiếp tục quy trình review thủ công), `escalate` (chuyển chuyên viên/nhóm có thẩm quyền review thêm), `override/ignore suggestion` (bỏ qua hoặc không đồng ý gợi ý nghiên cứu; không ghi đè quyết định bảo hiểm).

Danh mục reason code đề xuất, áp dụng cho escalate/override và có thể dùng cho continue khi hữu ích:

- `missing_or_unclear_input`
- `out_of_scope_or_unusual_case`
- `model_output_unavailable_or_error`
- `interval_or_signal_needs_review`
- `contradicts_available_case_context`
- `policy_or_process_requires_manual_review`
- `reviewer_disagrees_with_suggestion`
- `other_non_sensitive`

`reason_code` bắt buộc cho `escalate` và `override/ignore`; `other_non_sensitive` yêu cầu ghi chú ngắn. Free text tùy chọn cho lý do khác, tối đa 240 ký tự (đề xuất), không nhập tên, liên hệ, địa chỉ, số claim/policy, nội dung sức khỏe/tài chính, chi tiết sự kiện có thể nhận diện hoặc thông tin đặc quyền. Nhắc reviewer: mô tả vấn đề xử lý chung, không kể lại hồ sơ. Reviewer ID trong log là mã giả danh. Giới hạn độ dài và cách mã hóa ID: **PENDING OWNER APPROVAL**.

## 7. Hướng dẫn reviewer

1. Chỉ dùng hồ sơ synthetic trong môi trường pilot; không chụp/chia sẻ màn hình hoặc sao chép dữ liệu ra ngoài kênh được phép.
2. Đọc trạng thái validation và provenance trước khi xem bất kỳ research output nào. `invalid_input`, `research_output_unavailable` và `processing_error` không phải kết luận về hồ sơ.
3. Nếu có output nghiên cứu được bật sau phê duyệt, xem đó là gợi ý có bất định; V2 CQR không phải xác suất hồ sơ được duyệt hay bảo đảm coverage cho từng hồ sơ.
4. Dùng một trong ba thao tác; reviewer vẫn thực hiện quy trình nghiệp vụ độc lập. Không suy ra quyết định tự động từ màu sắc, thứ hạng hoặc khoảng.
5. Chọn reason code trung thực; ghi chú ngắn, trung tính, không chứa thông tin nhạy cảm.
6. Báo ngay lỗi hiển thị, provenance, trường dữ liệu hoặc thông điệp gây hiểu nhầm cho operator; không tiếp tục hồ sơ liên quan cho đến khi được hướng dẫn.

### Phiếu phản hồi mỗi phiên (mẫu)

- `pilot_case_id`: ______  `reviewer_id` giả danh: ______  `session_time_utc`: ______
- Status hiển thị: `accepted_for_review` / `invalid_input` / `research_output_unavailable` / `processing_error`
- Thao tác: `continue review` / `escalate` / `override/ignore suggestion`
- Reason code: ______
- Trạng thái/giới hạn output dễ hiểu? Có / Một phần / Không
- Có lỗi hoặc thiếu provenance? Không / Có (error code: ______)
- Mức hữu ích cho quy trình review (1–5): ___; thời gian phiên (operator đo): ___
- Góp ý vận hành không chứa thông tin nhạy cảm (tùy chọn): ______

Phiếu không thu outcome bảo hiểm, dữ liệu nhận dạng, chi tiết claim hoặc trường hậu sự cố. Việc thu phản hồi và thang đo cần owner duyệt trước run.

## 8. Cohort, lịch và giới hạn run (đề xuất)

- **Cohort:** 2–5 reviewer được chỉ định; đây là phạm vi đề xuất từ yêu cầu S5.1, danh sách/người tham gia cần owner xác nhận.
- **Lịch:** một vòng offline, tối đa 5 ngày làm việc; 1 buổi hướng dẫn, tối đa 3 phiên review, 1 buổi debrief. Ngày bắt đầu/kết thúc chỉ đặt sau phê duyệt.
- **Volume cap:** đề xuất tối đa 20 synthetic cases tổng cộng trong vòng đầu, mỗi reviewer tối đa 10 case; không nới cap giữa run. Đây là cap thiết kế đề xuất, **PENDING OWNER APPROVAL**, không phải số liệu đã quan sát.
- **Môi trường:** local/isolated, không production integration, không shadow với dữ liệu thật. Mỗi run cố định schema/config/release và lưu provenance.
- **Lưu trữ:** event log tối thiểu; retention/xóa và quyền truy cập phải được security/privacy owner duyệt trước run.

## 9. Tiêu chí Go/No-Go và dừng

**Go sang bước triển khai tiếp theo** chỉ khi owner phê duyệt use case, cohort, lịch/cap, privacy/security checklist, schema/missing policy, reason codes, cách ghi log và tiêu chí đánh giá; QA xác nhận synthetic cases; không có lỗi critical mở; reviewer hiểu rằng output không ra quyết định. Go chỉ cho một vòng synthetic offline tiếp theo, không cho production.

**No-Go** nếu chưa rõ owner/quyền truy cập, schema hoặc missing policy; reviewer không hiểu trạng thái/giới hạn; provenance không đầy đủ; trường cấm có thể lọt qua; hoặc operator không thể dừng run.

**Dừng ngay** khi phát hiện dữ liệu nhận dạng/nhạy cảm, input trường cấm được nhận, output stale/sai version/không có provenance hiển thị như hợp lệ, lỗi làm mất/ghi sai event, truy cập trái phép, hoặc UI khiến người dùng nghĩ hệ thống đã quyết định bảo hiểm. Cô lập run, báo owner/security, bảo toàn log tối thiểu phù hợp, không tiếp tục cho đến khi điều tra và phê duyệt khởi động lại. Sự cố quyền dữ liệu hoặc bảo mật cần theo quy trình incident của tổ chức.

**Đánh giá sau run (không điền trước kết quả):** hoàn tất/không hoàn tất phiên; validation errors theo code; processing errors; p50/p95 thời gian; can thiệp operator; mức dễ hiểu/hữu ích; escalate/override theo reason; 0 trường cấm accepted, 0 output lỗi hiển thị hợp lệ, provenance đầy đủ cho mọi event/output. Owner xác nhận ngưỡng go/no-go trước run; các mục tiêu số 0 là guardrail, không phải kết quả đã đạt.

## 10. Phân công và quyết định đang chờ

- **Ái Mỹ:** Lead S5.2 Backend/Data Contract và Lead S5.3–S5.4 UI/Vận hành Pilot; ở S5.1 soạn contract đề xuất, luồng reviewer, hướng dẫn/phiếu, cohort, lịch/cap và tiêu chí vận hành.
- **Kim Ngân:** QA; synthetic data; format `pilot_case_id`; privacy/security checklist; kiểm toán event log. QA rà soát validator/output/UI liên quan ở các bước sau.
- **Owner nghiệp vụ/data/security:** phê duyệt các quyết định dưới đây trước mọi pilot run. Không được suy ra phê duyệt từ việc tài liệu này đã được soạn.

Các nội dung **PENDING OWNER APPROVAL**: use case và thông điệp UI; danh sách reviewer; cohort cuối; lịch; cap; schema version và required/nullability/domain cho từng feature; chính sách xử lý feature thiếu; lựa chọn `point_model` và bật V2 CQR; provenance/version checks và cách biểu diễn null/absent; reason codes/free text; quyền, retention/xóa và privacy/security checklist; chỉ số/ngưỡng Go/No-Go; điều kiện restart sau incident.

---

**S5.1 deliverable status:** protocol draft đã soạn để review. Đây chưa phải xác nhận owner, chưa phải pilot đã chạy và chưa triển khai S5.2.
