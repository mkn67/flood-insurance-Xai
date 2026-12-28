"""Blue Umbrella (Nhóm KMN) — Luminous Slate & Ocean Blue 4-Tier DSS."""

from __future__ import annotations

import html
import sys
from pathlib import Path
from typing import Any, Mapping

import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if not any(Path(entry or ".").resolve() == _REPOSITORY_ROOT for entry in sys.path):
    sys.path.insert(0, str(_REPOSITORY_ROOT))

from scripts.phase5_control_room_data import (
    ControlRoomDataError,
    DEFAULT_SNAPSHOT_PATH,
    load_and_validate_snapshot,
    render_gonogo_html,
    render_gonogo_markdown,
)

# === Luminous Slate + Ocean Blue SaaS Palette (no muddy beige, no rainbow, no green GO badge) ===
BG = "#F8FAFC"
SURFACE = "#FFFFFF"
INSET_BG = "#F1F5F9"
LINE = "#E2E8F0"
LINE_STRONG = "#CBD5E1"
LINE_SOFT = "#EEF2F6"
INK = "#0F172A"
INK_SOFT = "#334155"
MUTED = "#64748B"

ACCENT = "#0369A1"
ACCENT_BRIGHT = "#0284C7"
ACCENT_DARK = "#075985"
ACCENT_BG = "#F0F9FF"
ACCENT_BORDER = "#BAE6FD"

WARN = "#D97706"
WARN_BORDER = "#F59E0B"
WARN_BG = "#FFFBEB"
WARN_LINE = "#FDE68A"

STOP = "#DC2626"
STOP_BG = "#FEF2F2"
STOP_LINE = "#FECACA"

LOCKED = "#94A3B8"

ROLE_ORDER = ("leader", "reviewer", "qa")
XAI_SECTION_ORDER = (
    "sprint1_data",
    "models_and_features",
    "rq1_uncertainty",
    "rq2_shap",
    "rq3_routing",
    "human_in_the_loop",
)

SPRINT_TAB_LABELS: dict[str, dict[str, str]] = {
    "sprint1_data": {"tech": "S1 · Dữ liệu\n& Lockbox", "plain": "B1 · Dữ liệu\n& Phân chia"},
    "models_and_features": {"tech": "S2 · Mô hình\nM0–M3", "plain": "B2 · Mô hình\ndự báo"},
    "rq1_uncertainty": {"tech": "S3 · RQ1\nConformal", "plain": "B3 · Độ phủ\ntheo vùng"},
    "rq2_shap": {"tech": "S3 · RQ2\nSHAP (w=0) ★", "plain": "B3 · Bỏ điểm\nkhông ổn ★"},
    "rq3_routing": {"tech": "S4 · RQ3\n& SVI", "plain": "B4 · Chọn lọc\n& Công bằng"},
    "human_in_the_loop": {"tech": "S4–S5 · HITL\n& Giới hạn", "plain": "B4–5 · Con người\n& Giới hạn"},
}

SPRINT_MILESTONES: dict[str, list[tuple[str, str, str, str]]] = {
    "tech": [
        ("SPRINT 1", "Chương 1 · Dữ liệu & bão", "477,632 đơn", "377,438 Pre-Test · ~67% Lockbox (100,194 đơn) là Helene & Milton"),
        ("SPRINT 2", "Chương 2 · Dự báo điểm", "WAPE 0.8107", "M0: 0.8275 → M3: 0.8107 · SER ~99% (đoán thiếu vụ ≥ $189.5k)"),
        ("SPRINT 3", "Chương 3 · CQR & SHAP = 0", "91.87% phủ", "V2 CQR ổn định · loại SHAP (-0.0765, 5/5 fold w = 0)"),
        ("SPRINT 4", "Chương 4 · Tác động nghiệp vụ", "-13.38pp SSE", "SSE (Serious Share Error): 48.60% → 35.22% @ 80% · bắt 97.48%"),
    ],
    "plain": [
        ("BƯỚC 1", "Chương 1 · Quy mô dữ liệu", "477,632 hồ sơ", "10 năm dữ liệu · giữ riêng 100,194 hồ sơ cuối để chấm độc lập"),
        ("BƯỚC 2", "Chương 2 · Giới hạn 1 con số", "Chính xác nhất", "Bản kết hợp tốt nhất, nhưng vụ lớn vẫn cần khoảng dao động"),
        ("BƯỚC 3", "Chương 3 · Tín hiệu thật", "91.87% độ phủ", "Bỏ chỉ số kém ổn định để hệ thống gọn và trung thực"),
        ("BƯỚC 4", "Chương 4 · Hiệu quả thực tế", "Giảm 13.38%", "Bắt 97.48% vụ thiệt hại lớn · cân bằng 4 nhóm cộng đồng"),
    ],
}

# Operational maturity story takeaway for each Sprint 5 run (Tầng 4)
RUN_STORY_TAKEAWAY: dict[str, dict[str, str]] = {
    "d048fa57145b4817": {
        "tech": "Chặng 1/5: Luồng cơ bản chạy đúng (audit 8/8); lộ điểm cần vá là tracking riêng ca lỗi → sửa ở Chặng 2.",
        "plain": "Chặng 1/5: Quy trình cơ bản chạy trơn tru (3/3 mẫu); cần tách riêng theo dõi hồ sơ lỗi.",
    },
    "98a19f5761584abd": {
        "tech": "Chặng 2/5: Đã vá tracking can thiệp độc lập 3/3 — đủ nền mở rộng test tích hợp.",
        "plain": "Chặng 2/5: Đã theo dõi riêng từng hồ sơ lỗi (3/3), sẵn sàng kiểm tra mở rộng.",
    },
    "a1b2c3d4e5f6": {
        "tech": "Chặng 3/5: Trên 17 hồ sơ tích hợp, chặn sạch 0/6 trường hậu sự cố (~0.15 ms) và ghi đủ 36/36 sự kiện.",
        "plain": "Chặng 3/5: Chặn sạch 6/6 hồ sơ sai quy định (~0.15 ms), lưu vết đủ 36/36 thao tác.",
    },
    "0c39259": {
        "tech": "Chặng 4/5: Tái lập chéo Colab/Linux (273/1/0, backend 17/17 mode 0600), đối chiếu minh bạch macOS (277/1/0).",
        "plain": "Chặng 4/5: Kiểm tra độc lập máy chủ khác vẫn đạt 273/273 tình huống an toàn.",
    },
    "cloud_smoke": {
        "tech": "Chặng 5/5: 2 ứng dụng Cloud khởi động sạch (3/3), giữ nguyên banner tắt suy luận — chờ chữ ký Owner.",
        "plain": "Chặng 5/5: Hai trang web xem thử mở ổn định và giữ rõ cảnh báo an toàn.",
    },
}

DSS_ACTIONS = ("continue_review", "escalate", "override_ignore_suggestion")
DSS_ACTION_LABELS = {
    "continue_review": "Tiếp tục xem",
    "escalate": "Chuyển cấp trên",
    "override_ignore_suggestion": "Bỏ qua gợi ý",
}
DSS_ACTION_BY_LABEL = {v: k for k, v in DSS_ACTION_LABELS.items()}

DSS_ESCALATE_REASONS = (
    "Biên dao động rộng cần chuyên gia đánh giá thêm",
    "Hồ sơ ở khu vực ít dữ liệu lịch sử",
    "Hạn mức bảo hiểm cần đối chiếu thủ công",
)
DSS_OVERRIDE_REASONS = (
    "Đã xác minh thêm thông tin nhà / vùng ngoài hệ thống",
    "Kinh nghiệm thẩm định cho thấy mức độ rõ ràng hơn",
    "Cần giữ thứ tự ưu tiên theo lịch xử lý hiện tại",
)

CASE_PROPERTY_PROFILES: dict[str, dict[str, str]] = {
    "narrow_normal": {
        "tech": "Hạn mức $250k · Nhà 2 tầng · Xây 2004 · Vùng AE · Vùng dày dữ liệu",
        "plain": "Hạn mức $250k · Nhà 2 tầng · Xây 2004 · Khu vực ngập nhẹ · Nhiều hồ sơ đối chiếu",
        "note_tech": "Mã vùng 12086 là giả lập minh họa — không phải dữ liệu khách hàng thật.",
        "note_plain": "Hồ sơ nhà giả lập minh họa — không phải dữ liệu khách hàng thật.",
    },
    "sparse_wide_escalate": {
        "tech": "Hạn mức $350k · Nhà 1 tầng · Xây 1988 · Vùng VE · Vùng thưa (< 200 mẫu)",
        "plain": "Hạn mức $350k · Nhà 1 tầng · Xây 1988 · Ven biển · Ít hồ sơ đối chiếu",
        "note_tech": "Hồ sơ giả lập minh họa kích hoạt fallback pooled.",
        "note_plain": "Hồ sơ nhà giả lập minh họa — không phải dữ liệu khách hàng thật.",
    },
    "borderline_cap_review": {
        "tech": "Hạn mức $120k (thấp) · Nhà 1 tầng · Xây 1995 · Vùng A · Vùng trung bình",
        "plain": "Hạn mức $120k (thấp) · Nhà 1 tầng · Xây 1995 · Vùng nguy cơ trung bình",
        "note_tech": "Minh họa chống cap-artifact: đo độ rộng trước khi cắt trần hợp đồng.",
        "note_plain": "Hồ sơ nhà giả lập minh họa — không phải dữ liệu khách hàng thật.",
    },
}

STEP_REFUSAL_RULES: dict[int, dict[str, str]] = {
    1: {
        "tech": "Không tự điền giá trị thiếu; không nhận county_tier hoặc biến lạ ngoài allowlist 50 trường.",
        "plain": "Không tự điền bừa thông tin còn thiếu và không nhận dữ liệu ngoài danh mục cho phép.",
    },
    2: {
        "tech": "Chặn cứng mọi biến hậu sự cố (waterDepth, net*Payment, floodEvent, PII); không tự xóa rồi chạy tiếp.",
        "plain": "Dừng ngay nếu có thông tin chỉ biết sau trận ngập; không lờ đi để chạy tiếp.",
    },
    3: {
        "tech": "Không dùng điểm ước lượng đơn lẻ để tự duyệt hồ sơ; luôn gắn kèm kiểm định bất định ở bước sau.",
        "plain": "Không bao giờ dựa vào một con số ước tính duy nhất để tự quyết định hồ sơ.",
    },
    4: {
        "tech": "Fallback về phân vị pooled khi nhóm < 200 mẫu; không cắt trần trước khi tính độ rộng khoảng.",
        "plain": "Tự chuyển sang mức dự phòng rộng hơn khi khu vực có ít hồ sơ tương tự trước đây.",
    },
    5: {
        "tech": "Không dùng SHAP trong luật điều tuyến (weight = 0 do RQ2 âm tính); chỉ so uncapped_width với tau_width_80.",
        "plain": "Không trộn thêm chỉ số khó tin cậy; chỉ dùng một ngưỡng so sánh rõ ràng và nhất quán.",
    },
    6: {
        "tech": "Không có nút Duyệt chi / Từ chối / Báo phí; khóa ghi log nếu lệch quyền file hoặc thiếu provenance.",
        "plain": "Không tự động duyệt chi trả, từ chối bảo hiểm hay báo phí; con người luôn quyết định cuối.",
    },
}

DEEP_LINK_ROLE_MAP = {
    "leader": "leader",
    "lanh_dao": "leader",
    "reviewer": "reviewer",
    "chuyen_vien": "reviewer",
    "qa": "qa",
    "kiem_toan": "qa",
}

DEEP_LINK_TAB_MAP = {
    "s1": "sprint1_data",
    "sprint1_data": "sprint1_data",
    "s2": "models_and_features",
    "models_and_features": "models_and_features",
    "rq1": "rq1_uncertainty",
    "rq1_uncertainty": "rq1_uncertainty",
    "rq2": "rq2_shap",
    "rq2_shap": "rq2_shap",
    "rq3": "rq3_routing",
    "rq3_routing": "rq3_routing",
    "hitl": "human_in_the_loop",
    "human_in_the_loop": "human_in_the_loop",
}

DEEP_LINK_PAGE_MAP = {
    "1": "dss",
    "dss": "dss",
    "2": "xai",
    "xai": "xai",
    "xai-trace": "xai",
    "3": "research",
    "research": "research",
    "4": "readiness",
    "readiness": "readiness",
}

REVIEWER_RUN_COPY: dict[str, dict[str, str]] = {
    "d048fa57145b4817": {
        "label": "Đợt thử 1",
        "short_meta": "3/3 hồ sơ mẫu",
        "env": "Máy tính nội bộ",
        "proven_left": "3/3 hồ sơ mẫu chạy xong, kiểm tra 2 lượt thao tác của người xem.",
        "unproven_right": "Bước mở rộng tiếp theo: bổ sung theo dõi riêng cho hồ sơ lỗi.",
    },
    "98a19f5761584abd": {
        "label": "Đợt thử 2",
        "short_meta": "3/3 theo dõi riêng",
        "env": "Máy tính nội bộ",
        "proven_left": "3/3 hồ sơ mẫu chạy xong và ghi tách riêng lượt sửa hồ sơ lỗi.",
        "unproven_right": "Bước mở rộng tiếp theo: thu thập phiếu góp ý của chuyên viên.",
    },
    "a1b2c3d4e5f6": {
        "label": "Đợt thử 3",
        "short_meta": "17 hồ sơ mẫu",
        "env": "Môi trường tạm thời",
        "proven_left": "Chặn sạch 6/6 hồ sơ chứa thông tin sau trận ngập; mọi lượt đều có dấu vết.",
        "unproven_right": "Bước mở rộng tiếp theo: kiểm tra tay đủ 20 tình huống trên màn hình.",
    },
    "0c39259": {
        "label": "Kiểm tra chéo",
        "short_meta": "Máy chủ Linux",
        "env": "Kiểm tra độc lập",
        "proven_left": "Xác nhận lại 17 hồ sơ mẫu và 6/6 hồ sơ lỗi đều bị chặn đúng quy định.",
        "unproven_right": "Bước mở rộng tiếp theo: tổ chức đợt luyện tập với chuyên viên thực tế.",
    },
    "cloud_smoke": {
        "label": "Mở thử web",
        "short_meta": "3/3 cơ bản",
        "env": "Trang web thử nghiệm",
        "proven_left": "Trang web mở lên bình thường và luôn giữ thông báo an toàn cho người xem.",
        "unproven_right": "Bước mở rộng tiếp theo: kiểm chứng lưu trữ lâu dài, phân quyền và nhiều người dùng cùng lúc.",
    },
}

RUN_MEASURED_TILES: dict[str, dict[str, list[tuple[str, str]]]] = {
    "d048fa57145b4817": {
        "tech": [
            ("Tỷ lệ hoàn tất", "100% (3/3)"),
            ("Kiểm toán nội bộ", "Audit 8/8 PASS"),
            ("Latency p50 / p95", "0.189 / 1.974 ms"),
            ("Review p50 · Feedback", "193.6s · 50%"),
        ],
        "plain": [
            ("Tỷ lệ hoàn tất", "100% (3/3 hồ sơ)"),
            ("Kết quả kiểm tra", "8/8 đạt yêu cầu"),
            ("Tốc độ xử lý điển hình", "0.189 ms"),
            ("Thời gian xem · Góp ý", "193.6 giây · 50%"),
        ],
    },
    "98a19f5761584abd": {
        "tech": [
            ("Tỷ lệ hoàn tất", "100% (3/3)"),
            ("Theo dõi can thiệp", "Tracking độc lập 3/3"),
            ("Latency p50 / p95", "0.993 / 2.793 ms"),
            ("Can thiệp mô phỏng", "1/3 events/case"),
        ],
        "plain": [
            ("Tỷ lệ hoàn tất", "100% (3/3 hồ sơ)"),
            ("Theo dõi riêng", "3/3 hồ sơ đầy đủ"),
            ("Tốc độ xử lý điển hình", "0.993 ms"),
            ("Lượt hỗ trợ sửa lỗi", "1/3 hồ sơ mẫu"),
        ],
    },
    "a1b2c3d4e5f6": {
        "tech": [
            ("Tỷ lệ hoàn tất", "100% (17/17)"),
            ("Trường cấm được nhận", "0/6 (QA-12..17)"),
            ("Latency p50 / p95", "0.145 / 0.224 ms"),
            ("Nhật ký sự kiện", "36/36 events (0 lỗi)"),
        ],
        "plain": [
            ("Tỷ lệ hoàn tất", "100% (17/17 hồ sơ)"),
            ("Hồ sơ lỗi bị lọt qua", "0/6 bị lọt qua"),
            ("Tốc độ xử lý điển hình", "0.145 ms"),
            ("Ghi nhận thao tác", "36/36 đầy đủ (0 lỗi)"),
        ],
    },
    "0c39259": {
        "tech": [
            ("Kiểm thử Colab/Linux", "273 passed · 0 failed"),
            ("Backend bảo mật", "17/17 (mode 0600)"),
            ("Trường cấm được nhận", "0/6 (QA-12..17)"),
            ("Đối chiếu macOS", "277/1/0 (tách riêng)"),
        ],
        "plain": [
            ("Kiểm tra máy chủ Linux", "273 đạt · 0 lỗi"),
            ("Luồng xử lý mẫu", "17/17 an toàn"),
            ("Hồ sơ lỗi bị lọt qua", "0/6 bị lọt qua"),
            ("Đối chiếu máy thử nghiệm", "277 đạt · 0 lỗi"),
        ],
    },
    "cloud_smoke": {
        "tech": [
            ("Replay App smoke", "3/3 hoàn tất"),
            ("Ứng dụng trực tuyến", "2/2 App Cloud live"),
            ("Cảnh báo an toàn", "Giữ nguyên banner tắt"),
            ("Phạm vi đợt này", "Smoke khởi động cơ bản"),
        ],
        "plain": [
            ("Kiểm tra luồng xem thử", "3/3 hoàn tất"),
            ("Trang web trực tuyến", "2/2 mở bình thường"),
            ("Thông báo an toàn", "Luôn hiển thị rõ ràng"),
            ("Phạm vi kiểm tra", "Khởi động cơ bản"),
        ],
    },
}

REVIEWER_PENDING_APPROVALS: tuple[tuple[str, str], ...] = (
    ("Người phụ trách nghiệp vụ", "Chốt số lượng hồ sơ, lịch chạy thử và tiêu chí đánh giá"),
    ("Bộ phận bảo mật dữ liệu", "Duyệt quyền dùng dữ liệu, thời gian lưu trữ và kiểm soát web"),
    ("Nhóm kiểm tra độc lập", "Chạy kiểm tra tay đủ 20 tình huống trên màn hình luyện tập"),
    ("Nhóm kỹ thuật mô hình", "Quyết định có bật phần ước tính tự động hay tiếp tục tạm tắt"),
)

TECH_PENDING_APPROVALS: tuple[tuple[str, str], ...] = (
    ("Product / Underwriting", "Ký cohort, volume cap, lịch chạy & tiêu chí Go/No-Go"),
    ("Security / Privacy", "Duyệt quyền dữ liệu, retention/xóa & kiểm soát Cloud"),
    ("Independent QA (Kim Ngân)", "Nghiệm thu Full 20-case Manual UI matrix & audit log"),
    ("ML Owner", "Quyết định mở khóa inference trên v1.0-pretest-freeze hay giữ tắt"),
)

TIER3_DIGEST: dict[str, dict[str, dict[str, Any]]] = {
    "sprint1_data": {
        "tech": {
            "question": "Làm sao chấm công bằng khi bão 2024 khác hẳn quá khứ?",
            "takeaway": "Tách cứng 377,438 Pre-Test & 100,194 Test Lockbox (tổng 477,632 đơn).",
            "bullets": [
                "3 nguồn sạch trước tổn thất: OpenFEMA (33) + SVI (7) + NOAA (10).",
                "Chờ 180 ngày để nhãn chín; Q90_train = $189,467 (USD 2020).",
                "~67% Lockbox là Helene (51,502) & Milton (16,026) — mở 1 lần.",
            ],
            "so_what": "Chặn sạch rò rỉ tương lai, thử sức bền thật trước siêu bão.",
            "chart_title": "~67% tập Test Lockbox (100,194 đơn) đến từ bão Helene & Milton",
        },
        "plain": {
            "question": "Làm sao chắc chắn kết quả không bị học tủ từ quá khứ?",
            "takeaway": "Khóa riêng 100,194 hồ sơ mới nhất để chấm độc lập.",
            "bullets": [
                "Chỉ dùng 50 thông tin biết trước trận ngập từ 3 nguồn công khai.",
                "Chờ đủ 180 ngày để số tiền bồi thường thực tế được chốt.",
                "Tập kiểm tra cuối có hai trận bão lớn để thử độ bền.",
            ],
            "so_what": "Mọi con số đều là kiểm tra thật trên hồ sơ chưa từng thấy.",
            "chart_title": "Phân bổ 477,632 hồ sơ theo thời gian (không trộn tương lai)",
        },
    },
    "rq1_uncertainty": {
        "tech": {
            "question": "Dùng 1 biên an toàn chung hay tách theo mật độ vùng?",
            "takeaway": "Chốt V2 Mondrian CQR (91.87%) — cân bằng nhất dưới drift bão.",
            "bullets": [
                "Hơn V3 (92.22%): Sparse nhỉnh hơn (88.25% vs 88.22%), hẹp & gọn hơn.",
                "V0 (86.44%) phồng thừa Sparse (92.63%) nhưng hụt vùng vừa/đông; V2 thiếu ~1.75pp ở Sparse.",
                "V4 ACI tụt 81.72% (Sparse 88.78%) do trễ 180 ngày; bỏ Helene bật 90.84%.",
            ],
            "so_what": "Chọn V2 CQR chuẩn (trục Y dot plot rõ dải mục tiêu 88–92%, không phóng đại).",
            "chart_title": "V2 CQR đạt 91.87% · V4 ACI tụt 81.72% (màu cam = hụt dưới 90%)",
        },
        "plain": {
            "question": "Dùng chung 1 mức dự phòng hay chỉnh theo từng nhóm vùng?",
            "takeaway": "Chỉnh riêng theo nhóm vùng đạt độ phủ 91.87% (cao hơn dùng chung 86.44%).",
            "bullets": [
                "Bản được chọn gọn hơn và giữ nhóm ít mẫu nhỉnh hơn bản nặng hơn.",
                "Dùng chung dễ mở quá rộng ở vùng ít mẫu nhưng thiếu ở vùng đông.",
                "Cách tự chỉnh chậm 180 ngày tụt mạnh khi gặp bão lớn đột ngột.",
            ],
            "so_what": "Chọn biên an toàn theo từng nhóm vùng để vừa chắc chắn vừa gọn việc.",
            "chart_title": "Biểu đồ điểm độ phủ: cách theo vùng vượt 90% (màu cam = hụt mục tiêu)",
        },
    },
    "rq2_shap": {
        "tech": {
            "question": "Độ bất ổn SHAP có báo trước được lúc mô hình đoán sai?",
            "takeaway": "Validation 2020 (24,406 đơn, 20 seed): âm tính → SHAP weight = 0.0.",
            "bullets": [
                "Spearman: SHAP_model -0.0765 · SHAP_bg -0.1643 (ngược kỳ vọng).",
                "Đối chứng ensemble variance đạt +0.1409 — thắng tuyệt đối.",
                "5/5 fold GroupKFold đồng loạt chọn w = 0.0 (pAURC_SSE = 0.1884).",
            ],
            "so_what": "Loại thẳng SHAP khỏi luật điều tuyến — giữ trung thực khoa học.",
            "chart_title": "SHAP (-0.0765) thua xa đối chứng (+0.1409) → Cắt bỏ (w = 0)",
        },
        "plain": {
            "question": "Có nên dùng chỉ số giải thích tự động để ưu tiên hồ sơ?",
            "takeaway": "Thử trên hơn 24,000 hồ sơ: chỉ số đi ngược kỳ vọng (-0.0765) nên bỏ.",
            "bullets": [
                "Thua xa cách đo độ dao động đơn giản (+0.1409).",
                "Cả 5/5 lượt kiểm tra độc lập đều chọn trọng số bằng 0.",
                "Không giữ thước đo kém tin cậy chỉ vì nghe phức tạp.",
            ],
            "so_what": "Chỉ giữ tín hiệu đã chứng minh giúp ích thực tế cho chuyên viên.",
            "chart_title": "Chỉ số dao động bị loại (0/5 lượt chọn) — chỉ giữ tín hiệu ổn định",
        },
    },
    "models_and_features": {
        "tech": {
            "question": "Dự báo điểm tốt hơn đã đủ để tự duyệt hồ sơ chưa?",
            "takeaway": "M3 Hybrid dẫn đầu Test (WAPE 0.8107, MAE $59,906) — nhưng chưa đủ một mình.",
            "bullets": [
                "M0 GLM (0.8275) → M1 (0.8155) → M2 (0.8165) → M3 Hybrid (0.8107).",
                "RCBAP nhiều căn khó hơn đơn lẻ: WAPE 0.8744 vs 0.7829.",
                "SER ~99% (bỏ sót ca ≥ $189,467) → dự báo điểm che khuất rủi ro đuôi.",
            ],
            "so_what": "Bắt buộc ghép khoảng bất định CQR; cấm tự duyệt bằng 1 con số điểm.",
            "chart_title": "M3 Hybrid đạt WAPE thấp nhất (0.8107) — giảm rõ so với M0 (0.8275)",
        },
        "plain": {
            "question": "Ước tính tiền tốt hơn rồi có cần khoảng dao động nữa không?",
            "takeaway": "Vẫn cần! Bản kết hợp chính xác nhất nhưng vụ lớn vẫn dễ đoán thiếu.",
            "bullets": [
                "Sai số giảm đều qua từng bước nâng cấp mô hình.",
                "Hợp đồng nhiều căn hộ chênh lệch lớn hơn nhà đơn lẻ.",
                "Nhìn 1 con số dễ bỏ sót vụ thiệt hại vượt xa dự kiến.",
            ],
            "so_what": "Luôn hiển thị kèm khoảng dao động trước khi chuyên viên xem.",
            "chart_title": "Mô hình kết hợp giảm sai số rõ rệt qua cả hai giai đoạn kiểm tra",
        },
    },
    "rq3_routing": {
        "tech": {
            "question": "Độ rộng CQR giảm được bao nhiêu sai sót nghiêm trọng?",
            "takeaway": "Test (1,303 hạt): Serious Share Error giảm -13.38pp (48.60% → 35.22%).",
            "bullets": [
                "95% CI [-19.15, -6.48]pp; bền vững khi bỏ Helene/Milton (-12.15..-15.16pp).",
                "Fixed-tau ($149,729) tự chuyển 73.13% ca mùa bão, bắt 97.48% ca lớn.",
                "SVI Q1–Q4 đạt độ phủ 89.62%–93.97% (chỉ dùng kiểm toán công bằng).",
            ],
            "so_what": "Dùng độ rộng CQR chưa cắt trần làm trục xếp hạng chính của DSS.",
            "chart_title": "Độ rộng CQR cắt giảm 13.38pp Serious Share Error tại 80% tự duyệt",
        },
        "plain": {
            "question": "Ưu tiên theo khoảng dao động mang lại lợi ích cụ thể gì?",
            "takeaway": "Giảm ngay 13.38 điểm % sai sót nghiêm trọng so với xếp theo tiền dự báo.",
            "bullets": [
                "Hiệu quả giữ vững ngay cả khi loại bỏ hai trận bão lớn.",
                "Ngưỡng tự động giữ lại 97.48% vụ thiệt hại rất lớn cho người xem.",
                "Độ phủ cân bằng 89.62%–93.97% trên cả 4 nhóm cộng đồng.",
            ],
            "so_what": "Dồn thời gian chuyên viên vào đúng hồ sơ khó đoán nhất.",
            "chart_title": "Đường xanh càng thấp càng ít bỏ lọt vụ lớn ở mọi mức tự duyệt",
        },
    },
    "human_in_the_loop": {
        "tech": {
            "question": "Khi hệ thống chính xác hơn, ai giữ quyền quyết định cuối?",
            "takeaway": "Con người nắm 100% quyền; 120/120 test S1–4 & 0/6 trường cấm lọt qua.",
            "bullets": [
                "Đúng 3 thao tác: continue_review, escalate, override_ignore_suggestion.",
                "Khóa cứng Duyệt chi / Từ chối / Báo phí; lỗi quyền file tự dừng toàn phiên.",
                "Giới hạn: nghiên cứu xét L_core > 0 — thực tế cần thêm hurdle P(L > 0).",
            ],
            "so_what": "Blue Umbrella là trợ lý xếp hạng an toàn, không tự quyết bảo hiểm.",
            "chart_title": "3 thao tác chuyên viên được mở vs. 3 quyền tài chính bị khóa cứng",
        },
        "plain": {
            "question": "Phần mềm có tự ý duyệt hoặc từ chối hồ sơ khách hàng không?",
            "takeaway": "Không bao giờ. Chuyên viên giữ 100% quyền quyết định mọi hồ sơ.",
            "bullets": [
                "Chỉ mở 3 lựa chọn: Tiếp tục xem, Chuyển cấp trên, Bỏ qua gợi ý.",
                "Khóa cứng nút tự duyệt chi trả, từ chối bảo hiểm hoặc báo phí.",
                "Chặn sạch 6/6 tình huống chứa thông tin sai quy định.",
            ],
            "so_what": "Hỗ trợ nhìn rõ rủi ro nhanh hơn — quyết định cuối luôn là của bạn.",
            "chart_title": "3 nút hỗ trợ công việc và 3 quyền tài chính bị khóa an toàn",
        },
    },
}

DEFAULT_SCENARIO_ID = "narrow_normal"
DEFAULT_STEP = 1
DEFAULT_XAI_TAB = "rq1_uncertainty"
DEFAULT_RUN_ID = "a1b2c3d4e5f6"

# Refined gradient Blue Umbrella emblem (Linear / Stripe app-icon feel)
_BRAND_SVG = (
    '<svg width="42" height="42" viewBox="0 0 42 42" xmlns="http://www.w3.org/2000/svg" '
    'style="flex-shrink:0;display:block;border-radius:10px;box-shadow:0 4px 12px rgba(3,105,161,0.22);">'
    "<defs>"
    '<linearGradient id="bu-bg" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0%" stop-color="#0F172A"/><stop offset="100%" stop-color="#1E293B"/>'
    "</linearGradient>"
    '<linearGradient id="bu-canopy" x1="0" y1="0" x2="0" y2="1">'
    '<stop offset="0%" stop-color="#38BDF8"/><stop offset="100%" stop-color="#0369A1"/>'
    "</linearGradient>"
    "</defs>"
    '<rect width="42" height="42" rx="10" fill="url(#bu-bg)"/>'
    '<path d="M9.5 21 C9.5 13.6 14.7 9.5 21 9.5 C27.3 9.5 32.5 13.6 32.5 21 Z" fill="url(#bu-canopy)"/>'
    '<path d="M15.2 21 C15.2 15.2 17.8 11 21 9.5 C24.2 11 26.8 15.2 26.8 21 Z" fill="#7DD3FC" fill-opacity="0.35"/>'
    '<line x1="21" y1="7.5" x2="21" y2="28.5" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round"/>'
    '<path d="M21 28.5 A2.9 2.9 0 0 1 15.2 28.5" fill="none" stroke="#FBBF24" stroke-width="2.2" stroke-linecap="round"/>'
    "</svg>"
)

_SHIELD_ICON_SVG = (
    '<svg width="28" height="28" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">'
    f'<path d="M12 2.5L4.5 5.8V11.8C4.5 16.6 7.7 20.6 12 22C16.3 20.6 19.5 16.6 19.5 11.8V5.8L12 2.5Z" '
    f'fill="{STOP_BG}" stroke="{STOP}" stroke-width="1.9" stroke-linejoin="round"/>'
    f'<path d="M12 8.2V12.6" stroke="{STOP}" stroke-width="2" stroke-linecap="round"/>'
    f'<circle cx="12" cy="15.8" r="1.2" fill="{STOP}"/>'
    "</svg>"
)


@st.cache_data(show_spinner=False)
def _load_snapshot_cached(snapshot_path_str: str, mtime_ns: int) -> dict[str, Any]:
    _ = mtime_ns
    return load_and_validate_snapshot(Path(snapshot_path_str))


def _get_snapshot() -> dict[str, Any]:
    path = DEFAULT_SNAPSHOT_PATH
    if not path.is_file():
        raise ControlRoomDataError(
            "snapshot_missing", "Không tìm thấy file snapshot Blue Umbrella tĩnh."
        )
    return _load_snapshot_cached(str(path), path.stat().st_mtime_ns)


def _inject_css() -> None:
    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap');

        /* === Lock Ocean Blue theme variables (overrides shared .streamlit/config.toml teal) === */
        :root, [data-testid="stAppViewContainer"], [class*="stApp"] {{
            --primary-color: {ACCENT} !important;
        }}
        html, body, [class*="stApp"] {{
            background-color: {BG} !important;
            background-image: radial-gradient(ellipse 85% 30% at 50% -10%, rgba(2, 132, 199, 0.08), transparent 70%) !important;
            background-repeat: no-repeat !important;
            color: {INK};
            font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
            font-variant-numeric: tabular-nums;
            font-size: 14px;
            scroll-behavior: smooth;
            -webkit-font-smoothing: antialiased;
        }}
        header[data-testid="stHeader"] {{
            background: rgba(255, 255, 255, 0.96) !important;
            backdrop-filter: blur(8px);
            border-bottom: 1px solid {LINE} !important;
            pointer-events: auto !important;
        }}
        header[data-testid="stHeader"] a[aria-current="page"],
        [data-testid="stTopNavLink"][aria-current="page"] {{
            color: {ACCENT} !important;
            font-weight: 700 !important;
            background-color: {ACCENT_BG} !important;
            border-radius: 6px !important;
        }}
        div[data-baseweb="select"] > div:focus-within,
        div[data-baseweb="input"]:focus-within,
        input:focus-visible,
        button:focus-visible {{
            border-color: {ACCENT} !important;
            box-shadow: 0 0 0 2px rgba(3, 105, 161, 0.22) !important;
            outline: none !important;
        }}
        [data-testid="stAppDeployButton"],
        [data-testid="stDeployButton"] {{
            display: none !important;
        }}
        div[data-testid="stToolbar"] {{
            pointer-events: auto !important;
        }}
        .block-container {{
            padding-top: 4.1rem !important;
            padding-bottom: 2.4rem !important;
            padding-left: 1.5rem !important;
            padding-right: 1.5rem !important;
            max-width: 1380px;
        }}
        .rc-context-bar {{
            background: {SURFACE};
            border: 1px solid {LINE};
            border-radius: 10px;
            padding: 9px 14px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
            flex-wrap: wrap;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
        }}
        .rc-context-meta {{
            display: flex;
            align-items: center;
            gap: 10px;
            flex-wrap: wrap;
            font-size: 13px;
            color: {INK};
        }}
        .rc-page-nav-divider {{
            margin-top: 18px;
            padding-top: 12px;
            border-top: 1px solid {LINE};
        }}
        .rc-header-right-stack {{
            display: flex;
            flex-direction: column;
            gap: 6px;
        }}
        div[data-testid="stVerticalBlock"] {{
            gap: 0.68rem;
        }}
        iframe[title="streamlit_components_v1.html"],
        div[data-testid="stIFrame"] iframe {{
            background: transparent !important;
            border: none !important;
            display: block;
        }}

        /* === Floating Navbar Card === */
        .rc-navbar {{
            background: {SURFACE};
            border: 1px solid {LINE};
            border-radius: 12px;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04), 0 8px 24px -6px rgba(15, 23, 42, 0.06);
            padding: 12px 18px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 14px;
            flex-wrap: nowrap;
        }}
        .rc-brand-group {{
            display: flex;
            align-items: center;
            gap: 13px;
            min-width: 0;
        }}
        .rc-brand-wrap {{ min-width: 0; }}
        .rc-brand-row {{
            display: flex;
            align-items: center;
            gap: 9px;
            flex-wrap: nowrap;
        }}
        .rc-brand {{
            font-family: "Plus Jakarta Sans", "Inter", sans-serif;
            font-size: 20px;
            font-weight: 800;
            letter-spacing: -0.03em;
            color: {INK};
            line-height: 1.1;
            white-space: nowrap;
        }}
        .rc-team-pill {{
            display: inline-flex;
            align-items: center;
            padding: 2px 9px;
            border-radius: 99px;
            background: {ACCENT_BG};
            color: {ACCENT};
            border: 1px solid {ACCENT_BORDER};
            font-size: 11px;
            font-weight: 700;
            letter-spacing: 0.02em;
            white-space: nowrap;
        }}
        .rc-role-banner {{
            display: inline-flex;
            align-items: center;
            gap: 6px;
            margin-top: 5px;
            padding: 2.5px 9px;
            font-size: 11.5px;
            font-weight: 600;
            border-radius: 6px;
            background: {WARN_BG};
            color: {WARN};
            border: 1px solid {WARN_LINE};
        }}
        .rc-role-banner.qa {{
            font-family: "JetBrains Mono", ui-monospace, monospace;
            background: {INK};
            color: #F8FAFC;
            border-color: {INK};
            font-size: 11px;
        }}
        .rc-role-banner.reviewer {{
            background: {INSET_BG};
            color: {INK_SOFT};
            border-color: {LINE};
        }}
        .rc-ext-links {{
            display: flex;
            gap: 8px;
            align-items: center;
            justify-content: flex-end;
            flex-wrap: nowrap;
            white-space: nowrap;
        }}
        .rc-ext-link {{
            display: inline-flex;
            align-items: center;
            padding: 7px 13px;
            border: 1px solid {LINE};
            background: {SURFACE};
            color: {INK_SOFT} !important;
            text-decoration: none !important;
            font-size: 12.5px;
            font-weight: 600;
            border-radius: 8px;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
            transition: all 0.16s cubic-bezier(0.16, 1, 0.3, 1);
        }}
        .rc-ext-link:hover {{
            background: {ACCENT_BG};
            border-color: {ACCENT_BORDER};
            color: {ACCENT} !important;
            transform: translateY(-1px);
            box-shadow: 0 4px 10px -2px rgba(3, 105, 161, 0.14);
        }}
        .rc-role-hint {{
            font-size: 12px;
            color: {MUTED};
            font-weight: 500;
            text-align: right;
            line-height: 1.35;
        }}

        /* === 4-Tier Quick-Jump Stepper Pills === */
        .rc-jump-bar {{
            display: flex;
            align-items: center;
            justify-content: flex-end;
            gap: 6px;
            flex-wrap: wrap;
        }}
        .rc-jump-pill {{
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 6px 11px;
            background: {SURFACE};
            border: 1px solid {LINE};
            border-radius: 99px;
            color: {INK_SOFT} !important;
            text-decoration: none !important;
            font-size: 12px;
            font-weight: 600;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
            transition: all 0.16s cubic-bezier(0.16, 1, 0.3, 1);
            white-space: nowrap;
        }}
        .rc-jump-pill:hover {{
            border-color: {ACCENT_BORDER};
            background: {ACCENT_BG};
            color: {ACCENT_DARK} !important;
            transform: translateY(-1px);
        }}
        .rc-jump-num {{
            font-family: "JetBrains Mono", ui-monospace, monospace;
            font-size: 10px;
            font-weight: 700;
            color: {ACCENT};
            background: {ACCENT_BG};
            padding: 1px 5px;
            border-radius: 99px;
        }}

        /* === Modern SaaS Buttons & Segmented Controls === */
        button, [data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-primary"],
        [data-testid="stPopover"] > button, [data-testid="stPopoverButton"],
        [data-testid="stDownloadButton"] > button {{
            border-radius: 8px !important;
            border: 1px solid {LINE} !important;
            font-family: "Inter", -apple-system, BlinkMacSystemFont, sans-serif !important;
            font-size: 12.5px !important;
            font-weight: 600 !important;
            line-height: 1.28 !important;
            min-height: 2.55rem !important;
            white-space: normal !important;
            word-break: break-word !important;
            padding: 7px 10px !important;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04) !important;
            font-variant-numeric: tabular-nums;
            transition: all 0.16s cubic-bezier(0.16, 1, 0.3, 1) !important;
        }}
        button p, [data-testid="stBaseButton-secondary"] p, [data-testid="stBaseButton-primary"] p {{
            font-size: 12.5px !important;
            line-height: 1.28 !important;
            margin: 0 !important;
            white-space: pre-line !important;
            text-align: center !important;
        }}
        [data-testid="stBaseButton-secondary"] {{
            background-color: {SURFACE} !important;
            color: {INK_SOFT} !important;
        }}
        [data-testid="stBaseButton-secondary"]:hover {{
            border-color: {ACCENT_BORDER} !important;
            background-color: {ACCENT_BG} !important;
            color: {ACCENT_DARK} !important;
            transform: translateY(-1px);
            box-shadow: 0 4px 12px -2px rgba(15, 23, 42, 0.08) !important;
        }}
        [data-testid="stBaseButton-primary"] {{
            background: linear-gradient(180deg, {ACCENT_BRIGHT} 0%, {ACCENT} 100%) !important;
            color: #FFFFFF !important;
            border: 1px solid {ACCENT_DARK} !important;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.1), 0 6px 16px -4px rgba(3, 105, 161, 0.38) !important;
        }}
        [data-testid="stBaseButton-primary"] p,
        [data-testid="stBaseButton-primary"] span {{
            color: #FFFFFF !important;
            opacity: 1 !important;
        }}
        [data-testid="stPopover"] > button,
        [data-testid="stPopoverButton"] {{
            background-color: {INK} !important;
            color: #FFFFFF !important;
            border: 1px solid {INK} !important;
            white-space: nowrap !important;
            opacity: 1 !important;
            box-shadow: 0 2px 6px rgba(15, 23, 42, 0.18) !important;
        }}
        [data-testid="stPopover"] > button p,
        [data-testid="stPopover"] > button span,
        [data-testid="stPopover"] > button div,
        [data-testid="stPopover"] > button svg,
        [data-testid="stPopoverButton"] p,
        [data-testid="stPopoverButton"] span,
        [data-testid="stPopoverButton"] div,
        [data-testid="stPopoverButton"] svg {{
            color: #FFFFFF !important;
            fill: #FFFFFF !important;
            white-space: nowrap !important;
            opacity: 1 !important;
        }}
        [data-testid="stPopover"] > button:hover,
        [data-testid="stPopoverButton"]:hover {{
            background-color: {ACCENT} !important;
            border-color: {ACCENT} !important;
        }}
        [data-testid="stDownloadButton"] button,
        [data-testid="stDownloadButton"] a {{
            background-color: {ACCENT} !important;
            color: #FFFFFF !important;
            border: 1px solid {ACCENT_DARK} !important;
            opacity: 1 !important;
            min-height: 2.45rem !important;
            padding: 6px 12px !important;
        }}
        [data-testid="stDownloadButton"] button p,
        [data-testid="stDownloadButton"] button span,
        [data-testid="stDownloadButton"] button div,
        [data-testid="stDownloadButton"] a p,
        [data-testid="stDownloadButton"] a span {{
            color: #FFFFFF !important;
            opacity: 1 !important;
            font-weight: 700 !important;
        }}
        [data-testid="stDownloadButton"] button:hover,
        [data-testid="stDownloadButton"] a:hover {{
            background-color: {INK} !important;
            border-color: {INK} !important;
        }}
        div[data-testid="stHorizontalBlock"] [data-testid="stBaseButton-secondary"],
        div[data-testid="stHorizontalBlock"] [data-testid="stBaseButton-primary"] {{
            min-height: 3.15rem !important;
        }}
        button[data-variant="segmented_control"],
        div[data-baseweb="button-group"] button {{
            border-radius: 8px !important;
            font-size: 12.5px !important;
            font-weight: 600 !important;
            white-space: nowrap !important;
            min-height: 2.3rem !important;
            box-shadow: none !important;
            background-color: {SURFACE} !important;
            color: {INK_SOFT} !important;
            border: 1px solid {LINE} !important;
        }}
        button[data-variant="segmented_control"]:hover,
        div[data-baseweb="button-group"] button:hover {{
            background-color: {ACCENT_BG} !important;
            border-color: {ACCENT_BORDER} !important;
            color: {ACCENT_DARK} !important;
        }}
        button[data-variant="segmented_control"][aria-checked="true"],
        button[data-variant="segmented_control"][data-selected="true"],
        button[data-variant="segmented_control"][aria-pressed="true"],
        div[data-baseweb="button-group"] button[aria-pressed="true"],
        div[data-baseweb="button-group"] button[aria-checked="true"],
        [data-testid="stBaseButton-segmented_controlActive"],
        [data-testid="stBaseButton-pillsActive"] {{
            background: linear-gradient(180deg, {ACCENT_BRIGHT} 0%, {ACCENT} 100%) !important;
            color: #FFFFFF !important;
            border-color: {ACCENT_DARK} !important;
            box-shadow: 0 1px 3px rgba(3, 105, 161, 0.25) !important;
        }}
        button[data-variant="segmented_control"][aria-checked="true"] p,
        button[data-variant="segmented_control"][aria-checked="true"] span,
        button[data-variant="segmented_control"][data-selected="true"] p,
        button[data-variant="segmented_control"][data-selected="true"] span,
        div[data-baseweb="button-group"] button[aria-pressed="true"] p,
        div[data-baseweb="button-group"] button[aria-pressed="true"] span,
        div[data-baseweb="button-group"] button[aria-checked="true"] p,
        div[data-baseweb="button-group"] button[aria-checked="true"] span,
        [data-testid="stBaseButton-segmented_controlActive"] p,
        [data-testid="stBaseButton-segmented_controlActive"] span {{
            color: #FFFFFF !important;
        }}
        .rc-step-tabs-wrap {{
            margin-top: -10px;
            border-top: 1px solid {LINE};
            padding-top: 8px;
        }}
        .rc-prop-strip {{
            background: {BG};
            border-left: 1px solid {LINE};
            border-right: 1px solid {LINE};
            padding: 6px 20px;
            font-size: 12px;
            font-weight: 500;
            color: {INK_SOFT};
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 10px;
            flex-wrap: wrap;
        }}
        .rc-prop-note {{
            font-size: 11px;
            color: {MUTED};
            font-style: italic;
        }}

        /* === Section Headers (clean airy SaaS hierarchy) === */
        .rc-tier-anchor {{
            scroll-margin-top: 64px;
            margin-top: 28px;
            margin-bottom: 4px;
        }}
        .rc-tier-head-bar {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
            padding: 4px 0 10px 0;
            border-bottom: 1px solid {LINE};
            flex-wrap: wrap;
        }}
        .rc-tier-left {{
            display: flex;
            align-items: center;
            gap: 10px;
            min-width: 0;
            flex-wrap: wrap;
        }}
        .rc-tier-pill {{
            display: inline-flex;
            align-items: center;
            background: {ACCENT_BG};
            color: {ACCENT};
            border: 1px solid {ACCENT_BORDER};
            font-family: "JetBrains Mono", ui-monospace, monospace;
            font-size: 10.5px;
            font-weight: 700;
            letter-spacing: 0.05em;
            padding: 3px 9px;
            border-radius: 99px;
            text-transform: uppercase;
            white-space: nowrap;
        }}
        .rc-tier-title-txt {{
            font-family: "Plus Jakarta Sans", "Inter", sans-serif;
            font-size: 18px;
            font-weight: 800;
            color: {INK};
            letter-spacing: -0.025em;
        }}
        .rc-tier-sub {{
            font-size: 12.5px;
            font-weight: 500;
            color: {MUTED};
        }}
        .rc-tier-sim-tag {{
            font-size: 11px;
            font-weight: 600;
            color: {WARN};
            background: {WARN_BG};
            border: 1px solid {WARN_LINE};
            padding: 3px 10px;
            border-radius: 99px;
        }}

        /* === Origin Ribbon (sleek subtle notice bar) === */
        .rc-origin-ribbon {{
            border-radius: 8px;
            padding: 8px 14px;
            font-size: 12.5px;
            font-weight: 600;
            display: flex;
            align-items: center;
            gap: 8px;
        }}
        .rc-origin-ribbon.mock {{
            background: {WARN_BG};
            border: 1px solid {WARN_LINE};
            color: #92400E;
        }}
        .rc-origin-ribbon.unavailable {{
            background: {ACCENT_BG};
            border: 1px solid {ACCENT_BORDER};
            color: {ACCENT_DARK};
        }}
        .rc-origin-ribbon.stop {{
            background: {STOP_BG};
            border: 1px solid {STOP_LINE};
            color: {STOP};
        }}

        /* === Hero DSS Workbench Cards === */
        .rc-hero-top {{
            background: {SURFACE};
            border: 1px solid {LINE};
            border-bottom: none;
            border-radius: 12px 12px 0 0;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
            padding: 18px 20px 10px 20px;
            display: flex;
            align-items: flex-end;
            justify-content: space-between;
            gap: 16px;
            flex-wrap: wrap;
        }}
        .rc-hero-kicker {{
            font-size: 11px;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            color: {MUTED};
        }}
        .rc-hero-value {{
            font-family: "Plus Jakarta Sans", "Inter", sans-serif;
            font-size: 32px;
            font-weight: 800;
            color: {INK};
            letter-spacing: -0.035em;
            line-height: 1.1;
            margin-top: 2px;
        }}
        .rc-hero-pills {{
            display: flex;
            gap: 10px;
            flex-wrap: wrap;
        }}
        .rc-stat-pill {{
            background: {INSET_BG};
            border: 1px solid {LINE_SOFT};
            border-radius: 8px;
            padding: 7px 12px;
        }}
        .rc-stat-pill-k {{
            font-size: 10.5px;
            font-weight: 700;
            text-transform: uppercase;
            color: {MUTED};
            letter-spacing: 0.04em;
        }}
        .rc-stat-pill-v {{
            font-size: 13.5px;
            font-weight: 700;
            color: {INK};
            margin-top: 1px;
        }}

        /* Security Shield Card (Stripe Radar aesthetic) */
        .rc-shield-card {{
            background: {SURFACE};
            border: 1px solid {STOP_LINE};
            border-radius: 12px;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04), 0 10px 28px -8px rgba(220, 38, 38, 0.12);
            padding: 24px 24px;
            min-height: 204px;
            display: flex;
            align-items: center;
            gap: 20px;
        }}
        .rc-shield-halo {{
            width: 58px;
            height: 58px;
            min-width: 58px;
            border-radius: 99px;
            background: {STOP_BG};
            border: 1px solid {STOP_LINE};
            display: flex;
            align-items: center;
            justify-content: center;
        }}
        .rc-shield-title {{
            font-family: "Plus Jakarta Sans", "Inter", sans-serif;
            font-size: 17px;
            font-weight: 800;
            color: {STOP};
            letter-spacing: -0.02em;
        }}
        .rc-shield-desc {{
            font-size: 13.5px;
            line-height: 1.55;
            color: {INK_SOFT};
            margin-top: 5px;
        }}
        .rc-shield-next {{
            display: inline-block;
            margin-top: 12px;
            padding: 6px 12px;
            border-radius: 8px;
            background: {INSET_BG};
            border: 1px solid {LINE};
            font-size: 12.5px;
            font-weight: 600;
            color: {INK_SOFT};
        }}

        /* Verdict & DSS Action Card */
        .rc-receipt-verdict {{
            background: {SURFACE};
            border: 1px solid {LINE};
            border-radius: 12px;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04), 0 8px 24px -4px rgba(15, 23, 42, 0.06);
            padding: 18px 20px;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
            gap: 10px;
        }}
        .rc-badge {{
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 5px 12px;
            font-size: 12.5px;
            font-weight: 700;
            border-radius: 99px;
            white-space: nowrap;
            border: 1px solid transparent;
        }}
        .rc-badge.review_normally {{ background: {ACCENT_BG}; color: {ACCENT_DARK}; border-color: {ACCENT_BORDER}; }}
        .rc-badge.escalate {{ background: {WARN_BG}; color: #92400E; border-color: {WARN_LINE}; }}
        .rc-badge.unavailable {{ background: {INSET_BG}; color: {INK_SOFT}; border-color: {LINE_STRONG}; }}
        .rc-badge.stop {{ background: {STOP_BG}; color: {STOP}; border-color: {STOP_LINE}; }}
        .rc-dss-receipt {{
            background: {ACCENT_BG};
            border: 1px solid {ACCENT_BORDER};
            border-radius: 8px;
            padding: 10px 13px;
            font-size: 12.5px;
            line-height: 1.45;
            color: {INK};
        }}
        .rc-dss-receipt.override {{
            border-color: {WARN_LINE};
            background: {WARN_BG};
            color: #78350F;
        }}
        .rc-verdict-foot {{
            font-size: 11.5px;
            font-weight: 500;
            color: {MUTED};
            padding-top: 8px;
            border-top: 1px solid {LINE_SOFT};
        }}

        /* === Chart Card Wrapper (Economist/McKinsey Action Title) === */
        .rc-chart-card-head {{
            background: {SURFACE};
            border: 1px solid {LINE};
            border-bottom: none;
            border-radius: 12px 12px 0 0;
            padding: 14px 18px 6px 18px;
            font-family: "Plus Jakarta Sans", "Inter", sans-serif;
            font-size: 13px;
            font-weight: 700;
            color: {INK};
            letter-spacing: -0.01em;
            line-height: 1.35;
        }}
        .rc-story-question {{
            display: inline-block;
            font-size: 12px;
            font-weight: 600;
            color: {MUTED};
            background: {INSET_BG};
            border: 1px solid {LINE_SOFT};
            border-radius: 6px;
            padding: 4px 10px;
            margin-bottom: 10px;
            line-height: 1.35;
        }}
        .rc-so-what-box {{
            background: {ACCENT_BG};
            border: 1px solid {ACCENT_BORDER};
            border-left: 3px solid {ACCENT};
            border-radius: 8px;
            padding: 10px 13px;
            font-size: 12.5px;
            line-height: 1.45;
            color: {INK};
        }}
        .rc-so-what-k {{
            display: block;
            font-size: 10.5px;
            font-weight: 800;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: {ACCENT};
            margin-bottom: 2px;
        }}
        .rc-story-arc {{
            background: {SURFACE};
            border: 1px solid {LINE};
            border-radius: 10px;
            padding: 9px 14px;
            font-size: 12.5px;
            font-weight: 500;
            color: {INK_SOFT};
            line-height: 1.45;
        }}
        .rc-run-story {{
            background: {ACCENT_BG};
            border: 1px solid {ACCENT_BORDER};
            border-radius: 9px;
            padding: 10px 14px;
            font-size: 13px;
            font-weight: 600;
            color: {INK};
            line-height: 1.45;
        }}
        .rc-readiness-summary {{
            font-size: 12.5px;
            color: {INK_SOFT};
            line-height: 1.48;
            margin-bottom: 12px;
        }}

        /* === Tầng 2 Step Summary Strip === */
        .rc-step-summary {{
            background: {SURFACE};
            border: 1px solid {LINE};
            border-radius: 10px;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03), 0 6px 18px -6px rgba(15, 23, 42, 0.05);
            padding: 13px 18px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 16px;
            flex-wrap: wrap;
        }}
        .rc-step-summary.fail {{ border-color: {STOP_LINE}; background: #FFFBFB; }}
        .rc-step-summary.warn {{ border-color: {WARN_LINE}; background: #FFFDFA; }}
        .rc-step-summary.locked {{ border-color: {LINE}; background: {INSET_BG}; }}
        .rc-step-summary-main {{
            flex: 1 1 420px;
            font-size: 13.5px;
            line-height: 1.5;
            color: {INK};
        }}
        .rc-trigger-pill {{
            flex: 0 1 auto;
            background: {INSET_BG};
            border: 1px solid {LINE};
            padding: 6px 11px;
            font-size: 11.5px;
            font-weight: 600;
            color: {INK_SOFT};
            border-radius: 6px;
            font-family: "JetBrains Mono", ui-monospace, monospace;
        }}
        .rc-trigger-pill.plain {{
            font-family: "Inter", -apple-system, BlinkMacSystemFont, sans-serif;
            font-size: 12px;
        }}
        .rc-trigger-pill.fail {{
            background: {STOP_BG};
            border-color: {STOP_LINE};
            color: {STOP};
        }}

        /* === Equal-Height Inspector Grid === */
        .rc-inspector-grid {{
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 14px;
            align-items: stretch;
        }}
        .rc-inspector-cell {{
            background: {BG};
            border: 1px solid {LINE};
            border-radius: 10px;
            padding: 15px 17px;
            font-size: 13.5px;
            line-height: 1.55;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
            gap: 10px;
        }}
        .rc-inspector-cell.fail {{ border-color: {STOP_LINE}; background: #FFFBFB; }}
        .rc-inspector-cell.warn {{ border-color: {WARN_LINE}; background: #FFFDFA; }}
        .rc-col-head {{
            font-size: 11px;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: {ACCENT};
            margin-bottom: 6px;
        }}
        .rc-inset-note {{
            background: {SURFACE};
            border: 1px solid {LINE};
            padding: 8px 11px;
            font-size: 12.5px;
            color: {INK_SOFT};
            border-radius: 8px;
        }}

        /* === Tầng 3 Sprint Milestone Strip (Stripe Analytics cards) === */
        .rc-sprint-strip {{
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 12px;
            margin-bottom: 6px;
            align-items: stretch;
        }}
        .rc-sprint-card {{
            background: {SURFACE};
            border: 1px solid {LINE};
            border-radius: 12px;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04), 0 8px 24px -6px rgba(15, 23, 42, 0.05);
            padding: 15px 17px;
            display: flex;
            flex-direction: column;
            gap: 3px;
            transition: transform 0.16s ease, box-shadow 0.16s ease;
        }}
        .rc-sprint-card:hover {{
            transform: translateY(-2px);
            box-shadow: 0 4px 10px rgba(15, 23, 42, 0.05), 0 14px 28px -8px rgba(3, 105, 161, 0.12);
        }}
        .rc-sprint-tag {{
            font-family: "JetBrains Mono", ui-monospace, monospace;
            font-size: 10.5px;
            font-weight: 700;
            color: {ACCENT};
            letter-spacing: 0.05em;
            text-transform: uppercase;
        }}
        .rc-sprint-name {{
            font-size: 12.5px;
            font-weight: 600;
            color: {MUTED};
        }}
        .rc-sprint-val {{
            font-family: "Plus Jakarta Sans", "Inter", sans-serif;
            font-size: 22px;
            font-weight: 800;
            color: {INK};
            letter-spacing: -0.03em;
            margin-top: 4px;
            line-height: 1.15;
        }}
        .rc-sprint-sub {{
            font-size: 12px;
            color: {MUTED};
            line-height: 1.4;
            margin-top: 3px;
        }}

        /* === Tầng 3 Panel & HITL Matrix === */
        .rc-tier3-panel {{
            background: {SURFACE};
            border: 1px solid {LINE};
            border-radius: 12px;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04), 0 8px 24px -4px rgba(15, 23, 42, 0.06);
            padding: 20px 22px;
            min-height: 308px;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
            gap: 14px;
        }}
        .rc-tier3-takeaway {{
            font-family: "Plus Jakarta Sans", "Inter", sans-serif;
            font-size: 16.5px;
            font-weight: 700;
            color: {INK};
            line-height: 1.4;
            letter-spacing: -0.018em;
        }}
        .rc-tier3-list {{
            margin: 12px 0 0 0;
            padding: 0;
            list-style: none;
            font-size: 13.5px;
            line-height: 1.55;
            color: {INK_SOFT};
        }}
        .rc-tier3-list li {{
            display: flex;
            align-items: flex-start;
            gap: 9px;
            margin-bottom: 8px;
        }}
        .rc-dot {{
            width: 7px;
            height: 7px;
            min-width: 7px;
            border-radius: 50%;
            background: {ACCENT_BRIGHT};
            margin-top: 7px;
            box-shadow: 0 0 0 3px {ACCENT_BG};
        }}
        .rc-chart-badge {{
            display: inline-block;
            padding: 5px 11px;
            font-size: 11.5px;
            font-weight: 600;
            border: 1px solid {ACCENT_BORDER};
            background: {ACCENT_BG};
            color: {ACCENT_DARK};
            border-radius: 99px;
            align-self: flex-start;
        }}
        .rc-hitl-card {{
            background: {SURFACE};
            border: 1px solid {LINE};
            border-radius: 12px;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04), 0 8px 24px -4px rgba(15, 23, 42, 0.06);
            padding: 20px 20px;
            min-height: 308px;
            display: flex;
            flex-direction: column;
            justify-content: center;
        }}
        .rc-hitl-grid {{
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 16px;
        }}
        .rc-hitl-col-title {{
            font-size: 11px;
            font-weight: 800;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            margin-bottom: 10px;
        }}
        .rc-hitl-item {{
            padding: 11px 13px;
            margin-bottom: 9px;
            border-radius: 9px;
            font-size: 13px;
            font-weight: 600;
            border: 1px solid transparent;
            display: flex;
            align-items: center;
            gap: 10px;
        }}
        .rc-hitl-item.allow {{ background: {ACCENT_BG}; border-color: {ACCENT_BORDER}; color: {INK}; }}
        .rc-hitl-item.allow-warn {{ background: {WARN_BG}; border-color: {WARN_LINE}; color: {INK}; }}
        .rc-hitl-item.deny {{ background: {STOP_BG}; border-color: {STOP_LINE}; color: {STOP}; }}

        /* === Tầng 4 Dual KPI, Verified KPI Cards & Readiness Gate === */
        .rc-cloud-warn {{
            border: 1px solid {WARN_LINE};
            background: {WARN_BG};
            color: #92400E;
            padding: 9px 14px;
            font-size: 13px;
            font-weight: 600;
            border-radius: 8px;
        }}
        .rc-dual-kpi {{
            display: grid;
            grid-template-columns: 1fr 1fr;
            background: {SURFACE};
            border: 1px solid {LINE};
            border-radius: 12px;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04), 0 8px 24px -4px rgba(15, 23, 42, 0.06);
            overflow: hidden;
            margin-bottom: 6px;
        }}
        .rc-dual-left {{
            padding: 16px 20px;
            border-right: 1px solid {LINE};
            background: linear-gradient(135deg, {ACCENT_BG} 0%, {SURFACE} 60%);
            font-size: 13.5px;
            line-height: 1.5;
            color: {INK};
        }}
        .rc-dual-right {{
            padding: 16px 20px;
            background: linear-gradient(135deg, {WARN_BG} 0%, {SURFACE} 70%);
            font-size: 13.5px;
            line-height: 1.5;
            color: {INK_SOFT};
        }}
        .rc-dual-label {{
            font-size: 11px;
            font-weight: 800;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            margin-bottom: 5px;
        }}
        .rc-dual-left .rc-dual-label {{ color: {ACCENT}; }}
        .rc-dual-right .rc-dual-label {{ color: {WARN}; }}
        .rc-kpi-grid {{
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 12px;
            align-items: stretch;
        }}
        .rc-metric-tile {{
            box-sizing: border-box;
            height: 100%;
            margin: 0;
            background: {SURFACE};
            border: 1px solid {LINE};
            border-radius: 12px;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04), 0 8px 20px -6px rgba(15, 23, 42, 0.05);
            padding: 14px 16px;
            min-height: 88px;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
        }}
        .rc-metric-k {{
            font-size: 12px;
            font-weight: 600;
            color: {MUTED};
        }}
        .rc-metric-v {{
            font-family: "Plus Jakarta Sans", "Inter", sans-serif;
            font-size: 19px;
            font-weight: 800;
            color: {INK};
            font-variant-numeric: tabular-nums;
            margin-top: 6px;
            line-height: 1.2;
            letter-spacing: -0.025em;
        }}

        /* Readiness Card */
        .rc-readiness-card {{
            background: {SURFACE};
            border: 1px solid {LINE};
            border-radius: 12px;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04), 0 8px 24px -4px rgba(15, 23, 42, 0.06);
            padding: 18px 20px;
            margin-top: 8px;
        }}
        .rc-readiness-top {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
            flex-wrap: wrap;
            margin-bottom: 12px;
        }}
        .rc-readiness-title {{
            font-family: "Plus Jakarta Sans", "Inter", sans-serif;
            font-size: 15px;
            font-weight: 800;
            color: {INK};
            letter-spacing: -0.015em;
        }}
        .rc-pending-pill {{
            display: inline-flex;
            align-items: center;
            padding: 4px 11px;
            border-radius: 99px;
            background: {WARN_BG};
            border: 1px solid {WARN_LINE};
            color: #92400E;
            font-family: "JetBrains Mono", ui-monospace, monospace;
            font-size: 11px;
            font-weight: 700;
        }}
        .rc-pending-pill.plain {{
            font-family: "Inter", -apple-system, BlinkMacSystemFont, sans-serif;
            font-size: 11.5px;
        }}
        .rc-seg-bar {{
            display: flex;
            height: 10px;
            width: 100%;
            border-radius: 99px;
            overflow: hidden;
            background: {INSET_BG};
            margin-bottom: 10px;
            gap: 2px;
        }}
        .rc-seg-ready {{ background: linear-gradient(90deg, {ACCENT}, {ACCENT_BRIGHT}); height: 100%; border-radius: 99px 0 0 99px; }}
        .rc-seg-pending {{ background: {WARN_BORDER}; height: 100%; border-radius: 0 99px 99px 0; }}
        .rc-seg-legend {{
            display: flex;
            align-items: center;
            gap: 18px;
            font-size: 12px;
            font-weight: 600;
            color: {MUTED};
            margin-bottom: 14px;
            flex-wrap: wrap;
        }}
        .rc-legend-swatch {{
            display: inline-block;
            width: 10px;
            height: 10px;
            border-radius: 3px;
            margin-right: 6px;
            vertical-align: -1px;
        }}
        .rc-owner-grid {{
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 10px;
        }}
        .rc-owner-tile {{
            background: {BG};
            border: 1px solid {LINE};
            border-radius: 9px;
            padding: 10px 12px;
            font-size: 12px;
            line-height: 1.4;
        }}
        .rc-owner-name {{
            font-weight: 700;
            color: {INK};
            margin-bottom: 2px;
        }}
        .rc-owner-desc {{ color: {MUTED}; }}

        /* === Popover Go/No-Go compact HTML table & signatures === */
        .rc-pop-table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 11px;
            margin: 4px 0 8px 0;
        }}
        .rc-pop-table th, .rc-pop-table td {{
            border: 1px solid {LINE};
            padding: 3px 7px;
            text-align: left;
            vertical-align: middle;
        }}
        .rc-pop-table th {{
            background: {INK};
            color: #F8FAFC;
            font-weight: 600;
        }}
        .rc-pop-tag {{
            display: inline-block;
            padding: 1px 7px;
            border-radius: 99px;
            font-size: 10px;
            font-weight: 700;
            white-space: nowrap;
        }}
        .rc-pop-tag.tech {{ background: {ACCENT_BG}; color: {ACCENT}; border: 1px solid {ACCENT_BORDER}; }}
        .rc-pop-tag.pending {{ background: {WARN_BG}; color: #92400E; border: 1px solid {WARN_LINE}; }}
        .rc-sig-list {{
            border: 1px solid {LINE};
            border-radius: 8px;
            background: {BG};
            padding: 5px 10px;
            margin-bottom: 8px;
        }}
        .rc-sig-row {{
            display: flex;
            align-items: flex-start;
            gap: 8px;
            padding: 3px 0;
            font-size: 11.5px;
            line-height: 1.35;
            border-bottom: 1px solid {LINE_SOFT};
        }}
        .rc-sig-row:last-child {{ border-bottom: none; }}
        .rc-sig-box {{
            display: inline-block;
            width: 13px;
            height: 13px;
            min-width: 13px;
            border: 1.5px solid {MUTED};
            background: {SURFACE};
            margin-top: 2px;
            border-radius: 3px;
        }}

        /* === QA-only dark telemetry footer === */
        .rc-qa-footer {{
            padding: 9px 14px;
            border-radius: 8px;
            background: {INK};
            color: #E2E8F0;
            font-family: "JetBrains Mono", ui-monospace, monospace;
            font-size: 11.5px;
            line-height: 1.55;
            word-break: break-word;
            box-shadow: 0 4px 12px rgba(15, 23, 42, 0.14);
        }}

        /* === Expander === */
        div[data-testid="stExpander"] {{
            background: {SURFACE};
            border: 1px solid {LINE};
            border-radius: 10px;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
        }}
        div[data-testid="stExpander"] summary p {{
            font-size: 13px !important;
            font-weight: 600 !important;
            color: {INK_SOFT} !important;
        }}

        /* === Fail-closed Error Card === */
        .rc-error-card {{
            border: 1px solid {STOP_LINE};
            background: {STOP_BG};
            color: {INK};
            padding: 20px 22px;
            margin-top: 20px;
            max-width: 760px;
            border-radius: 12px;
            box-shadow: 0 10px 28px -8px rgba(220, 38, 38, 0.16);
        }}

        /* === Responsive breakpoints === */
        @media (max-width: 980px) {{
            .rc-navbar {{ flex-wrap: wrap; }}
            .rc-inspector-grid {{ grid-template-columns: 1fr; }}
            .rc-dual-kpi {{ grid-template-columns: 1fr; }}
            .rc-dual-left {{ border-right: none; border-bottom: 1px solid {LINE}; }}
            .rc-kpi-grid {{ grid-template-columns: repeat(2, 1fr); }}
            .rc-sprint-strip {{ grid-template-columns: repeat(2, 1fr); }}
            .rc-owner-grid {{ grid-template-columns: repeat(2, 1fr); }}
            .rc-hitl-grid {{ grid-template-columns: 1fr; }}
            .rc-jump-bar {{ justify-content: flex-start; }}
            .rc-shield-card {{ flex-direction: column; align-items: flex-start; }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def _init_state(snapshot: Mapping[str, Any]) -> None:
    valid_ids = [c["scenario_id"] for c in snapshot["walkthrough_cases"]]
    valid_runs = [r["run_id"] for r in snapshot["sprint5_runs"]]

    if "rc_role" not in st.session_state or st.session_state["rc_role"] not in ROLE_ORDER:
        st.session_state["rc_role"] = "leader"
    if "rc_scenario_id" not in st.session_state or st.session_state["rc_scenario_id"] not in valid_ids:
        st.session_state["rc_scenario_id"] = DEFAULT_SCENARIO_ID
    if "rc_selected_step" not in st.session_state or st.session_state["rc_selected_step"] not in range(1, 7):
        st.session_state["rc_selected_step"] = DEFAULT_STEP
    if "rc_xai_tab" not in st.session_state or st.session_state["rc_xai_tab"] not in XAI_SECTION_ORDER:
        st.session_state["rc_xai_tab"] = DEFAULT_XAI_TAB
    if "rc_run_id" not in st.session_state or st.session_state["rc_run_id"] not in valid_runs:
        st.session_state["rc_run_id"] = DEFAULT_RUN_ID

    if not st.session_state.get("_rc_qp_applied"):
        st.session_state["_rc_qp_applied"] = True
        qp = st.query_params
        raw_role = str(qp.get("role", "")).strip().lower()
        if raw_role in DEEP_LINK_ROLE_MAP:
            st.session_state["rc_role"] = DEEP_LINK_ROLE_MAP[raw_role]
        raw_case = str(qp.get("case", "")).strip()
        if raw_case:
            chosen_case_id = None
            if raw_case.isdigit():
                idx = int(raw_case) - 1
                if 0 <= idx < len(valid_ids):
                    chosen_case_id = valid_ids[idx]
            elif raw_case in valid_ids:
                chosen_case_id = raw_case
            if chosen_case_id is not None:
                st.session_state["rc_scenario_id"] = chosen_case_id
                matched = next(c for c in snapshot["walkthrough_cases"] if c["scenario_id"] == chosen_case_id)
                st.session_state["rc_selected_step"] = matched["failed_step"] or DEFAULT_STEP
        raw_tab = str(qp.get("tab", "")).strip().lower()
        if raw_tab in DEEP_LINK_TAB_MAP:
            st.session_state["rc_xai_tab"] = DEEP_LINK_TAB_MAP[raw_tab]
        raw_page = str(qp.get("page", "")).strip().lower()
        if raw_page in DEEP_LINK_PAGE_MAP:
            st.session_state["_rc_pending_page"] = DEEP_LINK_PAGE_MAP[raw_page]


def _pick_role_text(mapping: Mapping[str, Any], field_base: str, role: str) -> str:
    return str(mapping[f"{field_base}_plain" if role == "reviewer" else f"{field_base}_tech"])


def _set_selected_step(
    step_num: int,
    snapshot: Mapping[str, Any],
    skip_key: str | None = None,
) -> None:
    st.session_state["rc_selected_step"] = step_num
    for role_key in ROLE_ORDER:
        widget_key = f"rc_step_picker_{role_key}"
        if widget_key == skip_key:
            continue
        st.session_state[widget_key] = snapshot["roles_copy"][role_key]["step_labels"][step_num - 1]


def _render_tier_header(
    tier_num: int,
    title: str,
    subtitle: str | None = None,
    right_tag: str | None = None,
) -> None:
    esc = html.escape
    sub_html = f'<span class="rc-tier-sub">{esc(subtitle)}</span>' if subtitle else ""
    right_html = f'<span class="rc-tier-sim-tag">{esc(right_tag)}</span>' if right_tag else ""
    st.markdown(
        f'<div id="tier-{tier_num}" class="rc-tier-anchor">'
        '<div class="rc-tier-head-bar">'
        '<div class="rc-tier-left">'
        f'<span class="rc-tier-pill">Tầng {tier_num}</span>'
        f'<span class="rc-tier-title-txt">{esc(title)}</span>'
        f"{sub_html}"
        "</div>"
        f"{right_html}"
        "</div></div>",
        unsafe_allow_html=True,
    )


def _render_xai_svg(
    case: Mapping[str, Any],
    step_labels: list[str],
    role: str,
    selected_step: int,
    active_dss_action: str | None = None,
) -> None:
    """Linear/Vercel-style 6-step SVG pipeline (pointer-events: none, seamless background)."""
    esc = html.escape
    box_w = 186
    gap = 18
    total_w = 6 * box_w + 5 * gap + 24
    box_h = 108
    y_top = 12

    parts: list[str] = [
        '<!doctype html><html><head><meta charset="utf-8"><style>'
        f'html,body{{margin:0;padding:0;background:{BG};overflow:hidden;'
        'font-family:"Inter",-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;}}'
        '</style></head><body>',
        f'<svg viewBox="0 0 {total_w} 138" width="100%" height="138" '
        f'xmlns="http://www.w3.org/2000/svg" style="display:block;pointer-events:none;background:transparent;">',
        "<defs>"
        '<filter id="node-shadow" x="-6%" y="-10%" width="114%" height="136%">'
        '<feDropShadow dx="0" dy="4" stdDeviation="4" flood-color="#0F172A" flood-opacity="0.05"/>'
        "</filter>"
        f'<marker id="arrow-ink" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">'
        f'<path d="M0,0 L8,4 L0,8 Z" fill="{MUTED}"/></marker>'
        f'<marker id="arrow-lock" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">'
        f'<path d="M0,0 L8,4 L0,8 Z" fill="{LOCKED}"/></marker>'
        "</defs>",
    ]

    for idx, step in enumerate(case["steps"]):
        x = 12 + idx * (box_w + gap)
        status = step["status"]
        is_selected = step["step"] == selected_step

        if status == "fail":
            fill, stroke, dash, accent_col, pill_bg, pill_fg, badge_text = (
                STOP_BG, STOP, "", STOP, "#FFFFFF", STOP, "CHẶN",
            )
            filt = 'filter="url(#node-shadow)"'
        elif status == "warn":
            fill, stroke, dash, accent_col, pill_bg, pill_fg, badge_text = (
                WARN_BG, WARN_BORDER, "", WARN, "#FFFFFF", "#92400E", "CẢNH BÁO",
            )
            filt = 'filter="url(#node-shadow)"'
        elif status == "locked":
            fill, stroke, dash, accent_col, pill_bg, pill_fg, badge_text = (
                INSET_BG, "#CBD5E1", 'stroke-dasharray="5,4"', LOCKED, "#E2E8F0", MUTED, "KHÓA",
            )
            filt = ""
        else:
            fill, stroke, dash, accent_col, pill_bg, pill_fg, badge_text = (
                SURFACE, ACCENT_BRIGHT if is_selected else LINE, "", ACCENT, ACCENT_BG, ACCENT_DARK, "ĐẠT",
            )
            filt = 'filter="url(#node-shadow)"'

        stroke_w = "2.2" if is_selected else "1.1"
        label_txt = step_labels[idx]
        short_txt = _pick_role_text(step, "short", role)
        if idx == 5 and case["data_origin"] == "illustrative_mock" and active_dss_action:
            short_txt = f"Đã ghi: {DSS_ACTION_LABELS.get(active_dss_action, active_dss_action)}"
            badge_text = "ĐÃ CHỌN"

        parts.append(
            f'<rect x="{x}" y="{y_top}" width="{box_w}" height="{box_h}" rx="10" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{stroke_w}" {dash} {filt}/>'
        )
        cx, cy = x + 24, y_top + 26
        circle_fill = accent_col if status != "locked" else "#CBD5E1"
        circle_txt = "#FFFFFF" if status != "locked" else "#475569"
        parts.append(
            f'<circle cx="{cx}" cy="{cy}" r="11" fill="{circle_fill}"/>'
            f'<text x="{cx}" y="{cy+4}" text-anchor="middle" font-family="JetBrains Mono,monospace" '
            f'font-size="10" font-weight="700" fill="{circle_txt}">0{idx+1}</text>'
        )
        if status == "locked":
            lx, ly = x + box_w - 24, y_top + 17
            parts.append(
                f'<path d="M{lx+3},{ly+6} V{ly+3.5} a3.5,3.5 0 0 1 7,0 V{ly+6}" '
                f'fill="none" stroke="{MUTED}" stroke-width="1.5"/>'
                f'<rect x="{lx+1}" y="{ly+6}" width="11" height="8" rx="2" fill="{MUTED}"/>'
            )

        clean_lbl = label_txt.lstrip("①②③④⑤⑥ ").strip()
        parts.append(
            f'<text x="{x+41}" y="{y_top+30}" font-size="12" font-weight="700" '
            f'fill="{INK if status != "locked" else MUTED}">{esc(clean_lbl)}</text>'
        )
        parts.append(
            f'<text x="{x+14}" y="{y_top+63}" font-size="13.5" font-weight="700" '
            f'fill="{INK if status != "locked" else MUTED}" style="font-variant-numeric:tabular-nums;">'
            f"{esc(short_txt)}</text>"
        )
        pill_w = 72 if badge_text in {"CẢNH BÁO", "ĐÃ CHỌN"} else 56
        parts.append(
            f'<rect x="{x+14}" y="{y_top+77}" width="{pill_w}" height="19" rx="9.5" fill="{pill_bg}" '
            f'stroke="{accent_col}" stroke-opacity="0.45" stroke-width="1"/>'
            f'<text x="{x+14+pill_w/2}" y="{y_top+90}" text-anchor="middle" font-size="10" '
            f'font-weight="700" fill="{pill_fg}" letter-spacing="0.03em">{esc(badge_text)}</text>'
        )
        if is_selected:
            parts.append(
                f'<polygon points="{x + box_w/2 - 6},{y_top + box_h + 2} '
                f'{x + box_w/2 + 6},{y_top + box_h + 2} '
                f'{x + box_w/2},{y_top + box_h + 10}" fill="{ACCENT_BRIGHT}"/>'
            )

        if idx < 5:
            next_status = case["steps"][idx + 1]["status"]
            ax1 = x + box_w + 2
            ax2 = x + box_w + gap - 2
            ay = y_top + box_h / 2
            if status in {"fail", "locked"} or next_status == "locked":
                parts.append(
                    f'<line x1="{ax1}" y1="{ay}" x2="{ax2}" y2="{ay}" '
                    f'stroke="{LOCKED}" stroke-width="1.5" stroke-dasharray="4,3" marker-end="url(#arrow-lock)"/>'
                )
            else:
                parts.append(
                    f'<line x1="{ax1}" y1="{ay}" x2="{ax2}" y2="{ay}" '
                    f'stroke="{MUTED}" stroke-width="1.6" marker-end="url(#arrow-ink)"/>'
                )

    parts.append("</svg></body></html>")
    components.html("".join(parts), height=140, scrolling=False)


def _render_receipt_chart(receipt: Mapping[str, Any], role: str) -> go.Figure:
    """2-track receipt chart: Row 1 = 90% Interval [lower, upper], Row 2 = Width vs tau_width_80."""
    low = receipt["lower_usd"]
    pt = receipt["point_usd"]
    high = receipt["upper_usd"]
    tau = receipt["tau_width_80_usd"]
    width = receipt["uncapped_width_usd"]
    is_wide = width > tau
    width_color = WARN_BORDER if is_wide else ACCENT
    max_x = max(high, width, tau) * 1.24

    row1_lbl = "Ước tính" if role == "reviewer" else "Khoảng 90%"
    row2_lbl = "Độ rộng"
    tau_label = (
        f"Ngưỡng rộng ${tau:,.0f}"
        if role == "reviewer"
        else f"tau_width_80 = ${tau:,.0f}"
    )

    fig = go.Figure()
    # Row 1: Prediction interval [lower, upper] + point estimate (NO tau line here to prevent confusion)
    fig.add_trace(
        go.Scatter(
            x=[low, high],
            y=[1, 1],
            mode="lines",
            line=dict(color=ACCENT_BRIGHT, width=14),
            hoverinfo="text",
            text=[
                f"Cận dưới: ${low:,.0f} (USD 2020)<br>Ước lượng điểm: ${pt:,.0f}",
                f"Cận trên: ${high:,.0f} (USD 2020)<br>Khoảng: ${low:,.0f} – ${high:,.0f}",
            ],
            showlegend=False,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[pt],
            y=[1],
            mode="markers+text",
            marker=dict(color=INK, size=11, symbol="circle", line=dict(color="#FFFFFF", width=2)),
            text=[f"${pt:,.0f}"],
            textposition="top center",
            textfont=dict(size=11, color=INK, family="Inter, sans-serif"),
            hoverinfo="text",
            hovertext=f"Ước lượng điểm: ${pt:,.0f} (USD 2020)<br>Khoảng: ${low:,.0f} – ${high:,.0f}",
            showlegend=False,
        )
    )
    # Row 2: Uncapped interval width [0, width] directly compared against tau_width_80 segment
    fig.add_trace(
        go.Scatter(
            x=[0, width],
            y=[0, 0],
            mode="lines",
            line=dict(color=width_color, width=14),
            hoverinfo="text",
            text=[
                f"Độ rộng (trên − dưới): ${width:,.0f}",
                f"Độ rộng: ${width:,.0f} vs. ngưỡng ${tau:,.0f} ({'vượt' if is_wide else 'dưới'} ngưỡng)",
            ],
            showlegend=False,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[width],
            y=[0],
            mode="text",
            text=[f"  ${width:,.0f}"],
            textposition="middle right",
            textfont=dict(size=11, color=WARN if is_wide else ACCENT_DARK, family="Inter, sans-serif"),
            hoverinfo="skip",
            showlegend=False,
        )
    )
    fig.add_shape(
        type="line",
        x0=tau,
        x1=tau,
        y0=-0.38,
        y1=0.38,
        line=dict(color=STOP if is_wide else INK_SOFT, width=2.0, dash="dash"),
    )
    fig.add_annotation(
        x=tau,
        y=-0.52,
        text=tau_label,
        showarrow=False,
        xanchor="center" if tau < max_x * 0.72 else "right",
        font=dict(size=10.5, color=STOP if is_wide else INK_SOFT, family="Inter, sans-serif"),
        bgcolor=WARN_BG if is_wide else INSET_BG,
        bordercolor=STOP_LINE if is_wide else LINE_STRONG,
        borderwidth=1,
        borderpad=3,
    )
    fig.update_layout(
        margin=dict(l=72, r=24, t=18, b=26),
        height=156,
        paper_bgcolor=SURFACE,
        plot_bgcolor=SURFACE,
        font=dict(color=MUTED, size=11, family="Inter, sans-serif"),
        xaxis=dict(
            range=[0, max_x],
            tickprefix="$",
            tickformat=",.0f",
            showgrid=True,
            gridcolor="#F1F5F9",
            zeroline=False,
            fixedrange=True,
        ),
        yaxis=dict(
            tickvals=[0, 1],
            ticktext=[row2_lbl, row1_lbl],
            range=[-0.82, 1.56],
            showgrid=False,
            fixedrange=True,
            tickfont=dict(size=11.5, color=INK_SOFT, family="Inter, sans-serif"),
        ),
    )
    return fig


def _render_tier3_chart(section_key: str, role: str, rq1_view: str = "compare") -> go.Figure:
    """Minimalist Stripe-style charts displaying verified Sprint 1–4 results with rich tooltips."""
    fig = go.Figure()
    margin = dict(l=16, r=18, t=38, b=36)

    if section_key == "sprint1_data":
        splits = (
            ["Kiểm tra độc lập (2023–24)", "Hiệu chỉnh (2021–22)", "Tinh chỉnh (2020)", "Huấn luyện (2015–19)"]
            if role == "reviewer"
            else ["Test Lockbox (2023–24)", "Calibration (2021–22)", "Validation (2020)", "Train (2015–19)"]
        )
        counts = [100194, 82094, 24406, 270938]
        notes = (
            [
                "Chứa 2 trận bão lớn cuối 2024 — giữ riêng để chấm độc lập",
                "Dùng để hiệu chỉnh khoảng dao động theo từng nhóm vùng",
                "Dùng để chọn cấu hình và khóa ngưỡng ưu tiên",
                "Dữ liệu lịch sử 2015–2019 dùng để huấn luyện ban đầu",
            ]
            if role == "reviewer"
            else [
                "Helene 51,502 + Milton 16,026 (~67% Lockbox) · mở 1 lần",
                "Fit phân vị Conformal V0–V3 & khởi tạo V4",
                "Tinh chỉnh, kiểm định RQ2 (20 seed) & khóa fixed-tau",
                "Fit M0–M3, county_tier, Q90_train = $189,467",
            ]
        )
        fig.add_trace(
            go.Bar(
                y=splits,
                x=counts,
                orientation="h",
                marker_color=[WARN_BORDER, "#38BDF8", "#CBD5E1", ACCENT],
                text=[f"{v:,} đơn" for v in counts],
                textposition="outside",
                textfont=dict(size=11.5, color=INK),
                customdata=notes,
                hovertemplate="<b>%{y}</b><br>Số hồ sơ: %{x:,}<br>%{customdata}<extra></extra>",
            )
        )
        fig.update_layout(
            margin=dict(l=16, r=78, t=24, b=34),
            height=272,
            paper_bgcolor=SURFACE,
            plot_bgcolor=SURFACE,
            font=dict(color=INK_SOFT, size=11.5, family="Inter, sans-serif"),
            xaxis=dict(title="Số lượng hồ sơ tổn thất dương", range=[0, 345000], gridcolor="#F1F5F9", fixedrange=True),
            yaxis=dict(fixedrange=True),
        )
        return fig

    if section_key == "models_and_features":
        models = (
            ["M0 Cơ bản", "M1 Hồ sơ", "M2 +Thời tiết", "M3 Kết hợp ★"]
            if role == "reviewer"
            else ["M0 GLM", "M1 FEMA", "M2 +NOAA+SVI", "M3 Hybrid ★"]
        )
        val_wape = [1.3624, 0.7880, 0.7873, 0.7865]
        test_wape = [0.8275, 0.8155, 0.8165, 0.8107]
        test_mae = ["$61,152", "$60,260", "$60,338", "$59,906"]
        test_ser = ["90.19%", "100.00%", "99.97%", "99.47%"]
        fig.add_trace(
            go.Bar(
                name="Tinh chỉnh 2020" if role == "reviewer" else "Val 2020 WAPE",
                x=models,
                y=val_wape,
                marker_color="#BAE6FD",
                text=[f"{v:.4f}" for v in val_wape],
                textposition="outside",
                textfont=dict(size=10.5, color=MUTED),
                hovertemplate=(
                    "<b>%{x}</b><br>Năm 2020 (24,406 hồ sơ): %{y:.4f}<extra></extra>"
                    if role == "reviewer"
                    else "<b>%{x}</b><br>Val 2020 (n=24,406): %{y:.4f}<extra></extra>"
                ),
            )
        )
        fig.add_trace(
            go.Bar(
                name="Kiểm tra 2023–24" if role == "reviewer" else "Test 2023–24 WAPE",
                x=models,
                y=test_wape,
                marker_color=ACCENT,
                text=[f"{v:.4f}" for v in test_wape],
                textposition="outside",
                textfont=dict(size=11, color=INK),
                customdata=list(zip(test_mae, test_ser)),
                hovertemplate=(
                    "<b>%{x}</b><br>Kiểm tra 2023–24 (100,194 hồ sơ): %{y:.4f}<br>Lệch TB: %{customdata[0]} · Sót vụ lớn: %{customdata[1]}<extra></extra>"
                    if role == "reviewer"
                    else "<b>%{x}</b><br>Test (n=100,194): %{y:.4f}<br>MAE: %{customdata[0]} · SER: %{customdata[1]}<extra></extra>"
                ),
            )
        )
        y_title = "Mức sai số (thấp hơn tốt hơn)" if role == "reviewer" else "Sai số WAPE (thấp hơn tốt hơn)"
        y_range = [0.0, 1.58]
    elif section_key == "rq1_uncertainty":
        if rq1_view == "helene":
            scenarios = (
                ["Đủ bão 2023–24\n(100,194 đơn)", "Bỏ Helene\n(48,692 đơn)"]
                if role == "reviewer"
                else ["Full Test\n(100,194)", "Drop Helene\n(48,692)"]
            )
            v2_vals = [91.87, 93.70]
            v4_vals = [81.72, 90.84]
            fig.add_trace(
                go.Bar(
                    name="Theo vùng ★" if role == "reviewer" else "V2 Mondrian CQR ★",
                    x=scenarios,
                    y=v2_vals,
                    marker_color=ACCENT,
                    text=[f"{v:.2f}%" for v in v2_vals],
                    textposition="outside",
                    textfont=dict(size=11.5, color=INK),
                    hovertemplate=(
                        "<b>%{x}</b><br>Theo vùng ★: %{y:.2f}%<extra></extra>"
                        if role == "reviewer"
                        else "<b>%{x}</b><br>V2 CQR: %{y:.2f}%<extra></extra>"
                    ),
                )
            )
            fig.add_trace(
                go.Bar(
                    name="Tự chỉnh trễ 180d" if role == "reviewer" else "V4 Delayed ACI",
                    x=scenarios,
                    y=v4_vals,
                    marker_color=WARN_BORDER,
                    text=[f"{v:.2f}%" for v in v4_vals],
                    textposition="outside",
                    textfont=dict(size=11.5, color=INK),
                    hovertemplate=(
                        "<b>%{x}</b><br>Tự chỉnh trễ 180 ngày: %{y:.2f}%<br>Phản ứng chậm khi bão lớn ập tới<extra></extra>"
                        if role == "reviewer"
                        else "<b>%{x}</b><br>V4 ACI: %{y:.2f}%<br>Độ trễ 180d trước Helene<extra></extra>"
                    ),
                )
            )
            fig.add_hline(y=90.0, line_dash="dash", line_color=MUTED, line_width=1.3, layer="below")
            margin = dict(l=16, r=24, t=38, b=42)
            y_title = "Độ phủ thực tế (% · gốc từ 75%)"
            y_range = [75, 99]
        else:
            methods = (
                ["V0 Chung", "V1 Vùng", "V2 Vùng ★", "V3 Trọng số", "V4 Trễ 180d"]
                if role == "reviewer"
                else ["V0 Pooled", "V1 Split", "V2 CQR ★", "V3 Time-W", "V4 ACI"]
            )
            overall_cov = [86.44, 86.88, 91.87, 92.22, 81.72]
            sparse_cov = [92.63, 91.09, 88.25, 88.22, 88.78]
            mean_widths = ["$169,262", "$171,396", "$185,612", "$188,556", "$140,726"]
            ci_notes = (
                [
                    "Cách dùng chung cơ bản (9,846 hồ sơ ít mẫu)",
                    "Cách tách vùng cơ bản: thấp hơn dùng chung 1.53 điểm %",
                    "Cách được chọn: cân bằng nhất trên cả tổng thể lẫn vùng ít mẫu",
                    "Cách thêm trọng số: độ rộng lớn hơn và phức tạp hơn",
                    "Cách tự chỉnh trễ 180 ngày: hụt mạnh khi bão lớn ập tới",
                ]
                if role == "reviewer"
                else [
                    "Tham chiếu cơ sở (Sparse: 9,846 đơn / 650 hạt)",
                    "V1−V0 Sparse: −1.53pp [−1.84; −1.23]pp",
                    "V2−V0 Sparse: −4.38pp [−5.52; −3.35]pp · Chọn chuẩn",
                    "V3−V0 Sparse: −4.41pp [−5.56; −3.39]pp · Đắt & nặng hơn",
                    "V4−V0 Sparse: −3.85pp [−5.28; −2.67]pp (Holm p=5.8e-9)",
                ]
            )
            # Shaded 88%-92% target band + 90% dashed line
            fig.add_hrect(y0=88, y1=92, fillcolor="rgba(2,132,199,0.06)", line_width=0, layer="below")
            fig.add_hline(y=90.0, line_dash="dash", line_color=MUTED, line_width=1.2, layer="below")
            # Dumbbell connector segments between Overall & Sparse
            for m, ov, sp in zip(methods, overall_cov, sparse_cov):
                fig.add_trace(
                    go.Scatter(
                        x=[m, m],
                        y=[ov, sp],
                        mode="lines",
                        line=dict(color="#CBD5E1", width=2.4),
                        hoverinfo="skip",
                        showlegend=False,
                    )
                )
            # Overall >= 90% (Ocean Blue)
            pass_idx = [i for i, v in enumerate(overall_cov) if v >= 90.0]
            fail_idx = [i for i, v in enumerate(overall_cov) if v < 90.0]
            fig.add_trace(
                go.Scatter(
                    name="Tổng thể ≥ 90%" if role == "reviewer" else "Overall ≥ 90%",
                    x=[methods[i] for i in pass_idx],
                    y=[overall_cov[i] for i in pass_idx],
                    mode="markers+text",
                    marker=dict(color=ACCENT, size=13, line=dict(color="#FFFFFF", width=1.8)),
                    text=[f"{overall_cov[i]:.2f}%" for i in pass_idx],
                    textposition="top center",
                    textfont=dict(size=10.5, color=ACCENT_DARK),
                    customdata=[(mean_widths[i], ci_notes[i]) for i in pass_idx],
                    hovertemplate=(
                        "<b>%{x}</b><br>Tổng thể (100,194 hồ sơ): %{y:.2f}%<br>Độ rộng TB: %{customdata[0]}<br>%{customdata[1]}<extra></extra>"
                        if role == "reviewer"
                        else "<b>%{x}</b><br>Overall (n=100,194): %{y:.2f}%<br>Độ rộng TB: %{customdata[0]}<br>%{customdata[1]}<extra></extra>"
                    ),
                )
            )
            # Overall < 90% (Amber — clear legend!)
            fig.add_trace(
                go.Scatter(
                    name="Tổng thể < 90%" if role == "reviewer" else "Overall < 90% (hụt)",
                    x=[methods[i] for i in fail_idx],
                    y=[overall_cov[i] for i in fail_idx],
                    mode="markers+text",
                    marker=dict(color=WARN_BORDER, size=13, line=dict(color="#FFFFFF", width=1.8)),
                    text=[f"{overall_cov[i]:.2f}%" for i in fail_idx],
                    textposition="bottom center",
                    textfont=dict(size=10.5, color="#92400E"),
                    customdata=[(mean_widths[i], ci_notes[i]) for i in fail_idx],
                    hovertemplate=(
                        "<b>%{x}</b><br>Tổng thể (100,194 hồ sơ): %{y:.2f}%<br>Độ rộng TB: %{customdata[0]}<br>%{customdata[1]}<extra></extra>"
                        if role == "reviewer"
                        else "<b>%{x}</b><br>Overall (n=100,194): %{y:.2f}%<br>Độ rộng TB: %{customdata[0]}<br>%{customdata[1]}<extra></extra>"
                    ),
                )
            )
            # Sparse (%) — crisp Slate hollow diamond
            fig.add_trace(
                go.Scatter(
                    name="Nhóm ít mẫu (%)" if role == "reviewer" else "Sparse (%)",
                    x=methods,
                    y=sparse_cov,
                    mode="markers+text",
                    marker=dict(color="#FFFFFF", size=11, symbol="diamond", line=dict(color=INK_SOFT, width=2.2)),
                    text=[f"{v:.2f}%" for v in sparse_cov],
                    textposition=["top center", "top center", "bottom center", "bottom center", "bottom center"],
                    textfont=dict(size=10, color=MUTED),
                    customdata=ci_notes,
                    hovertemplate=(
                        "<b>%{x}</b><br>Nhóm ít mẫu (9,846 hồ sơ): %{y:.2f}%<br>%{customdata}<extra></extra>"
                        if role == "reviewer"
                        else "<b>%{x}</b><br>Sparse (n=9,846, 650 hạt): %{y:.2f}%<br>%{customdata}<extra></extra>"
                    ),
                )
            )
            fig.add_annotation(
                xref="paper",
                x=1.01,
                y=90.0,
                text="Mục tiêu 90%",
                showarrow=False,
                xanchor="left",
                font=dict(size=10.5, color=INK),
                bgcolor=INSET_BG,
                bordercolor=LINE_STRONG,
                borderwidth=1,
                borderpad=3,
            )
            fig.update_layout(
                margin=dict(l=16, r=90, t=38, b=36),
                height=272,
                paper_bgcolor=SURFACE,
                plot_bgcolor=SURFACE,
                font=dict(color=INK_SOFT, size=11, family="Inter, sans-serif"),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, font=dict(size=10.5)),
                yaxis=dict(
                    title=(
                        "Độ phủ thực tế (dải mục tiêu 88%–92%)"
                        if role == "reviewer"
                        else "Độ phủ · Dot plot (dải 88%–92%)"
                    ),
                    range=[78, 96.5],
                    gridcolor="#F1F5F9",
                    fixedrange=True,
                ),
                xaxis=dict(fixedrange=True),
            )
            return fig
    elif section_key == "rq2_shap":
        labels = (
            ["Mẫu nền phụ", "Chỉ số giải thích", "Biến thiên ổn định\n(đối chứng)"]
            if role == "reviewer"
            else ["SHAP_bg\n(chẩn đoán)", "SHAP_model\n(Spearman)", "Ensemble var\n(đối chứng)"]
        )
        vals = [-0.1643, -0.0765, 0.1409]
        notes = (
            [
                "Thử phụ trên 90 hồ sơ cân bằng — chỉ để đối chiếu",
                "Kiểm tra năm 2020 (24,406 hồ sơ) — đi ngược kỳ vọng",
                "Mốc đối chứng đơn giản (24,406 hồ sơ) — đúng hướng hơn",
            ]
            if role == "reviewer"
            else [
                "KernelSHAP mẫu 90 đơn — chỉ chẩn đoán phụ",
                "Val 2020 (n=24,406, 20 seed) — ngược kỳ vọng",
                "Đối chứng bắt buộc (n=24,406) — thắng tuyệt đối",
            ]
        )
        fig.add_trace(
            go.Bar(
                x=labels,
                y=vals,
                marker_color=["#CBD5E1", STOP, ACCENT],
                text=[f"{v:+.4f}" for v in vals],
                textposition="outside",
                textfont=dict(size=11.5, color=INK),
                width=0.46,
                customdata=notes,
                hovertemplate=(
                    "<b>%{x}</b><br>Độ đồng thuận: %{y:+.4f}<br>%{customdata}<extra></extra>"
                    if role == "reviewer"
                    else "<b>%{x}</b><br>Spearman rho: %{y:+.4f}<br>%{customdata}<extra></extra>"
                ),
            )
        )
        fig.add_hline(y=0.0, line_color=INK, line_width=1.2)
        fig.add_annotation(
            xref="paper",
            x=0.02,
            y=0.168,
            text="5/5 lần chọn w = 0.0" if role == "reviewer" else "GroupKFold 5/5: w = 0.0",
            showarrow=False,
            xanchor="left",
            font=dict(size=11, color=STOP),
            bgcolor=STOP_BG,
            bordercolor=STOP_LINE,
            borderwidth=1,
            borderpad=4,
        )
        y_title = "Tương quan riêng phần"
        y_range = [-0.22, 0.22]
    else:
        cov_levels = [60, 70, 80, 85]
        cqr_sse = [11.97, 21.19, 35.22, 43.67]
        pred_sse = [35.46, 41.20, 48.60, 54.31]
        rand_sse = [59.28, 69.45, 79.44, 84.57]
        cqr_hover = (
            [
                "100,194 hồ sơ · Sai số lớn lọt qua: 11.97%",
                "100,194 hồ sơ · Sai số lớn lọt qua: 21.19%",
                "Giảm 13.38 điểm % so với xếp theo số tiền dự báo",
                "100,194 hồ sơ · Sai số lớn lọt qua: 43.67%",
            ]
            if role == "reviewer"
            else [
                "n=100,194 (1,303 hạt) · SSE=11.97%",
                "n=100,194 (1,303 hạt) · SSE=21.19%",
                "−13.38pp vs Predicted-Loss · 95% CI [−19.15; −6.48]pp · WAPE −2.55pp",
                "n=100,194 (1,303 hạt) · SSE=43.67%",
            ]
        )
        fig.add_trace(
            go.Scatter(
                name="Độ rộng dự báo ★" if role == "reviewer" else "CQR USD-width ★",
                x=cov_levels,
                y=cqr_sse,
                mode="lines+markers+text",
                line=dict(color=ACCENT, width=3),
                marker=dict(size=9, line=dict(color="#FFFFFF", width=1.5)),
                text=[f"{v:.1f}%" for v in cqr_sse],
                textposition="bottom center",
                textfont=dict(size=10.5, color=ACCENT_DARK),
                customdata=cqr_hover,
                hovertemplate=(
                    "<b>Ưu tiên theo độ rộng @ %{x}%</b><br>Sai số lớn lọt qua: %{y:.2f}%<br>%{customdata}<extra></extra>"
                    if role == "reviewer"
                    else "<b>CQR @ %{x}% tự duyệt</b><br>SSE: %{y:.2f}%<br>%{customdata}<extra></extra>"
                ),
            )
        )
        fig.add_trace(
            go.Scatter(
                name="Theo dự báo" if role == "reviewer" else "Predicted-Loss",
                x=cov_levels,
                y=pred_sse,
                mode="lines+markers",
                line=dict(color=WARN_BORDER, width=2.4, dash="dash"),
                marker=dict(size=8),
                hovertemplate=(
                    "<b>Theo số tiền dự báo @ %{x}%</b><br>Sai số lớn lọt qua: %{y:.2f}%<extra></extra>"
                    if role == "reviewer"
                    else "<b>Predicted-Loss @ %{x}%</b><br>SSE: %{y:.2f}%<extra></extra>"
                ),
            )
        )
        fig.add_trace(
            go.Scatter(
                name="Ngẫu nhiên" if role == "reviewer" else "Random",
                x=cov_levels,
                y=rand_sse,
                mode="lines+markers",
                line=dict(color="#CBD5E1", width=2, dash="dot"),
                marker=dict(size=7),
                hovertemplate=(
                    "<b>Chọn ngẫu nhiên @ %{x}%</b><br>Sai số lớn lọt qua: %{y:.2f}%<extra></extra>"
                    if role == "reviewer"
                    else "<b>Random @ %{x}%</b><br>SSE: %{y:.2f}%<extra></extra>"
                ),
            )
        )
        fig.add_shape(
            type="line",
            x0=80,
            x1=80,
            y0=35.22,
            y1=48.60,
            line=dict(color=ACCENT_DARK, width=2.2),
        )
        fig.add_annotation(
            x=80,
            y=41.91,
            ax=-48,
            ay=-14,
            text="Giảm 13.38pp" if role == "reviewer" else "-13.38pp @ 80%",
            showarrow=True,
            arrowhead=2,
            arrowsize=0.9,
            arrowwidth=1.4,
            arrowcolor=ACCENT_DARK,
            font=dict(size=11, color=ACCENT_DARK),
            bgcolor=ACCENT_BG,
            bordercolor=ACCENT_BORDER,
            borderwidth=1,
            borderpad=4,
        )
        fig.update_layout(
            margin=dict(l=16, r=18, t=38, b=36),
            height=272,
            paper_bgcolor=SURFACE,
            plot_bgcolor=SURFACE,
            font=dict(color=INK_SOFT, size=11.5, family="Inter, sans-serif"),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, font=dict(size=11)),
            yaxis=dict(title="Sai số lớn lọt qua (% · thấp hơn tốt hơn)", range=[0, 96], gridcolor="#F1F5F9", fixedrange=True),
            xaxis=dict(
                tickvals=cov_levels,
                ticktext=["60%", "70%", "80%", "85%"],
                range=[57, 88],
                title="Tỷ lệ tự duyệt",
                gridcolor="#F1F5F9",
                fixedrange=True,
            ),
        )
        return fig

    fig.update_layout(
        margin=margin,
        height=272,
        barmode="group",
        paper_bgcolor=SURFACE,
        plot_bgcolor=SURFACE,
        font=dict(color=INK_SOFT, size=11.5, family="Inter, sans-serif"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, font=dict(size=11)),
        yaxis=dict(title=y_title, range=y_range, gridcolor="#F1F5F9", fixedrange=True),
        xaxis=dict(fixedrange=True),
    )
    return fig


def _render_hitl_matrix(role: str) -> str:
    """Clean rounded-12 HITL Permission Matrix."""
    if role == "reviewer":
        allow = [
            ("Tiếp tục xem", "allow", "✓"),
            ("Chuyển cấp trên", "allow-warn", "↗"),
            ("Bỏ qua gợi ý", "allow", "↺"),
        ]
        deny = [
            "Tự động duyệt chi trả",
            "Tự động từ chối hồ sơ",
            "Tự động báo phí bảo hiểm",
        ]
        a_head, d_head = "3 thao tác được mở", "3 quyền bị khóa cứng"
    else:
        allow = [
            ("continue_review (Tiếp tục xem)", "allow", "✓"),
            ("escalate (Chuyển chuyên viên)", "allow-warn", "↗"),
            ("override_ignore_suggestion", "allow", "↺"),
        ]
        deny = [
            "Approve / Duyệt chi bồi thường",
            "Deny / Từ chối bảo hiểm",
            "Premium / Định giá báo phí",
        ]
        a_head, d_head = "3 thao tác hợp lệ (HITL)", "Bị cấm tuyệt đối trên UI"

    allow_html = "".join(
        f'<div class="rc-hitl-item {cls}"><span>{icon}</span><span>{html.escape(lbl)}</span></div>'
        for lbl, cls, icon in allow
    )
    deny_html = "".join(
        f'<div class="rc-hitl-item deny"><span>✕</span><span>{html.escape(lbl)}</span></div>'
        for lbl in deny
    )
    return (
        '<div class="rc-hitl-card">'
        '<div class="rc-hitl-grid">'
        f'<div><div class="rc-hitl-col-title" style="color:{ACCENT};">{a_head}</div>{allow_html}</div>'
        f'<div><div class="rc-hitl-col-title" style="color:{STOP};">{d_head}</div>{deny_html}</div>'
        "</div>"
        "</div>"
    )


def _render_metric_tile(label: str, value: str) -> str:
    esc = html.escape
    return (
        '<div class="rc-metric-tile">'
        f'<div class="rc-metric-k">{esc(label)}</div>'
        f'<div class="rc-metric-v">{esc(value)}</div>'
        "</div>"
    )


def _render_popover_body(snapshot: Mapping[str, Any]) -> None:
    esc = html.escape
    meta = snapshot["meta"]
    gov = snapshot["governance"]
    st.markdown(
        f"**Trạng thái:** `{meta['decision_status']}` · **Release:** `{meta['release']}` · `inference=disabled` · **Nhóm KMN**"
    )
    rows_html = []
    for idx, dod in enumerate(gov["dod_items"], start=1):
        is_tech = dod["status"] == "technical_ready"
        tag_cls = "tech" if is_tech else "pending"
        tag_lbl = "Sẵn sàng KT" if is_tech else "PENDING"
        rows_html.append(
            f"<tr><td>{idx}</td><td>{esc(dod['item'])}</td>"
            f'<td><span class="rc-pop-tag {tag_cls}">{tag_lbl}</span></td></tr>'
        )
    st.markdown(
        '<table class="rc-pop-table">'
        "<thead><tr><th>#</th><th>Hạng mục DoD (9 mục)</th><th>Trạng thái</th></tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody></table>",
        unsafe_allow_html=True,
    )
    st.markdown("**Danh sách ô chờ ký (chưa ký):**")
    sig_rows = "".join(
        f'<div class="rc-sig-row"><span class="rc-sig-box"></span><span>{esc(item)}</span></div>'
        for item in gov["pending_approvals"]
    )
    st.markdown(f'<div class="rc-sig-list">{sig_rows}</div>', unsafe_allow_html=True)

    html_bytes = render_gonogo_html(snapshot).encode("utf-8")
    md_bytes = render_gonogo_markdown(snapshot).encode("utf-8")
    d1, d2 = st.columns(2)
    with d1:
        st.download_button(
            "Tải .html (in A4)",
            data=html_bytes,
            file_name="blue_umbrella_gonogo_packet.html",
            mime="text/html",
            width="stretch",
            key="rc_dl_html",
        )
    with d2:
        st.download_button(
            "Tải .md",
            data=md_bytes,
            file_name="blue_umbrella_gonogo_packet.md",
            mime="text/markdown",
            width="stretch",
            key="rc_dl_md",
        )


def _render_header(snapshot: Mapping[str, Any], role: str, role_copy: Mapping[str, Any]) -> None:
    esc = html.escape
    meta = snapshot["meta"]
    gov = snapshot["governance"]
    cloud_links_html = "".join(
        f'<a class="rc-ext-link" href="{esc(link["url"])}" target="_blank" '
        f'rel="noopener noreferrer" title="{esc(link["tooltip"])}">{esc(link["label"])}</a>'
        for link in gov["cloud_links"]
    )
    banner_cls = "qa" if role == "qa" else ("reviewer" if role == "reviewer" else "")

    h_left, h_right = st.columns([3.5, 2.5], vertical_alignment="center")
    with h_left:
        st.markdown(
            f'<div class="rc-navbar">'
            f'<div class="rc-brand-group">'
            f"{_BRAND_SVG}"
            f'<div class="rc-brand-wrap">'
            f'<div class="rc-brand-row">'
            f'<span class="rc-brand">{esc(meta["app_name"])}</span>'
            f'<span class="rc-team-pill">Nhóm KMN</span>'
            f"</div>"
            f'<div class="rc-role-banner {banner_cls}">{esc(role_copy["header_banner"])}</div>'
            f"</div>"
            f"</div>"
            f'<div class="rc-ext-links">{cloud_links_html}</div>'
            f"</div>",
            unsafe_allow_html=True,
        )
    with h_right:
        role_label_map = {k: snapshot["roles_copy"][k]["label"] for k in ROLE_ORDER}
        label_to_role = {v: k for k, v in role_label_map.items()}

        def _sync_role_from_widget() -> None:
            picked = st.session_state.get("rc_role_widget")
            if picked in label_to_role:
                new_role = label_to_role[picked]
                st.session_state["rc_role"] = new_role
                st.session_state["_rc_last_synced_role"] = new_role
                st.session_state[f"rc_step_picker_{new_role}"] = snapshot["roles_copy"][new_role][
                    "step_labels"
                ][st.session_state["rc_selected_step"] - 1]

        expected_role_label = role_label_map[role]
        if (
            st.session_state.get("_rc_last_synced_role") != role
            or "rc_role_widget" not in st.session_state
        ):
            st.session_state["rc_role_widget"] = expected_role_label
            st.session_state["_rc_last_synced_role"] = role

        st.segmented_control(
            "Góc nhìn",
            options=[role_label_map[k] for k in ROLE_ORDER],
            label_visibility="collapsed",
            key="rc_role_widget",
            on_change=_sync_role_from_widget,
        )
        pop_col, hint_col = st.columns([1.15, 1.35], vertical_alignment="center")
        with pop_col:
            with st.popover("📄 Go/No-Go", width="stretch"):
                _render_popover_body(snapshot)
        with hint_col:
            hint_txt = f"Snapshot {meta['snapshot_date']}"
            st.markdown(f'<div class="rc-role-hint">{esc(hint_txt)}</div>', unsafe_allow_html=True)


def _ribbon_style_and_text(case: Mapping[str, Any], role: str, role_copy: Mapping[str, Any]) -> tuple[str, str]:
    if case["data_origin"] == "illustrative_mock":
        return "mock", role_copy["mock_ribbon"]
    if case["decision_key"] == "unavailable":
        txt = (
            "Hồ sơ hợp lệ trong bản luyện tập — chức năng ước tính đang tạm tắt."
            if role == "reviewer"
            else "Trạng thái thực tế Sprint 5 — hồ sơ hợp lệ nhưng dự báo đang tạm tắt (PreviewOnly)."
        )
        return "unavailable", txt
    txt = (
        "Tình huống chặn lỗi thực tế — lá chắn an toàn dừng ngay để tránh kết quả sai."
        if role == "reviewer"
        else "Tình huống chặn lỗi thực tế Sprint 5 — dừng cứng ngay tại cổng lỗi (fail-closed)."
    )
    return "stop", txt


def _compute_active_dss_state(active_case: Mapping[str, Any]) -> tuple[str | None, str | None, str]:
    """Read cross-page DSS decision & reason from persistent non-widget session_state dicts."""
    if active_case["data_origin"] != "illustrative_mock":
        return None, None, ""
    sid = active_case["scenario_id"]
    d_key = active_case["decision_key"]
    recommended_action = "escalate" if d_key == "escalate" else "continue_review"
    action_store = st.session_state.setdefault("_rc_dss_action_by_case", {})
    reason_store = st.session_state.setdefault("_rc_dss_reason_by_case", {})
    chosen_key = action_store.get(sid, recommended_action)
    if chosen_key not in DSS_ACTIONS:
        chosen_key = recommended_action
    reason_note = ""
    if chosen_key == "escalate":
        reason_note = reason_store.get(f"{sid}:escalate", DSS_ESCALATE_REASONS[0])
    elif chosen_key == "override_ignore_suggestion":
        reason_note = reason_store.get(f"{sid}:override", DSS_OVERRIDE_REASONS[0])
    return recommended_action, chosen_key, reason_note


def _render_scenario_buttons(snapshot: Mapping[str, Any], role_copy: Mapping[str, Any]) -> Mapping[str, Any]:
    cases = snapshot["walkthrough_cases"]
    btn_cols = st.columns([1, 1, 1, 1, 1, 0.65])
    current_id = st.session_state["rc_scenario_id"]
    for idx, case in enumerate(cases):
        with btn_cols[idx]:
            is_active = case["scenario_id"] == current_id
            if st.button(
                role_copy["case_labels"][idx],
                key=f"rc_case_btn_{case['scenario_id']}",
                type="primary" if is_active else "secondary",
                width="stretch",
            ):
                st.session_state["rc_scenario_id"] = case["scenario_id"]
                _set_selected_step(case["failed_step"] or DEFAULT_STEP, snapshot)
                st.rerun()
    with btn_cols[5]:
        if st.button("Đặt lại\n(mặc định)", key="rc_reset_btn", width="stretch"):
            st.session_state["rc_scenario_id"] = DEFAULT_SCENARIO_ID
            st.session_state["_rc_dss_action_by_case"] = {}
            st.session_state["_rc_dss_reason_by_case"] = {}
            st.session_state.pop("_rc_last_dss_scenario", None)
            _set_selected_step(DEFAULT_STEP, snapshot)
            st.rerun()
    return next(c for c in cases if c["scenario_id"] == st.session_state["rc_scenario_id"])


def _render_tier1(snapshot: Mapping[str, Any], role: str, role_copy: Mapping[str, Any]) -> None:
    esc = html.escape
    t1_title = (
        "Bàn làm việc hỗ trợ ưu tiên hồ sơ"
        if role == "reviewer"
        else ("Bàn làm việc Hỗ trợ Quyết định (DSS)" if role == "leader" else "DSS Workbench & Decision Receipt")
    )
    _render_tier_header(1, t1_title, right_tag=role_copy["sim_banner"])

    active_case = _render_scenario_buttons(snapshot, role_copy)
    ribbon_cls, ribbon_text = _ribbon_style_and_text(active_case, role, role_copy)
    st.markdown(
        f'<div class="rc-origin-ribbon {ribbon_cls}"><span>{esc(ribbon_text)}</span></div>',
        unsafe_allow_html=True,
    )

    d_key = active_case["decision_key"]
    d_label = role_copy["decision_labels"][d_key]
    reason_text = _pick_role_text(active_case, "reason", role)
    trigger_text = _pick_role_text(active_case, "trigger_field", role)

    left_r, right_r = st.columns([2.05, 1.4], vertical_alignment="top")
    with left_r:
        if active_case["data_origin"] == "illustrative_mock" and active_case["receipt"] is not None:
            r = active_case["receipt"]
            width_status = "Vượt ngưỡng" if r["uncapped_width_usd"] > r["tau_width_80_usd"] else "Dưới ngưỡng"
            lbl_pt = "Ước lượng minh họa" if role == "reviewer" else "Điểm ước lượng (USD 2020)"
            lbl_rng = "Khoảng dao động" if role == "reviewer" else "Khoảng CQR 90%"
            lbl_w = "So mức ưu tiên" if role == "reviewer" else "Độ rộng vs. tau_80"
            prop = CASE_PROPERTY_PROFILES.get(active_case["scenario_id"], {})
            prop_txt = prop.get("plain" if role == "reviewer" else "tech", "")
            prop_note = prop.get("note_plain" if role == "reviewer" else "note_tech", "")
            st.markdown(
                '<div class="rc-hero-top">'
                f'<div><div class="rc-hero-kicker">{lbl_pt}</div>'
                f'<div class="rc-hero-value">${r["point_usd"]:,.0f}</div></div>'
                '<div class="rc-hero-pills">'
                f'<div class="rc-stat-pill"><div class="rc-stat-pill-k">{lbl_rng}</div>'
                f'<div class="rc-stat-pill-v">${r["lower_usd"]:,.0f} – ${r["upper_usd"]:,.0f}</div></div>'
                f'<div class="rc-stat-pill"><div class="rc-stat-pill-k">{lbl_w}</div>'
                f'<div class="rc-stat-pill-v">${r["uncapped_width_usd"]:,.0f} · {width_status}</div></div>'
                "</div></div>"
                f'<div class="rc-prop-strip"><span>🏠 {esc(prop_txt)}</span>'
                f'<span class="rc-prop-note">{esc(prop_note)}</span></div>',
                unsafe_allow_html=True,
            )
            fig = _render_receipt_chart(r, role)
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
        else:
            gate_num = active_case["failed_step"] or 1
            shield_title = (
                f"Lá chắn an toàn đã kích hoạt (Cổng {gate_num})"
                if role != "reviewer"
                else f"Lá chắn an toàn đã dừng hồ sơ (Bước {gate_num})"
            )
            next_step_txt = (
                "Chuyển bộ phận dữ liệu làm sạch nguồn trước khi thẩm định lại."
                if role == "reviewer"
                else "Trả hồ sơ về nguồn sửa dữ liệu / log trước khi cho đi tiếp."
            )
            st.markdown(
                '<div class="rc-shield-card">'
                f'<div class="rc-shield-halo">{_SHIELD_ICON_SVG}</div>'
                "<div>"
                f'<div class="rc-shield-title">{esc(shield_title)}</div>'
                f'<div class="rc-shield-desc"><strong>{esc(role_copy["receipt_empty"])}</strong> — {esc(trigger_text)}</div>'
                f'<div class="rc-shield-next">{esc(next_step_txt)}</div>'
                "</div>"
                "</div>",
                unsafe_allow_html=True,
            )

    with right_r:
        tier_line = ""
        if active_case["data_origin"] == "illustrative_mock" and active_case["receipt"] is not None:
            tier_val = _pick_role_text(active_case["receipt"], "county_tier", role)
            tier_line = (
                f'<div style="display:inline-block;margin-top:8px;padding:3px 9px;border-radius:6px;'
                f'background:{INSET_BG};border:1px solid {LINE_SOFT};font-size:12px;font-weight:600;color:{MUTED};">'
                f"{esc(tier_val)}</div>"
            )
        foot_txt = (
            "Chỉ hỗ trợ sắp xếp — chuyên viên luôn tự quyết định."
            if role == "reviewer"
            else "Chỉ hỗ trợ xếp hạng — không tự duyệt chi / không báo giá."
        )
        st.markdown(
            f'<div class="rc-receipt-verdict {esc(d_key)}">'
            "<div>"
            f'<div><span class="rc-badge {esc(d_key)}">{esc(d_label)}</span></div>'
            f'<div style="margin-top:10px;font-size:13.5px;line-height:1.5;color:{INK_SOFT};">{esc(reason_text)}</div>'
            f"{tier_line}"
            "</div>"
            f'<div class="rc-verdict-foot">{esc(foot_txt)}</div>'
            "</div>",
            unsafe_allow_html=True,
        )

        if active_case["data_origin"] == "illustrative_mock":
            sid = active_case["scenario_id"]
            action_store = st.session_state.setdefault("_rc_dss_action_by_case", {})
            reason_store = st.session_state.setdefault("_rc_dss_reason_by_case", {})
            recommended_action = "escalate" if d_key == "escalate" else "continue_review"
            saved_action = action_store.get(sid, recommended_action)
            if (
                st.session_state.get("_rc_last_dss_scenario") != sid
                or "rc_dss_action" not in st.session_state
            ):
                st.session_state["rc_dss_action"] = DSS_ACTION_LABELS[saved_action]
                st.session_state["_rc_last_dss_scenario"] = sid

            def _sync_dss_action() -> None:
                lbl = st.session_state.get("rc_dss_action")
                if lbl in DSS_ACTION_BY_LABEL:
                    action_store[sid] = DSS_ACTION_BY_LABEL[lbl]

            picked_lbl = st.segmented_control(
                "Quyết định của chuyên viên (mô phỏng)",
                options=[DSS_ACTION_LABELS[k] for k in DSS_ACTIONS],
                key="rc_dss_action",
                on_change=_sync_dss_action,
            )
            chosen_key = DSS_ACTION_BY_LABEL.get(picked_lbl or "", saved_action)
            action_store[sid] = chosen_key

            reason_note = ""
            if chosen_key == "escalate":
                saved_esc = reason_store.get(f"{sid}:escalate", DSS_ESCALATE_REASONS[0])
                if "rc_dss_reason_escalate" not in st.session_state or st.session_state.get("_rc_last_esc_sid") != sid:
                    st.session_state["rc_dss_reason_escalate"] = saved_esc
                    st.session_state["_rc_last_esc_sid"] = sid
                reason_note = st.selectbox(
                    "Lý do chuyển cấp trên",
                    options=list(DSS_ESCALATE_REASONS),
                    key="rc_dss_reason_escalate",
                )
                reason_store[f"{sid}:escalate"] = reason_note
            elif chosen_key == "override_ignore_suggestion":
                saved_ovr = reason_store.get(f"{sid}:override", DSS_OVERRIDE_REASONS[0])
                if "rc_dss_reason_override" not in st.session_state or st.session_state.get("_rc_last_ovr_sid") != sid:
                    st.session_state["rc_dss_reason_override"] = saved_ovr
                    st.session_state["_rc_last_ovr_sid"] = sid
                reason_note = st.selectbox(
                    "Lý do bỏ qua gợi ý",
                    options=list(DSS_OVERRIDE_REASONS),
                    key="rc_dss_reason_override",
                )
                reason_store[f"{sid}:override"] = reason_note

            agreed = chosen_key == recommended_action
            rec_cls = "rc-dss-receipt" if agreed else "rc-dss-receipt override"
            status_txt = (
                "Đồng thuận gợi ý"
                if agreed
                else "Chuyên viên điều chỉnh ưu tiên"
            )
            qa_code = f" · <code>{chosen_key}</code>" if role == "qa" else ""
            reason_html = f"<br>Lý do: {esc(reason_note)}" if reason_note else ""
            st.markdown(
                f'<div class="{rec_cls}">'
                f'<strong>Biên nhận quyết định:</strong> {esc(status_txt)} → '
                f'<strong>{esc(DSS_ACTION_LABELS[chosen_key])}</strong>{qa_code}'
                f"{reason_html}"
                "</div>",
                unsafe_allow_html=True,
            )


def _render_tier2(snapshot: Mapping[str, Any], role: str, role_copy: Mapping[str, Any]) -> None:
    esc = html.escape
    t2_title = (
        "Cách hệ thống đi qua 6 bước"
        if role == "reviewer"
        else ("Đường đi giải thích 6 bước" if role == "leader" else "XAI Trace 6 cổng (fail-closed)")
    )
    t2_sub = (
        "Chọn bước bên dưới sơ đồ để xem chi tiết"
        if role == "reviewer"
        else "Cổng lỗi khóa cứng toàn bộ bước sau · đồng bộ live với Trang 01"
    )
    _render_tier_header(2, t2_title, subtitle=t2_sub)

    active_case = _render_scenario_buttons(snapshot, role_copy)
    cases = snapshot["walkthrough_cases"]
    active_idx = next(i for i, c in enumerate(cases) if c["scenario_id"] == active_case["scenario_id"])
    case_name_short = role_copy["case_labels"][active_idx].replace("\n", " · ")
    d_key = active_case["decision_key"]
    d_label = role_copy["decision_labels"][d_key]
    _, active_dss_action, active_dss_reason = _compute_active_dss_state(active_case)
    trigger_text = _pick_role_text(active_case, "trigger_field", role)

    action_pill_html = ""
    if active_case["data_origin"] == "illustrative_mock" and active_dss_action:
        act_lbl = DSS_ACTION_LABELS.get(active_dss_action, active_dss_action)
        action_pill_html = (
            f'<span style="font-size:12px;color:{INK_SOFT};font-weight:600;">'
            f'Quyết định đang chọn: <strong style="color:{ACCENT_DARK};">{esc(act_lbl)}</strong></span>'
        )
    st.markdown(
        '<div class="rc-context-bar">'
        '<div class="rc-context-meta">'
        f'<span><strong>Hồ sơ đang xem:</strong> {esc(case_name_short)}</span>'
        f'<span class="rc-badge {esc(d_key)}" style="padding:3px 10px;font-size:11.5px;">{esc(d_label)}</span>'
        "</div>"
        f"<div>{action_pill_html}</div>"
        "</div>",
        unsafe_allow_html=True,
    )

    _render_xai_svg(
        active_case,
        role_copy["step_labels"],
        role,
        st.session_state["rc_selected_step"],
        active_dss_action=active_dss_action,
    )

    step_labels = role_copy["step_labels"]
    step_map = {lbl: idx + 1 for idx, lbl in enumerate(step_labels)}
    step_widget_key = f"rc_step_picker_{role}"
    expected_step_lbl = step_labels[st.session_state["rc_selected_step"] - 1]
    if step_widget_key not in st.session_state:
        st.session_state[step_widget_key] = expected_step_lbl

    def _sync_step_from_widget() -> None:
        picked = st.session_state.get(step_widget_key)
        if picked in step_map:
            _set_selected_step(step_map[picked], snapshot, skip_key=step_widget_key)

    st.markdown('<div class="rc-step-tabs-wrap"></div>', unsafe_allow_html=True)
    st.segmented_control(
        "Chọn bước giải thích",
        options=step_labels,
        label_visibility="collapsed",
        key=step_widget_key,
        on_change=_sync_step_from_widget,
    )

    step_num = st.session_state["rc_selected_step"]
    step_obj = active_case["steps"][step_num - 1]
    s_cls = step_obj["status"] if step_obj["status"] in {"fail", "warn", "locked"} else ""
    trig_cls = "fail" if active_case["failed_step"] == step_num else ""
    trig_plain_cls = "plain" if role == "reviewer" else ""

    what_text = _pick_role_text(step_obj, "what", role)
    why_text = _pick_role_text(step_obj, "why", role)
    short_headline = _pick_role_text(step_obj, "short", role)
    if step_num == 6 and active_case["data_origin"] == "illustrative_mock" and active_dss_action:
        act_lbl = DSS_ACTION_LABELS.get(active_dss_action, active_dss_action)
        short_headline = f"Đã ghi nhận: {act_lbl}"
        extra = f" · Lý do: {active_dss_reason}" if active_dss_reason else ""
        what_text = f"Thao tác chuyên viên đang chọn ở Trang 01: {act_lbl}{extra}. " + what_text

    # Gate-specific trigger pill (accurate FIPS per scenario & zero future leakage on blocked cases!)
    if active_case["data_origin"] == "illustrative_mock" and active_case["receipt"] is not None:
        r = active_case["receipt"]
        if step_num == 1:
            fips_map = {
                "narrow_normal": ("12086", "Dense", 250000),
                "sparse_wide_escalate": ("48999", "Sparse", 350000),
                "borderline_cap_review": ("22051", "Medium", 120000),
            }
            fips_code, tier_tag, limit_val = fips_map.get(
                active_case["scenario_id"], ("12086", "Dense", 250000)
            )
            gate_badge = (
                "Đủ 50 trường · hồ sơ giả lập"
                if role == "reviewer"
                else f"features: 50/50 · county_fips='{fips_code}' (giả lập {tier_tag}) · limit: ${limit_val:,}"
            )
        elif step_num == 2:
            gate_badge = "0 thông tin bị cấm" if role == "reviewer" else "forbidden_matches=0 · pii=0"
        elif step_num == 3:
            gate_badge = f"Ước tính: ${r['point_usd']:,.0f}" if role == "reviewer" else f"M3 Hybrid (mock): ${r['point_usd']:,.0f}"
        elif step_num == 4:
            gate_badge = f"Dao động: ${r['uncapped_width_usd']:,.0f}" if role == "reviewer" else f"width_uncapped: ${r['uncapped_width_usd']:,.0f}"
        elif step_num == 5:
            op = ">" if r["uncapped_width_usd"] > r["tau_width_80_usd"] else "≤"
            gate_badge = (
                f"Dao động {op} mức ưu tiên"
                if role == "reviewer"
                else f"width ${r['uncapped_width_usd']:,.0f} {op} tau ${r['tau_width_80_usd']:,.0f}"
            )
        else:
            gate_badge = short_headline
    else:
        failed_num = active_case["failed_step"] or 1
        if step_obj["status"] == "fail":
            gate_badge = trigger_text
        elif step_obj["status"] == "locked":
            gate_badge = (
                f"Đã khóa sau bước {failed_num}"
                if role == "reviewer"
                else f"Khóa an toàn (do Cổng {failed_num} chặn)"
            )
        else:
            gate_badge = (
                "Đã nhận hồ sơ · chờ bước kiểm tra tiếp"
                if role == "reviewer"
                else f"pilot_case_id hợp lệ · chuyển sang Cổng {step_num + 1}"
            )

    refusal_text = STEP_REFUSAL_RULES[step_num]["plain" if role == "reviewer" else "tech"]
    status_label = {"pass": "ĐẠT", "warn": "CẢNH BÁO", "fail": "CHẶN", "locked": "KHÓA"}.get(step_obj["status"], "ĐẠT")

    st.markdown(
        f'<div class="rc-step-summary {s_cls}">'
        f'<div class="rc-step-summary-main"><strong>{esc(step_labels[step_num-1])}</strong> · {esc(short_headline)} · <span style="color:{MUTED};font-size:12px;font-weight:600;">{status_label}</span></div>'
        f'<div class="rc-trigger-pill {trig_cls} {trig_plain_cls}">{esc(gate_badge)}</div>'
        "</div>",
        unsafe_allow_html=True,
    )

    exp_label = (
        "Xem thêm: Chi tiết bước & nguyên tắc an toàn"
        if role == "reviewer"
        else "Xem chi tiết kỹ thuật, từ chối làm gì & rủi ro nghiệp vụ"
    )
    refusal_head = "Hệ thống giữ nguyên tắc:" if role == "reviewer" else "Hệ thống từ chối làm gì:"
    with st.expander(exp_label, expanded=(role == "qa")):
        st.markdown(
            '<div class="rc-inspector-grid">'
            f'<div class="rc-inspector-cell {s_cls}">'
            f'<div><div class="rc-col-head">{esc(role_copy["left_col_title"])}</div>'
            f"<div>{esc(what_text)}</div></div>"
            f'<div class="rc-inset-note"><strong>{esc(refusal_head)}</strong> {esc(refusal_text)}</div>'
            "</div>"
            f'<div class="rc-inspector-cell {s_cls}">'
            f'<div><div class="rc-col-head">{esc(role_copy["right_col_title"])}</div>'
            f"<div>{esc(why_text)}</div></div>"
            f'<div class="rc-inset-note"><strong>Mốc kiểm soát:</strong> '
            f'{"Mọi bước phía sau đã tự động khóa an toàn." if active_case["failed_step"] is not None else "Luồng hợp lệ đi tiếp qua cổng kiểm tra tiếp theo."}</div>'
            "</div>"
            "</div>",
            unsafe_allow_html=True,
        )

    if role == "qa":
        meta = snapshot["meta"]
        if step_num == 1:
            gate_telemetry = "allowlist=50 · unknown_keys=0 · forbidden_prefix=pass"
        elif step_num == 4:
            gate_telemetry = f"maturity_days={meta['maturity_days']} · n_min_stratum={meta['n_min_stratum']}"
        else:
            gate_telemetry = f"data_origin={active_case['data_origin']}"
        st.markdown(
            f'<div class="rc-qa-footer">'
            f'step={step_num} · {esc(gate_telemetry)} · {esc(step_obj["qa_footer"])}'
            "</div>",
            unsafe_allow_html=True,
        )


def _render_tier3(snapshot: Mapping[str, Any], role: str, role_copy: Mapping[str, Any]) -> None:
    esc = html.escape
    _ = role_copy
    t3_title = (
        "Tổng hợp kết quả nghiên cứu (Nhóm KMN)"
        if role == "reviewer"
        else ("Kết quả Sprint 1–4 & Kiểm chứng RQ1–RQ3" if role == "leader" else "Sprint 1–4 Evidence & Verified RQ1–RQ3")
    )
    t3_sub = (
        "Từ 477,632 hồ sơ thiệt hại thực tế đến quy tắc ưu tiên an toàn"
        if role == "reviewer"
        else "Số liệu xác minh từ Pre-Test (377,438) & Final Test Lockbox (100,194 đơn)"
    )
    _render_tier_header(3, t3_title, subtitle=t3_sub)

    milestones = SPRINT_MILESTONES["plain" if role == "reviewer" else "tech"]
    strip_html = "".join(
        '<div class="rc-sprint-card">'
        f'<div class="rc-sprint-tag">{esc(tag)}</div>'
        f'<div class="rc-sprint-name">{esc(name)}</div>'
        f'<div class="rc-sprint-val">{esc(val)}</div>'
        f'<div class="rc-sprint-sub">{esc(sub)}</div>'
        "</div>"
        for tag, name, val, sub in milestones
    )
    st.markdown(f'<div class="rc-sprint-strip">{strip_html}</div>', unsafe_allow_html=True)

    tab_cols = st.columns(6)
    current_tab = st.session_state["rc_xai_tab"]
    label_mode = "plain" if role == "reviewer" else "tech"
    for idx, sec_key in enumerate(XAI_SECTION_ORDER):
        with tab_cols[idx]:
            if st.button(
                SPRINT_TAB_LABELS[sec_key][label_mode],
                key=f"rc_xai_btn_{sec_key}",
                type="primary" if sec_key == current_tab else "secondary",
                width="stretch",
            ):
                st.session_state["rc_xai_tab"] = sec_key
                st.rerun()

    sec_key = st.session_state["rc_xai_tab"]
    if sec_key in snapshot["xai_sections"]:
        sec_title = _pick_role_text(snapshot["xai_sections"][sec_key], "title", role)
    elif sec_key == "sprint1_data":
        sec_title = (
            "Nguồn dữ liệu & Cách chia kiểm tra (Bước 1)"
            if role == "reviewer"
            else "Sprint 1 · Dữ liệu 3 nguồn, 50 đặc trưng & Tách vật lý Lockbox"
        )
    else:
        sec_title = (
            "Hiệu quả chọn lọc hồ sơ & Kiểm tra công bằng (Bước 4)"
            if role == "reviewer"
            else "Sprint 4 · RQ3 Risk–Coverage, Fixed-tau & Kiểm toán công bằng SVI"
        )

    digest = TIER3_DIGEST[sec_key][label_mode]
    badge_txt = (
        "Số liệu kiểm chứng thực tế từ nghiên cứu của nhóm KMN"
        if role == "reviewer"
        else "Tham số khóa: v1.0-pretest-freeze · Số liệu đo: Final Test Lockbox (mở 1 lần)"
    )
    bullets_html = "".join(
        f'<li><span class="rc-dot"></span><span>{esc(item)}</span></li>'
        for item in digest["bullets"]
    )

    p_left, p_right = st.columns([1.18, 1.32], vertical_alignment="center")
    with p_left:
        so_what_k = "Quyết định cho sản phẩm" if role == "reviewer" else "So What · Hành động của Blue Umbrella"
        st.markdown(
            '<div class="rc-tier3-panel">'
            "<div>"
            f'<div style="font-size:11px;font-weight:700;color:{ACCENT};text-transform:uppercase;letter-spacing:0.06em;margin-bottom:6px;">{esc(sec_title)}</div>'
            f'<div class="rc-story-question">{esc(digest["question"])}</div>'
            f'<div class="rc-tier3-takeaway">{esc(digest["takeaway"])}</div>'
            f'<ul class="rc-tier3-list">{bullets_html}</ul>'
            "</div>"
            f'<div class="rc-so-what-box"><span class="rc-so-what-k">{esc(so_what_k)}</span>{esc(digest["so_what"])}</div>'
            f'<div class="rc-chart-badge">{esc(badge_txt)}</div>'
            "</div>",
            unsafe_allow_html=True,
        )
    with p_right:
        if sec_key == "human_in_the_loop":
            st.markdown(f'<div class="rc-chart-card-head">{esc(digest["chart_title"])}</div>', unsafe_allow_html=True)
            st.markdown(_render_hitl_matrix(role), unsafe_allow_html=True)
        else:
            rq1_view = "compare"
            if sec_key == "rq1_uncertainty":
                opts = (
                    ["Tổng thể vs. Ít mẫu", "Thử thách bão Helene"]
                    if role == "reviewer"
                    else ["Overall vs. Sparse", "Stress-test bão Helene"]
                )
                picked_rq1 = st.segmented_control(
                    "Góc nhìn RQ1",
                    options=opts,
                    default=opts[0],
                    label_visibility="collapsed",
                    key=f"rc_rq1_view_{role}",
                )
                if picked_rq1 == opts[1]:
                    rq1_view = "helene"
            chart_head = (
                digest["chart_title"]
                if rq1_view == "compare"
                else (
                    "Bỏ trận bão lớn giúp cách tự chỉnh trễ bật lại từ 81.72% lên 90.84%"
                    if role == "reviewer"
                    else "Bỏ Helene: V4 ACI bật lại 90.84% (Full Test: 81.72% do trễ 180 ngày)"
                )
            )
            st.markdown(f'<div class="rc-chart-card-head">{esc(chart_head)}</div>', unsafe_allow_html=True)
            fig = _render_tier3_chart(sec_key, role, rq1_view=rq1_view)
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

    if role == "qa":
        meta = snapshot["meta"]
        st.markdown(
            f'<div class="rc-qa-footer">'
            f'section={esc(sec_key)} · commit=393d574 · snapshot_date={esc(meta["snapshot_date"])} · '
            f'lockbox=opened_once · rq2_positive={meta["rq2_positive"]} · shap_weight={meta["shap_weight"]:.1f} · '
            f'source=document/BAO_CAO_TONG_HOP_RQ1_RQ3.md'
            "</div>",
            unsafe_allow_html=True,
        )


def _render_tier4(snapshot: Mapping[str, Any], role: str, role_copy: Mapping[str, Any]) -> None:
    esc = html.escape
    runs = snapshot["sprint5_runs"]
    gov = snapshot["governance"]
    meta = snapshot["meta"]

    t4_title = (
        "Kết quả các đợt luyện tập & Mức sẵn sàng"
        if role == "reviewer"
        else ("Bằng chứng Sprint 5 & Cổng phê duyệt" if role == "leader" else "Bằng chứng Sprint 5 & Go/No-Go Readiness")
    )
    _render_tier_header(4, t4_title, subtitle="Hành trình trưởng thành vận hành — mỗi chặng kiểm chứng 1 lớp an toàn")

    story_arc = (
        "5 chặng: Thử cơ bản → Vá theo dõi lỗi → Tích hợp 17 hồ sơ → Kiểm tra máy chủ → Mở thử web."
        if role == "reviewer"
        else "5 chặng trưởng thành: Smoke → Vá tracking 3/3 → E6 (0/6 cấm) → Colab/Linux → Cloud Smoke."
    )
    st.markdown(f'<div class="rc-story-arc">{esc(story_arc)}</div>', unsafe_allow_html=True)

    t_cols = st.columns(5)
    current_run_id = st.session_state["rc_run_id"]
    for idx, run in enumerate(runs):
        with t_cols[idx]:
            if role == "reviewer":
                rc = REVIEWER_RUN_COPY[run["run_id"]]
                btn_lbl = f"{idx+1}. {rc['label']}\n{rc['short_meta']}"
            else:
                btn_lbl = f"{idx+1}. {run['label']}\n{run['short_meta']}"
            if st.button(
                btn_lbl,
                key=f"rc_run_btn_{run['run_id']}",
                type="primary" if run["run_id"] == current_run_id else "secondary",
                width="stretch",
            ):
                st.session_state["rc_run_id"] = run["run_id"]
                st.rerun()

    active_run = next(r for r in runs if r["run_id"] == st.session_state["rc_run_id"])
    run_key = active_run["run_id"]
    if role == "reviewer":
        rc = REVIEWER_RUN_COPY[run_key]
        proven_txt = rc["proven_left"]
        unproven_txt = rc["unproven_right"]
        env_txt = rc["env"]
        right_label = "Bước tiếp theo"
    else:
        proven_txt = active_run["proven_left"]
        unproven_txt = active_run["unproven_right"]
        env_txt = active_run["env"]
        right_label = "Phạm vi tiếp theo"

    if active_run["warning_banner"]:
        st.markdown(
            f'<div class="rc-cloud-warn">⚠ {esc(active_run["warning_banner"])}</div>',
            unsafe_allow_html=True,
        )

    run_story = RUN_STORY_TAKEAWAY[run_key]["plain" if role == "reviewer" else "tech"]
    st.markdown(f'<div class="rc-run-story">{esc(run_story)}</div>', unsafe_allow_html=True)

    st.markdown(
        '<div class="rc-dual-kpi">'
        '<div class="rc-dual-left">'
        f'<div class="rc-dual-label">{esc(role_copy["proven_label"])}</div>'
        f"<div>{esc(proven_txt)}</div>"
        "</div>"
        '<div class="rc-dual-right">'
        f'<div class="rc-dual-label">{esc(right_label)}</div>'
        f"<div>{esc(unproven_txt)}</div>"
        "</div>"
        "</div>",
        unsafe_allow_html=True,
    )

    tiles = RUN_MEASURED_TILES[run_key]["plain" if role == "reviewer" else "tech"]
    tiles_html = "".join(_render_metric_tile(lbl, val) for lbl, val in tiles)
    st.markdown(f'<div class="rc-kpi-grid">{tiles_html}</div>', unsafe_allow_html=True)

    dod_items = gov["dod_items"]
    ready_count = sum(1 for d in dod_items if d["status"] == "technical_ready")
    pending_count = len(dod_items) - ready_count
    ready_pct = (ready_count / len(dod_items)) * 100
    pending_pct = (pending_count / len(dod_items)) * 100

    if role == "reviewer":
        r_title = "Tiến độ sẵn sàng trước khi dùng thử rộng · Nhóm KMN"
        r_pill = "Đang chờ phê duyệt trước khi dùng thử rộng"
        r_pill_cls = "rc-pending-pill plain"
        r_summary = (
            f"{ready_count}/{len(dod_items)} phần kỹ thuật xong · "
            f"{pending_count}/{len(dod_items)} phần chờ ký duyệt trước khi mở rộng."
        )
        legend_ready = f"{ready_count}/{len(dod_items)} hạng mục kỹ thuật đã xong"
        legend_pending = f"{pending_count}/{len(dod_items)} hạng mục chờ người phụ trách duyệt"
        owners = REVIEWER_PENDING_APPROVALS
    else:
        r_title = "Cổng phê duyệt Go/No-Go (9 mục DoD) · Nhóm KMN"
        r_pill = meta["decision_status"]
        r_pill_cls = "rc-pending-pill"
        r_summary = (
            f"{ready_count}/{len(dod_items)} mục kỹ thuật sẵn sàng · "
            f"{pending_count}/{len(dod_items)} mục chờ phê duyệt quản trị (Owner/QA)."
        )
        legend_ready = f"{ready_count}/{len(dod_items)} Sẵn sàng kỹ thuật"
        legend_pending = f"{pending_count}/{len(dod_items)} Chờ phê duyệt"
        owners = TECH_PENDING_APPROVALS

    owners_html = "".join(
        '<div class="rc-owner-tile">'
        f'<div class="rc-owner-name">{esc(name)}</div>'
        f'<div class="rc-owner-desc">{esc(desc)}</div>'
        "</div>"
        for name, desc in owners
    )
    st.markdown(
        '<div class="rc-readiness-card">'
        '<div class="rc-readiness-top">'
        f'<div class="rc-readiness-title">{esc(r_title)}</div>'
        f'<div class="{r_pill_cls}">{esc(r_pill)}</div>'
        "</div>"
        f'<div class="rc-readiness-summary">{esc(r_summary)}</div>'
        '<div class="rc-seg-bar">'
        f'<div class="rc-seg-ready" style="width:{ready_pct:.1f}%;"></div>'
        f'<div class="rc-seg-pending" style="width:{pending_pct:.1f}%;"></div>'
        "</div>"
        '<div class="rc-seg-legend">'
        f'<span><span class="rc-legend-swatch" style="background:{ACCENT};"></span>{esc(legend_ready)}</span>'
        f'<span><span class="rc-legend-swatch" style="background:{WARN_BORDER};"></span>{esc(legend_pending)}</span>'
        "</div>"
        f'<div class="rc-owner-grid">{owners_html}</div>'
        "</div>",
        unsafe_allow_html=True,
    )

    if role == "qa":
        suites = snapshot["test_suites"]
        mac = suites["macos_latest"]
        colab = suites["colab_linux"]
        st.markdown(
            '<div class="rc-qa-footer">'
            f'run_id={esc(run_key)} · env={esc(env_txt)} · perm_guard=os.fchmod(0600)/Win-owner-ACL<br>'
            f'pytest ({esc(mac["env"])}): {mac["passed"]} passed, {mac["skipped"]} skipped, {mac["failed"]} failed '
            f'({esc(mac["breakdown"])}) | đối chiếu {esc(colab["env"])} ({esc(colab["commit"])}): '
            f'{colab["passed"]}/{colab["skipped"]}/{colab["failed"]}<br>'
            f'ownership: {esc(gov["ownership"])}'
            "</div>",
            unsafe_allow_html=True,
        )


def _render_page_footer_nav(
    prev_label: str | None = None,
    prev_key: str | None = None,
    prev_page: Any = None,
    next_label: str | None = None,
    next_key: str | None = None,
    next_page: Any = None,
) -> None:
    st.markdown('<div class="rc-page-nav-divider"></div>', unsafe_allow_html=True)
    left_col, _, right_col = st.columns([1.4, 2.2, 1.4])
    with left_col:
        if prev_label and prev_page is not None:
            if st.button(prev_label, key=prev_key, width="stretch"):
                st.switch_page(prev_page)
    with right_col:
        if next_label and next_page is not None:
            if st.button(next_label, key=next_key, type="primary", width="stretch"):
                st.switch_page(next_page)


def main() -> None:
    st.set_page_config(
        page_title="Blue Umbrella · Nhóm KMN",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    _inject_css()

    try:
        snapshot = _get_snapshot()
    except ControlRoomDataError as exc:
        st.markdown(
            '<div class="rc-error-card">'
            '<div style="font-size:18px;font-weight:800;color:#DC2626;">Không thể mở Blue Umbrella (Fail-closed)</div>'
            f'<div style="margin-top:8px;font-size:14px;">Dữ liệu snapshot tĩnh không vượt qua kiểm tra schema/allowlist: <code>{html.escape(exc.code)}</code></div>'
            f'<div style="margin-top:6px;font-size:13px;">{html.escape(str(exc))}</div>'
            "</div>",
            unsafe_allow_html=True,
        )
        return

    _init_state(snapshot)
    role = st.session_state["rc_role"]
    role_copy = snapshot["roles_copy"][role]

    if role == "reviewer":
        t_p1, t_p2, t_p3, t_p4 = (
            "01 · Hỗ trợ ưu tiên",
            "02 · 6 bước giải thích",
            "03 · Kết quả kiểm chứng",
            "04 · Sẵn sàng vận hành",
        )
    else:
        t_p1, t_p2, t_p3, t_p4 = (
            "01 · Hỗ trợ quyết định",
            "02 · Đường đi XAI 6 bước",
            "03 · Nghiên cứu RQ1–RQ3",
            "04 · Bằng chứng & Go/No-Go",
        )

    def _page_dss() -> None:
        r = st.session_state["rc_role"]
        rc = snapshot["roles_copy"][r]
        _render_header(snapshot, r, rc)
        _render_tier1(snapshot, r, rc)
        _render_page_footer_nav(
            next_label="Tiếp: Xem 6 bước giải thích →" if r == "reviewer" else "Tiếp: Xem đường đi 6 bước →",
            next_key="rc_nav_next_2",
            next_page=page_xai,
        )

    def _page_xai() -> None:
        r = st.session_state["rc_role"]
        rc = snapshot["roles_copy"][r]
        _render_header(snapshot, r, rc)
        _render_tier2(snapshot, r, rc)
        _render_page_footer_nav(
            prev_label="← Quay lại Hỗ trợ ưu tiên" if r == "reviewer" else "← Quay lại Hỗ trợ QĐ",
            prev_key="rc_nav_prev_1",
            prev_page=page_dss,
            next_label="Tiếp: Kết quả kiểm chứng →" if r == "reviewer" else "Tiếp: Bằng chứng nghiên cứu →",
            next_key="rc_nav_next_3",
            next_page=page_research,
        )

    def _page_research() -> None:
        r = st.session_state["rc_role"]
        rc = snapshot["roles_copy"][r]
        _render_header(snapshot, r, rc)
        _render_tier3(snapshot, r, rc)
        _render_page_footer_nav(
            prev_label="← 6 bước giải thích" if r == "reviewer" else "← Đường đi 6 bước",
            prev_key="rc_nav_prev_2",
            prev_page=page_xai,
            next_label="Tiếp: Sẵn sàng vận hành →" if r == "reviewer" else "Tiếp: Bằng chứng & Go/No-Go →",
            next_key="rc_nav_next_4",
            next_page=page_readiness,
        )

    def _page_readiness() -> None:
        r = st.session_state["rc_role"]
        rc = snapshot["roles_copy"][r]
        _render_header(snapshot, r, rc)
        _render_tier4(snapshot, r, rc)
        _render_page_footer_nav(
            prev_label="← Kết quả kiểm chứng" if r == "reviewer" else "← Nghiên cứu RQ1–RQ3",
            prev_key="rc_nav_prev_3",
            prev_page=page_research,
        )

    page_dss = st.Page(_page_dss, title=t_p1, default=True)
    page_xai = st.Page(_page_xai, title=t_p2, url_path="xai-trace")
    page_research = st.Page(_page_research, title=t_p3, url_path="research")
    page_readiness = st.Page(_page_readiness, title=t_p4, url_path="readiness")

    pg = st.navigation([page_dss, page_xai, page_research, page_readiness], position="top")

    pending_page = st.session_state.pop("_rc_pending_page", None)
    if pending_page:
        page_lookup = {
            "dss": page_dss,
            "xai": page_xai,
            "research": page_research,
            "readiness": page_readiness,
        }
        target = page_lookup.get(pending_page)
        if target is not None and target != pg:
            st.switch_page(target)

    pg.run()


if __name__ == "__main__":
    main()
