# Sprint 5 Log — Pilot Ứng dụng Có Kiểm soát

**Thời gian:** Tuần 5 | **Định hướng:** dựng lát cắt sản phẩm nhỏ để kiểm chứng quy trình nghiệp vụ và khả năng tích hợp, không tuyên bố mô hình đã sẵn sàng tự động quyết định.
**Trạng thái:** S5.1/S5.2 **Technical Implementation Draft Complete — Pending Review**; S5.3 **Technical Implementation Draft Complete — Pending Owner/QA Review**; S5.4 **Technical implementation and synthetic-preview evaluation complete — Official pilot and owner/QA acceptance pending**. Latest targeted 12-file suite: **277 passed, 1 skipped, 0 failed** on macOS/Python 3.12.16 (S5.2 86; S5.3 81; S5.4 108; QA preview 2 passed + 1 skipped). Minimal Streamlit Community Cloud startup/synthetic smoke evidence is recorded below; independent QA, owner/security approval and official pilot remain pending. Cloud filesystem permissions, retention, access control and multi-session concurrency were not directly verified. Colab/Linux evidence exists only within its previously documented scope; WSL2 is optional and unverified; native Windows is unsupported.

---

## 1. Mục tiêu Sprint

Xây một lát cắt underwriting-assist cho **một nhóm thẩm định nhỏ, một loại hồ sơ và một luồng xử lý giới hạn**. Pilot kiểm chứng xem công cụ có giúp chuyên viên xem hồ sơ nhất quán, phát hiện dữ liệu thiếu và ưu tiên hồ sơ cần xem kỹ hay không; không kiểm chứng khả năng thay thế chuyên viên hoặc chứng minh hiệu quả thương mại.

**Use case giả định để pilot:** khi một hồ sơ yêu cầu đánh giá tổn thất tài sản do lũ được đưa vào hàng đợi, công cụ kiểm tra cấu trúc dữ liệu và tạo một bản tóm tắt hỗ trợ chuyên viên. Nếu có model/artifact đủ điều kiện và được phê duyệt, bản tóm tắt có thể hiển thị ước lượng severity và prediction interval; nếu không, chỉ hiển thị kiểm tra dữ liệu và trạng thái `research output unavailable`. Hệ thống có thể gợi ý `review normally` hoặc `escalate for manual review`, nhưng không tự ra quyết định bảo hiểm.

Pilot chạy trong môi trường cô lập, ban đầu bằng dữ liệu tổng hợp. Chỉ chuyển sang dữ liệu lịch sử đã được phê duyệt nếu có owner dữ liệu, căn cứ sử dụng, quyền truy cập giới hạn, biện pháp bảo vệ và lịch lưu/xóa. Nếu các điều kiện này chưa sẵn sàng, Sprint vẫn có thể nghiệm thu data contract, giao diện và quy trình bằng synthetic data; không cần chờ dữ liệu thật.

## 1.1 Người dùng, phạm vi và vai trò

- **Người dùng chính:** 2–5 chuyên viên thẩm định/claims reviewer được chỉ định; con số cuối cùng do đơn vị nghiệp vụ xác nhận. Họ xem thông tin, ghi nhận nhận xét, chọn tiếp tục review hoặc escalate và luôn giữ quyền quyết định.
- **Product/underwriting owner:** xác nhận use case, trường dữ liệu, ngôn ngữ hiển thị, quy tắc escalation và tiêu chí go/no-go trước khi chạy.
- **Data/ML owner:** quản lý schema, phiên bản model/artifact, kiểm tra chất lượng và provenance; không tự ý thay đổi model hoặc ngưỡng trong pilot.
- **Pilot operator:** cấp tài khoản, theo dõi log/lỗi, xử lý sự cố và tổng hợp phản hồi; không có quyền biến output thành quyết định tự động.
- **Trong phạm vi:** một loại hồ sơ, một luồng nhập, một dashboard review, một môi trường thử nghiệm; dữ liệu giả/lịch sử đã duyệt.
- **Ngoài phạm vi:** nhiều sản phẩm bảo hiểm/địa bàn, tích hợp core system, xử lý real-time production, tự động underwriting, pricing, quyết định bồi thường hoặc đánh giá fairness/pháp lý đầy đủ.

## 1.2 Luồng xử lý một hồ sơ

1. **Tạo hồ sơ thử nghiệm:** operator nhập một synthetic claim hoặc nạp batch đã được duyệt. Mỗi record dùng `pilot_case_id` giả danh, không dùng tên/số liên lạc/địa chỉ chi tiết nếu không cần thiết.
2. **Kiểm tra đầu vào:** validator kiểm tra schema/version, kiểu dữ liệu, trường bắt buộc, miền giá trị và dấu hiệu trường bị cấm. Lỗi trả về mã/lý do cụ thể; hồ sơ lỗi không được gửi vào model.
3. **Xử lý theo trạng thái:** hệ thống ghi đúng một trong bốn `output_status` loại trừ lẫn nhau. `research_output_unavailable` vẫn có thể được reviewer xem thủ công dưới chính trạng thái đó; chỉ `accepted_for_review` đòi hỏi output nghiên cứu hợp lệ. Không thay giá trị thiếu bằng giá trị nghiệp vụ ngầm định.
4. **Tạo bản tóm tắt hỗ trợ:** hiển thị các trường được phép, ước lượng và khoảng bất định khi artifact đã qua kiểm tra nguồn gốc/phiên bản, kèm thời điểm tạo và nhãn rõ đây là output hỗ trợ. SHAP/feature explanation chỉ hiện nếu nhánh nghiên cứu tương ứng đã được chấp thuận; nếu chưa thì không thay bằng giải thích tự chế.
5. **Review của con người:** reviewer chọn `continue review`, `escalate` hoặc `override/ignore suggestion`, ghi lý do theo danh mục ngắn và có thể thêm ghi chú không chứa thông tin nhạy cảm. Không có nút approve/deny/premium.
6. **Kết thúc lượt pilot:** lưu event log tối thiểu gồm case ID giả danh, thời gian, phiên bản schema/model/config, trạng thái validator, hành động reviewer và mã lỗi nếu có. Không ghi payload nhạy cảm vào log.
7. **Đối soát:** operator tổng hợp thời gian xử lý, lỗi, tỷ lệ escalate/override và phản hồi; báo cáo tách rõ số liệu vận hành khỏi metric hiệu năng mô hình.

## 1.3 Chế độ chạy và quy mô khởi đầu

- **Chế độ mặc định:** offline replay bằng synthetic data; nạp batch nhỏ, chạy thủ công và review trong app. Có thể chạy lại để kiểm thử tính nhất quán nhưng phải giữ version/config bất biến trong mỗi đợt.
- **Shadow mode tùy chọn:** chỉ được bật sau khi dữ liệu/quyền sử dụng được duyệt. Công cụ xử lý bản sao đầu vào song song với quy trình hiện hữu; output không hiển thị cho người ra quyết định thật hoặc không được dùng để tác động outcome. Nếu không thể đảm bảo điều này, không dùng shadow mode.
- **Quy mô:** một cohort người dùng được chỉ định, tối đa một nhóm pilot và một tập nhỏ được operator quản lý. Trước khi chạy phải ghi con số hồ sơ tối đa, ngày bắt đầu/kết thúc và owner; không tự tăng quy mô giữa đợt.
- **Thời lượng:** Sprint 5 tập trung dựng và chạy một vòng ngắn; thời hạn/volume cụ thể phải được product owner chốt trước khi thực thi, không ghi số quan sát chưa có vào log.

## 1.4 Tiêu chí đánh giá pilot

Đánh giá theo bốn nhóm, ghi giá trị thực tế sau khi chạy và không đặt ngưỡng hậu nghiệm để làm đẹp kết quả:

- **Tính khả dụng:** tỷ lệ phiên hoàn tất, lỗi validation theo loại, lỗi xử lý, thời gian phản hồi p50/p95 và số lần cần operator can thiệp.
- **Tính hữu ích với reviewer:** thời gian review tự báo cáo hoặc đo trong pilot, mức dễ hiểu của trạng thái/giới hạn, tỷ lệ reviewer cho rằng cần escalate, số lần override và lý do. Đây là phản hồi sử dụng, không phải bằng chứng model chính xác hơn.
- **An toàn và kiểm soát:** số trường cấm bị chấp nhận (mục tiêu 0), số event thiếu provenance (mục tiêu 0), số lần output không hợp lệ hiển thị như kết quả hợp lệ (mục tiêu 0), khả năng dừng/rollback và truy vết thao tác.
- **Điều kiện sản phẩm:** schema ổn định, quy trình có owner, quyền dữ liệu rõ, chi phí/độ trễ sơ bộ và các phụ thuộc tích hợp được nhận diện. Chưa kết luận khả năng scale production.

Go/no-go được product owner và technical/data owner quyết định cùng nhau. Bất kỳ sự cố quyền dữ liệu, lộ thông tin nhạy cảm, output sai phiên bản hoặc UI gây hiểu nhầm rằng hệ thống đã ra quyết định đều là điều kiện dừng ngay; xử lý sự cố trước khi chạy tiếp.

## 2. Bảng theo dõi đầu việc (`S5.1` – `S5.4`)

| Mã | Tên việc | Trạng thái | Đầu ra bắt buộc |
|---|---|---|---|
| **S5.1** | Chốt use case và tiêu chí pilot | `[~]` Draft protocol đã soạn; PENDING OWNER APPROVAL | [`S5_1_PILOT_PROTOCOL.md`](./S5_1_PILOT_PROTOCOL.md): luồng synthetic offline, contract proposal, reviewer actions, hướng dẫn/feedback form, cohort/lịch/cap đề xuất, Go/No-Go và stop conditions. Chưa có owner approval hay pilot run. |
| **S5.2** | Chốt data contract và tích hợp tối thiểu | **Technical Implementation Draft Complete — Pending Review**; real-artifact inference/pilot chưa làm | [`S5_2_DATA_CONTRACT.md`](./S5_2_DATA_CONTRACT.md), [`S5_2_WRAPPER.md`](./S5_2_WRAPPER.md), [`S5_2_RUNBOOK.md`](./S5_2_RUNBOOK.md), service/manifests/validator/wrapper và targeted tests. Chưa nghiệm thu pilot; owner/QA approval pending. |
| **S5.3** | Hoàn thiện trải nghiệm review có người duyệt | **Technical Implementation Draft Complete — Pending Owner/QA Review**; current S5.3 groups **78 passed** | Audit Explorer, reviewer action validation, event correlation and trusted preview provenance checks. UI/runbook and historical smoke evidence are documented below. Inference disabled; not an official pilot. |
| **S5.4** | Controlled Offline Replay & Operational Evaluation | **Technical Implementation Draft Complete — Pending Owner/QA Sign-off and Official Replay**; final suite **107 passed** | Replay runner, observations/operator tracking, metrics aggregator, Go/No-Go report generator, Streamlit replay UI và [`S5_4_RUNBOOK.md`](./S5_4_RUNBOOK.md). Chỉ synthetic developer preview; không có model metrics hoặc quyết định Go/No-Go. |

### 2.1 S5.1 đã thực hiện

- Soạn `S5_1_PILOT_PROTOCOL.md` cho offline synthetic FNOL/claims review, human-in-the-loop, không quyết định tự động.
- Trường feature allowlist/cấm được căn vào frozen config; required/nullability/domain chưa định nghĩa trong config được đánh dấu cần chốt, không có missing-value imputation đề xuất.
- Ghi nhận mốc `v1.0-pretest-freeze`, V2 Mondrian CQR, nominal coverage 90%, `tau_width_80 ≈ 149728.90 USD 2020`, SHAP weight 0; đề xuất `point_model` trong bundle pre-Test với owner approval pending.
- Định nghĩa bốn trạng thái, ba thao tác reviewer, reason codes, hướng dẫn, phiếu phản hồi, cohort/lịch/cap và tiêu chí Go/No-Go/dừng.
- Ái Mỹ đảm nhiệm Lead S5.2 Backend/Data Contract và Lead S5.3–S5.4 UI/Vận hành Pilot; Kim Ngân phụ trách QA, synthetic data, `pilot_case_id`, privacy/security checklist và event-log audit.
- Chỉ ghi nhận soạn thảo tài liệu; không chạy pilot, không tạo số liệu quan sát, không triển khai S5.2.
- Sau owner review, protocol được làm rõ về enum `output_status` loại trừ lẫn nhau, envelope synthetic-only, pilot metadata so với metadata nghiên cứu, provenance, missing-field outcomes và ranh giới synthetic-fixture implementation với inference/pilot approval. Mọi quyết định phê duyệt vẫn pending.

### 2.2 S5.2 Phần A đã thực hiện

- Tạo versioned contract draft `pilot-input.v1`, pure validator và synthetic-only focused tests; đối chiếu 50 feature names với frozen config và xem ETL source code để ghi nhận kiểu/cast.
- Không load model/artifact, không gọi inference, không truy cập data; không triển khai wrapper, service hay UI.
- Review fix: `features` là envelope object bắt buộc; validator derives envelope key set từ YAML, giữ `feature_complete=false` trên mọi invalid input, redacts caller-controlled unknown keys, chặn forbidden prefixes không phân biệt hoa thường, reject oversized integers, và thêm optional provisional `county_fips` metadata ngoài `features` (không nhận county tier). `.venv312/bin/python -m pytest tests/test_s5_2_contract.py -v` → **18 passed**. Đây không phải QA sign-off; owner/QA approvals và provisional domains/nullability/routing vẫn pending.

### 2.3 S5.2 Phần B đã thực hiện

- Tạo frozen artifact manifest với approval pending/inference disabled và wrapper fail-closed; kiểm tra exact paths/hash trước deserialize, bundle/preprocessor schema, output provenance, tier/fallback, V2 CQR, cap và uncapped-width routing.
- Tạo wrapper tests chỉ dùng mock predictors/bundles và temporary files. Lệnh targeted gồm contract + wrapper tests → **35 passed**. Một fixture test ban đầu bị cap bởi limit synthetic; đã chỉnh fixture về zero-limit để so uncapped CQR bounds, lần chạy cuối pass.
- Không mở/hash/deserialize artifact thật, không chạy inference thật, không đọc dataset/lockbox/Final Test artifacts. Owner/QA approval và inference gate vẫn pending; chưa đánh dấu toàn bộ S5.2 hoàn thành.
- Code review follow-up: khớp bundle source thêm `maturity_days=180`; cho phép correction âm hữu hạn nhưng fail closed khi đảo cận/width âm/non-finite; positive limit yêu cầu cả hai cận không vượt limit. Hashes được pin trong runtime, manifest identity/version/approval và `test_accessed=false` được validate, bytes chỉ đọc một lần rồi chính bytes đó được hash/deserialise. Invalid input ưu tiên trước manifest và giữ safe validator paths. Tách cờ county-tier fallback khỏi pooled-quantile fallback. Combined targeted suite → **47 passed**; mock digest injection chỉ dùng test subclass/temp files. Approval còn pending.

### 2.4 S5.2 Phần C đã thực hiện

- Tạo offline Python service `process_case`/`process_batch`, batch cap 20 provisional, kiểm tra duplicate case ID và mixed run IDs; mọi response có output status/provenance và chỉ accepted status mới giữ research output đã xác minh.
- Tạo JSONL event log mặc định tại `output/phase5_pilot/events.jsonl`; log tối thiểu không chứa payload, feature values, county, prediction hay raw exception. Event failure trả `processing_error`, bỏ research output và dừng batch.
- Tạo runbook; targeted command cho contract + wrapper + service tests → **63 passed**. Tests chỉ ghi temp logs và dùng mock wrapper/model; không chạy pilot hoặc real-artifact inference. Owner/QA approvals, cap và pilot ID format vẫn pending.

### 2.5 S5.2 Phần C review fixes đã thực hiện

- Siết accepted provenance theo đúng frozen schema/model/config versions và so sánh chính xác expected/verified SHA-256 maps với `FROZEN_EXPECTED_HASHES`; provenance/output sai trả `processing_error` và bỏ research output.
- Validate đúng wrapper output schema, giá trị số hữu hạn/không boolean, interval/order/nonnegative bounds, severity/width, fallback/tier/review policy/SHAP/RQ2 và positive policy limit. Mock fixtures dùng zero limit để đúng cap semantics.
- Response trả `event_id`, `event_time_utc`, `event_logged`; fail khi log ghi lỗi, đánh dấu khả năng partial append, bỏ output và dừng batch. Operator phải dừng để kiểm tra log, không retry.
- Batch cap được kiểm tra trước validation/logging; duplicate/mixed identifiers kiểm tra độc lập feature validity. `completed` mô tả xử lý kết thúc và tách khỏi cờ tất cả case accepted. Uniqueness chỉ trong một batch call.
- Error code/field path bị giới hạn allowlist; log path mặc định cố định, từ chối symlink, kiểm regular file và đặt quyền `0600`. Temporary paths chỉ qua test injection.
- Targeted suite sau review fixes → **78 passed** với synthetic fixtures/mock wrapper/temp logs. Manifest pending, inference disabled; approvals owner/QA vẫn pending.

### 2.6 S5.2 final safety fixes đã thực hiện

- Event log yêu cầu trusted root, walk từng component mà không resolve xuyên symlink; mở no-follow, kiểm tra descriptor regular file và hardlink count trước khi chmod/ghi, giữ quyền `0600`. Default path được cố định trong `output/phase5_pilot/`.
- Response/event chỉ dùng canonical schema/model/config constants. Provenance không khớp fail closed; chỉ ghi nhận artifact/model use khi hashes và flags nhất quán. Accepted cần feature-complete và county FIPS.
- Đồng bộ allowlist với error codes thực tế từ contract và wrapper, gồm invalid type, non-finite, split/CPI và predictor/artifact codes, vẫn redacting mã không biết.
- Regression suite gồm parent symlink, file symlink/hardlink, version injection, missing county/incomplete features, error-code retention và default path. Lần chạy cuối bằng lệnh bên dưới: **86 passed, 0 failed** (contract 18, wrapper 29, service 39); manifest pending, inference disabled và mọi owner/QA approvals còn pending.

### 2.7 Gói bàn giao S5.1/S5.2 cho nhóm trưởng review

**Deliverables và chức năng**

- `docs/sprint 5/S5_1_PILOT_PROTOCOL.md`: protocol offline FNOL/claims review bằng synthetic data, human-in-the-loop, đề xuất cohort/lịch/cap, reviewer guide/form, Go/No-Go và stop conditions; quyết định vận hành chưa duyệt vẫn PENDING OWNER APPROVAL.
- `configs/pilot_contract_v1.yaml` + `scripts/phase5_pilot_contract.py`: versioned `pilot-input.v1`, allowlist 50 model features, envelope/metadata, type/domain/null/missing validation, safe error paths; không impute.
- `configs/pilot_artifacts_v1.yaml` + `scripts/phase5_pilot_wrapper.py`: manifest và V2 Mondrian CQR wrapper fail-closed, allowlisted artifact names/paths, exact registered hashes, frozen bundle/config checks và output provenance. Manifest đang `pending`, inference disabled.
- `scripts/phase5_pilot_service.py`: `process_case`/`process_batch`, schema/provenance/output validation, cap/ID checks và privacy-minimized JSONL event log. Default log path ở `output/phase5_pilot/events.jsonl`, không thuộc Git.
- `tests/test_s5_2_contract.py`, `tests/test_s5_2_wrapper.py`, `tests/test_s5_2_service.py`: synthetic fixtures, mock wrappers/models và temporary files/logs; không phải synthetic QA sign-off của Kim Ngân.
- `docs/sprint 5/S5_2_DATA_CONTRACT.md`, `S5_2_WRAPPER.md`, `S5_2_RUNBOOK.md`: contract, wrapper/provenance và hướng dẫn chạy/review.

**Four exclusive statuses:** `invalid_input` (schema/field/type/domain error); `research_output_unavailable` (valid input but inference unavailable/not approved); `accepted_for_review` (valid complete input, county metadata and verified approved research output); `processing_error` (internal/service/provenance/output/log failure). Chỉ `accepted_for_review` có `research_output`; không status nào là quyết định bảo hiểm.

**Frozen provenance and fail-closed:** release `v1.0-pretest-freeze`, V2 Mondrian CQR, nominal coverage 90%, `tau_width_80 ≈ 149728.90 USD 2020`, SHAP weight 0, frozen model/config IDs and both runtime-pinned SHA-256 values. Expected/verified provenance phải khớp; wrapper không deserialize trước verification. Service chỉ cho accepted khi version/hash/output schema hợp lệ, đủ 50 feature và có county FIPS. Caller version strings không được echo; event log không chứa payload/feature/PII. Hashes, inference enablement, point-model choice, release approval và pilot use vẫn chờ owner/QA gate.

**Code review issues đã phát hiện và cách sửa:** (1) bundle schema thiếu `maturity_days` → thêm key và check `180`; (2) wrapper từ chối correction âm hợp lệ → cho phép correction âm hữu hạn, fail khi đảo cận/width âm/non-finite; (3) positive limit invariant → kiểm cả lower/upper; (4) manifest self-claim có thể thay hash → pin exact runtime hashes, verify bytes rồi dùng chính bytes đó; (5) invalid input phải ưu tiên manifest → validator chạy trước loader; (6) fallback county bị lẫn pooled fallback → tách hai flags; (7) service provenance/output chưa strict → canonical frozen versions/hash, validate exact output schema, values and cap; (8) batch cap bị kiểm sau validation, IDs chỉ xét valid feature rows → cap trước validate, safe duplicate/mixed IDs xét độc lập; (9) event correlation/failure semantics → response trả event ID/time, `event_logged=false` và may-be-partial khi write/fsync lỗi, stop/no retry; (10) path/error privacy gaps → trusted-root component walk, no-follow fd, regular/single-link check trước chmod/write, fixed error/path allowlists. Regression suite cuối xác nhận các nhánh này bằng synthetic/mock inputs.

**Lần chạy cuối:**

```sh
.venv312/bin/python -m pytest tests/test_s5_2_contract.py tests/test_s5_2_wrapper.py tests/test_s5_2_service.py -v
```

Kết quả: **86 passed, 0 failed**. Đây là kiểm thử contract/service với fixtures synthetic và mock dependencies; không phải metric model hay bằng chứng inference/pilot. Không chạy real inference, không mở/đọc/hash/deserialize artifact thật, không truy cập dataset/master/Test lockbox/Final Test artifacts. `git diff --check` sạch; không stage/commit/push.

**Pending/giới hạn:** owner và QA chưa phê duyệt schema/domain/nullability, county routing, artifact/hash release, point-model choice, manifest approval/inference enablement, official `pilot_case_id`, privacy/security/retention checklist, batch cap 20, cohort/calendar/volume và Go/No-Go. Batch uniqueness hiện chỉ trong một `process_batch` call; không có coordination giữa nhiều process. Không có UI, production integration hoặc pilot run. Giữ trạng thái **Technical Implementation Draft Complete — Pending Review**.

### 2.8 S5.3 Phần A — Controlled Audit Explorer UI

- Tạo `app/phase5_pilot_app.py`, Streamlit app độc lập với Sprint 4: một luồng review duy nhất, banner advisory cố định, synthetic-only developer preview, owner approval pending, inference disabled và không có upload. Chỉ nút **Process case** gọi backend. Default dùng `PreviewOnlyWrapper` luôn unavailable và không đọc manifest/artifact, nên thay đổi manifest ngoài ý muốn không thể mở inference.
- Run ID theo regex service, sinh một lần/Streamlit session; case IDs theo regex và khác nhau trong run. UI giữ validated `event_id`, UTC `event_time_utc`, `event_logged`; accepted cần local/backend validation khớp, frozen provenance/hash đúng, complete features, county FIPS, schema output hợp lệ và event log confirmed. Event lỗi/thiếu correlation/partial set persistent stop flag; nút Process bị disable và case change/rerun không xóa flag.
- UI chỉ render summary allowlist khi input valid (coverage limits, building age, floors, rated flood zone); không render summary cho input invalid, và không render county/coordinates/raw payload. Bốn status không accepted không hiện prediction. Error log hướng operator dừng và kiểm tra.
- Tạo `tests/test_s5_3_ui.py`: AppTest, mock backend và temp event log. Lần chạy cuối `.venv312/bin/python -m pytest tests/test_s5_3_ui.py -v` → **17 passed, 0 failed**. Regression gồm IDs, stable run, correlation, accepted log failure/stop persistence, validation mismatch, profile allowlist, invalid payload privacy và preview-only no-inference. Không dùng mock output làm metric mô hình.
- Tạo `S5_3_UI_RUNBOOK.md` cập nhật luồng, stop semantics và safe preview. Chưa triển khai reviewer actions/reviewer-action event logging. Không truy cập dataset/master/Test lockbox/Final Test artifacts/artifact thật; không chạy inference/pilot. Owner/QA approvals còn pending.

**Snapshot sau S5.3 Part A (trước Part B):** S5.1/S5.2 giữ **Technical Implementation Draft Complete — Pending Review**; Part A có 17 targeted tests pass; owner/QA review pending.

### 2.9 S5.3 Phần B — Human-in-the-loop Reviewer Actions

- Tạo `scripts/phase5_pilot_review.py` pure validator với đúng ba action và tám reason codes từ S5.1; không thêm reason nghiệp vụ. Escalate/override bắt buộc reason, continue cho phép để trống; `other_non_sensitive` cần note, giới hạn 240 ký tự. Reviewer ID phải là synthetic pseudonym theo regex an toàn.
- Mở rộng UI với review form, reason dropdown, note cảnh báo không nhập dữ liệu nhạy cảm và nút **Confirm review action**. Accepted có ba action; unavailable chỉ continue/escalate; invalid/error/stop hoặc event correlation không hợp lệ bị chặn. Các availability/ID/note rules còn provisional, owner/QA approval pending.
- Draft gắn đúng case/run/reviewer/source event IDs, lưu action/reason/note-present flag, không lưu raw note trong draft; clear-on-submit xóa note field. Draft hiển thị “Draft action validated — not yet written to audit log.” Không ghi reviewer event JSONL trong Part B; form submit không gọi lại backend hoặc append event.
- Tạo `tests/test_s5_3_review.py` và mở rộng AppTest. Lệnh `.venv312/bin/python -m pytest tests/test_s5_3_ui.py tests/test_s5_3_review.py -v` → **45 passed, 0 failed** (17 UI + 28 pure-review tests). Cover action availability, reasons/note bounds, event correlation, PII/raw-note exclusion, stale state, rerun/no duplicate and no reviewer event write.
- Cập nhật `S5_3_UI_RUNBOOK.md`. Chưa triển khai reviewer event logging (Part C), pilot hoặc production; manifest/inference/owner/QA gates giữ nguyên pending. Không truy cập Test lockbox, dataset, master dataset, Final Test hay artifact thật.

**Trạng thái Sprint 5 hiện tại:** S5.1/S5.2 **Technical Implementation Draft Complete — Pending Review**; S5.3 Parts A–B technical draft complete, combined targeted suite 45 passed; owner/QA review pending; S5.3 Part C/S5.4/pilot chưa bắt đầu.

### 2.10 S5.3 Phần C — Reviewer Action Event Log Integration

- Tạo `scripts/phase5_pilot_review_log.py`, dùng cùng `JsonlEventLog` và event JSONL của S5.2. Trước khi ghi, logger đọc đúng event log dưới trusted root, từ chối symlink/hardlink, malformed/partial JSONL và xác minh source UUID duy nhất là `case_processed`, đúng case/run, `validation_status=valid` và status có thể review (`accepted_for_review` hoặc `research_output_unavailable`). Không thể review source `invalid_input` hay `processing_error`.
- Reviewer event mới có event ID, source event ID, synthetic case/run/reviewer IDs, UTC time, source validation/output status, action/reason/note-present và provenance được sao chép từ source event đã xác minh. Provenance/version/hash không nhận từ UI/caller. Raw note, input/features, county FIPS, prediction, PII, raw exception/stack không được ghi.
- Idempotency provisional theo `(source_event_id, reviewer_id)`: submit lặp giống action/reason/note-present trả lại event ID cũ, không append dòng mới; action hoặc metadata khác bị reject. Kiểm tra và append nằm trong critical section cho offline single-process; không tuyên bố an toàn multi-process/production.
- UI chỉ ghi sau nút xác nhận và validation. Chỉ báo success cùng reviewer event ID sau append thành công. Lỗi kiểm tra source hoặc append không báo success, bật persistent stop và yêu cầu operator dừng/kiểm tra log; không tự retry. Rerun không submit lại, đổi case xóa draft.
- Rà soát `tests/test_s5_3_ui.py`: bỏ các function trùng tên trước đó để pytest không che khuất định nghĩa; giữ/gộp assertion vào một bộ kiểm tra duy nhất. Tạo `tests/test_s5_3_review_log.py` với complete synthetic source events, provenance, idempotency/conflict, malformed/partial log, symlink/hardlink, append failure và privacy assertions.
- Lần chạy cuối đúng targeted suite S5.2–S5.3: **139 passed, 0 failed** — S5.2 contract/wrapper/service **86**, S5.3 UI **19**, pure review **19**, reviewer event log **15**. Chạy bằng `.venv312/bin/python -m pytest tests/test_s5_2_contract.py tests/test_s5_2_wrapper.py tests/test_s5_2_service.py tests/test_s5_3_ui.py tests/test_s5_3_review.py tests/test_s5_3_review_log.py -v`. Mock accepted output chỉ kiểm tra guard/UI/log schema, không phải metric mô hình.
- Không truy cập Test lockbox, dataset/master, Final Test hay artifact thật; không inference, pilot, production, commit hoặc push. PreviewOnlyWrapper và inference-disabled/manifest-pending giữ nguyên. Owner/QA approval còn pending; concurrency giới hạn single-process. S5.4 chưa triển khai.

**Trạng thái Sprint 5 sau S5.3 Part C:** S5.1/S5.2 và S5.3 A–C là implementation drafts chờ review; combined targeted suite có **149 passed, 0 failed**; owner/QA approval vẫn pending. Không tuyên bố nghiệm thu pilot.

### 2.11 S5.3 final safety fixes

- `ReviewerActionEventLogger` giờ tự kiểm tra action/reason/note flag, synthetic reviewer/case/run IDs và canonical source UUID thay vì tin `draft.valid`. Override chỉ được ghi khi source event thực tế là `accepted_for_review`; draft khẳng định accepted không thể vượt source `research_output_unavailable`. Logger so khớp source status và UTC event time với context hiện đang review.
- Trước idempotent success, reviewer event cũ phải qua kiểm tra schema đầy đủ, UUID/time, case/run/reviewer/source correlation, action/reason và provenance giống source. Log reader kiểm tra mọi path component qua trusted root, dùng `lstat` và `O_NOFOLLOW|O_NONBLOCK`, từ chối symlink/hardlink/non-regular (FIFO không làm process treo), JSONL partial/malformed, duplicate event IDs và metadata không hợp lệ. Chỉ event log Sprint 5 được đọc.
- UI xác thực response logger gồm `recorded is True`, event ID UUID canonical và schema response chính xác. Nếu source check, append hoặc response lỗi: clear kết quả/output hiện tại, bật stop bền trong session, rerun an toàn một lần không submit lại, khóa Process case và review form; operator nhận thông báo allowlist, không thấy raw exception.
- Regression tests mới: forged draft/override status, source status/time mismatch, malformed existing reviewer event/provenance, duplicate IDs, FIFO no-block, path links, logger response false/invalid ID/unknown field, UI output clear/stop persistence. Không xóa test cũ; `tests/test_s5_3_ui.py` không còn function trùng tên.
- Lệnh cuối theo yêu cầu: `.venv312/bin/python -m pytest tests/test_s5_2_contract.py tests/test_s5_2_wrapper.py tests/test_s5_2_service.py tests/test_s5_3_ui.py tests/test_s5_3_review.py tests/test_s5_3_review_log.py -v` → **149 passed, 0 failed** — 86 S5.2 contract/wrapper/service + 22 S5.3 UI + 19 pure review + 22 reviewer event log. `git diff --check` sạch.
- PreviewOnlyWrapper, synthetic-only, manifest pending và inference disabled được giữ. Không truy cập Test lockbox/dataset/master/Final Test/artifact thật, không chạy pilot, không triển khai S5.4, không commit/push. Owner/QA approval vẫn pending; logger concurrency chỉ hỗ trợ offline single-process.

**Trạng thái hiện tại:** Technical implementation draft S5.1–S5.3 chờ owner/QA review; S5.4 chưa bắt đầu; không tuyên bố nghiệm thu pilot.

### 2.12 S5.3 manual smoke test và read-only audit — 2026-12-20

- **Manual UI smoke test:** chạy Streamlit local trên MacBook với Python **3.12.16**; hoàn tất **5/5 bước PASS**. (1) Khởi động giao diện thành công. (2) Complete synthetic preview: validation `valid`, output `research_output_unavailable`, error `inference_not_approved`. (3) Reviewer escalation được ghi nhận; action `escalate`, reason `model_output_unavailable_or_error`, `note_present=true`; UI báo **Reviewer action recorded**. (4) Invalid source preview: validation `invalid`, output `invalid_input`, error `unsupported_value`; reviewer actions không khả dụng. (5) Incomplete synthetic preview: validation `valid`, output `research_output_unavailable`; manual review khả dụng, override bị disable.
- Đây là technical smoke test với built-in synthetic fixtures, không phải pilot chính thức hoặc đánh giá performance mô hình. PreviewOnlyWrapper vẫn hoạt động; inference disabled. Chưa dùng official synthetic QA dataset của Kim Ngân.
- **Read-only audit** `output/phase5_pilot/events.jsonl`: **10/10 tiêu chí PASS**. Có **3** `case_processed` và **1** reviewer action event thuộc phiên; trong đó **2** case `research_output_unavailable`, **1** case `invalid_input`. Có **0** dòng malformed và **0** event ID trùng. Reviewer event nối đúng source event và case/run/reviewer IDs. Event không lưu raw note, raw payload, feature hoặc prediction fields. Cả bốn event ghi nhận model unused, `artifact_verified=false`, `inference_called=false`. File mode **0600**, đường dẫn được Git ignore.
- Runtime event log không được đưa vào Git. Chưa xác minh concurrency production hoặc inference với model thật. Owner/QA approval vẫn pending; S5.4 chưa thực hiện.

**Bàn giao S5.3:** **Technical Implementation Draft Complete — Pending Owner/QA Review**. Kết quả smoke test/audit chỉ xác nhận luồng synthetic local và cấu trúc event, không phải pilot acceptance hay model performance evidence.

### 2.13A S5.1–S5.2 — Gói QA Kim Ngân (2026-12-21)

- S5.1 có [Privacy/Security checklist và điều kiện dừng](S5_QA_PRIVACY_CHECKLIST.md), quy ước synthetic case/run IDs tương thích mẫu event log và các mục cần owner/security duyệt trước pilot.
- S5.2 có bộ [synthetic QA v1](../../tests/fixtures/s5_synthetic_qa/README.md), gồm `cases.json` và `expected_results.json` tách riêng. Có 20 case tổng hợp, 3 valid và 17 invalid, bao phủ hồ sơ đầy đủ, thiếu/null optional, thiếu/null bắt buộc, lỗi kiểu/miền/schema/nguồn/ID, trường cấm và trường lạ. Kỳ vọng preview và ID event được ghi theo từng case.
- Kiểm tra trên Windows/Python 3.12.16 bằng validator hiện hành cho kết quả 20/20 fixture khớp kỳ vọng. Case đầy đủ có đúng 50 feature. Các ID an toàn không trùng và trường hợp ID thiếu/sai có kỳ vọng null đúng pattern service. `pytest tests/test_s5_2_contract.py -q` cho kết quả 18 passed trong môi trường tạm.
- Gói QA sẵn sàng cho review S5.1 và chia sẻ S5.2 trên nhánh riêng. S5.3 cần replay bộ JSON qua UI theo cơ chế tích hợp thống nhất với Ái Mỹ. S5.4 và các số đo an toàn thực tế vẫn chờ kiểm thử; manifest/inference và approval giữ trạng thái theo runbook.

### 2.13B S5.3–S5.4 — QA chuẩn bị và kiểm thử preview độc lập (2026-12-21)

- Tạo [bảng kiểm thử UI 20 case](S5_3_QA_UI_TEST_MATRIX.md) và [mẫu audit event log, hướng dẫn dừng/rollback](S5_4_QA_AUDIT_ROLLBACK.md). Bảng 20 case giữ trạng thái chờ replay; tiêu chí audit ghi tử số/mẫu số và xử lý trường hợp thiếu bằng chứng.
- Chạy `pytest tests/test_s5_qa_preview.py -q -s` trên Windows/Python 3.12.16 với Streamlit AppTest: 3 passed trong 9,45 giây. Kiểm tra độc lập dùng 3 fixture nội bộ, 4 event qua writer tạm QA (3 case + 1 reviewer), 4/4 schema/provenance đạt, 0/1 case invalid hiện research output và 2/2 sentinel giả trong phản hồi backend bị ẩn.
- Phát hiện bộ ghi log thật trên Windows gọi `os.fchmod` không được hỗ trợ: 1 lượt xử lý cho `processing_error` với `event_log_write_failed`, 0 event hoàn chỉnh, UI bật stop và chặn xử lý tiếp. Đã kiểm tra fail closed. Cần chuyển backend/UI owner xử lý hoặc chọn môi trường hỗ trợ. Writer tạm chỉ kiểm chứng UI và cấu trúc event, không kiểm chứng quyền file/an toàn ghi log chính.
- Các số đo an toàn của replay 20 case vẫn chờ tích hợp fixture với UI và log replay. Chưa thực hiện pilot chính thức.

### 2.13 S5.4 — Controlled Offline Replay & Operational Evaluation

**Trạng thái:** **Technical Implementation Draft Complete — Pending Owner/QA Sign-off and Official Replay.** Phạm vi S5.4 mới chỉ chạy synthetic developer preview; owner/QA sign-off và official replay chưa thực hiện.

**Deliverables:**

- `scripts/phase5_pilot_replay.py`: bounded offline runner, run-isolated manifest/events/attempts/summary và fixed PreviewOnly adapter.
- `scripts/phase5_replay_observations.py`: reviewer observation schema và independent `operator_observations.jsonl`, có tracking-complete confirmation cho từng attempted case.
- `scripts/phase5_operational_metrics.py`: kiểm tra audit/correlation/provenance rồi tính operational availability/usefulness, với missing metrics là unavailable/not measured.
- `scripts/phase5_gonogo_report.py`: report generator chỉ lấy validated metrics; mặc định `PENDING OWNER/QA DECISION`.
- `app/phase5_replay_review_app.py`: Streamlit controlled replay UI cho synthetic fixtures, reviewer actions, observations, metrics và finalize report.
- `docs/sprint 5/S5_4_RUNBOOK.md`: kiến trúc, luồng chạy, metric definitions, QA coordination, stop conditions và targeted tests.

**Final automated targeted suite:** **256 passed, 0 failed**. Breakdown: S5.2 **86**; S5.3 **63**; S5.4 replay **30**; observations **34**; metrics **25**; report **8**; UI **10**. S5.4 tổng **107** test. Test dùng synthetic fixtures, temporary directories và mock clock; đây là regression evidence, không phải model-performance evidence hoặc QA sign-off.

#### Smoke test trước independent intervention tracking fix

Run `synthetic-run-d048fa57145b4817`: 3/3 cases completed, gồm 2 `research_output_unavailable`, 1 `invalid_input`; ghi nhận 2 reviewer actions (1 continue, 1 escalate). Completion rate **100%**, escalation rate **50%**, feedback response rate **50%**. Processing latency p50 **0.189084 ms**, p95 **1.974421 ms**; review-duration p50 **193573.275604 ms**, p95 **210437.073398 ms**. Intervention/override metrics **N/A**. Read-only audit **8/8 PASS**. Đây là một run riêng và số liệu không được gộp với run sau fix.

Review smoke test này phát hiện invalid case không có independent operator-intervention tracking control, nên không thể xác nhận tracking coverage cho mọi attempted case. Khắc phục bằng schema/log operator riêng, không phụ thuộc reviewer event; cho phép tracking mọi case có case event hợp lệ, kể cả invalid input; cho phép nhiều intervention events/case và yêu cầu confirmation tường minh để đánh dấu tracking complete. Metrics chỉ cung cấp intervention count/rate chính thức khi mọi attempted case đã được track.

#### Smoke test sau fix

Run `synthetic-run-98a19f5761584abd`: 3/3 cases completed, tracking completeness **3/3**; có **1 simulated intervention** với reason `input_correction`, gắn với invalid case. Intervention rate **1/3 events/case**. Processing latency p50 **0.993 ms**, p95 **2.793 ms**. Reviewer metrics **N/A**; audit **7/7 PASS**. Intervention chỉ mô phỏng thao tác smoke test: không sửa payload và không đại diện cho pilot thực tế. Hai smoke-test run được giữ riêng, không gộp metrics.

#### Kim Ngân QA fixture integration verification

Đọc fixture JSON tại commit `cd8b17d` qua `git show`, xử lý trong memory và dùng temporary directories. Validator đạt **20/20 PASS**; service với PreviewOnly adapter được inject tường minh đạt **20/20 PASS**, bao gồm safe ID redaction, event correlation, expected statuses/error codes và privacy. Full 20-case batch bị preflight reject trước khi tạo output hoặc xử lý case; QA-04 (missing run ID), QA-11 (negative source) và QA-20 (invalid case ID) bị admission block đúng thiết kế. 17 admitted cases chạy trong replay cô lập: **3** `research_output_unavailable`, **14** `invalid_input`, **0** `processing_error`, completion **100%**, **0 inference calls**. Đây là technical QA verification, không phải QA sign-off, official replay hay pilot acceptance; UI QA matrix vẫn chưa nghiệm thu.

#### Code review fixes và safety gates A–D

- **A — replay runner:** kiểm chứng event correlation bằng event log thực, reject response/provenance/output bất thường và dừng sớm khi audit failure; harden toàn bộ path components, symlink/hardlink/non-regular-file checks, private permissions, fail-closed writes và counter invariants. Giữ canonical versions cùng PreviewOnly adapter; không đọc manifest/artifact để chạy model.
- **B1 — observations:** review duration chỉ đo từ Start review timer đến reviewer confirmation; feedback/reason enums provisional, không tự tạo thời gian/feedback. Sau smoke-test phát hiện tracking thiếu cho invalid case, tách operator observations khỏi reviewer events, thêm per-case tracking confirmation và regression coverage cho legacy compatibility, duplicate/correlation/path/finalize failures.
- **B2 — metrics:** chuẩn hóa intervention count thành số event và rate thành events/attempted case, chỉ available khi tracking đầy đủ; thêm observed count riêng khi tracking thiếu. Kiểm tra completion không diễn giải thành acceptance/model success; percentiles dùng linear interpolation `(n-1)*q`; malformed/inconsistent audit fail closed, denominator thiếu/0 là N/A.
- **C — report:** chỉ render allowlisted, validated metrics; partial run và unavailable values được nêu rõ; không đặt threshold, không quyết định Go/No-Go, model performance metrics luôn not measured khi inference disabled.
- **D1 — UI:** replay chỉ chạy theo explicit action, run isolation, stop flag bền qua rerun, reviewer/operator logging có xác nhận, không double-submit hoặc append sau finalize; invalid case khóa reviewer action nhưng vẫn hỗ trợ operator tracking. Không upload dữ liệu hoặc nhận arbitrary paths.

**Giới hạn/pending:** official replay và QA UI matrix chưa nghiệm thu; owner/QA approval, thresholds, retention policy, privacy/security checklist và cohort vẫn pending. Windows writer compatibility chưa xác minh. Reviewer duration là timed interval từ lúc bấm Start review đến confirmation, không phải total review time hoặc thước đo năng suất. Go/No-Go vẫn **PENDING OWNER/QA DECISION**; model metrics not measured, inference disabled. Runtime logs không đưa vào Git.

### 2.14 QA compatibility finalization — Parts B1/B2/B3 and WSL2 decision

**Part B1 reproduction:** the S5.3 UI suite returned **26 passed, 3 failed**. The three failures reproduced QA-04 missing `pilot_run_id`, QA-20 unsafe `pilot_case_id`, and a response-ID mismatch. For QA-04/20 the service correctly wrote `invalid_input` and redacted the bad identifier, while the UI changed status to `processing_error` because it required both IDs to pass the normal valid-case check. The response-ID mismatch was not compared with request/event IDs.

**Part B2 fix:** UI validation became status-aware. Invalid records retain `invalid_input` only when the local validator agrees, the expected unsafe/missing ID is redacted, the remaining identifier matches request/event, and response/event correlation is valid. Valid/unavailable and accepted cases still require safe IDs. The UI verifies the actual event log and rejects response-ID mismatch. Results: **29/29 S5.3 UI tests passed** and **263/263 combined S5.2–S5.4 targeted tests passed** on macOS/Python 3.12.16. QA-11 remained valid as the invalid-source control.

**Part B3 provenance regression:** before the fix, the expanded UI suite returned **34 passed, 3 failed**. The failures reproduced an unavailable response with non-null `model_version_used`, a response/event pair consistently claiming inference-enabled provenance, and invalid input with inference-enabled provenance. Preview mode is now determined from the trusted `PreviewOnlyWrapper` execution configuration, not response claims. In preview mode response and event must both carry `model_version_used=null`, `artifact_verified=false`, `inference_called=false`, and empty `verified_artifact_hashes`. Mismatch becomes `processing_error`, sets audit stop, hides output, and blocks reviewer actions. Existing accepted-output test scenarios remain present. Final results: **37/37 S5.3 UI tests passed**; **271/271 combined S5.2–S5.4 targeted tests passed, 0 failed** on macOS/Python 3.12.16. These tests are synthetic/mock regression checks, not inference or model-performance results.

**Platform decision:** S5.2–S5.4 event writers retain POSIX `os.fchmod` and current descriptor/path protections. Windows-native file/ACL support is not implemented; removing or skipping `fchmod` would weaken security and is not accepted. The team selected WSL2 with Ubuntu 24.04, Python 3.12, and repository/venv under the Linux home filesystem as the intended Windows-hosted QA environment; `/mnt/c` and Windows-mounted worktrees are excluded. macOS has been tested. Linux/WSL2 runtime compatibility is pending and has not been marked PASS. QA sign-off, owner/security approval and official pilot remain pending.

**C1 scope note:** `scripts/phase5_secure_io.py` and `tests/test_s5_secure_io.py` are untracked prototypes from a separate experiment. They are unintegrated, do not replace or modify current event writers, are not part of the QA compatibility handoff, and must not be staged with this change.

### 2.4 Phân công chi tiết (2 thành viên: Kim Ngân & Ái Mỹ)

> **Cập nhật bối cảnh sau Phase 5 (`v1.0-pretest-freeze`):** Sprint 1–4 và Final Test đã hoàn tất. Khi tích hợp phần suy luận tùy chọn ở S5.2/S5.3, chỉ được dùng artifact **Pre-Test đã khóa** (`V2 Mondrian CQR`, `tau_width_80 = $149,729`, `M3`/`M2`, **không** dùng `SHAP` cho routing do RQ2 âm tính). Tuyệt đối không mở/đọc `flood_test_lockbox.parquet` trong Sprint 5.

| Mã việc | Kim Ngân *(Lead kỹ thuật & Kiểm soát dữ liệu)* | Ái Mỹ *(Lead UI Review & Vận hành Pilot)* | Ranh giới chốt cứng |
|---|---|---|---|
| **S5.1** *(Đồng chủ trì)*<br>Chốt use case & tiêu chí pilot | • Soạn danh sách trường được phép / trường bị cấm (post-loss, nhạy cảm).<br>• Lập Privacy/Security checklist và điều kiện dừng khẩn cấp.<br>• Ghi nhận cấu trúc `pilot_case_id` giả danh. | • Chốt 1 luồng review cụ thể, danh mục ngắn lý do `escalate` / `override`.<br>• Soạn tài liệu hướng dẫn giới hạn output cho 2–5 reviewer và mẫu phiếu phản hồi.<br>• Chuẩn bị khung lịch chạy, volume cap, cohort để owner ký duyệt. | Product/Underwriting owner phải chốt trước volume cap, ngày bắt đầu/kết thúc và tiêu chí go/no-go; không tự tăng quy mô giữa đợt. |
| **S5.2**<br>Ngân Lead · Mỹ test chéo | • Định nghĩa data contract có phiên bản (input/output JSON/Parquet schema).<br>• Viết validator kiểm tra kiểu dữ liệu, trường bắt buộc, miền giá trị, trường bị cấm — không tự điền giá trị thiếu.<br>• Cài luồng API hoặc batch interface xuất 4 trạng thái (`accepted_for_review`, `invalid_input`, `research_output_unavailable`, `processing_error`) kèm provenance.<br>• *(Nếu nối model Pre-Test đã khóa:)* đóng gói wrapper cô lập `V2 Mondrian CQR` (`tau_width_80`), fail-closed khi thiếu/sai hash artifact, không tự chế SHAP.<br>• Tạo bộ synthetic data phủ đủ case hợp lệ, thiếu, sai miền, chứa trường cấm và `event_log` tối thiểu (không ghi payload nhạy cảm). | • Đọc thử output thật từ S5.2 để xác nhận mã lỗi và trường provenance đủ rõ để hiển thị lên UI.<br>• Gửi ngược danh sách trường hợp lỗi khó hiểu để Ngân chỉnh thông báo lỗi. | Không kết nối hệ thống production, không đọc/mở tập Test hoặc lockbox; hồ sơ lỗi không được đi tiếp vào model. |
| **S5.3**<br>Mỹ Lead · Ngân test chéo | • Rà soát logic tích hợp trên UI: xác nhận `invalid_input` không hiển thị như kết quả hợp lệ, không tự nối artifact chưa duyệt.<br>• Kiểm tra thao tác bấm trên UI ghi đủ `case_id`, thời gian, version schema/model/config và mã lỗi vào `event_log`. | • Dựng Audit Explorer đúng 1 luồng review:<br>– Hiển thị trường được phép + trạng thái validator.<br>– Chỉ hiện severity/interval khi artifact hợp lệ; chưa có thì hiện rõ `research output unavailable` (không tự chế SHAP).<br>– Làm 3 thao tác: `continue review`, `escalate`, `override/ignore suggestion` + dropdown lý do + ô ghi chú (cảnh báo không nhập thông tin nhạy cảm).<br>• Gắn nhãn rõ ở mọi màn hình rằng đây là output hỗ trợ, không phải quyết định bảo hiểm. | Không có nút approve/deny/premium; không dùng con số giả hay output Validation chưa duyệt làm kết quả như thật. |
| **S5.4**<br>Mỹ Lead · Ngân phối hợp | • Kiểm toán `event_log` sau đợt replay để đo 3 chỉ số an toàn (mục tiêu: **0** trường cấm được nhận, **0** event thiếu provenance, **0** output lỗi hiển thị như hợp lệ).<br>• Viết hướng dẫn dừng/rollback, hướng dẫn chạy lại (README) và test liên quan. | • Điều phối đợt offline replay bằng synthetic data với version/config bất biến mỗi đợt.<br>• Tổng hợp 2 nhóm số liệu vận hành: **tính khả dụng** (tỷ lệ hoàn tất, lỗi theo loại, p50/p95, số lần operator can thiệp) và **tính hữu ích** (thời gian review, độ dễ hiểu, tỷ lệ escalate/override + lý do).<br>• Soạn báo cáo Go/No-Go tách riêng số liệu vận hành khỏi metric model. | Không bật shadow mode nếu chưa duyệt quyền dữ liệu; không điền số quan sát chưa chạy và không xem Sprint 5 là đạt Gate 5 cũ. |

## 3. Ranh giới dữ liệu và nghiên cứu

- Sprint 5 không đọc/đánh giá Test và không mở lockbox. Không dùng Test để demo, chọn ngưỡng, hiệu chỉnh, huấn luyện hay đánh giá pilot.
- Cho đến khi Gate 3–4 và artifact được phê duyệt, UI phải hiển thị rõ kết quả research unavailable/pending; không điền số liệu giả hoặc biến Validation prototype thành kết quả production.
- Validation/synthetic chỉ dùng cho kiểm thử giao diện, data contract và quy trình; kết quả không chứng minh hiệu quả ngoài mẫu hay khả năng chuyển giao sang thị trường khác.
- Các trường post-loss, thông tin nhạy cảm và dữ liệu không cần thiết phải bị loại khỏi input; lưu audit log theo nguyên tắc tối thiểu hóa dữ liệu.
- Không tự động chấp nhận hồ sơ, từ chối bảo hiểm, đề xuất premium hoặc thay thế thẩm định viên trong Sprint này.

## 4. Definition of Done — Pilot Gate

- `[ ]` Use case, người dùng, dữ liệu, thời hạn, tiêu chí go/no-go và chủ sở hữu nghiệp vụ được ghi nhận.
- `[ ]` Cohort, volume cap, lịch chạy, quyền truy cập và điều kiện dừng được chốt trước pilot; reviewer được hướng dẫn về giới hạn của output.
- `[ ]` Data contract có schema/version, validation, lỗi dễ hiểu và provenance; có test với dữ liệu tổng hợp.
- `[ ]` Luồng end-to-end chạy trong môi trường cô lập, không kết nối production và không phát sinh quyết định bảo hiểm.
- `[ ]` Người review có thể hiểu trạng thái/giới hạn, override hoặc escalate; mọi thao tác pilot có log phù hợp.
- `[ ]` Privacy/security checklist và quyền sử dụng dữ liệu được duyệt trước khi dùng dữ liệu không tổng hợp.
- `[ ]` Chỉ số vận hành được định nghĩa trước; kết quả thực đo được phân biệt khỏi metric model và không dùng để tuyên bố tác động nhân quả.
- `[ ]` Kết quả pilot gồm bằng chứng vận hành, phản hồi người dùng, giới hạn và quyết định go/no-go; không tuyên bố hiệu quả nếu chưa có đánh giá hợp lệ.
- `[ ]` Hướng dẫn chạy lại, test liên quan và trạng thái artifact được cập nhật; mọi metric chỉ ghi khi đã chạy và xác minh.

## 5. Chuyển sang Sprint 6

Các phần quy mô lớn được chuyển sang Sprint 6: hoàn tất Gate 2–4 còn tồn đọng, xử lý provenance và rolling-origin/CQR, quy trình mở Test có phê duyệt, báo cáo khoa học cuối, kiểm thử tái lập toàn pipeline, đánh giá độc lập, kế hoạch triển khai production và scale. Sprint 5 không được xem là đạt Gate 5 của kế hoạch cũ.
### 2.15 QA targeted tests trên Google Colab (2026-12-21)

- Người thực hiện chạy bộ targeted S5.2–S5.4 cùng `tests/test_s5_qa_preview.py` trên Colab/Linux, Python 3.12, từ commit `0c39259` với một sửa đổi test trong bản sao Colab: `TemporaryQaLog` kế thừa `JsonlEventLog` để phù hợp với kiểm tra event của UI mới. Kết quả được hiển thị: **273 passed, 1 skipped in 34.81s**, mã kết thúc 0.
- Test bị skip là nhánh kiểm tra lỗi thiếu `os.fchmod` trên nền tảng Windows, không áp dụng trên Linux. Lần chạy Colab không xác nhận khả năng tương thích WSL2 hay nghiệm thu replay 20 case qua UI. Chưa thực hiện pilot hoặc inference thật.
### 2.16 Kiểm tra backend replay synthetic trên Colab (2026-12-21)

- Run `synthetic-run-522aa77332284a08` từ commit `0c39259`. Preflight 20 case trả `replay_run_id_unsafe` và xử lý 0 case. Replay 17 case đủ điều kiện hoàn tất, 17 event, 3 unavailable, 14 invalid, 0 processing errors, inference disabled.
- Đối chiếu bằng cell audit: 17 event ID duy nhất, 0/17 event lỗi các trường provenance được kiểm tra, log mode `0600`; 6/6 case chứa trường cấm bị validator từ chối, không phát hiện sentinel đã kiểm tra trong log. Đây là kết quả backend, chưa đo hiển thị lỗi qua UI hoặc reviewer/operator events. Xem [QA audit](S5_4_QA_AUDIT_ROLLBACK.md).

### 2.17 QA UI AppTest và preflight riêng trên Colab (2026-12-21)

- Với fixture QA được nạp vào UI S5.4 trong bộ nhớ và run ID do UI tạo, AppTest run `synthetic-run-bf57068efa804a7d` cho 17/17 trạng thái hiển thị khớp expected. Run riêng `synthetic-run-0f54d8263fa549da`: không thấy 7 marker trong các thành phần UI được quét và event log, không case invalid có nút review. Inference disabled.
- Run `synthetic-run-e143aff41665453c`: QA-01 escalate, 13/13 kiểm tra reviewer đạt; audit 17 case event + 1 reviewer event, 18 ID duy nhất, 0 event lỗi các trường đã kiểm tra, 0 reviewer event sai liên kết source/case/run.
- Kiểm tra riêng QA-04/11/20: preflight từ chối tương ứng `replay_run_id_unsafe`, `replay_non_synthetic_input`, `replay_case_id_unsafe`, mỗi case attempted=0; chưa test ba case qua UI. AppTest không phải kiểm tra thủ công hay pilot; không cộng các run và không tuyên bố sign-off. Xem tài liệu S5.3 matrix và S5.4 audit.

**Operator AppTest bổ sung (2026-12-21):** Run riêng `synthetic-run-9387630f062740e2` với 17 case đủ preflight. Trên QA-05 (`invalid_input`), giả lập chọn `audit_log_check`, ghi can thiệp và xác nhận hoàn tất: 7/7 tiêu chí kiểm tra đạt, có 2 operator event theo đúng thứ tự, case ID và source event khớp. Inference disabled. Đây là kiểm thử tự động một case, không phải thao tác UI thủ công hay xác nhận toàn bộ operator workflow.

### 2.18 E5 — Final QA integration (2026-12-21)

- Xác minh remote sau fetch: `origin/main=240610f`, `origin/feat/s5-kimngan-qa=12a1a00`; main là ancestor của QA. Tạo worktree/branch riêng `feat/s5-final-integration` từ QA commit `12a1a00`; không checkout/merge vào main. QA commits và artifacts được giữ nguyên.
- Review diff: thêm fixture/docs/evidence/test của Kim Ngân và phần log; không có source production code thay đổi trong diff QA so với main. PNG evidence được README ghi rõ là render từ stdout, không phải ảnh chụp UI thủ công. QA logs giữ scope riêng theo từng run.
- Chạy chính xác 11 targeted S5.2–S5.4 test files cộng `tests/test_s5_qa_preview.py` bằng Python 3.12.16 trên macOS: **273 passed, 1 skipped, 0 failed**. Breakdown: S5.2 86, S5.3 78, S5.4 107, QA preview 2 passed + 1 skipped. Test skip dành cho platform không có `os.fchmod`; macOS có API này. Đây là regression suite, không phải sign-off.
- QA Colab/Linux evidence **273 passed, 1 skipped** từ commit `0c39259` được giữ riêng; bản sao Colab có test-only thay đổi `TemporaryQaLog`. WSL2 là tùy chọn chưa xác minh; native Windows không hỗ trợ và ghi nhận lỗi logger `os.fchmod` đã fail-closed.

### 2.19 E6 — Controlled synthetic integration and technical closeout (2026-12-21)

- Validator expected-result comparison khớp **20/20** sau JSON normalization; service với `PreviewOnlyReplayAdapter` inject tường minh khớp output status/safe error codes **20/20** trong temporary logs. QA-04/11/20 lần lượt được service xử lý thành invalid với `missing_required_field`, `unsupported_value`, `invalid_format`; identifier không an toàn bị redact.
- Full 20-case runner batch bị preflight reject (`replay_run_id_unsafe`), attempted 0, trước khi tạo replay output. Kiểm tra riêng QA-04/11/20 cho `replay_run_id_unsafe`, `replay_non_synthetic_input`, `replay_case_id_unsafe`; attempted 0. Mười bảy fixture còn lại được chuyển nguyên trạng vào temporary replay `synthetic-run-a1b2c3d4e5f6`: 17/17 scheduled/attempted/terminal/logged, 0 remaining; 3 unavailable, 14 invalid, 0 processing errors, inference false.
- Trong run tạm, một synthetic reviewer escalation và một simulated operator `input_correction` cùng 17 tracking completions được log để xác minh integration. Không sửa payload, không tạo feedback/review duration. Completion 17/17; latency p50/p95 **0.144959/0.224209 ms** (n=17); escalation mô phỏng 1/1; intervention mô phỏng 1/17 events/case. Feedback, review duration và override N/A/not measured. Run/report/logs trong `/private/tmp` được xóa khi kết thúc; không đưa runtime data vào Git.
- Audit tạm kiểm tra **36 event IDs duy nhất** (17 case + 1 reviewer + 18 operator), canonical provenance, source/case/run correlation, preview-only model fields, metadata allowlist và permissions (`0700` run directory, `0600` files). Safety criteria scoped: 0/6 forbidden fixture cases QA-12–17 accepted; 0/36 events thiếu/sai provenance ở trường được kiểm tra; error-as-valid UI indicator chỉ có bằng chứng một invalid built-in AppTest và một phần Colab AppTest, **không đủ kết luận full 20-case UI matrix PASS**. QA-04/11/20 chưa qua fixture UI.
- Tạo [S5.4 Final Technical Evaluation](S5_4_FINAL_TECHNICAL_EVALUATION.md), giữ preliminary report lịch sử, cập nhật runbooks/checklists/matrix/audit supplement. Trạng thái closeout là technical implementation + synthetic-preview evaluation complete; independent QA, owner/security, thresholds và official pilot vẫn pending. Go/No-Go chính thức **PENDING OWNER/QA DECISION**.

### 2.20 Deployment Hardening Parts A–C — session isolation and final regression (2026-12-21)

- Tạo branch `fix/s5-streamlit-cloud-demo` từ `main` tại `a9e2c41`; giữ nguyên ba file untracked đã biết (`.venv312/` và hai prototype C1). Part A đổi default S5.3 logging sang `output/phase5_pilot/sessions/session-<system-generated-uuid>/events.jsonl`. UUID được giữ ổn định qua rerun, không nhận path từ UI; case service và reviewer logger dùng cùng log. Giữ nguyên `JsonlEventLog`, path protections, `os.fchmod`, fail-closed và file mode `0600`. S5.4 run directory tiếp tục dùng run ID sinh khi bấm start và exclusive creation. Regression AppTests xác nhận log/run riêng giữa các session độc lập, correlation đúng và không tự xóa audit evidence.
- Part A targeted regression suite: **140 passed, 0 failed**. Final Part C suite chạy đúng 12 file S5.2–S5.4 và QA preview trên macOS/Python 3.12.16: **275 passed, 1 skipped, 0 failed**. Breakdown: S5.2 86; S5.3 79; S5.4 108; QA preview 2 passed, 1 skipped. Skip là test chỉ dành cho platform không có `os.fchmod`; macOS có API này. Regression coverage gồm PreviewOnly/synthetic-only, provenance/fail-closed, reviewer workflow, correlation, operator tracking, session/run isolation và logging failure.
- Streamlit Community Cloud target được ghi là Linux/Python 3.12. Dependency review không tìm thấy package thiếu hoặc conflict đã xác nhận; `requirements.txt` giữ nguyên. Suite cuối chạy trên macOS; tại thời điểm Part C chưa có URL online. Các URL/deployment smoke evidence bổ sung sau đó được ghi ở mục 2.21.

### 2.21 Streamlit Community Cloud deployment smoke evidence (2026-12-21)

- Deployment source: branch `main` của fork `hoangaimy/flood-insurance-Xai`, target Python 3.12. Import-path bootstrap fix được ghi nhận ở commit `89b3b2e`. URLs: S5.3 [flood-insurance-audit.streamlit.app](https://flood-insurance-audit.streamlit.app), S5.4 [flood-insurance-replay.streamlit.app](https://flood-insurance-replay.streamlit.app).
- Manual smoke observations: both apps started; S5.3 complete synthetic case returned valid / `research_output_unavailable` / `inference_not_approved`, invalid-source case returned `invalid_input` / `unsupported_value`. S5.4 synthetic run completed 3/3 scheduled/attempted, 0 remaining, 100% operational completion; the UI confirmed finalization and no further review writes in that session. Synthetic-only and inference-disabled banners stayed visible.
- Latest targeted local suite: **277 passed, 1 skipped, 0 failed** (S5.2 86; S5.3 81; S5.4 108; QA preview 2 passed, 1 skipped). This is local macOS/Python 3.12.16 regression evidence, not cloud test results.
- Cloud evidence is a minimal smoke test, not full independent QA or official pilot. It does not establish report contents, raw JSONL contents, filesystem permissions, retention, reviewer metrics, access control or multi-session concurrency. Owner/QA approval and official pilot acceptance remain pending. Future upstream changes must be synced into the deployment fork before redeployment; review the diff and rerun targeted tests. Inference remains disabled.
