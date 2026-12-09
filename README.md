# Flood Insurance XAI — Conditional Loss Severity & Reliability Auditing

> **Dự báo Tổn thất có Điều kiện và Kiểm định Độ tin cậy Mô hình trong Thẩm định Bảo hiểm Lũ lụt**  
> *Conditional Loss Severity Forecasting and Model Reliability Auditing for Flood Insurance Underwriting*

[![Spec](https://img.shields.io/badge/Spec-FROZEN%20v5.1-blue.svg)](./SPEC.md)
[![Python](https://img.shields.io/badge/Python-3.10%20~%203.12-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![DuckDB](https://img.shields.io/badge/Engine-DuckDB%20%2B%20PyArrow-FFF000.svg?logo=duckdb&logoColor=black)](https://duckdb.org/)
[![LightGBM](https://img.shields.io/badge/Model-GLM%20%2B%20LightGBM-02569B.svg)](https://lightgbm.readthedocs.io/)
[![Uncertainty](https://img.shields.io/badge/Uncertainty-Mondrian%20CQR%20%2B%20ACI-8A2BE2.svg)](#3-kiến-trúc--phương-pháp-lõi)
[![XAI](https://img.shields.io/badge/XAI-SHAP%20Stability%20Audit-FF6F00.svg)](#3-kiến-trúc--phương-pháp-lõi)
[![Demo](https://img.shields.io/badge/Demo-Streamlit-FF4B4B.svg?logo=streamlit&logoColor=white)](https://streamlit.io/)

---

## 1. Tổng quan Bài toán

Trong thẩm định bảo hiểm lũ lụt (*underwriting*), dự báo mức độ tổn thất có điều kiện khi hồ sơ bồi thường phát sinh (*conditional claim severity*) hỗ trợ trực tiếp cho việc kiểm soát hạn mức và trích lập dự phòng. Tuy nhiên, dữ liệu bồi thường thực tế đối mặt với **4 thách thức cấu trúc**:

1. **Bất định nội tại cao & giới hạn trần chi trả (*upper-bounded payout*):** Bắt buộc loại bỏ biến hậu sự cố (`waterDepth`, `floodEvent`, `buildingDamageAmount`, ...) để chống rò rỉ tại thời điểm thẩm định; đồng thời số tiền chi trả thực tế bị chặn trên tại hạn mức hợp đồng (*statutory policy limits*).
2. **Tương quan theo siêu bão & lệch mật độ không gian:** Tổn thất tập trung mạnh vào một số ít sự kiện lớn và cụm hạt *Hotspot*, trong khi phần lớn địa bàn khác rất thưa dữ liệu (*Sparse*).
3. **Trôi dữ liệu theo thời gian (*temporal drift*):** Biến động khí hậu và lạm phát làm dịch chuyển phân phối tổn thất qua các năm, phá vỡ giả định *exchangeability* của Conformal Prediction chuẩn.
4. **Bất ổn giải thích XAI (*Explanation Multiplicity*):** Dùng SHAP toàn cục mà không kiểm toán độ ổn định thứ hạng ở cấp từng hồ sơ dễ tạo ra lời giải thích nhiễu, chưa rõ có phản ánh rủi ro sai số thực sự của mô hình hay không.

Thay vì tự chế thuật toán dự báo điểm mới, dự án tập trung vào **Conformalized Quantile Regression (CQR) + Mondrian + Xử lý Drift (Time-Weighted / Delayed-Feedback ACI)** làm lõi định lượng bất định, kết hợp với **SHAP Stability Audit** và **Selective Underwriting (Risk–Coverage)** trên dữ liệu hợp nhất đa nguồn.

---

## 2. Ba Câu hỏi Nghiên cứu (RQ1 – RQ3)

| Mã | Câu hỏi nghiên cứu | Tiêu chí kiểm chứng chính |
|---|---|---|
| **RQ1** | **Khôi phục độ phủ dưới lệch mật độ & trôi thời gian:** Trong thiết lập *out-of-time*, **Mondrian CQR** kết hợp **Time-Weighted / Delayed-Feedback ACI** theo từng tầng có giữ độ phủ ổn định hơn Pooled/Split Conformal tại vùng *Sparse* và qua các năm/sự kiện lớn không? | Giảm $\max_{g,t}\lvert \text{Cov}_{g,t} - 0.90 \rvert$ (mục tiêu danh nghĩa 90%), thu hẹp sai lệch tầng *Sparse* so với `V0/V1`, kèm **95% CI cluster bootstrap** (County & Event-year). |
| **RQ2** | **Ý nghĩa bất ổn giải thích XAI cấp hồ sơ:** Sau khi tách riêng `SHAP_bg` (tập nền) và `SHAP_model` (retraining), bất ổn cục bộ của `SHAP_model` có tương quan riêng phần với sai số thực tế và cải thiện Risk–Coverage trên `Validation (Audit-Dev)` không? | Kiểm định đăng ký trước: $\rho_{\text{partial}} > 0.05$ (95% CI $> 0$) **VÀ** giảm `AURC` trên `Validation` so với chỉ dùng độ rộng CQR; nếu không đạt sẽ loại SHAP khỏi chỉ số phân luồng trước khi mở `Final Test`. |
| **RQ3** | **Hiệu quả phân luồng thẩm định (*Selective Underwriting*):** Trên `Final Test` độc lập ở dải *Automation Rate* **60%–85%**, cơ chế phân luồng dựa trên chỉ số tin cậy giúp giảm sai số tự duyệt và giữ lại hồ sơ nghiêm trọng (*Serious Escalation Recall*) tốt hơn bao nhiêu so với ngẫu nhiên, ngưỡng $\hat{L}_i$, và cận trên Oracle? | Báo cáo **pAURC-WAPE**, **pAURC-SER**, `WAPE`, `Serious MAE`, `Serious Error Rate`, và **Serious Escalation Recall** theo cả ngưỡng khóa `Fixed-τ` và `Rank-based`. |

> Xem đặc tả chi tiết toàn bộ estimand, quy tắc chống rò rỉ (*anti-leakage*), 4-way temporal split và Decision Log tại [`SPEC.md`](./SPEC.md).

---

## 3. Kiến trúc & Phương pháp Lõi

```mermaid
flowchart LR
    subgraph S1["Bước 1: Dữ liệu Đa nguồn & Gate 1"]
        A1["OpenFEMA NFIP v2<br/>(2.71M dòng · 73 cột)"]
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
        U1["V0: Pooled Split → V1: Mondrian Split"]
        U2["V2: Mondrian CQR → V3: Time-Weighted → V4: Delayed ACI"]
        X1["SHAP Audit cấp hồ sơ<br/>(≥1,000 mẫu · ≥20 seeds)"]
    end

    subgraph S4["Bước 4: Selective Underwriting & Demo"]
        D1["Kiểm định RQ2 trên Validation"]
        D2["Risk–Coverage (60%–85%)<br/>Auto-Approve vs. Escalate"]
        D3["Audit Explorer (Streamlit)"]
    end

    A1 & A2 & A3 --> G1 --> M0 --> M1 --> M2 --> M3
    M2 & M3 --> U1 --> U2 --> D1
    M2 & M3 --> X1 --> D1
    D1 --> D2 --> D3
```

### Quy chuẩn chống rò rỉ & Thiết kế Thực nghiệm (`FROZEN v5.1`)
- **Estimand:** *Insured Net Paid Loss* quy đổi về **USD 2020** theo CPI-U thường niên (`y = log(1 + L_core_real)`). Không dùng `waterDepth`, `floodEvent`, `floodZoneCurrent` làm *feature*.
- **Release-Aligned SVI:** Chỉ ghép mốc CDC SVI khi `dateOfLoss >= release_date(SVI_Y)` để tránh rò rỉ nhân khẩu học tương lai.
- **4-Way Temporal Split:** `Train (2015–2019)` → `Validation (2020)` → `Calibration (2021–2022)` → `Final Test (2023–2024-12-05)` (áp dụng cắt mốc trưởng thành $\Delta_{\text{mat}} = 180$ ngày thống nhất, không lọc bỏ đơn lẻ hồ sơ chưa đóng).
- **5 Biến thể Conformal (mức danh nghĩa 90%, $\alpha = 0.10$):**
  - `V0`: Pooled Split Conformal
  - `V1`: Mondrian Split Conformal (`Hotspot` / `Medium` / `Sparse`)
  - `V2`: Mondrian CQR (chống *quantile crossing* & cắt cận trên theo `Limit_i` của hợp đồng)
  - `V3`: Mondrian CQR + Time-Weighted (không dùng nhãn tương lai)
  - `V4`: Mondrian CQR + Delayed-Feedback ACI (cập nhật $\alpha_{t,g}$ nhân quả theo độ trễ trưởng thành $\Delta_{\text{mat}}$)

---

## 4. Kiểm kê Dữ liệu (`dataset/`)

> **Lưu ý:** Thư mục `dataset/` (~1.7 GB) và `output/` được loại trừ khỏi Git qua [`.gitignore`](./.gitignore).

| Nguồn dữ liệu | Đường dẫn cục bộ | Quy mô & Ghi chú |
|---|---|---|
| **OpenFEMA NFIP Claims (v2)** | `dataset/openfema_nfip_claims/FimaNfipClaims.parquet` (và `.csv`) | **2.712.863 dòng**, 73 cột, snapshot `2025-06-03`. Dữ liệu bồi thường, công trình (`ratedFloodZone`, elevation) & hạn mức hợp đồng. |
| **NOAA Storm Events** | `dataset/noaa_storm_events/*.csv.gz` | **49 file thường niên (1978–2026)**, ~345 MB. Tổng hợp lịch sử 5 năm trước tổn thất: lũ nội địa/mưa lớn cấp hạt (`CZ_TYPE = 'C'`) + bão nhiệt đới/ngập ven biển/nước dâng cấp bang (`CZ_TYPE = 'Z'`). |
| **CDC/ATSDR SVI** | `dataset/cdc_svi/SVI_*_US_COUNTY.csv` & `SVI_*_US_tract.csv` | ~131 MB. Đủ **7 mốc County** (`2000, 2010, 2014, 2016, 2018, 2020, 2022`) & **2 mốc Census Tract** (`2020, 2022`). |

---

## 5. Cấu trúc Dự án

```text
flood/
├── SPEC.md                 # Đặc tả kỹ thuật đóng băng (v5.1)
├── README.md               # Tài liệu tổng quan & hướng dẫn chạy
├── requirements.txt        # Danh sách thư viện Python
├── .gitignore              # Loại trừ dataset/, output/, .venv/, file trung gian
├── dataset/                # Dữ liệu thô đa nguồn (~1.7 GB, không đưa lên Git)
│   ├── cdc_svi/
│   ├── noaa_storm_events/
│   └── openfema_nfip_claims/
├── document/               # Kế hoạch dự án (.docx) & slide kickoff (.pptx)
├── notebook/               # Notebook phân tích & thí nghiệm (Local & Colab)
│   └── task1.ipynb
├── scripts/                # Pipeline ETL, train/eval, conformal & SHAP audit
├── docs/                   # Báo cáo kiểm định từng phase
└── output/                 # Model đã train, bảng kết quả, biểu đồ (ignored)
```

---

## 6. Hướng dẫn Cài đặt & Chạy

### A. Chạy trên máy Local (Linux / macOS / Windows)

Khuyến nghị dùng **Python 3.10 – 3.12** (tránh xung đột wheel với Python 3.15+ và ràng buộc `numpy<2.2.0` trong [`requirements.txt`](./requirements.txt)).

```bash
# 1. Clone repo (nếu chưa có)
git clone https://github.com/mkn67/flood-insurance-Xai.git
cd flood-insurance-Xai

# 2. Tạo môi trường ảo với Python 3.12
python3.12 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Cài đặt thư viện
pip install --upgrade pip
pip install -r requirements.txt
```

Đảm bảo thư mục `dataset/` đã được đặt đúng cấu trúc như Mục 4 trước khi chạy pipeline.

---

### B. Chạy trên Google Colab (Kết hợp GitHub + Google Drive)

1. Nén thư mục `dataset/` thành `dataset.zip` và upload lên Google Drive (ví dụ `MyDrive/flood/dataset.zip`).
2. Trong cell đầu tiên của Colab, mount Drive, clone code và giải nén dữ liệu vào ổ đĩa local `/content/` để DuckDB & LightGBM đọc nhanh nhất:

```python
from google.colab import drive
drive.mount('/content/drive')

!git clone https://github.com/mkn67/flood-insurance-Xai.git
%cd /content/flood-insurance-Xai

!unzip -q "/content/drive/MyDrive/flood/dataset.zip" -d /content/flood-insurance-Xai/
!pip install -q -r requirements.txt
```

---

## 7. Tài liệu & Ngăn xếp Công nghệ

- **Đặc tả chi tiết:** [`SPEC.md`](./SPEC.md)
- **Tài liệu đề án:** [`document/Ke_hoach_du_an_Kiem_dinh_do_tin_cay_Bao_hiem_lu_lut_v1.docx`](./document/Ke_hoach_du_an_Kiem_dinh_do_tin_cay_Bao_hiem_lu_lut_v1.docx)
- **Tech Stack:** `DuckDB` · `PyArrow` · `Pandas` · `NumPy` · `LightGBM` · `Statsmodels` · `Scikit-learn` · `SciPy` · `SHAP` · `Plotly` · `Streamlit`
