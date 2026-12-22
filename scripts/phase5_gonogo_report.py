"""Render a pending Go/No-Go review report from validated replay metrics only."""

from __future__ import annotations

import math
import os
import stat
from pathlib import Path
from typing import Any

from scripts.phase5_file_perms import restrict_private_file
from scripts.phase5_operational_metrics import MetricsInputError, aggregate_operational_metrics


REPORT_FILENAME = "go_no_go_report.md"
_OUTPUT_STATUSES = (
    "accepted_for_review", "invalid_input", "research_output_unavailable", "processing_error",
)


class ReportGenerationError(RuntimeError):
    """Safe report failure without filesystem or payload details."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def generate_gonogo_report(run_dir: str | Path) -> dict[str, str]:
    """Validate, render, and exclusively create one report in a replay run.

    The caller supplies only a run directory. Metrics and every rendered value
    are sourced from the aggregator, which validates the run's allowlisted files.
    """
    directory = Path(run_dir).absolute()
    try:
        metrics = aggregate_operational_metrics(directory)
    except MetricsInputError:
        raise ReportGenerationError("report_audit_integrity_failed") from None
    except Exception:
        raise ReportGenerationError("report_audit_integrity_failed") from None
    markdown = _render(metrics)
    path = directory / REPORT_FILENAME
    _write_exclusive(path, directory, markdown.encode("utf-8"))
    return {
        "run_id": metrics["run_id"],
        "report_path": str(path),
        "report_status": "pending_owner_qa_decision",
    }


def _render(metrics: dict[str, Any]) -> str:
    run_id = metrics["run_id"]
    partial = metrics["run_status"] == "partial"
    availability = metrics["availability"]
    usefulness = metrics["usefulness"]
    provenance = metrics["provenance"]
    lines = [
        "# S5.4 Operational Go/No-Go Review",
        "",
        "> **PENDING OWNER/QA DECISION** — this report presents operational observations only. It does not make a Go/No-Go decision.",
        "",
        "This is a synthetic developer-preview report, not an official pilot result or model-performance evaluation.",
    ]
    if partial:
        lines.extend(["", "**PARTIAL RUN:** replay stopped early. Values below describe only validated records from this partial run."])

    lines.extend([
        "",
        "## 1. Run information",
        "",
        f"- Run ID: `{run_id}`",
        f"- Mode: `{metrics['run_mode']}`",
        f"- Run status: **{metrics['run_status']}**",
        f"- Schema version: `{provenance['schema_version']}`",
        f"- Configured model version: `{provenance['model_version']}`",
        f"- Config version: `{provenance['config_version']}`",
        f"- Scheduled / attempted: {availability['scheduled_count']['value']} / {availability['attempted_count']['value']}",
        "- Inference: **disabled**; no model used",
        "- Approval: **pending**",
        "",
        "## 2. Operational availability",
        "",
        f"- Completion rate: {_format_metric(availability['completion_rate'])}",
        "  - Definition: logged terminal cases excluding `processing_error` / scheduled cases; this is operational completion, not acceptance or model success.",
        f"- Attempt completion rate: {_format_metric(availability['attempt_completion_rate'])}",
        f"- Scheduled / attempted / terminal / logged / remaining: {_format_metric(availability['scheduled_count'])} / {_format_metric(availability['attempted_count'])} / {_format_metric(availability['terminal_response_count'])} / {_format_metric(availability['logged_count'])} / {_format_metric(availability['remaining_count'])}",
        "- Output status distribution:",
    ])
    for status in _OUTPUT_STATUSES:
        item = availability["output_status_distribution"][status]
        lines.append(f"  - `{status}`: {_format_metric(item)}")
    lines.extend([
        "- Error counts/rates by safe code:",
    ])
    if availability["error_counts_by_code"]:
        for code, item in sorted(availability["error_counts_by_code"].items()):
            lines.append(f"  - `{code}` ({item['category']}): {_format_metric(item, show_rate=True)}")
    else:
        lines.append("  - N/A — no error codes recorded.")
    lines.extend([
        f"- Service-call latency p50: {_format_metric(availability['latency_p50'])}",
        f"- Service-call latency p95: {_format_metric(availability['latency_p95'])}",
        f"- Operator intervention count (official): {_format_metric(availability['operator_intervention_count'])}",
        f"- Operator intervention count (observed subset): {_format_metric(availability['operator_intervention_observed_count'])}",
        f"- Operator intervention rate: {_format_metric(availability['operator_intervention_rate'])}",
        f"- Intervention tracking coverage: {_format_metric(availability['operator_intervention_tracking_completeness'])}",
        "  - Rate unit: intervention events per attempted case; official count/rate require complete tracking for every attempted case.",
        "",
        "## 3. Operational usefulness",
        "",
        f"- Review duration p50: {_format_metric(usefulness['review_duration_p50'])}",
        f"- Review duration p95: {_format_metric(usefulness['review_duration_p95'])}",
        "  - Review duration measures from Start review timer to reviewer confirmation; it excludes case preview time and is not total review time.",
        f"- Understandability feedback distribution: {_format_distribution(usefulness['understandability_feedback_distribution'])}",
        f"- Feedback response rate: {_format_metric(usefulness['feedback_response_rate'])}",
        f"- Escalation rate: {_format_metric(usefulness['escalation_rate'])}",
        f"- Override rate: {_format_metric(usefulness['override_rate'])}",
        f"- Reason-code distribution: {_format_distribution(usefulness['reason_code_distribution'])}",
        f"- Missing reason count: {_format_metric(usefulness['missing_reason_count'])}",
        "- Missing feedback is reported as unavailable/not received; it is not treated as negative feedback.",
        "",
        "## 4. Safety evidence",
        "",
        "- Audit integrity: **validated by the S5.4 aggregator for the allowlisted files in this replay run**.",
        "- Provenance: canonical frozen schema/model/config; `artifact_verified=false`, `inference_called=false`, `model_version_used=null`.",
        "- Privacy: report values come from validated status, safe error/reason enums, counts, durations, and canonical provenance. No payload, notes, features, PII, or prediction values are rendered.",
        "- Run isolation: report is stored under this replay run directory; runtime S5.3 log is not read.",
        "- Fail-closed behavior: malformed, partial, duplicate, uncorrelated, or inconsistent audit inputs prevent report creation.",
        "- Kim Ngân's QA audit is **not asserted as passed** by this report.",
        "",
        "## 5. Model performance",
        "",
        "These are model-performance metrics and remain separate from operational metrics:",
    ])
    model_labels = {
        "coverage": "Coverage",
        "calibration": "Calibration",
        "prediction_error": "Prediction error",
        "risk_coverage": "Risk-coverage",
    }
    for key, label in model_labels.items():
        lines.append(f"- {label}: **not measured — inference disabled**.")
    lines.extend([
        "",
        "## 6. Go/No-Go decision",
        "",
        "**PENDING OWNER/QA DECISION.** No acceptance thresholds are defined here, and this generator does not decide Go or No-Go.",
        "",
        "Developer-preview observations are not official replay or pilot results.",
        "",
        "## 7. Outstanding dependencies",
        "",
        "- Official synthetic QA dataset and validation from Kim Ngân.",
        "- Approved synthetic pilot case-ID convention.",
        "- Privacy/security checklist.",
        "- Reviewer feedback collection and owner-approved understandability scale.",
        "- QA audit of replay event logs; not completed or asserted here.",
        "- Owner-approved operational acceptance thresholds.",
        "- Owner/QA approval gates for any future scope change; inference remains disabled in this preview.",
        "",
    ])
    return "\n".join(lines)


def _format_metric(metric: dict[str, Any], *, show_rate: bool = False) -> str:
    value = metric.get("value")
    if value is None:
        formatted = "N/A (not measured)"
    elif isinstance(value, bool):
        formatted = "yes" if value else "no"
    elif isinstance(value, (int, float)):
        if isinstance(value, float) and not math.isfinite(value):
            formatted = "N/A (not measured)"
        elif metric.get("unit") == "ratio":
            formatted = f"{value:.4f} ({value:.1%})"
        else:
            formatted = f"{value:.3f}" if isinstance(value, float) else str(value)
    else:
        formatted = "N/A (not measured)"
    unit = metric.get("unit")
    if unit and unit != "ratio" and value is not None:
        formatted += f" {unit}"
    if show_rate and value is not None:
        rate = metric.get("rate")
        formatted += f"; rate {rate:.4f} ({rate:.1%})" if isinstance(rate, (int, float)) and math.isfinite(rate) else "; rate N/A"
    denominator = metric.get("denominator")
    numerator = metric.get("numerator")
    if denominator is not None:
        formatted += f"; n={numerator}/{denominator}"
    formatted += f"; sample={metric.get('sample_count', 0)}, missing={metric.get('missing_count', 0)}, availability={metric.get('availability', 'not_measured')}"
    return formatted


def _format_distribution(metric: dict[str, Any]) -> str:
    value = metric.get("value")
    if not isinstance(value, dict) or not value:
        display = "N/A (not measured)"
    else:
        display = ", ".join(f"`{key}`: {value[key]}" for key in sorted(value))
    return (
        f"{display}; sample={metric.get('sample_count', 0)}, missing={metric.get('missing_count', 0)}, "
        f"availability={metric.get('availability', 'not_measured')}"
    )


def _write_exclusive(path: Path, trusted_root: Path, data: bytes) -> None:
    directory = path.parent.absolute()
    root = trusted_root.absolute()
    try:
        if directory != root:
            raise ReportGenerationError("report_path_rejected")
    except ValueError:
        raise ReportGenerationError("report_path_rejected") from None
    current = Path(directory.anchor)
    for part in directory.parts[1:]:
        current = current / part
        try:
            info = os.lstat(current)
        except OSError:
            raise ReportGenerationError("report_path_unavailable") from None
        if stat.S_ISLNK(info.st_mode):
            raise ReportGenerationError("report_symlink_rejected")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags, 0o600)
    except FileExistsError:
        raise ReportGenerationError("report_already_exists") from None
    except OSError:
        raise ReportGenerationError("report_file_create_failed") from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ReportGenerationError("report_file_rejected")
        restrict_private_file(fd, path)
        offset = 0
        while offset < len(data):
            written = os.write(fd, data[offset:])
            if written <= 0:
                raise ReportGenerationError("report_write_failed")
            offset += written
        os.fsync(fd)
    except ReportGenerationError:
        raise
    except OSError:
        raise ReportGenerationError("report_write_failed") from None
    finally:
        os.close(fd)
