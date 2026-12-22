"""Fail-closed snapshot loader and Go/No-Go exporters for RainCheck Control Room."""

from __future__ import annotations

import html
import json
import math
from pathlib import Path
from typing import Any, Mapping

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SNAPSHOT_PATH = (
    REPOSITORY_ROOT / "docs" / "sprint 5" / "raincheck_control_room_snapshot.json"
)

ALLOWED_TOP_LEVEL_KEYS = frozenset(
    {
        "meta",
        "roles_copy",
        "walkthrough_cases",
        "xai_sections",
        "sprint5_runs",
        "test_suites",
        "governance",
    }
)

ALLOWED_META_KEYS = frozenset(
    {
        "app_name",
        "snapshot_version",
        "release",
        "decision_status",
        "inference_enabled",
        "approval_status",
        "tau_width_80_usd_2020",
        "nominal_coverage",
        "shap_weight",
        "rq2_positive",
        "maturity_days",
        "n_min_stratum",
        "snapshot_date",
    }
)

ALLOWED_ROLE_KEYS = frozenset({"leader", "reviewer", "qa"})

ALLOWED_ROLE_COPY_KEYS = frozenset(
    {
        "label",
        "header_banner",
        "sim_banner",
        "mock_ribbon",
        "real_ribbon",
        "tier1_title",
        "tier2_title",
        "tier3_title",
        "case_labels",
        "step_labels",
        "decision_labels",
        "xai_tab_labels",
        "receipt_empty",
        "proven_label",
        "unproven_label",
        "not_measured_label",
        "left_col_title",
        "right_col_title",
    }
)

ALLOWED_DECISION_KEYS = frozenset({"review_normally", "escalate", "unavailable", "stop"})

ALLOWED_DATA_ORIGINS = frozenset({"illustrative_mock", "synthetic_sprint5_contract"})

ALLOWED_STEP_STATUSES = frozenset({"pass", "warn", "fail", "locked"})

ALLOWED_CASE_KEYS = frozenset(
    {
        "scenario_id",
        "data_origin",
        "decision_key",
        "failed_step",
        "trigger_field_tech",
        "trigger_field_plain",
        "refusal_summary_tech",
        "refusal_summary_plain",
        "reason_tech",
        "reason_plain",
        "receipt",
        "steps",
    }
)

ALLOWED_RECEIPT_KEYS = frozenset(
    {
        "point_usd",
        "lower_usd",
        "upper_usd",
        "uncapped_width_usd",
        "tau_width_80_usd",
        "county_tier_tech",
        "county_tier_plain",
    }
)

ALLOWED_STEP_KEYS = frozenset(
    {
        "step",
        "status",
        "short_tech",
        "short_plain",
        "what_tech",
        "what_plain",
        "why_tech",
        "why_plain",
        "qa_footer",
    }
)

ALLOWED_XAI_SECTION_KEYS = frozenset(
    {"rq1_uncertainty", "rq2_shap", "models_and_features", "human_in_the_loop"}
)

ALLOWED_XAI_SECTION_FIELDS = frozenset(
    {
        "title_tech",
        "title_plain",
        "summary_tech",
        "summary_plain",
        "chart_badge",
        "validation_metrics",
    }
)

ALLOWED_RUN_KEYS = frozenset(
    {
        "run_id",
        "label",
        "short_meta",
        "env",
        "warning_banner",
        "proven_left",
        "unproven_right",
        "metrics",
    }
)

ALLOWED_RUN_METRIC_KEYS = frozenset(
    {
        "completion_rate",
        "latency_p50_ms",
        "latency_p95_ms",
        "review_duration_p50_ms",
        "review_duration_p95_ms",
        "feedback_response_rate",
        "escalation_rate",
        "override_rate",
        "intervention_rate",
        "forbidden_accepted",
    }
)

ALLOWED_TEST_SUITE_KEYS = frozenset({"macos_latest", "colab_linux"})
ALLOWED_MACOS_SUITE_KEYS = frozenset({"env", "passed", "skipped", "failed", "breakdown"})
ALLOWED_COLAB_SUITE_KEYS = frozenset({"commit", "env", "passed", "skipped", "failed", "note"})

ALLOWED_GOVERNANCE_KEYS = frozenset(
    {"ownership", "cloud_links", "dod_items", "pending_approvals"}
)
ALLOWED_CLOUD_LINK_KEYS = frozenset({"label", "url", "tooltip"})
ALLOWED_DOD_ITEM_KEYS = frozenset({"item", "status"})
ALLOWED_DOD_STATUSES = frozenset({"pending", "technical_ready"})

# Technical jargon forbidden inside Chuyên viên (reviewer) labels and *_plain text.
BANNED_REVIEWER_TOKENS = (
    "os.fchmod",
    "provenance",
    "QA-04",
    "QA-20",
    "v1.0-pretest-freeze",
    "waterDepth",
    "county_tier",
    "tau_width_80",
    "SHAP",
    "Mondrian",
    "LightGBM",
    "GLM",
    "JSONL",
    "hash",
    "seed",
    "p50",
    "p95",
    "fail-closed",
    "synthetic_sprint5_contract",
    "illustrative_mock",
)


class ControlRoomDataError(ValueError):
    """Fail-closed error raised when the static Control Room snapshot is invalid."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"[{code}] {message}")


def _reject_json_constant(token: str) -> Any:
    raise ControlRoomDataError(
        "invalid_json_number", f"Không cho phép hằng số JSON không hữu hạn: {token}."
    )


def _require_mapping(value: Any, allowed_keys: frozenset[str], context: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ControlRoomDataError("schema_type_error", f"{context} phải là object JSON.")
    actual_keys = set(value.keys())
    unknown = sorted(actual_keys - allowed_keys)
    if unknown:
        raise ControlRoomDataError(
            "unknown_key", f"{context} chứa trường ngoài allowlist: {', '.join(unknown)}."
        )
    missing = sorted(allowed_keys - actual_keys)
    if missing:
        raise ControlRoomDataError(
            "missing_key", f"{context} thiếu trường bắt buộc: {', '.join(missing)}."
        )
    return value


def _require_non_empty_str(value: Any, context: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ControlRoomDataError("schema_string_error", f"{context} phải là chuỗi không rỗng.")
    return value


def _require_optional_str(value: Any, context: str) -> str | None:
    if value is None:
        return None
    return _require_non_empty_str(value, context)


def _require_finite_number(value: Any, context: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ControlRoomDataError("schema_number_error", f"{context} phải là số hữu hạn.")
    num = float(value)
    if not math.isfinite(num):
        raise ControlRoomDataError("schema_number_error", f"{context} không hữu hạn.")
    return num


def _require_non_negative_int(value: Any, context: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ControlRoomDataError("schema_int_error", f"{context} phải là số nguyên không âm.")
    return value


def _require_bool(value: Any, context: str) -> bool:
    if not isinstance(value, bool):
        raise ControlRoomDataError("schema_bool_error", f"{context} phải là boolean.")
    return value


def _validate_meta(raw: Any) -> dict[str, Any]:
    meta = _require_mapping(raw, ALLOWED_META_KEYS, "meta")
    return {
        "app_name": _require_non_empty_str(meta["app_name"], "meta.app_name"),
        "snapshot_version": _require_non_empty_str(meta["snapshot_version"], "meta.snapshot_version"),
        "release": _require_non_empty_str(meta["release"], "meta.release"),
        "decision_status": _require_non_empty_str(meta["decision_status"], "meta.decision_status"),
        "inference_enabled": _require_bool(meta["inference_enabled"], "meta.inference_enabled"),
        "approval_status": _require_non_empty_str(meta["approval_status"], "meta.approval_status"),
        "tau_width_80_usd_2020": _require_finite_number(
            meta["tau_width_80_usd_2020"], "meta.tau_width_80_usd_2020"
        ),
        "nominal_coverage": _require_finite_number(meta["nominal_coverage"], "meta.nominal_coverage"),
        "shap_weight": _require_finite_number(meta["shap_weight"], "meta.shap_weight"),
        "rq2_positive": _require_bool(meta["rq2_positive"], "meta.rq2_positive"),
        "maturity_days": _require_non_negative_int(meta["maturity_days"], "meta.maturity_days"),
        "n_min_stratum": _require_non_negative_int(meta["n_min_stratum"], "meta.n_min_stratum"),
        "snapshot_date": _require_non_empty_str(meta["snapshot_date"], "meta.snapshot_date"),
    }


def _validate_roles_copy(raw: Any) -> dict[str, Any]:
    roles = _require_mapping(raw, ALLOWED_ROLE_KEYS, "roles_copy")
    validated: dict[str, Any] = {}
    for role_key in ("leader", "reviewer", "qa"):
        block = _require_mapping(roles[role_key], ALLOWED_ROLE_COPY_KEYS, f"roles_copy.{role_key}")
        for field in (
            "label",
            "header_banner",
            "sim_banner",
            "mock_ribbon",
            "real_ribbon",
            "tier1_title",
            "tier2_title",
            "tier3_title",
            "receipt_empty",
            "proven_label",
            "unproven_label",
            "not_measured_label",
            "left_col_title",
            "right_col_title",
        ):
            _require_non_empty_str(block[field], f"roles_copy.{role_key}.{field}")

        for list_field, expected_len in (
            ("case_labels", 5),
            ("step_labels", 6),
            ("xai_tab_labels", 4),
        ):
            arr = block[list_field]
            if not isinstance(arr, list) or len(arr) != expected_len:
                raise ControlRoomDataError(
                    "schema_list_length",
                    f"roles_copy.{role_key}.{list_field} phải có đúng {expected_len} phần tử.",
                )
            for idx, item in enumerate(arr):
                _require_non_empty_str(item, f"roles_copy.{role_key}.{list_field}[{idx}]")

        decisions = _require_mapping(
            block["decision_labels"], ALLOWED_DECISION_KEYS, f"roles_copy.{role_key}.decision_labels"
        )
        for d_key, d_val in decisions.items():
            _require_non_empty_str(d_val, f"roles_copy.{role_key}.decision_labels.{d_key}")

        validated[role_key] = dict(block)
        validated[role_key]["decision_labels"] = dict(decisions)
    return validated


def _validate_receipt(raw: Any, data_origin: str, context: str) -> dict[str, Any] | None:
    if data_origin == "illustrative_mock":
        if raw is None:
            raise ControlRoomDataError(
                "missing_mock_receipt",
                f"{context} là illustrative_mock nhưng thiếu khối receipt.",
            )
        receipt = _require_mapping(raw, ALLOWED_RECEIPT_KEYS, f"{context}.receipt")
        point_usd = _require_finite_number(receipt["point_usd"], f"{context}.receipt.point_usd")
        lower_usd = _require_finite_number(receipt["lower_usd"], f"{context}.receipt.lower_usd")
        upper_usd = _require_finite_number(receipt["upper_usd"], f"{context}.receipt.upper_usd")
        width_usd = _require_finite_number(
            receipt["uncapped_width_usd"], f"{context}.receipt.uncapped_width_usd"
        )
        tau_usd = _require_finite_number(
            receipt["tau_width_80_usd"], f"{context}.receipt.tau_width_80_usd"
        )
        if not (0 <= lower_usd <= point_usd <= upper_usd):
            raise ControlRoomDataError(
                "invalid_receipt_bounds",
                f"{context}.receipt vi phạm thứ tự 0 <= lower <= point <= upper.",
            )
        if width_usd < 0 or tau_usd <= 0:
            raise ControlRoomDataError(
                "invalid_receipt_width",
                f"{context}.receipt có độ rộng hoặc ngưỡng tau không hợp lệ.",
            )
        return {
            "point_usd": point_usd,
            "lower_usd": lower_usd,
            "upper_usd": upper_usd,
            "uncapped_width_usd": width_usd,
            "tau_width_80_usd": tau_usd,
            "county_tier_tech": _require_non_empty_str(
                receipt["county_tier_tech"], f"{context}.receipt.county_tier_tech"
            ),
            "county_tier_plain": _require_non_empty_str(
                receipt["county_tier_plain"], f"{context}.receipt.county_tier_plain"
            ),
        }

    # synthetic_sprint5_contract must NEVER carry fake numeric receipts.
    if raw is not None:
        raise ControlRoomDataError(
            "unexpected_contract_receipt",
            f"{context} là synthetic_sprint5_contract nhưng lại chứa receipt khác null.",
        )
    return None


def _validate_walkthrough_cases(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list) or len(raw) != 5:
        raise ControlRoomDataError(
            "schema_list_length", "walkthrough_cases phải có đúng 5 kịch bản."
        )
    seen_ids: set[str] = set()
    validated: list[dict[str, Any]] = []
    for idx, item in enumerate(raw):
        ctx = f"walkthrough_cases[{idx}]"
        case = _require_mapping(item, ALLOWED_CASE_KEYS, ctx)
        scenario_id = _require_non_empty_str(case["scenario_id"], f"{ctx}.scenario_id")
        if scenario_id in seen_ids:
            raise ControlRoomDataError("duplicate_scenario_id", f"Trùng scenario_id: {scenario_id}.")
        seen_ids.add(scenario_id)

        data_origin = _require_non_empty_str(case["data_origin"], f"{ctx}.data_origin")
        if data_origin not in ALLOWED_DATA_ORIGINS:
            raise ControlRoomDataError(
                "invalid_data_origin", f"{ctx}.data_origin không hợp lệ: {data_origin}."
            )

        decision_key = _require_non_empty_str(case["decision_key"], f"{ctx}.decision_key")
        if decision_key not in ALLOWED_DECISION_KEYS:
            raise ControlRoomDataError(
                "invalid_decision_key", f"{ctx}.decision_key không hợp lệ: {decision_key}."
            )

        failed_step = case["failed_step"]
        if failed_step is not None:
            if isinstance(failed_step, bool) or not isinstance(failed_step, int) or not (1 <= failed_step <= 6):
                raise ControlRoomDataError(
                    "invalid_failed_step", f"{ctx}.failed_step phải là null hoặc số nguyên 1..6."
                )

        for field in (
            "trigger_field_tech",
            "trigger_field_plain",
            "refusal_summary_tech",
            "refusal_summary_plain",
            "reason_tech",
            "reason_plain",
        ):
            _require_non_empty_str(case[field], f"{ctx}.{field}")

        receipt = _validate_receipt(case["receipt"], data_origin, ctx)

        steps_raw = case["steps"]
        if not isinstance(steps_raw, list) or len(steps_raw) != 6:
            raise ControlRoomDataError(
                "schema_list_length", f"{ctx}.steps phải có đúng 6 bước."
            )
        steps_out: list[dict[str, Any]] = []
        for s_idx, step_raw in enumerate(steps_raw):
            s_ctx = f"{ctx}.steps[{s_idx}]"
            step = _require_mapping(step_raw, ALLOWED_STEP_KEYS, s_ctx)
            step_num = step["step"]
            if isinstance(step_num, bool) or step_num != s_idx + 1:
                raise ControlRoomDataError(
                    "invalid_step_order",
                    f"{s_ctx}.step phải đánh số liên tiếp 1..6.",
                )
            status = _require_non_empty_str(step["status"], f"{s_ctx}.status")
            if status not in ALLOWED_STEP_STATUSES:
                raise ControlRoomDataError(
                    "invalid_step_status", f"{s_ctx}.status không hợp lệ: {status}."
                )
            for field in (
                "short_tech",
                "short_plain",
                "what_tech",
                "what_plain",
                "why_tech",
                "why_plain",
                "qa_footer",
            ):
                _require_non_empty_str(step[field], f"{s_ctx}.{field}")
            steps_out.append(dict(step))

        # Fail-closed invariant: if failed_step is set, every downstream step must be locked.
        if failed_step is not None:
            for step in steps_out:
                if step["step"] == failed_step and step["status"] != "fail":
                    raise ControlRoomDataError(
                        "inconsistent_fail_step",
                        f"{ctx} đặt failed_step={failed_step} nhưng status không phải 'fail'.",
                    )
                if step["step"] > failed_step and step["status"] != "locked":
                    raise ControlRoomDataError(
                        "unlocked_downstream_step",
                        f"{ctx} có bước {step['step']} sau failed_step={failed_step} chưa bị khóa.",
                    )

        validated.append(
            {
                **{k: case[k] for k in case if k not in {"receipt", "steps"}},
                "receipt": receipt,
                "steps": steps_out,
            }
        )
    return validated


def _validate_xai_sections(raw: Any) -> dict[str, Any]:
    sections = _require_mapping(raw, ALLOWED_XAI_SECTION_KEYS, "xai_sections")
    validated: dict[str, Any] = {}
    for key in ("rq1_uncertainty", "rq2_shap", "models_and_features", "human_in_the_loop"):
        sec = _require_mapping(sections[key], ALLOWED_XAI_SECTION_FIELDS, f"xai_sections.{key}")
        for field in ("title_tech", "title_plain", "summary_tech", "summary_plain", "chart_badge"):
            _require_non_empty_str(sec[field], f"xai_sections.{key}.{field}")
        val_metrics = sec["validation_metrics"]
        if val_metrics is not None and not isinstance(val_metrics, Mapping):
            raise ControlRoomDataError(
                "invalid_validation_metrics",
                f"xai_sections.{key}.validation_metrics phải là null hoặc object.",
            )
        validated[key] = dict(sec)
    return validated


def _validate_sprint5_runs(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list) or len(raw) != 5:
        raise ControlRoomDataError(
            "schema_list_length", "sprint5_runs phải có đúng 5 mốc thời gian."
        )
    seen_ids: set[str] = set()
    validated: list[dict[str, Any]] = []
    for idx, item in enumerate(raw):
        ctx = f"sprint5_runs[{idx}]"
        run = _require_mapping(item, ALLOWED_RUN_KEYS, ctx)
        run_id = _require_non_empty_str(run["run_id"], f"{ctx}.run_id")
        if run_id in seen_ids:
            raise ControlRoomDataError("duplicate_run_id", f"Trùng run_id: {run_id}.")
        seen_ids.add(run_id)
        for field in ("label", "short_meta", "env", "proven_left", "unproven_right"):
            _require_non_empty_str(run[field], f"{ctx}.{field}")
        _require_optional_str(run["warning_banner"], f"{ctx}.warning_banner")

        metrics = _require_mapping(run["metrics"], ALLOWED_RUN_METRIC_KEYS, f"{ctx}.metrics")
        metrics_out: dict[str, Any] = {}
        for m_key, m_val in metrics.items():
            if m_val is None:
                metrics_out[m_key] = None
            elif m_key.endswith("_ms"):
                metrics_out[m_key] = _require_finite_number(m_val, f"{ctx}.metrics.{m_key}")
            else:
                metrics_out[m_key] = _require_non_empty_str(m_val, f"{ctx}.metrics.{m_key}")
        validated.append({**{k: run[k] for k in run if k != "metrics"}, "metrics": metrics_out})
    return validated


def _validate_test_suites(raw: Any) -> dict[str, Any]:
    suites = _require_mapping(raw, ALLOWED_TEST_SUITE_KEYS, "test_suites")
    mac = _require_mapping(suites["macos_latest"], ALLOWED_MACOS_SUITE_KEYS, "test_suites.macos_latest")
    colab = _require_mapping(suites["colab_linux"], ALLOWED_COLAB_SUITE_KEYS, "test_suites.colab_linux")
    return {
        "macos_latest": {
            "env": _require_non_empty_str(mac["env"], "test_suites.macos_latest.env"),
            "passed": _require_non_negative_int(mac["passed"], "test_suites.macos_latest.passed"),
            "skipped": _require_non_negative_int(mac["skipped"], "test_suites.macos_latest.skipped"),
            "failed": _require_non_negative_int(mac["failed"], "test_suites.macos_latest.failed"),
            "breakdown": _require_non_empty_str(mac["breakdown"], "test_suites.macos_latest.breakdown"),
        },
        "colab_linux": {
            "commit": _require_non_empty_str(colab["commit"], "test_suites.colab_linux.commit"),
            "env": _require_non_empty_str(colab["env"], "test_suites.colab_linux.env"),
            "passed": _require_non_negative_int(colab["passed"], "test_suites.colab_linux.passed"),
            "skipped": _require_non_negative_int(colab["skipped"], "test_suites.colab_linux.skipped"),
            "failed": _require_non_negative_int(colab["failed"], "test_suites.colab_linux.failed"),
            "note": _require_non_empty_str(colab["note"], "test_suites.colab_linux.note"),
        },
    }


def _validate_governance(raw: Any) -> dict[str, Any]:
    gov = _require_mapping(raw, ALLOWED_GOVERNANCE_KEYS, "governance")
    ownership = _require_non_empty_str(gov["ownership"], "governance.ownership")

    links_raw = gov["cloud_links"]
    if not isinstance(links_raw, list) or len(links_raw) != 2:
        raise ControlRoomDataError("schema_list_length", "governance.cloud_links phải có đúng 2 liên kết.")
    links: list[dict[str, str]] = []
    for idx, link_raw in enumerate(links_raw):
        link = _require_mapping(link_raw, ALLOWED_CLOUD_LINK_KEYS, f"governance.cloud_links[{idx}]")
        url = _require_non_empty_str(link["url"], f"governance.cloud_links[{idx}].url")
        if not url.startswith("https://"):
            raise ControlRoomDataError(
                "unsafe_url", f"governance.cloud_links[{idx}].url phải dùng HTTPS."
            )
        links.append(
            {
                "label": _require_non_empty_str(link["label"], f"governance.cloud_links[{idx}].label"),
                "url": url,
                "tooltip": _require_non_empty_str(link["tooltip"], f"governance.cloud_links[{idx}].tooltip"),
            }
        )

    dod_raw = gov["dod_items"]
    if not isinstance(dod_raw, list) or len(dod_raw) != 9:
        raise ControlRoomDataError("schema_list_length", "governance.dod_items phải có đúng 9 mục.")
    dod_items: list[dict[str, str]] = []
    for idx, dod_entry in enumerate(dod_raw):
        entry = _require_mapping(dod_entry, ALLOWED_DOD_ITEM_KEYS, f"governance.dod_items[{idx}]")
        status = _require_non_empty_str(entry["status"], f"governance.dod_items[{idx}].status")
        if status not in ALLOWED_DOD_STATUSES:
            raise ControlRoomDataError(
                "invalid_dod_status", f"governance.dod_items[{idx}].status không hợp lệ: {status}."
            )
        dod_items.append(
            {
                "item": _require_non_empty_str(entry["item"], f"governance.dod_items[{idx}].item"),
                "status": status,
            }
        )

    approvals_raw = gov["pending_approvals"]
    if not isinstance(approvals_raw, list) or not approvals_raw:
        raise ControlRoomDataError(
            "schema_list_length", "governance.pending_approvals không được rỗng."
        )
    approvals = [
        _require_non_empty_str(item, f"governance.pending_approvals[{idx}]")
        for idx, item in enumerate(approvals_raw)
    ]

    return {
        "ownership": ownership,
        "cloud_links": links,
        "dod_items": dod_items,
        "pending_approvals": approvals,
    }


def validate_snapshot(raw: Any) -> dict[str, Any]:
    """Validate an already-parsed snapshot dict against the strict allowlist schema."""
    root = _require_mapping(raw, ALLOWED_TOP_LEVEL_KEYS, "snapshot")
    return {
        "meta": _validate_meta(root["meta"]),
        "roles_copy": _validate_roles_copy(root["roles_copy"]),
        "walkthrough_cases": _validate_walkthrough_cases(root["walkthrough_cases"]),
        "xai_sections": _validate_xai_sections(root["xai_sections"]),
        "sprint5_runs": _validate_sprint5_runs(root["sprint5_runs"]),
        "test_suites": _validate_test_suites(root["test_suites"]),
        "governance": _validate_governance(root["governance"]),
    }


def load_and_validate_snapshot(path: Path | None = None) -> dict[str, Any]:
    """Load and fail-closed validate the static sanitized Control Room snapshot."""
    target = DEFAULT_SNAPSHOT_PATH if path is None else Path(path)
    if not target.is_file():
        raise ControlRoomDataError(
            "snapshot_missing", "Không tìm thấy file snapshot Control Room tĩnh."
        )
    try:
        raw_text = target.read_text(encoding="utf-8")
    except OSError as exc:
        raise ControlRoomDataError(
            "snapshot_unreadable", "Không thể đọc file snapshot Control Room."
        ) from exc

    try:
        parsed = json.loads(raw_text, parse_constant=_reject_json_constant)
    except json.JSONDecodeError as exc:
        raise ControlRoomDataError(
            "snapshot_invalid_json", f"Snapshot JSON không hợp lệ tại dòng {exc.lineno}."
        ) from exc

    return validate_snapshot(parsed)


def _fmt_metric_or_na(value: Any, suffix: str = "") -> str:
    if value is None:
        return "— Chưa đo (N/A)"
    if isinstance(value, float):
        return f"{value:,.3f}{suffix}" if value < 100 else f"{value:,.1f}{suffix}"
    return f"{value}{suffix}"


def render_gonogo_markdown(snapshot: Mapping[str, Any]) -> str:
    """Render a Go/No-Go packet summary in Markdown preserving PENDING status."""
    meta = snapshot["meta"]
    gov = snapshot["governance"]
    suites = snapshot["test_suites"]
    mac = suites["macos_latest"]
    colab = suites["colab_linux"]

    lines: list[str] = [
        f"# Blue Umbrella — Nhóm KMN · Hồ sơ Go/No-Go Sprint 5",
        "",
        f"- **Trạng thái quyết định:** `{meta['decision_status']}`",
        f"- **Release:** `{meta['release']}` | **Snapshot:** `{meta['snapshot_version']}` ({meta['snapshot_date']})",
        f"- **Suy luận tự động (Inference):** `{'ENABLED' if meta['inference_enabled'] else 'DISABLED'}` (`approval_status={meta['approval_status']}`)",
        f"- **Phân công:** {gov['ownership']}",
        f"- **Ghi chú:** Không cộng gộp số liệu giữa các đợt chạy. Không dùng số liệu minh họa (`illustrative_mock`) làm bằng chứng phê duyệt.",
        "",
        "## 1. Bảng bằng chứng tách biệt theo từng đợt chạy (Sprint 5)",
        "",
        "| Đợt chạy | Run ID | Môi trường | Đã chứng minh | Chưa chứng minh | Latency p50/p95 | Review p50/p95 | Feedback | Override | Trường cấm nhận |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for run in snapshot["sprint5_runs"]:
        m = run["metrics"]
        lat = (
            "— Chưa đo (N/A)"
            if m["latency_p50_ms"] is None and m["latency_p95_ms"] is None
            else f"{_fmt_metric_or_na(m['latency_p50_ms'], ' ms')} / {_fmt_metric_or_na(m['latency_p95_ms'], ' ms')}"
        )
        rev = (
            "— Chưa đo (N/A)"
            if m["review_duration_p50_ms"] is None and m["review_duration_p95_ms"] is None
            else f"{_fmt_metric_or_na(m['review_duration_p50_ms'], ' ms')} / {_fmt_metric_or_na(m['review_duration_p95_ms'], ' ms')}"
        )
        lines.append(
            f"| {run['label']} | `{run['run_id']}` | {run['env']} | {run['proven_left']} | {run['unproven_right']} "
            f"| {lat} | {rev} | {_fmt_metric_or_na(m['feedback_response_rate'])} | {_fmt_metric_or_na(m['override_rate'])} "
            f"| {_fmt_metric_or_na(m['forbidden_accepted'])} |"
        )

    lines.extend(
        [
            "",
            "## 2. Đối chiếu bộ kiểm thử tự động (tách theo môi trường)",
            "",
            f"- **{mac['env']}:** `{mac['passed']} passed, {mac['skipped']} skipped, {mac['failed']} failed` ({mac['breakdown']})",
            f"- **{colab['env']} (`{colab['commit']}`):** `{colab['passed']} passed, {colab['skipped']} skipped, {colab['failed']} failed` — {colab['note']}",
            "",
            "## 3. Danh mục 9 mục Definition of Done (DoD)",
            "",
            "| # | Hạng mục | Trạng thái |",
            "| --- | --- | --- |",
        ]
    )
    for idx, dod in enumerate(gov["dod_items"], start=1):
        status_label = "Sẵn sàng kỹ thuật" if dod["status"] == "technical_ready" else "PENDING OWNER/QA"
        lines.append(f"| {idx} | {dod['item']} | `{status_label}` |")

    lines.extend(
        [
            "",
            "## 4. Danh sách ô chờ ký duyệt (chưa ký)",
            "",
        ]
    )
    for item in gov["pending_approvals"]:
        lines.append(f"- [ ] {item} — Chữ ký: `__________________` | Ngày: `____-__-__`")

    lines.extend(
        [
            "",
            "---",
            f"_Xuất tự động từ `raincheck_control_room_snapshot.json` (`{meta['snapshot_version']}`). Giữ nguyên trạng thái `{meta['decision_status']}`._",
            "",
        ]
    )
    return "\n".join(lines)


def render_gonogo_html(snapshot: Mapping[str, Any]) -> str:
    """Render an A4-printable standalone HTML Go/No-Go packet preserving PENDING status."""
    esc = html.escape
    meta = snapshot["meta"]
    gov = snapshot["governance"]
    suites = snapshot["test_suites"]
    mac = suites["macos_latest"]
    colab = suites["colab_linux"]

    run_rows = []
    for run in snapshot["sprint5_runs"]:
        m = run["metrics"]
        warn_html = (
            f'<div class="warn-note">{esc(run["warning_banner"])}</div>'
            if run["warning_banner"]
            else ""
        )
        lat = (
            "— Chưa đo (N/A)"
            if m["latency_p50_ms"] is None and m["latency_p95_ms"] is None
            else f"{_fmt_metric_or_na(m['latency_p50_ms'], ' ms')} / {_fmt_metric_or_na(m['latency_p95_ms'], ' ms')}"
        )
        run_rows.append(
            "<tr>"
            f"<td><strong>{esc(run['label'])}</strong><br><span class='mono'>{esc(run['run_id'])}</span>{warn_html}</td>"
            f"<td>{esc(run['env'])}</td>"
            f"<td>{esc(run['proven_left'])}</td>"
            f"<td>{esc(run['unproven_right'])}</td>"
            f"<td class='mono'>{esc(lat)}</td>"
            f"<td class='mono'>{esc(_fmt_metric_or_na(m['forbidden_accepted']))}</td>"
            "</tr>"
        )

    dod_rows = []
    for idx, dod in enumerate(gov["dod_items"], start=1):
        cls = "tag-tech" if dod["status"] == "technical_ready" else "tag-pending"
        label = "Sẵn sàng kỹ thuật" if dod["status"] == "technical_ready" else "PENDING OWNER/QA"
        dod_rows.append(
            f"<tr><td class='mono'>{idx}</td><td>{esc(dod['item'])}</td>"
            f"<td><span class='tag {cls}'>{esc(label)}</span></td></tr>"
        )

    sign_rows = []
    for item in gov["pending_approvals"]:
        sign_rows.append(
            f"<tr><td>{esc(item)}</td><td class='sig-cell'>Ký tên / Ngày: ______________________</td></tr>"
        )

    return f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<title>Blue Umbrella — Nhóm KMN · Go/No-Go Packet — {esc(meta['release'])}</title>
<style>
  @page {{ size: A4; margin: 14mm; }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 20px;
    background: #F5F6F2;
    color: #12263A;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    font-size: 12px;
    line-height: 1.45;
    font-variant-numeric: tabular-nums;
  }}
  .page {{
    max-width: 210mm;
    margin: 0 auto;
    background: #FFFFFF;
    border: 1px solid #12263A;
    padding: 18px 20px;
  }}
  .header {{
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    border-bottom: 2px solid #12263A;
    padding-bottom: 10px;
    margin-bottom: 14px;
    gap: 12px;
  }}
  h1 {{ margin: 0; font-size: 18px; letter-spacing: -0.01em; }}
  h2 {{
    margin: 16px 0 6px 0;
    font-size: 13px;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: #145A75;
    border-bottom: 1px solid #12263A;
    padding-bottom: 3px;
  }}
  .status-badge {{
    border: 1px solid #12263A;
    background: #FFF6E0;
    color: #12263A;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 11px;
    font-weight: 700;
    padding: 5px 8px;
    white-space: nowrap;
  }}
  .meta-grid {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 8px;
    margin-bottom: 12px;
  }}
  .meta-box {{
    border: 1px solid #12263A;
    padding: 6px 8px;
    background: #F5F6F2;
  }}
  .meta-k {{ font-size: 10px; text-transform: uppercase; color: #145A75; font-weight: 700; }}
  .meta-v {{ font-size: 12px; font-weight: 600; margin-top: 2px; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 4px; font-size: 11px; }}
  th, td {{ border: 1px solid #12263A; padding: 5px 6px; text-align: left; vertical-align: top; }}
  th {{ background: #12263A; color: #F5F6F2; font-weight: 600; }}
  .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 10.5px; }}
  .warn-note {{
    margin-top: 4px;
    padding: 3px 5px;
    border: 1px dashed #B87A14;
    background: #FFF6E0;
    font-size: 10px;
  }}
  .tag {{ display: inline-block; padding: 2px 6px; border: 1px solid #12263A; font-size: 10px; font-weight: 700; white-space: nowrap; }}
  .tag-tech {{ background: #E6F0F4; color: #145A75; }}
  .tag-pending {{ background: #FFF6E0; color: #12263A; border-style: dashed; }}
  .sig-cell {{ width: 210px; white-space: nowrap; font-family: ui-monospace, monospace; font-size: 10px; }}
  .footer {{
    margin-top: 14px;
    padding-top: 8px;
    border-top: 1px solid #12263A;
    font-size: 10px;
    color: #12263A;
    display: flex;
    justify-content: space-between;
  }}
  @media print {{
    body {{ background: #FFFFFF; padding: 0; }}
    .page {{ border: none; padding: 0; max-width: none; }}
  }}
</style>
</head>
<body>
<div class="page">
  <div class="header">
    <div>
      <h1>{esc(meta['app_name'])} — Nhóm KMN · Hồ sơ Go/No-Go (In chuẩn A4)</h1>
      <div class="mono">Release: {esc(meta['release'])} · Snapshot: {esc(meta['snapshot_version'])} · Ngày: {esc(meta['snapshot_date'])}</div>
    </div>
    <div class="status-badge">{esc(meta['decision_status'])}</div>
  </div>

  <div class="meta-grid">
    <div class="meta-box">
      <div class="meta-k">Trạng thái suy luận</div>
      <div class="meta-v mono">inference={'enabled' if meta['inference_enabled'] else 'disabled'} ({esc(meta['approval_status'])})</div>
    </div>
    <div class="meta-box">
      <div class="meta-k">Quyết định khoa học</div>
      <div class="meta-v mono">SHAP w={meta['shap_weight']:.1f} · tau≈${meta['tau_width_80_usd_2020']:,.0f}</div>
    </div>
    <div class="meta-box">
      <div class="meta-k">Phân công Sprint 5</div>
      <div class="meta-v">{esc(gov['ownership'])}</div>
    </div>
  </div>

  <h2>1. Bằng chứng từng đợt chạy (Không cộng gộp)</h2>
  <table>
    <thead>
      <tr>
        <th>Đợt / Run ID</th>
        <th>Môi trường</th>
        <th>Đã chứng minh</th>
        <th>Chưa chứng minh</th>
        <th>Latency p50/p95</th>
        <th>Trường cấm</th>
      </tr>
    </thead>
    <tbody>{''.join(run_rows)}</tbody>
  </table>

  <h2>2. Đối chiếu bộ kiểm thử tự động</h2>
  <table>
    <tbody>
      <tr>
        <td><strong>{esc(mac['env'])}</strong></td>
        <td class="mono">{mac['passed']} passed, {mac['skipped']} skipped, {mac['failed']} failed</td>
        <td>{esc(mac['breakdown'])}</td>
      </tr>
      <tr>
        <td><strong>{esc(colab['env'])}</strong> (<span class="mono">{esc(colab['commit'])}</span>)</td>
        <td class="mono">{colab['passed']} passed, {colab['skipped']} skipped, {colab['failed']} failed</td>
        <td>{esc(colab['note'])}</td>
      </tr>
    </tbody>
  </table>

  <h2>3. Danh mục 9 mục Definition of Done (DoD)</h2>
  <table>
    <thead><tr><th>#</th><th>Hạng mục</th><th>Trạng thái</th></tr></thead>
    <tbody>{''.join(dod_rows)}</tbody>
  </table>

  <h2>4. Danh sách ô chờ ký duyệt (chưa ký)</h2>
  <table>
    <tbody>{''.join(sign_rows)}</tbody>
  </table>

  <div class="footer">
    <span>Không chứa dữ liệu cá nhân, raw JSONL hoặc kết quả từ tập lockbox.</span>
    <span class="mono">{esc(meta['decision_status'])}</span>
  </div>
</div>
</body>
</html>
"""
