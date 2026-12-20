# Sprint 5 Log — Pilot Ứng dụng Có Kiểm soát

**Thời gian:** Tuần 5 | **Định hướng:** dựng lát cắt sản phẩm nhỏ để kiểm chứng quy trình nghiệp vụ và khả năng tích hợp, không tuyên bố mô hình đã sẵn sàng tự động quyết định.
**Trạng thái:** **Chưa bắt đầu; pilot phụ thuộc dữ liệu/artifact được phê duyệt và không thay thế Gate 3–4.**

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
3. **Xử lý theo trạng thái:** hệ thống ghi `accepted_for_review`, `invalid_input`, `research_output_unavailable` hoặc `processing_error`. Chỉ trạng thái hợp lệ mới tiếp tục; không thay giá trị thiếu bằng một giá trị nghiệp vụ ngầm định.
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
| **S5.1** | Chốt use case và tiêu chí pilot | `[ ]` Chưa làm | Một luồng hỗ trợ cụ thể, nhóm người dùng, quy mô/ thời hạn pilot, tiêu chí thành công và tiêu chí dừng; xác nhận chuyên viên là người ra quyết định cuối cùng. |
| **S5.2** | Chốt data contract và tích hợp tối thiểu | `[ ]` Chưa làm | Schema input/output có phiên bản; kiểm tra thiếu/sai dữ liệu; ví dụ synthetic; nhập một hồ sơ và xuất kết quả có provenance qua API hoặc batch interface. Không kết nối hệ thống nghiệp vụ production. |
| **S5.3** | Hoàn thiện trải nghiệm review có người duyệt | `[ ]` Chưa làm | Bản Audit Explorer phục vụ một luồng review: kết quả, khoảng bất định nếu artifact hợp lệ, lý do/giới hạn, trạng thái dữ liệu, thao tác accept-for-review/escalate và ghi nhận override. Mọi màn hình thể hiện rõ đây không phải quyết định tự động. |
| **S5.4** | Chạy pilot offline/shadow và đánh giá vận hành | `[ ]` Chưa làm | Replay có kiểm soát trên dữ liệu được phê duyệt hoặc synthetic; nhật ký phiên bản/config, thời gian xử lý, lỗi dữ liệu, tỷ lệ chuyển chuyên viên và phản hồi người dùng. Không gửi khuyến nghị vào quyết định thật; lập báo cáo go/no-go. |

### 2.1 Phân công chi tiết (2 thành viên: Kim Ngân & Ái Mỹ)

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
