# SPEC.md — Dự báo Tổn thất có Điều kiện và Kiểm định Độ tin cậy Mô hình trong Thẩm định Bảo hiểm Lũ lụt

**Tên tiếng Anh:** _Conditional Loss Severity Forecasting and Model Reliability Auditing for Flood Insurance Underwriting_  
**Phiên bản:** `v5.1 (Controlled Unlock — FRT Audit Fixes)`  
**Kế thừa từ:** `FROZEN v4` → `v5` *(đã vá 5 lỗ hổng `FRT-01` → `FRT-05` — xem Mục 9: Decision Log)*  
**Hạng mục:** Khoa học dữ liệu (Data Science) — Phạm vi 5–6 tuần  
**Trạng thái:** **FROZEN (v5.1)** — Khóa cứng estimand, quy tắc 4-way split chống nhiễm Test, công thức đánh giá, quy tắc chống rò rỉ và giao thức suy diễn trước khi chạy mô hình.

---

## 1. Bối cảnh, Vấn đề Cốt lõi & 3 Câu hỏi Nghiên cứu

### 1.1. Bốn thách thức cấu trúc của dữ liệu bồi thường lũ
Trong thẩm định bảo hiểm lũ lụt (*underwriting*), dự báo mức độ tổn thất có điều kiện khi hồ sơ bồi thường phát sinh (*conditional claim severity*) hỗ trợ trực tiếp cho việc kiểm soát hạn mức và trích lập dự phòng. Tuy nhiên, trên dữ liệu thực tế, việc ứng dụng học máy đối mặt với 4 thách thức cấu trúc:
1. **Bất định nội tại cao và phân phối bị chặn trần tại hạn mức (*upper-bounded payout*):** Do phải loại bỏ tuyệt đối biến hậu sự cố (`waterDepth`, `floodEvent`,...) để chống rò rỉ tại thời điểm thẩm định, sai số dự báo điểm vốn có trần giới hạn; đồng thời số tiền chi trả thực tế bị chặn trên tại hạn mức trần của chính sách bảo hiểm (*statutory policy limits*), tạo ra điểm khối (*point mass*) tại mức trần. *(Lưu ý: do estimand là số tiền bảo hiểm thực tế chi trả — không phải thiệt hại vật chất thô chưa giới hạn — hiện tượng chạm trần là đặc trưng biên của phân phối chi trả, không tự động đồng nghĩa với right-censoring của target).*
2. **Tương quan theo sự kiện bão lớn và lệch mật độ không gian:** Phần lớn tổn thất tập trung vào một số ít siêu bão (gây tương quan mạnh giữa các hồ sơ cùng sự kiện) và một nhóm nhỏ hạt (*Hotspot*), trong khi phần lớn địa bàn khác rất thưa dữ liệu (*Sparse*).
3. **Trôi dữ liệu theo thời gian (*temporal drift*):** Biến động khí hậu và lạm phát làm dịch chuyển phân phối tổn thất giữa các năm, phá vỡ giả định hoán đổi (*exchangeability*) của các phương pháp ước lượng khoảng tin cậy tiêu chuẩn.
4. **Độ ổn định giải thích XAI chưa được kiểm chứng:** Dùng SHAP với tập nền toàn cục mà không kiểm tra độ ổn định thứ hạng dễ gây biến động lời giải thích (*Explanation Multiplicity*), nhưng chưa rõ độ bất ổn cấp từng hồ sơ có thực sự phản ánh rủi ro sai số của mô hình hay chỉ là nhiễu thuật toán.

### 1.2. Định vị Đóng góp (Core Architecture)
Thay vì tự chế thuật toán dự báo điểm hoàn toàn mới, đề tài chọn **Conformalized Quantile Regression (CQR) + Mondrian + Xử lý Drift (Time-Weighted / ACI theo từng tầng)** làm **lõi phương pháp**, kết hợp với quy trình kiểm toán giả thuyết chặt chẽ (*hypothesis-driven auditing pipeline*) trên dữ liệu hợp nhất **OpenFEMA NFIP + NOAA Storm Events + CDC/ATSDR SVI**. Mô hình điểm (*GLM → LightGBM → Actuarial–ML Hybrid*) đóng vai trò động cơ nền trong bảng Ablation.

### 1.3. Hệ thống 3 Câu hỏi Nghiên cứu (RQ1 – RQ3)

| Mã | Câu hỏi nghiên cứu | Tiêu chí kiểm chứng & Quy tắc quyết định |
|---|---|---|
| **RQ1** | **Khôi phục độ phủ dưới lệch mật độ & trôi thời gian:** Dưới thiết lập chia tập *out-of-time*, mức suy giảm độ phủ thực nghiệm qua các năm và theo từng sự kiện lớn là bao nhiêu; liệu **Mondrian CQR** kết hợp **hiệu chỉnh có trọng số thời gian / Delayed-Feedback ACI theo từng tầng** có khôi phục độ phủ ổn định hơn Pooled/Split Conformal tại các hạt thưa dữ liệu (*Sparse*) hay không? | **Tiêu chí định lượng:** Giảm **độ lệch độ phủ cực đại** $\max_{g,t}\lvert \text{Cov}_{g,t} - 0.90 \rvert$ (mục tiêu danh nghĩa **90%**) và thu hẹp độ lệch tại tầng *Sparse* so với `V0/V1`, kèm **95% CI cluster bootstrap** (báo cáo rõ số cụm $G$ và tỷ lệ *fallback* khi tầng calibration $< 200$ mẫu). |
| **RQ2** | **Kiểm chứng ý nghĩa của bất ổn giải thích XAI cấp hồ sơ:** Sau khi tách bạch 2 nguồn bất ổn SHAP (`SHAP_bg` và `SHAP_model`), bất ổn giải thích cấp từng hồ sơ có tương quan riêng phần với sai số dự báo (sau khi kiểm soát tầng mật độ và $\hat{L}_i$) và cải thiện đường Risk–Coverage trên tập **Validation (Audit-Dev)** hay không? | **1 kiểm định chính đăng ký trước (tránh multiple testing):** Tương quan riêng phần (partial Spearman, kiểm soát tầng & $\hat{L}_i$) giữa *Local Cosine Instability* của `SHAP_model` với sai số tương đối trên `Validation` ($\rho_{\text{partial}} > 0.05$, 95% CI cluster bootstrap $> 0$) **VÀ** giảm **AURC** trên `Validation` so với chỉ dùng độ rộng CQR. Nếu không đạt cả hai, loại SHAP khỏi chỉ số phân luồng trước khi mở **Final Test**. |
| **RQ3** | **Hiệu quả phân luồng thẩm định:** Trên tập **Final Test** độc lập (dải *Automation Rate* **60%–85%**), cơ chế phân luồng dựa trên chỉ số tin cậy đã chốt cải thiện bao nhiêu so với **chọn lọc ngẫu nhiên**, **lọc theo ngưỡng $\hat{L}_i$**, và đạt gần đến đâu so với cận trên **Oracle**? | Đánh giá đồng thời **AURC**, `Serious MAE`, `Serious Error Rate` trên nhóm tự duyệt và **Serious Escalation Recall** (tỷ lệ bắt giữ hồ sơ *serious* vào nhóm chuyển chuyên gia) theo cả ngưỡng cố định $\tau$ khóa từ Validation lẫn rank-based. |

### 1.4. 4 biên giới kết luận bắt buộc (Scientific Rigor)
1. **Chỉ mô hình hóa severity có điều kiện:** Không tuyên bố dự báo xác suất xảy ra lũ hay tần suất phát sinh claim do OpenFEMA Claims không chứa tổng danh mục hợp đồng lưu hành (*policy exposure*).
2. **Không quy kết nhân quả cho XAI:** SHAP chỉ đo *Model Faithfulness* và *Explanation Stability*, không chứng minh nguyên nhân vật lý thực tế.
3. **Không cam kết "coverage guarantee" dưới drift:** Vì dữ liệu trôi theo thời gian và vi phạm *exchangeability*, chỉ báo cáo **Empirical Coverage** kèm khoảng tin cậy 95% bằng cluster bootstrap.
4. **Biên giới RQ3:** Chỉ kết luận về mức giảm sai số trên nhóm hồ sơ được hệ thống chuyển sang tự động duyệt; tuyệt đối không tuyên bố tăng doanh thu, giảm tổng tiền chi trả bảo hiểm hoặc thay thế thẩm định viên.

---

## 2. Kiến trúc Hệ thống & Quy trình 4 Bước Thực thi

```mermaid
flowchart LR
    subgraph S1["Bước 1: Dữ liệu Đa nguồn & EDA / Gate 1"]
        A1["OpenFEMA NFIP v2<br/>(2,71M dòng · 73 cột)"]
        A2["NOAA Storm Events<br/>(1978–2026 · 5-yr lag)"]
        A3["CDC/ATSDR SVI<br/>(2000–2022 · Release-aligned)"]
        G1["Gate 1 & EDA<br/>(4 nhóm ngoại lệ · Tỷ lệ chạm trần)"]
    end

    subgraph S2["Bước 2: Model Ladder (Ablation)"]
        M0["M0: GLM Baseline"]
        M1["M1: LightGBM (OpenFEMA)"]
        M2["M2: LightGBM (+ SVI + NOAA)"]
        M3["M3: Actuarial–ML Hybrid<br/>(GLM init_score + LGB residual)"]
    end

    subgraph S3["Bước 3: Uncertainty Core & XAI Audit"]
        U1["Pooled Split → Mondrian Split"]
        U2["Mondrian CQR (Lõi)<br/>+ Time-Weighted / ACI theo tầng"]
        X1["SHAP Audit cấp hồ sơ<br/>(≥1.000 mẫu · ≥20 seeds)"]
    end

    subgraph S4["Bước 4: Selective Underwriting & Demo"]
        D1["Kiểm định tương quan RQ2<br/>(CQR Width + SHAP nếu dương tính)"]
        D2["Risk–Coverage (60%–85%)<br/>(Auto-Approve vs. Escalate)"]
        D3["Audit Explorer (Streamlit 1 trang)"]
    end

    A1 & A2 & A3 --> G1 --> M0 --> M1 --> M2 --> M3
    M2 & M3 --> U1 --> U2 --> D1
    M2 & M3 --> X1 --> D1
    D1 --> D2 --> D3
```

**Thứ tự thực thi bắt buộc (không chạy nhảy cóc):**
1. **Bước 1 (EDA & Gate 1):** Đếm tỷ lệ 4 nhóm ngoại lệ, kiểm tra Q1–Q4 2023–2024 để khóa Split, và **đếm tỷ lệ hồ sơ chạm trần hạn mức (`right-censored`) theo năm và từng tầng mật độ**.
2. **Bước 2 (Model Ladder — làm nhanh):** Chạy `M0 (GLM) → M1 (LightGBM) → M2 (+ SVI + NOAA) → M3 (Actuarial–ML Hybrid)`.
3. **Bước 3 (Uncertainty Core & Drift + SHAP Audit):** Chạy `Pooled Split Conformal → Mondrian Split Conformal → Mondrian CQR → Time-Weighted / ACI theo từng tầng`, đo độ phủ theo từng năm/tầng/sự kiện lớn; đo tương quan độ rộng CQR với sai số thực và kiểm toán SHAP (RQ2). *(Chỉ sau khi xong Bước 3, nếu EDA ở Bước 1 cho thấy tỷ lệ chạm trần đủ lớn mới cân nhắc nhánh mở rộng Limit-Aware Two-Head).*
4. **Bước 4 (Risk–Coverage & Packaging):** Xây dựng đường cong Risk–Coverage với 4 chiến lược đối sánh và đóng gói Audit Explorer.

---

## 3. Kiểm kê Dữ liệu Workspace Thực tế

| Nguồn | Đường dẫn trong `dataset/` | Quy mô & Thực trạng đã xác minh | Vai trò trong bài toán |
|---|---|---|---|
| **OpenFEMA NFIP Claims (v2)** | `openfema_nfip_claims/FimaNfipClaims.parquet` (216 MB, ZSTD) | **2.712.863 dòng**, 73 cột; `MAX(asOfDate) = 2025-06-03`; có claim đến năm 2025 (năm 2023: 21.663 claim; năm 2024: 101.515 claim). ~22,88% có Core Net Loss $\le 0$ hoặc thiếu; 2,87% có `totalBuildingInsuranceCoverage <= 0` hoặc thiếu; 2,30% thiếu `countyCode`. | Dữ liệu xương sống: tổn thất bồi thường, đặc trưng công trình & vùng ngập. |
| **NOAA Storm Events** | `noaa_storm_events/*.csv.gz` (345 MB) | **49 file thường niên (1978–2026)** đã kiểm tra toàn vẹn `gzip`; bản ghi cấp hạt `CZ_TYPE = 'C'` chiếm khoảng 57%–60% tổng số dòng mỗi năm. | Lịch sử bão, mưa lớn, lũ quét 5 năm trước tại từng hạt để đo *climate drift*. |
| **CDC/ATSDR SVI** | `cdc_svi/SVI_*_US_COUNTY.csv` & `SVI_*_US_tract.csv` (131 MB) | Đủ **7 mốc cấp County** (`2000, 2010, 2014, 2016, 2018, 2020, 2022`) và **2 mốc cấp Census Tract** (`2020, 2022`). Các mốc 2014, 2016, 2018 không có `STCNTY` nên dùng thống nhất cột `FIPS`. | Chỉ số tổn thương xã hội giúp XAI tách bạch rủi ro công trình vs. địa bàn. |

---

## 4. Biến Mục tiêu, Ngoại lệ và Quy tắc Chống Rò rỉ

### 4.1. Estimand và Bộ biến mục tiêu khóa cứng

**Xác định rõ Estimand (`FRT-01`):**
- Đề tài ước lượng **Insured Net Paid Loss** (*số tiền bồi thường thực tế doanh nghiệp bảo hiểm phải chi trả theo điều khoản hợp đồng*), **không** ước lượng thiệt hại vật chất thô trước khi bị giới hạn bởi hợp đồng (*unconstrained ground-up property damage*).
- Do đó, các hồ sơ chạm trần hạn mức (`Limit_i`) là giá trị thực hợp lệ của phân phối chi trả (tạo thành *point mass* ở biên trên), **không** phải quan sát bị che khuất (*right-censored*) của biến mục tiêu chi trả. Nhánh mở rộng `M4*` (nếu kích hoạt) nhằm mô hình hóa cấu trúc hỗn hợp tại điểm khối trần hạn mức, không áp dụng mô hình kiểm duyệt Tobit cho thiệt hại vật chất thô.

1. **Mục tiêu chính — Core Net Paid Loss:**

$$
L^{core}_i =
\text{netBuildingPaymentAmount}_i +
\text{netContentsPaymentAmount}_i
$$

Quy đổi về **USD cố định năm 2020** theo CPI-U thường niên khớp theo `yearOfLoss`, sau đó huấn luyện trên thang:

$$
y_i = \log(1 + L^{core,real}_i)
$$

> **Quy tắc đảo ngược thang log (Jensen / Retransformation):** Kiểm tra đối chứng giữa biến đổi trực tiếp $\exp(\hat{y}_i) - 1$ và **Duan's smearing estimator** trên tập Calibration; chốt 1 quy tắc duy nhất trước khi đánh giá trên Test.

2. **Mục tiêu kiểm tra độ nhạy — Total Net Paid Loss + ICC:**

$$
L^{total}_i =
L^{core}_i +
\text{netIccPaymentAmount}_i
$$

Chạy song song để đo riêng tác động của khoản ICC lên phân phối đuôi nặng.

3. **Mục tiêu phụ — Building Damage Ratio:**

$$
DR_i =
\frac{\text{netBuildingPaymentAmount}_i}
{\text{totalBuildingInsuranceCoverage}_i}
$$

- Loại dòng có `totalBuildingInsuranceCoverage <= 0` hoặc `NULL`.
- Tách riêng nhóm có $DR_i > 1$ thành nhóm ngoại lệ để báo cáo riêng.
- **Không winsorize target** trước khi đánh giá.

### 4.2. Phân loại 4 nhóm ngoại lệ & thiếu dữ liệu

Không gộp chung ~22,88% dòng bất thường vào một nhãn duy nhất. Phải xuất thống kê theo **năm** và **từng tầng mật độ** cho 4 nhóm độc lập:

| Nhóm | Điều kiện | Quy tắc xử lý |
|---|---|---|
| **A. `loss_nonpositive`** | Payment tồn tại và $L^{core} \le 0$ | Loại khỏi positive severity; giữ thống kê theo năm/tầng; dùng cho *two-stage hurdle sensitivity* nếu còn quỹ thời gian ở giai đoạn cuối. |
| **B. `loss_missing`** | Cả `netBuildingPaymentAmount` và `netContentsPaymentAmount` đều `NULL` | Loại khỏi training và evaluation; theo dõi đột biến theo quý của 2023–2024 tại Gate 1. |
| **C. `coverage_invalid`** | `totalBuildingInsuranceCoverage <= 0` hoặc `NULL` | Loại khỏi Building Damage Ratio; trong severity model giữ cờ báo thiếu hoặc loại theo quy tắc đã đăng ký. |
| **D. `positive_loss_missing_cov`** | $L^{core} > 0$ nhưng coverage bị thiếu hoặc $\le 0$ | Báo cáo riêng tỷ lệ; loại khỏi Building Damage Ratio; giữ hoặc kiểm tra độ nhạy trong severity model. |

### 4.3. Quy tắc Anti-Leakage và CPI-U

- **Loại tuyệt đối khỏi tập đặc trưng đầu vào (*features*):**
  - Toàn bộ cột thanh toán: `netBuildingPaymentAmount`, `netContentsPaymentAmount`, `netIccPaymentAmount`, `amountPaidOn*`.
  - Cột đánh giá hậu sự cố: `buildingDamageAmount`, `contentsDamageAmount`, `waterDepth`, `causeOfDamage`, `floodEvent`, `floodWaterDuration`, `nonPaymentReason*`.
  - Biến cập nhật sau tổn thất hoặc bị ghi đè theo trạng thái hiện tại: `asOfDate`, **`floodZoneCurrent`**, **`nfipCommunityNumberCurrent`**, các cột khấu trừ/điều chỉnh sau claim, giám định sau claim.
  - **Quy tắc siêu dữ liệu đánh giá (*evaluation-only metadata*):** Nhãn `floodEvent` bị loại tuyệt đối khỏi *features* khi huấn luyện và chỉ được giữ lại sau khi mô hình đã dự báo xong để bóc tách sai số và bootstrap theo từng sự kiện bão lũ lớn.
- **Chỉ giữ đặc trưng biết trước ngày xảy ra tổn thất (`dateOfLoss`) & Giới hạn Point-in-Time:**
  - Công trình (ưu tiên giá trị tại thời điểm định phí): **`ratedFloodZone`**, `elevationDifference`, `baseFloodElevation`, `lowestFloorElevation`, `originalConstructionDate`, `numberOfFloorsInTheInsuredBuilding`, `occupancyType`, `elevatedBuildingIndicator`, `postFIRMConstructionIndicator`, `basementEnclosureCrawlspaceType`.
  - Hợp đồng & địa lý: `totalBuildingInsuranceCoverage`, `totalContentsInsuranceCoverage`, `policyCount`, **`nfipRatedCommunityNumber`**, `crsClassificationCode`, `primaryResidenceIndicator`, `countyCode`, `state`, tọa độ làm tròn.
  - **Ghi nhận giới hạn Point-in-Time Reconstruction:** Phân biệt rạch ròi giữa *biến có ý nghĩa vật lý trước sự cố* và *giá trị thực sự được lưu lại trước `dateOfLoss`*. Vì OpenFEMA là bản trích xuất đơn thời điểm (*single-snapshot* tại `2025-06-03`) và NOAA Storm Events có thể được NCEI hiệu đính hồi tố, hệ thống không có snapshot lịch sử tại từng ngày tổn thất. Do đó, mọi cột `*Current` bị loại bỏ, chỉ dùng cột `rated*`, và báo cáo bắt buộc ghi rõ giới hạn tái tạo đơn thời điểm này.
- **Quy tắc CPI-U:** Dùng CPI-U thường niên theo `yearOfLoss`, quy đổi về USD 2020; không dùng CPI tương lai để điều chỉnh tập Train; không đưa CPI vào *feature* đầu vào của mô hình.

---

## 5. Hợp nhất 3 Nguồn và Cổng Kiểm tra Gate 1

### 5.1. Chuẩn hóa khóa địa lý

- **OpenFEMA:** `county_fips = LPAD(CAST(countyCode AS VARCHAR), 5, '0')`. Loại và ghi nhận tỷ lệ thiếu `countyCode`.
- **NOAA (Phương án B — đầy đủ nội địa & bão ven biển):**
  - Cấp hạt (`CZ_TYPE = 'C'`): lũ nội địa & mưa lớn (`Flash Flood`, `Flood`, `Heavy Rain`), ghép bằng `county_fips = LPAD(CAST(STATE_FIPS AS VARCHAR), 2, '0') || LPAD(CAST(CZ_FIPS AS VARCHAR), 3, '0')`.
  - Cấp bang (`CZ_TYPE = 'Z'`): bão nhiệt đới, ngập ven biển & nước dâng (`Hurricane/Tropical/Coastal Flood/Storm Surge`, do 99,9%–100% các bản ghi này nằm ở `'Z'`), ghép bằng `state_fips = LPAD(CAST(STATE_FIPS AS VARCHAR), 2, '0')`.
  - Đọc với `strict_mode=false` (do file 1997 có dấu ngoặc kép chưa escape) và chỉ tổng hợp trong cửa sổ **5 năm hoàn toàn trước `yearOfLoss`** (`yearOfLoss - 5` đến `yearOfLoss - 1`).

- **CDC SVI:** Dùng cột `FIPS` trên mọi mốc và chuẩn hóa thành `LPAD(CAST(FIPS AS VARCHAR), 5, '0')`. Chuyển `-999` thành `NULL`. Loại hạt có `E_HU <= 0` hoặc `NULL` khỏi phép tính mật độ.

### 5.2. Bảng nối mốc SVI theo ngày công bố thực tế (Release-Aligned — Chống rò rỉ)

> **Quy tắc bắt buộc:** Mốc SVI năm $Y$ dùng ACS 5 năm kết thúc năm $Y$ (Census công bố cuối năm $Y+1$, riêng ACS 2016–2020 trễ sang 2022 do COVID), sau đó ATSDR mới công bố SVI. Do đó chỉ được ghép SVI năm $Y$ khi `dateOfLoss >= release_date(SVI_Y)` cho **mọi mốc** (phải xác minh ngày công bố chính xác từ tài liệu chính thức của ATSDR ở Gate 1):

| Khoảng `dateOfLoss` (dự kiến chống rò rỉ) | Mốc SVI | Căn cứ ngày công bố thực tế của ATSDR |
|---|---|---|
| `2015-01-01` đến `2016-12-31` | **SVI 2010** | SVI 2014 dùng ACS 2010–2014 (công bố cuối 2015, SVI 2014 phát hành ~2016); dùng SVI 2010 cho an toàn tới khi xác minh ngày phát hành chính xác của SVI 2014. |
| `2017-01-01` đến `2018-12-31` | **SVI 2014** | SVI 2016 dùng ACS 2012–2016 (công bố cuối 2017, SVI 2016 phát hành ~2018); xác minh ngày phát hành SVI 2016 ở Gate 1. |
| `2019-01-01` đến `2020-01-31` | **SVI 2016** | SVI 2018 chính thức công bố ngày `2020-01-31`. |
| `2020-02-01` đến `2022-10-31` | **SVI 2018** | SVI 2020 chính thức công bố ngày `2022-10-27` (cập nhật `2022-12-22`). |
| `2022-11-01` đến `2024-05-31` | **SVI 2020** | SVI 2022 chính thức công bố vào tháng `05/2024`. |
| Từ `2024-06-01` trở đi *(nếu giữ 2024 trong Test)* | **SVI 2022** | Chỉ áp dụng sau ngày công bố thực tế của SVI 2022 (`05/2024`). |

### 5.3. Gate 1: Độ đầy đủ 2023–2024, Kiểm tra Cỡ mẫu Tầng & Sự kiện Chi phối

Do snapshot `asOfDate = 2025-06-03`, phải xuất báo cáo Gate 1 trước khi khóa mọi thiết lập, gồm 6 mục bắt buộc:
1. **Độ đầy đủ theo quý (Q1–Q4 2023 & 2024):** Số lượng claim, tỷ lệ `loss_nonpositive`, `loss_missing`, và claim chưa có payment/còn mở.
2. **Tỷ lệ chạm trần hạn mức (*upper-bounded spike at limit*):** Đếm tỷ lệ hồ sơ có mức chi trả sát/chạm tổng hạn mức hợp đồng theo năm và theo 3 tầng mật độ.
3. **Cỡ mẫu claim theo từng tầng mật độ trên từng tập:** Kiểm tra xem định nghĩa tầng theo phân vị hạt (*county-quantile*) có làm tầng `Sparse` có quá ít claim (ví dụ $< 200$ mẫu ở Calibration gây rơi vào *fallback* gần như toàn bộ) hay không. **Nếu `Sparse` quá ít claim, định nghĩa lại tầng theo phân vị khối lượng claim (trên Train) trước khi khóa Gate 1.**
4. **Thành phần sự kiện lớn & độ tập trung theo hạt:** Kiểm tra tỷ trọng của từng siêu bão (đặc biệt **bão Ian 2022** tại Florida) và các hạt lớn trong từng năm để tránh một tập bị chi phối bởi 1 sự kiện duy nhất.
5. **Xác minh ngày công bố SVI 2014 & 2016** từ tài liệu ATSDR để chốt cứng Bảng 5.2.
6. **Quy tắc Độ trưởng thành Hồ sơ cho cả Target & ACI ($\Delta_{\text{mat}}$):**
   - *Định nghĩa trưởng thành:* Với snapshot $T_{\text{snap}} = \max(\text{asOfDate}) = \text{2025-06-03}$, một hồ sơ được coi là **đã trưởng thành** khi tuổi hồ sơ $T_{\text{snap}} - \text{dateOfLoss}_i \ge \Delta_{\text{mat}}$, với **cùng một cửa sổ theo dõi thống nhất $\Delta_{\text{mat}}$ cho mọi năm** (chốt ở Gate 1, dự kiến 180–365 ngày dựa trên tốc độ ổn định tỷ lệ `loss_missing` / `loss_nonpositive` theo quý).
   - *Chống thiên lệch chọn mẫu trên Final Test:* **Tuyệt đối không** lọc bỏ từng dòng "chưa đóng / chưa thanh toán xong" trong cùng một quý (vì hồ sơ tổn thất lớn thường đóng chậm hơn hồ sơ nhỏ, gây *settlement-speed selection bias*). Thay vào đó, áp dụng **cắt theo mốc lịch `dateOfLoss <= T_snap - Δ_mat`** (loại nguyên các quý cuối chưa đủ tuổi trưởng thành khỏi `Final Test` và giữ nguyên toàn bộ hồ sơ hợp lệ trước mốc cắt).

**Quy tắc chốt Split 4 tầng chống nhiễm Test (`FRT-03` — ĐÃ KHÓA sau Gate 1 theo Phương án 1):**
- **`Train` (`2015–2019`, 270,938 dòng):** Huấn luyện mô hình (GLM, LightGBM point & quantile, `proxy_density_tier`, `Q90_train`, imputers, OOF $\hat{\sigma}(x)$).
- **`Validation (Audit-Dev)` (`2020`, 24,406 dòng):** Tune hyperparameters, early stopping, $\lambda, \gamma$, **kiểm định RQ2 (giữ/loại SHAP)** và khóa ngưỡng $\tau$ cho Risk–Coverage.
- **`Calibration` (`2021–2022`, 82,094 dòng):** Hiệu chỉnh ngưỡng Conformal ($q_g$, trọng số thời gian) ngay sát Test và kết hợp cân bằng 2 mùa bão Ida 2021 + Ian 2022 (`Sparse` đạt `17,695` mẫu $\gg 200$).
- **`Final Test (Lockbox)` (`2023–2024-12-05`, 100,194 dòng):** Khóa theo độ trễ trưởng thành $\Delta_{\text{mat}} = 180$ ngày (`dateOfLoss <= 2024-12-05`), chỉ mở khóa **đúng 1 lần cuối cùng** để báo cáo độc lập RQ1, RQ2 và RQ3.

---

## 6. Thang Mô hình Ablation & Công thức Thước đo

### 6.1. Thang Mô hình (Model Ladder — Bước 2)

| Mã | Mô hình / Cấu hình | Nguồn dữ liệu | Vai trò trong Ablation |
|---|---|---|---|
| **M0** | GLM Baseline (Gamma / Log-Linear) | OpenFEMA only | Chuẩn định phí bảo hiểm truyền thống (Actuarial baseline). |
| **M1** | LightGBM (L2 trên $\log(1+L)$) | OpenFEMA only | Đo mức cải thiện của mô hình phi tuyến GBDT so với GLM. |
| **M2** | LightGBM + Domain Features | OpenFEMA + SVI + NOAA (5-yr lag) | Đo giá trị gia tăng của dữ liệu khí hậu & kinh tế–xã hội. |
| **M3** | **Actuarial–ML Hybrid** *(GLM `init_score` + LightGBM Residual)* | OpenFEMA + SVI + NOAA | Kiểm chứng giả thuyết liệu mỏ neo GLM có giúp giảm sai số ngoại suy ở vùng *Sparse* / dưới *drift* không. **Chống rò rỉ bắt buộc:** GLM chỉ fit trên tập Train; `init_score` cho Calibration và Test phải suy ra từ chính GLM đã fit trên Train. |
| **M4*** *(Có điều kiện)* | **Limit-Aware Two-Head Hybrid** | Full Features | **Chỉ cân nhắc sau Bước 3** nếu EDA ở Gate 1 cho thấy tỷ lệ chạm trần lớn. Phải biện minh rõ ngưỡng chạm trần và xử lý phân phối hỗn hợp khi dựng khoảng Conformal. |

### 6.2. Proxy Density Tier (Fit chỉ trên Train)

Chỉ tính trên Train và loại hạt có `E_HU <= 0` hoặc `NULL`:

$$
\text{Proxy Density}_c =
\frac{\text{Train Positive Claim Count}_c}
{\text{Housing Units}_c}
$$

- **Hotspot:** từ $P_{95}$ trở lên.
- **Medium:** từ $P_{50}$ đến dưới $P_{95}$.
- **Sparse:** dưới $P_{50}$.

### 6.3. Công thức Thước đo Sai số & Thống kê Phi tham số

Ngưỡng đuôi nặng duy nhất:

$$
Q_{90}^{train} = \text{P90 của } L^{core,real} \text{ trên tập Train}
$$

> $P_{90}$ Test chỉ dùng trong phụ lục *sensitivity*, không thay thế $Q_{90}^{train}$ ở kết quả chính.

Với tập đánh giá hoặc tập tự động duyệt $A$:

$$
\text{WAPE}(A) = \frac{\sum_{i \in A}|L_i - \hat{L}_i|}{\sum_{i \in A} L_i}
$$

$$
\text{Serious MAE}(A) = \frac{1}{|S_{90}(A)|} \sum_{i \in S_{90}(A)} |L_i - \hat{L}_i|, \qquad S_{90}(A) = \{i \in A : L_i \ge Q_{90}^{train}\}
$$

$$
\text{Serious Error Rate}(A) = \frac{1}{|A|} \sum_{i \in A} \mathbb{I}\left(L_i \ge Q_{90}^{train} \;\land\; \frac{|L_i - \hat{L}_i|}{L_i} > 0.25\right)
$$

- **Đo độ lớn khác biệt nhóm:** Trên tập dữ liệu lớn, dùng **Cliff's Delta** kèm khoảng tin cậy có tính đến tự tương quan thay vì chỉ dựa vào *p-value*. Báo cáo sai số cả tổng thể, theo 3 tầng mật độ, theo từng năm và **bóc tách theo từng sự kiện bão lũ lớn**.

---

## 7. Giao thức Kiểm định Lõi: CQR + Mondrian + Drift & SHAP Audit

### 7.1. Giao thức Conformal & Xử lý Drift (RQ1 — `FRT-02` & `FRT-05`)

Định nghĩa rõ **5 biến thể thực nghiệm tách bạch** để quy kết chính xác nguồn cải thiện (mức danh nghĩa **90%**, $\alpha = 0.10$):

| Mã biến thể | Tên biến thể | Cơ chế & Mục đích tách biến |
|---|---|---|
| **V0** | `Pooled Split Conformal` | Nonconformity score $s_i = \lvert y_i - \hat{y}_i \rvert$ gộp chung toàn tập Calibration. Đường cơ sở chuẩn. |
| **V1** | `Mondrian Split Conformal` | Phân vị $q_g$ riêng cho từng tầng $g \in \{\text{Hotspot}, \text{Medium}, \text{Sparse}\}$. Tách riêng lợi ích của phân tầng không gian. |
| **V2** | `Mondrian CQR (Static)` | Dùng LightGBM Quantile dự báo $(\hat{q}_{\text{lo},i}, \hat{q}_{\text{hi},i})$ ở mức $\alpha/2 = 0.05$ và $1 - \alpha/2 = 0.95$. **Chống Quantile Crossing (`FRT-05`):** Sắp xếp đơn điệu $\tilde{q}_{\text{lo},i} = \min(\hat{q}_{\text{lo},i}, \hat{q}_{\text{hi},i})$, $\tilde{q}_{\text{hi},i} = \max(\hat{q}_{\text{lo},i}, \hat{q}_{\text{hi},i})$ trước khi tính $s_i^{\text{CQR}} = \max(\tilde{q}_{\text{lo},i} - y_i,\; y_i - \tilde{q}_{\text{hi},i})$. **Chặn cận trên theo hạn mức hợp đồng:** Với $\text{Limit}_i = \text{totalBuildingInsuranceCoverage}_i + \text{totalContentsInsuranceCoverage}_i$ (quy đổi USD 2020, đã biết tại lúc thẩm định), khoảng dự báo bị chặn tại hạn mức: $[\max(0, e^{\tilde{q}_{\text{lo},i}-Q_g}-1),\; \min(e^{\tilde{q}_{\text{hi},i}+Q_g}-1,\; \text{Limit}_i)]$, và tính $\text{Relative Width}_i = (\text{Upper}_i^{\text{cap}} - \text{Lower}_i)/\max(\hat{L}_i, 100)$ **sau khi cắt trần**. |
| **V3** | `Mondrian CQR + Time-Weighted` | Gán trọng số suy giảm theo thời gian trên tập Calibration: $w_j = \exp(-\lambda \cdot (t_{\text{cal\_end}} - t_j))$, chuẩn hóa $\tilde{w}_j = w_j / \sum_k w_k$ để lấy phân vị có trọng số $Q_g^{(w)}$. Tham số $\lambda$ được chọn trên **`Validation (Audit-Dev)`**. Không sử dụng nhãn tương lai (**zero Test feedback**). |
| **V4** | `Mondrian CQR + Delayed-Feedback ACI` | **Đặc tả vận hành nhân quả theo thời gian:** (1) *Khởi tạo:* Tại bước đầu $t_0$ của giai đoạn đánh giá (`Validation` hoặc `Final Test`), đặt $\alpha_{t_0,g} = \alpha = 0.10$ cho mọi tầng $g$. (2) *Tần suất:* Cập nhật cố định theo **từng tháng** (hoặc **từng quý** nếu tầng *Sparse* quá thưa — chốt 1 tần suất duy nhất trên `Validation`, bước nhảy $\gamma$ chọn trên `Validation`). (3) *Thứ tự Predict-then-Update tại mỗi kỳ $t$:* Dự báo toàn bộ hồ sơ trong kỳ $t$ bằng $\alpha_{t,g}$ cố định (không dùng bất kỳ nhãn nào trong kỳ $t$); sau đó thu thập tập hồ sơ $M_{t,g}$ thuộc tầng $g$ mới đạt độ tuổi trưởng thành trong kỳ $t$ (`t - Δ_mat - Δ_step < dateOfLoss <= t - Δ_mat`); cập nhật $\alpha_{t+1,g} = \text{clip}(\alpha_{t,g} + \gamma(\alpha - \text{err}_{t,g}),\, 0.01,\, 0.50)$ với $\text{err}_{t,g}$ là tỷ lệ trượt phủ trên $M_{t,g}$. (4) *Thiếu feedback:* Nếu $\lvert M_{t,g} \rvert < n_{\min}$ ($n_{\min} = 30$), **giữ nguyên** $\alpha_{t+1,g} = \alpha_{t,g}$ (cộng dồn $M_{t,g}$ sang kỳ kế tiếp cho đến khi đủ $n_{\min}$ và ghi log số kỳ giữ nguyên). |

- **Kiểm chứng bắt buộc cho CQR:** Đo tương quan giữa $\text{Relative Width}_i$ với sai số thực tế $|L_i - \hat{L}_i|$ trên **`Validation (Audit-Dev)`** trước, sau đó kiểm chứng lại trên **`Final Test`**.
- **Quy tắc Fallback & Suy diễn thống kê (`FRT-05`):**
  - Nếu tầng Calibration $g$ có ít hơn **200 mẫu**, chuyển sang dùng *pooled quantile* và đặt `fallback = true`. Báo cáo riêng tỷ lệ *fallback*.
  - Mọi ước lượng **Empirical Coverage (90%)** phải kèm **95% CI bằng cluster bootstrap** ($B = 1{,}000$ lần lấy mẫu lại) ở 2 cấp: (a) **County-cluster bootstrap** và (b) **Event-year cluster bootstrap**, đồng thời **báo cáo rõ số lượng cụm $G$** đi kèm mỗi CI để minh bạch độ tin cậy tiệm cận khi $G$ nhỏ. Không khẳng định *coverage guarantee* dưới *temporal drift*.

### 7.2. Kiểm toán SHAP Phân tách 2 Nguồn Bất ổn (RQ2 — `FRT-04`)

- Lấy tối thiểu **1.000 hồ sơ** trên `Validation (Audit-Dev)` (và bộ mẫu độc lập tương đương trên `Final Test`), chia đều cho 3 tầng mật độ.
- **Tách bạch 2 nguồn bất ổn SHAP có ý nghĩa** *(bỏ `SHAP_alg` vì TreeSHAP `tree_path_dependent` là tất định cho mô hình cố định)*:
  1. **`SHAP_bg` (Background-Sampling Instability):** Cố định mô hình $f$; chỉ thay đổi tập nền qua $\ge 20$ lần lấy mẫu độc lập (đối chiếu *Global background* vs. *Stratified background* theo vùng ngập/tầng mật độ).
  2. **`SHAP_model` (Model-Retraining Instability):** Cố định tập nền; huấn luyện lại mô hình qua $\ge 20$ seed/bootstrap trên tập Train để đo **bất ổn mô hình** phản chiếu qua lời giải thích.
- Đo lường kèm **95% CI bằng county cluster bootstrap**:
  - **Model Faithfulness:** *Comprehensiveness* và *Sufficiency*.
  - **Explanation Stability (cấp từng hồ sơ $i$ & cấp tầng):** *Spearman Rank Correlation*, *Top-$k$ Jaccard Overlap*, và *Local Cosine Instability* trung bình giữa các cặp vector $\phi_i^{(a)}, \phi_i^{(b)}$ của chính hồ sơ $i$.
- **Kiểm định chính đăng ký trước (chống nhiễu & multiple testing):**
  - Kiểm định tương quan riêng phần (*partial Spearman*, kiểm soát theo tầng mật độ và $\hat{L}_i$) giữa *Local Cosine Instability* của `SHAP_model` với sai số tương đối trên **`Validation (Audit-Dev)`** (ngưỡng $\rho_{\text{partial}} > 0.05$ và 95% CI cluster bootstrap $> 0$), **VÀ** kiểm tra xem bổ sung SHAP có **giảm AURC trên `Validation` so với chỉ dùng độ rộng CQR** hay không.
  - Nếu không đạt đồng thời cả hai điều kiện trên, loại bỏ SHAP khỏi chỉ số phân luồng và giữ **độ rộng CQR** làm tiêu chí chính trước khi mở khóa **`Final Test`**.

### 7.3. Sàng lọc Selective Underwriting (RQ3 — `FRT-05`)

- Hoành độ là **Automation Rate / Selective Coverage** từ **60% đến 85%** (không nhầm lẫn với *Conformal Empirical Coverage* 90%).
- Báo cáo song song **2 chế độ chọn ngưỡng**:
  1. **Fixed-$\tau$ Threshold:** Khóa ngưỡng $\tau$ tương ứng với mức 60%–85% trên `Validation (Audit-Dev)`, rồi áp nguyên $\tau$ lên `Final Test`.
  2. **Batch Rank-Based Top-$k\%$:** Xếp hạng chọn top-$k\%$ hồ sơ có độ tin cậy cao nhất trên từng lô đánh giá.
- **Thước đo bắt buộc (khắc phục thiên lệch điều kiện & chuẩn hóa tích phân AURC):**
  - **Normalized Partial AURC (pAURC) trên dải $c \in [0.60, 0.85]$:** Tính tích phân hình thang trên lưới $c \in \{0.60, 0.65, 0.70, 0.75, 0.80, 0.85\}$ và chuẩn hóa theo độ dài khoảng: $\text{pAURC}(R) = \frac{1}{0.25}\int_{0.60}^{0.85} R(c)\,dc$, báo cáo riêng cho 2 hàm rủi ro chính: **`pAURC-WAPE`** ($R(c) = \text{WAPE}(A_c)$) và **`pAURC-SER`** ($R(c) = \text{Serious Error Rate}(A_c)$); toàn đường cong $[0.10, 1.00]$ đưa vào phụ lục.
  - `WAPE`, `Serious MAE`, `Serious Error Rate` trên nhóm tự động duyệt $A_c$.
  - **Serious Escalation Recall:** Tỷ lệ hồ sơ thuộc nhóm *serious* ($L_i \ge Q_{90}^{train}$) được đẩy đúng sang thẩm định viên (không để lọt vào nhóm tự động duyệt).
- So sánh **6 chiến lược** (tách riêng 2 cận trên Oracle theo đúng mục tiêu tối ưu):
  1. `Random Selection` (chọn ngẫu nhiên).
  2. `Predicted-Loss Threshold` (lọc theo ngưỡng tổn thất dự báo điểm $\hat{L}_i$ thấp).
  3. `CQR-Width Selection` (lọc theo $\text{Relative Width}_i$ sau cắt trần của biến thể CQR tốt nhất chọn từ Validation).
  4. `Dual-Confidence Selection` *(chỉ kích hoạt nếu Validation ở RQ2 vượt qua kiểm định chính)*: kết hợp hạng chuẩn hóa giữa độ rộng CQR và độ ổn định SHAP cấp hồ sơ.
  5. **`Oracle-Error`** *(cận trên giảm sai số)*: xếp hạng theo sai số tuyệt đối thực tế $\lvert L_i - \hat{L}_i \rvert$ tăng dần (chuẩn đối chiếu cho `pAURC-WAPE` / `MAE`).
  6. **`Oracle-Serious`** *(cận trên bắt giữ hồ sơ nghiêm trọng)*: xếp hạng theo tổn thất thực tế $L_i$ tăng dần (chuẩn đối chiếu cho **Serious Escalation Recall** và `pAURC-SER`).

---

## 8. Lộ trình 5–6 Tuần & Sản phẩm Demo (IT Talent HUTECH)

### 8.1. Lộ trình thực chiến 5 Phase

| Phase | Thời gian | Trọng tâm & Gate nghiệm thu | Đầu ra chính |
|---|---|---|---|
| **Phase 1** | Tuần 1 | **Gate 1, EDA & Related Work nền:** Kiểm kê 4 nhóm ngoại lệ, Q1–Q4 2023–2024, **tỷ lệ chạm trần**, **cỡ mẫu claim theo tầng**, **thành phần sự kiện (bão Ian 2022)**, xác minh ngày công bố SVI 2014/2016, rà soát *related work* (conformalized selective regression) trước khi khóa cấu hình. | `flood_master_clean.parquet`, `01_STATE_AND_DATA_AUDIT.md`, `02_RELATED_WORK_AND_CONTRIBUTION.md` |
| **Phase 2** | Tuần 2 | **Model Ladder (Bước 2):** Chạy `M0 (GLM) → M1 (LGB) → M2 (+ SVI/NOAA) → M3 (Actuarial–ML Hybrid)`; phân tích *Sparse* & sự kiện lớn. | Scripts train/eval, bảng đối sánh M0–M3 |
| **Phase 3** | Tuần 3–4 | **CQR Core, SHAP & Risk–Coverage (Bước 3–4):** Chạy `V0–V4` (có cắt trần hạn mức); SHAP Audit 2 trục (`SHAP_bg`, `SHAP_model`); Risk–Coverage (5 chiến lược gồm **Oracle**, **AURC**, **Serious Escalation Recall**). | `03_EXPERIMENTS_AND_RESULTS.md`, toàn bộ bảng/biểu đồ |
| **Phase 4** | Tuần 4–5 | **Audit Explorer (Streamlit 1 trang):** Tra cứu hồ sơ (kể cả case **Escalate/Từ chối**), biểu đồ *Spatial/Drift*, thanh trượt *Automation Rate* (60%–85%), *What-If Stress Test*. | `04_SYSTEM_AND_DEMO.md`, `app.py` |
| **Phase 5** | Tuần 5–6 | **Đóng băng & Bảo vệ IT Talent HUTECH:** Đóng băng `v5-FINAL`, kiểm tra khớp số liệu 100% giữa log và slide, diễn tập Q&A. | `05_DEFENSE_AND_FREEZE_MANIFEST.md`, Báo cáo PDF, Slide 12–15 trang, Video dự phòng |

### Thứ tự cắt scope khẩn cấp (nếu thời gian bị ép)
1. Giữ Streamlit tối giản **1 trang duy nhất**.
2. Giữ trục xương sống: **ETL (Gate 1) → GLM & LightGBM → Pooled vs. Mondrian Split vs. Mondrian CQR (+ Time-Weighted) → Risk–Coverage (`Random`, `Predicted-Loss`, `CQR-Width`)**.
3. Chỉ chạy **Actuarial–ML Hybrid** nếu không làm chậm trục Conformal; bỏ **Limit-Aware Two-Head** nếu EDA cho thấy tỷ lệ chạm trần thấp hoặc quỹ thời gian không đủ.
4. Giữ **SHAP Audit** ở mức chuẩn 1.000 mẫu chia đều 3 tầng với 20 seed.

---

## 9. Quản trị Thay đổi & Decision Log (`v4 → v5`)

| Issue ID | Nội dung thay đổi so với `v4` | Lý do & Bằng chứng | Ảnh hưởng tới thiết kế | Trạng thái |
|---|---|---|---|---|
| **CHG-01** | Đặt **Mondrian CQR + Time-Weighted / ACI theo từng tầng** làm lõi thay cho Split Conformal đơn thuần. | Split Conformal gán độ rộng cố định cho mọi hồ sơ cùng tầng, thiếu tín hiệu phân biệt rủi ro từng claim cho RQ3 và không tự thích nghi dưới *temporal drift*. | Trả lời trực tiếp RQ1 & RQ3; bắt buộc kiểm chứng tương quan độ rộng CQR với sai số thật. | `APPROVED (v5)` |
| **CHG-02** | Định vị **Actuarial–ML Hybrid (GLM `init_score` + LightGBM)** là nhánh `M3` trong bảng Ablation. | GLM offset không phải thuật toán mới nhưng dễ triển khai và cần kiểm chứng thực nghiệm xem có giảm sai số vùng *Sparse* hay không (chống rò rỉ fit GLM chỉ trên Train). | Mở rộng bảng Ablation `M0–M3` mà không làm lệch trọng tâm Conformal. | `APPROVED (v5)` |
| **CHG-03** | Chuyển **Limit-Aware Two-Head (`M4*`)** sang nhánh có điều kiện sau EDA Gate 1. | Tránh tăng độ phức tạp và phân phối hỗn hợp khi chưa biết tỷ lệ hồ sơ thực sự chạm trần hạn mức. | Chỉ kích hoạt sau Bước 3 nếu EDA chứng minh tỷ lệ chạm trần đáng kể. | `DEFERRED_TO_GATE1` |
| **CHG-04** | Bắt buộc đo **SHAP Stability ở cấp từng hồ sơ** + quy tắc loại bỏ nếu tương quan âm tính với sai số; thêm baseline **Predicted-Loss Threshold** ở RQ3. | Bịt lỗ hổng ngộ nhận *global SHAP stability* = *claim confidence* và trả lời câu hỏi thực tế của hội đồng về lọc theo $\hat{L}_i$. | Giữ chặt tính trung thực khoa học (RQ2 & RQ3). | `APPROVED (v5)` |
| **CHG-05** | Cho phép giữ `floodEvent` làm **evaluation-only metadata** sau dự báo; bổ sung **Cliff's Delta** và kiểm tra **Duan's smearing**. | Cần `floodEvent` để bóc tách sai số/bootstrap theo sự kiện bão lớn nhưng vẫn cấm tuyệt đối đưa vào *features*. | Không gây leakage huấn luyện; tăng độ chính xác đánh giá thống kê. | `APPROVED (v5)` |
| **FRT-01** | Làm rõ Estimand là **Insured Net Paid Loss** (không phải thiệt hại vật chất thô); sửa diễn đạt từ *right-censored* sang *upper-bounded payout at policy limit*. | Chạm trần hạn mức hợp đồng là biên thực của khoản chi trả, không tự động là right-censoring của target payout. | Khóa đúng bản chất M4* (mô hình hóa điểm khối tại hạn mức, không dùng Tobit cho thiệt hại thô). | `APPROVED (v5.1)` |
| **FRT-02** | Khóa giao thức nhân quả **Delayed-Feedback ACI** với độ trễ trưởng thành $\Delta_{\text{mat}}$. | Ngăn tuyệt đối việc dùng nhãn tương lai hoặc nhãn chưa chốt thanh toán để cập nhật $\alpha_t$ trong backtest. | Tách rõ `V3 (Time-Weighted, zero Test feedback)` vs. `V4 (Delayed-Feedback ACI)`. | `APPROVED (v5.1)` |
| **FRT-03** | Nâng cấp từ 3-way split lên **4-way temporal split** (`Train \| Calibration \| Validation (Audit-Dev) \| Final Test`). | Chống nhiễm Test khi RQ2 dùng kết quả để chọn chiến lược cho RQ3 và chọn tham số $\lambda, \gamma, \tau$. | `Final Test` chỉ mở khóa 1 lần cuối cùng (lockbox). | `APPROVED (v5.1)` |
| **FRT-04** | Tách SHAP Instability thành 3 trục: **`SHAP_bg`**, **`SHAP_alg`**, **`SHAP_model`**. | Tránh trộn lẫn nhiễu tập nền/thuật toán giải thích với bất ổn do huấn luyện lại mô hình. | Báo cáo riêng từng nguồn bất ổn trong `03_EXPERIMENTS_AND_RESULTS.md`. | `APPROVED (v5.1)` |
| **FRT-05** | Khóa chống **Quantile Crossing**, công thức `V0–V4`, báo cáo số cụm $G$ trong cluster bootstrap, và 2 chế độ ngưỡng Risk–Coverage (`Fixed-τ` & `Rank-based`). | Đảm bảo mọi cải thiện đều quy kết rõ ràng và suy diễn thống kê không sai lệch. | Hoàn thiện giao thức thực nghiệm trước khi chạy Phase 3–4. | `APPROVED (v5.1)` |
