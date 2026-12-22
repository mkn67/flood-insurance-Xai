"""Fail-closed operational metrics for one isolated synthetic replay run.

Only the five S5.4 run files are read. Results describe developer-preview
operations and never model performance. No acceptance thresholds are defined.
"""

from __future__ import annotations

import json
import math
import os
import re
import stat
import uuid
from collections import Counter
from pathlib import Path
from typing import Any

from scripts.phase5_file_perms import is_private_dir, is_private_file
from scripts.phase5_pilot_contract import SCHEMA_VERSION
from scripts.phase5_pilot_review import SAFE_CASE_ID, SAFE_REVIEWER_ID, SAFE_RUN_ID
from scripts.phase5_pilot_review_log import ReviewerActionEventLogger, ReviewerActionLogError
from scripts.phase5_pilot_service import KNOWN_ERROR_CODES, OUTPUT_STATUSES, JsonlEventLog
from scripts.phase5_pilot_wrapper import FROZEN_CONFIG_VERSION, FROZEN_MODEL_VERSION
from scripts.phase5_pilot_replay import _REPLAY_ERROR_CODES
from scripts.phase5_replay_observations import (
    OBSERVATION_FILENAME,
    OPERATOR_OBSERVATION_FILENAME,
    OperatorObservationRecorder,
    ReplayObservationRecorder,
    ObservationError,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPLAY_ROOT = PROJECT_ROOT / "output" / "phase5_replay"
_RUN_FILES = frozenset({
    "run_manifest.json", "events.jsonl", "case_attempts.jsonl", "run_summary.json",
    OBSERVATION_FILENAME, OPERATOR_OBSERVATION_FILENAME,
})
_MANIFEST_KEYS = {
    "run_id", "run_mode", "schema_version", "model_version", "model_version_used", "config_version",
    "approval_status", "inference_enabled", "artifact_verified", "inference_called", "scheduled_count",
    "created_at_utc",
}
_SUMMARY_KEYS = {
    "run_id", "run_status", "scheduled_count", "attempted_count", "terminal_response_count", "logged_count",
    "processing_error_count", "remaining_count", "output_status_counts", "error_counts", "stop_error_code",
    "provenance", "finished_at_utc",
}
_ATTEMPT_KEYS = {
    "pilot_run_id", "pilot_case_id", "event_id", "output_status", "validation_status", "error_codes",
    "service_call_duration_ms", "attempt_outcome", "provenance",
}
_ATTEMPT_OUTCOMES = frozenset({"logged", "audit_failure", "response_rejected", "service_exception"})
_VALIDATION_CODES = frozenset({
    "invalid_envelope_type", "missing_required_field", "invalid_type", "null_not_allowed", "empty_string",
    "invalid_format", "out_of_domain", "unsupported_value", "non_finite_number", "unknown_field",
    "forbidden_field", "forbidden_target_field", "forbidden_split_field", "forbidden_cpi_field",
    "forbidden_payment_field", "forbidden_payment_reason_field", "forbidden_routing_metadata",
    "misplaced_routing_metadata", "sensitive_field_forbidden", "unsupported_schema_version",
    "unsupported_data_source", "invalid_county_fips", "feature_incomplete",
})
_GATING_CODES = frozenset({
    "manifest_unavailable", "inference_input_incomplete", "inference_not_approved", "artifact_missing",
    "artifact_verification_failed", "manifest_invalid", "manifest_version_invalid", "manifest_release_invalid",
    "manifest_artifact_version_invalid", "manifest_approval_gate_invalid", "manifest_policy_invalid",
    "manifest_shap_policy_invalid", "manifest_artifacts_invalid", "manifest_path_not_allowlisted",
    "manifest_hash_not_pinned", "artifact_hash_mismatch", "artifact_path_not_allowed",
})


class MetricsInputError(RuntimeError):
    """Safe failure; contains only a fixed error code."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def aggregate_operational_metrics(run_dir: str | Path) -> dict[str, Any]:
    """Validate an allowlisted replay directory and return operational metrics."""
    directory = Path(run_dir).absolute()
    run_id = directory.name
    _validate_run_directory(directory, run_id)
    manifest = _read_json(directory / "run_manifest.json")
    summary = _read_json(directory / "run_summary.json")
    attempts = _read_jsonl(directory / "case_attempts.jsonl")
    audit_log = JsonlEventLog(directory / "events.jsonl", trusted_root=directory)
    try:
        events = ReviewerActionEventLogger(audit_log)._read_events()
    except Exception:
        raise MetricsInputError("metrics_audit_log_invalid") from None
    try:
        observations = ReplayObservationRecorder(directory)._read_observations()
    except Exception:
        raise MetricsInputError("metrics_observation_log_invalid") from None
    try:
        operator_observations = OperatorObservationRecorder(directory).read_events()
    except Exception:
        raise MetricsInputError("metrics_operator_observation_log_invalid") from None
    observation_path = directory / OBSERVATION_FILENAME
    try:
        observation_info = os.lstat(observation_path)
    except FileNotFoundError:
        observation_info = None
    except OSError:
        raise MetricsInputError("metrics_path_unavailable") from None
    if observation_info is not None and observation_info.st_size == 0:
        raise MetricsInputError("metrics_observation_log_partial")

    _validate_manifest(manifest, run_id)
    _validate_summary(summary, run_id)
    _validate_attempts(attempts, run_id)
    _validate_events_and_observations(events, observations, run_id)
    _validate_operator_observations(events, operator_observations, run_id)
    _validate_cross_file_invariants(manifest, summary, attempts, events, observations, operator_observations, run_id)
    return _calculate(run_id, manifest, summary, attempts, events, observations, operator_observations)


def _validate_run_directory(directory: Path, run_id: str) -> None:
    if SAFE_RUN_ID.fullmatch(run_id) is None:
        raise MetricsInputError("metrics_run_id_invalid")
    root = REPLAY_ROOT.absolute()
    try:
        relative = directory.relative_to(root)
    except ValueError:
        raise MetricsInputError("metrics_path_outside_replay_root") from None
    if len(relative.parts) != 1:
        raise MetricsInputError("metrics_path_outside_replay_root")
    current = Path(directory.anchor)
    for part in directory.parts[1:]:
        current = current / part
        try:
            info = os.lstat(current)
        except OSError:
            raise MetricsInputError("metrics_path_unavailable") from None
        if stat.S_ISLNK(info.st_mode):
            raise MetricsInputError("metrics_symlink_rejected")
        if not stat.S_ISDIR(info.st_mode):
            raise MetricsInputError("metrics_path_rejected")
    try:
        info = os.lstat(directory)
    except OSError:
        raise MetricsInputError("metrics_path_unavailable") from None
    if not stat.S_ISDIR(info.st_mode) or not is_private_dir(directory, info.st_mode):
        raise MetricsInputError("metrics_run_directory_rejected")


def _read_bytes(path: Path, *, missing_ok: bool = False) -> bytes:
    if path.name not in _RUN_FILES:
        raise MetricsInputError("metrics_file_not_allowlisted")
    current = Path(path.anchor)
    for part in path.parent.parts[1:]:
        current = current / part
        try:
            info = os.lstat(current)
        except OSError:
            raise MetricsInputError("metrics_path_unavailable") from None
        if stat.S_ISLNK(info.st_mode):
            raise MetricsInputError("metrics_symlink_rejected")
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        if missing_ok:
            return b""
        raise MetricsInputError("metrics_file_missing") from None
    except OSError:
        raise MetricsInputError("metrics_path_unavailable") from None
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise MetricsInputError("metrics_file_rejected")
    if not is_private_file(path, info.st_mode):
        raise MetricsInputError("metrics_file_permissions_invalid")
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except OSError:
        raise MetricsInputError("metrics_file_unreadable") from None
    try:
        opened = os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1 or not is_private_file(path, opened.st_mode):
            raise MetricsInputError("metrics_file_rejected")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            return stream.read()
    except MetricsInputError:
        raise
    except OSError:
        raise MetricsInputError("metrics_file_unreadable") from None
    finally:
        os.close(fd)


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(_read_bytes(path), parse_constant=lambda _value: (_ for _ in ()).throw(ValueError()))
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
        raise MetricsInputError("metrics_json_malformed") from None
    if not isinstance(value, dict):
        raise MetricsInputError("metrics_json_malformed")
    return value


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    data = _read_bytes(path)
    if data and not data.endswith(b"\n"):
        raise MetricsInputError("metrics_jsonl_partial")
    rows: list[dict[str, Any]] = []
    try:
        for line in data.splitlines():
            value = json.loads(line, parse_constant=lambda _value: (_ for _ in ()).throw(ValueError()))
            if not isinstance(value, dict):
                raise ValueError
            rows.append(value)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
        raise MetricsInputError("metrics_jsonl_malformed") from None
    return rows


def _valid_uuid(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return str(uuid.UUID(value)) == value
    except (ValueError, AttributeError):
        return False


def _valid_utc(value: Any) -> bool:
    if not isinstance(value, str) or not value.endswith("Z"):
        return False
    from datetime import datetime, timezone
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        return False
    return parsed.tzinfo == timezone.utc


def _canonical_summary_provenance(value: Any) -> bool:
    return isinstance(value, dict) and set(value) == {
        "schema_version", "model_version", "model_version_used", "config_version", "artifact_verified", "inference_called",
    } and value == {
        "schema_version": SCHEMA_VERSION,
        "model_version": FROZEN_MODEL_VERSION,
        "model_version_used": None,
        "config_version": FROZEN_CONFIG_VERSION,
        "artifact_verified": False,
        "inference_called": False,
    }


def _validate_manifest(manifest: dict[str, Any], run_id: str) -> None:
    scheduled = manifest.get("scheduled_count")
    if set(manifest) != _MANIFEST_KEYS or (
        manifest.get("run_id") != run_id
        or manifest.get("run_mode") != "developer_preview"
        or manifest.get("schema_version") != SCHEMA_VERSION
        or manifest.get("model_version") != FROZEN_MODEL_VERSION
        or manifest.get("model_version_used") is not None
        or manifest.get("config_version") != FROZEN_CONFIG_VERSION
        or manifest.get("approval_status") != "pending"
        or manifest.get("inference_enabled") is not False
        or manifest.get("artifact_verified") is not False
        or manifest.get("inference_called") is not False
        or isinstance(scheduled, bool) or not isinstance(scheduled, int) or not 1 <= scheduled <= 20
        or not _valid_utc(manifest.get("created_at_utc"))
    ):
        raise MetricsInputError("metrics_manifest_invalid")


def _validate_summary(summary: dict[str, Any], run_id: str) -> None:
    counters = ("scheduled_count", "attempted_count", "terminal_response_count", "logged_count", "processing_error_count", "remaining_count")
    if set(summary) != _SUMMARY_KEYS or summary.get("run_id") != run_id:
        raise MetricsInputError("metrics_summary_invalid")
    if not isinstance(summary.get("run_status"), str) or summary.get("run_status") not in {"completed", "stopped_early"}:
        raise MetricsInputError("metrics_summary_invalid")
    for key in counters:
        value = summary.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise MetricsInputError("metrics_counter_invalid")
    if not _canonical_summary_provenance(summary.get("provenance")) or not _valid_utc(summary.get("finished_at_utc")):
        raise MetricsInputError("metrics_provenance_invalid")
    if summary.get("stop_error_code") is not None and (
        not isinstance(summary["stop_error_code"], str)
        or summary["stop_error_code"] not in KNOWN_ERROR_CODES | _REPLAY_ERROR_CODES
    ):
        raise MetricsInputError("metrics_error_code_invalid")
    for field in ("output_status_counts", "error_counts"):
        values = summary.get(field)
        if not isinstance(values, dict) or any(
            not isinstance(key, str) or isinstance(value, bool) or not isinstance(value, int) or value < 0
            for key, value in values.items()
        ):
            raise MetricsInputError("metrics_summary_invalid")
    if any(key not in OUTPUT_STATUSES for key in summary["output_status_counts"]):
        raise MetricsInputError("metrics_summary_invalid")
    if any(key not in KNOWN_ERROR_CODES | _REPLAY_ERROR_CODES for key in summary["error_counts"]):
        raise MetricsInputError("metrics_error_code_invalid")


def _validate_attempts(attempts: list[dict[str, Any]], run_id: str) -> None:
    ids: set[str] = set()
    cases: set[str] = set()
    for item in attempts:
        if set(item) != _ATTEMPT_KEYS:
            raise MetricsInputError("metrics_attempt_invalid")
        case_id, item_run = item.get("pilot_case_id"), item.get("pilot_run_id")
        if not isinstance(case_id, str) or SAFE_CASE_ID.fullmatch(case_id) is None or item_run != run_id:
            raise MetricsInputError("metrics_attempt_correlation_invalid")
        if case_id in cases:
            raise MetricsInputError("metrics_duplicate_case_id")
        cases.add(case_id)
        event_id = item.get("event_id")
        if event_id is not None:
            if not _valid_uuid(event_id) or event_id in ids:
                raise MetricsInputError("metrics_duplicate_or_invalid_event_id")
            ids.add(event_id)
        status, validation_status = item.get("output_status"), item.get("validation_status")
        if (
            not isinstance(status, str) or status not in OUTPUT_STATUSES
            or not isinstance(validation_status, str) or validation_status not in {"valid", "invalid"}
        ):
            raise MetricsInputError("metrics_attempt_invalid")
        if (status == "invalid_input") != (validation_status == "invalid"):
            raise MetricsInputError("metrics_attempt_status_mismatch")
        if status == "accepted_for_review":
            raise MetricsInputError("metrics_unexpected_inference_output")
        if not isinstance(item.get("attempt_outcome"), str) or item.get("attempt_outcome") not in _ATTEMPT_OUTCOMES:
            raise MetricsInputError("metrics_attempt_invalid")
        codes = item.get("error_codes")
        if not isinstance(codes, list) or any(not isinstance(code, str) or code not in KNOWN_ERROR_CODES | _REPLAY_ERROR_CODES for code in codes):
            raise MetricsInputError("metrics_error_code_invalid")
        if len(codes) != len(set(codes)):
            raise MetricsInputError("metrics_error_code_duplicate")
        duration = item.get("service_call_duration_ms")
        if duration is not None and (
            isinstance(duration, bool) or not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration < 0
        ):
            raise MetricsInputError("metrics_latency_invalid")
        provenance = item.get("provenance")
        if not isinstance(provenance, dict) or set(provenance) != {
            "schema_version", "model_version", "model_version_used", "config_version", "artifact_verified", "inference_called",
        } or provenance != {
            "schema_version": SCHEMA_VERSION, "model_version": FROZEN_MODEL_VERSION, "model_version_used": None,
            "config_version": FROZEN_CONFIG_VERSION, "artifact_verified": False, "inference_called": False,
        }:
            raise MetricsInputError("metrics_provenance_invalid")


def _validate_events_and_observations(events: list[dict[str, Any]], observations: list[dict[str, Any]], run_id: str) -> None:
    event_ids: set[str] = set()
    case_events: dict[str, dict[str, Any]] = {}
    review_events: dict[str, dict[str, Any]] = {}
    for event in events:
        event_id = event.get("event_id")
        if not _valid_uuid(event_id) or event_id in event_ids:
            raise MetricsInputError("metrics_duplicate_or_invalid_event_id")
        event_ids.add(event_id)
        if event.get("event_type") == "case_processed":
            if event.get("pilot_run_id") != run_id or not isinstance(event.get("pilot_case_id"), str):
                raise MetricsInputError("metrics_event_correlation_invalid")
            codes = event.get("error_codes")
            if (
                event.get("output_status") == "accepted_for_review"
                or event.get("artifact_verified") is not False
                or event.get("inference_called") is not False
                or event.get("model_version_used") is not None
                or not isinstance(codes, list)
                or any(not isinstance(code, str) or code not in KNOWN_ERROR_CODES for code in codes)
                or len(codes) != len(set(codes))
            ):
                raise MetricsInputError("metrics_event_provenance_or_code_invalid")
            if event["pilot_case_id"] in case_events:
                raise MetricsInputError("metrics_duplicate_case_event")
            case_events[event["pilot_case_id"]] = event
        elif event.get("event_type") == "reviewer_action_recorded":
            if event.get("pilot_run_id") != run_id:
                raise MetricsInputError("metrics_event_correlation_invalid")
            if (
                event.get("artifact_verified") is not False
                or event.get("inference_called") is not False
                or event.get("model_version_used") is not None
            ):
                raise MetricsInputError("metrics_event_provenance_or_code_invalid")
            review_events[event_id] = event
        else:
            raise MetricsInputError("metrics_event_invalid")
    for review in review_events.values():
        source = next((event for event in case_events.values() if event.get("event_id") == review.get("source_event_id")), None)
        if source is None or (
            review.get("pilot_case_id") != source.get("pilot_case_id")
            or review.get("pilot_run_id") != source.get("pilot_run_id")
            or review.get("validation_status") != source.get("validation_status")
            or review.get("output_status") != source.get("output_status")
            or review.get("schema_version") != source.get("schema_version")
            or review.get("model_version") != source.get("model_version")
            or review.get("model_version_used") != source.get("model_version_used")
            or review.get("config_version") != source.get("config_version")
            or review.get("artifact_verified") is not source.get("artifact_verified")
            or review.get("inference_called") is not source.get("inference_called")
            or review.get("verified_artifact_hashes") != source.get("verified_artifact_hashes")
        ):
            raise MetricsInputError("metrics_review_event_mismatch")
    for row in observations:
        source = case_events.get(row["pilot_case_id"])
        review = review_events.get(row["reviewer_event_id"])
        if (
            row["pilot_run_id"] != run_id
            or source is None or review is None
            or source.get("event_id") != row["source_event_id"]
            or review.get("source_event_id") != row["source_event_id"]
            or review.get("pilot_case_id") != row["pilot_case_id"]
            or review.get("reviewer_id") != row["reviewer_id"]
        ):
            raise MetricsInputError("metrics_observation_correlation_invalid")


def _validate_cross_file_invariants(
    manifest: dict[str, Any], summary: dict[str, Any], attempts: list[dict[str, Any]],
    events: list[dict[str, Any]], observations: list[dict[str, Any]], operator_observations: list[dict[str, Any]], run_id: str,
) -> None:
    scheduled, attempted = summary["scheduled_count"], summary["attempted_count"]
    if (
        manifest["scheduled_count"] != scheduled
        or attempted != len(attempts)
        or scheduled != attempted + summary["remaining_count"]
        or summary["terminal_response_count"] > attempted
        or summary["logged_count"] > attempted
        or summary["processing_error_count"] > attempted
    ):
        raise MetricsInputError("metrics_counter_inconsistent")
    if summary["run_status"] == "completed" and (summary["remaining_count"] != 0 or summary["stop_error_code"] is not None):
        raise MetricsInputError("metrics_summary_inconsistent")
    if summary["run_status"] == "stopped_early" and summary["stop_error_code"] is None:
        raise MetricsInputError("metrics_summary_inconsistent")
    attempt_by_event = {item["event_id"]: item for item in attempts if item["event_id"] is not None}
    logged_attempts = 0
    terminal_attempts = 0
    status_counts: Counter[str] = Counter()
    error_counts: Counter[str] = Counter()
    processing_errors = 0
    for item in attempts:
        status_counts[item["output_status"]] += 1
        if item["output_status"] == "processing_error":
            processing_errors += 1
        for code in set(item["error_codes"]):
            error_counts[code] += 1
        outcome = item["attempt_outcome"]
        if outcome in {"logged", "audit_failure"}:
            terminal_attempts += 1
        if outcome == "logged":
            logged_attempts += 1
        if outcome == "logged":
            event = next((value for value in events if value["event_id"] == item["event_id"]), None)
            if event is None or (
                event.get("event_type") != "case_processed"
                or event.get("pilot_case_id") != item["pilot_case_id"]
                or event.get("pilot_run_id") != run_id
                or event.get("output_status") != item["output_status"]
                or event.get("validation_status") != item["validation_status"]
                or event.get("error_codes") != item["error_codes"]
                or event.get("schema_version") != SCHEMA_VERSION
                or event.get("model_version") != FROZEN_MODEL_VERSION
                or event.get("model_version_used") is not None
                or event.get("config_version") != FROZEN_CONFIG_VERSION
                or event.get("artifact_verified") is not False
                or event.get("inference_called") is not False
            ):
                raise MetricsInputError("metrics_case_event_mismatch")
        elif outcome == "audit_failure":
            # A failed append may leave no complete event. If a row exists for
            # its event ID it is ambiguous/partial, so fail closed.
            if item["event_id"] in {event["event_id"] for event in events}:
                raise MetricsInputError("metrics_audit_failure_inconsistent")
        elif item["event_id"] is not None:
            raise MetricsInputError("metrics_attempt_event_mismatch")
    if (
        summary["terminal_response_count"] != terminal_attempts
        or summary["logged_count"] != logged_attempts
        or summary["processing_error_count"] != processing_errors
        or summary["output_status_counts"] != dict(status_counts)
        or summary["error_counts"] != dict(error_counts)
    ):
        raise MetricsInputError("metrics_counter_inconsistent")
    # No unmatched logged case or reviewer events are allowed. A service exception
    # or failed append may account for an attempted case with no case event.
    expected_case_event_ids = {
        item["event_id"] for item in attempts if item["attempt_outcome"] == "logged"
    }
    actual_case_event_ids = {event["event_id"] for event in events if event["event_type"] == "case_processed"}
    if actual_case_event_ids != expected_case_event_ids:
        raise MetricsInputError("metrics_case_event_mismatch")
    if any(event.get("output_status") in {"invalid_input", "research_output_unavailable"} and event.get("validation_status") == "invalid" and event.get("output_status") != "invalid_input" for event in events):
        raise MetricsInputError("metrics_event_status_mismatch")
    action_ids = {event["event_id"] for event in events if event["event_type"] == "reviewer_action_recorded"}
    observation_ids = {row["reviewer_event_id"] for row in observations}
    if not observation_ids.issubset(action_ids):
        raise MetricsInputError("metrics_observation_correlation_invalid")


def _validate_operator_observations(events, operator_observations, run_id):
    case_events = {event.get("pilot_case_id"): event for event in events if event.get("event_type") == "case_processed"}
    event_ids = {event.get("event_id") for event in events}
    operator_ids, submissions, completed_sources = set(), set(), set()
    for row in operator_observations:
        event_id, submission_id = row.get("event_id"), row.get("submission_id")
        source = case_events.get(row.get("pilot_case_id"))
        if (
            not _valid_uuid(event_id) or event_id in event_ids or event_id in operator_ids
            or not _valid_uuid(submission_id) or submission_id in submissions
            or row.get("pilot_run_id") != run_id or source is None
            or row.get("source_event_id") != source.get("event_id")
            or row.get("schema_version") != SCHEMA_VERSION
            or row.get("model_version") != FROZEN_MODEL_VERSION
            or row.get("model_version_used") is not None
            or row.get("config_version") != FROZEN_CONFIG_VERSION
            or row.get("artifact_verified") is not False
            or row.get("inference_called") is not False
            or row.get("verified_artifact_hashes") != {}
        ):
            raise MetricsInputError("metrics_operator_observation_correlation_invalid")
        operator_ids.add(event_id)
        submissions.add(submission_id)
        if row.get("event_type") == "operator_tracking_completed":
            if row["source_event_id"] in completed_sources:
                raise MetricsInputError("metrics_operator_tracking_duplicate")
            completed_sources.add(row["source_event_id"])


def _metric(value: Any, *, numerator: int | None = None, denominator: int | None = None,
            sample_count: int = 0, missing_count: int = 0, availability: str = "measured", unit: str | None = None) -> dict[str, Any]:
    return {
        "value": value,
        "numerator": numerator,
        "denominator": denominator,
        "sample_count": sample_count,
        "missing_count": missing_count,
        "availability": availability,
        "unit": unit,
    }


def _rate(
    numerator: int,
    denominator: int,
    *,
    missing_count: int,
    partial: bool = False,
    unit: str = "ratio",
    definition: str | None = None,
) -> dict[str, Any]:
    if denominator <= 0:
        result = _metric(None, numerator=numerator, denominator=denominator, sample_count=0,
                         missing_count=missing_count, availability="not_measured", unit=unit)
    else:
        result = _metric(numerator / denominator, numerator=numerator, denominator=denominator,
                         sample_count=denominator, missing_count=missing_count,
                         availability="partial" if partial else "measured", unit=unit)
    if definition is not None:
        result["definition"] = definition
    return result


def _percentile(values: list[float], quantile: float) -> float:
    if not values:
        raise ValueError("percentile requires sample")
    ordered = sorted(values)
    position = (len(ordered) - 1) * quantile
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return float(ordered[lower])
    fraction = position - lower
    return float(ordered[lower] + (ordered[upper] - ordered[lower]) * fraction)


def _calculate(run_id, manifest, summary, attempts, events, observations, operator_observations) -> dict[str, Any]:
    scheduled, attempted = summary["scheduled_count"], summary["attempted_count"]
    partial = summary["run_status"] == "stopped_early"
    statuses = Counter(item["output_status"] for item in attempts)
    valid_completed = sum(
        item["attempt_outcome"] == "logged" and item["output_status"] != "processing_error"
        for item in attempts
    )
    terminal = summary["terminal_response_count"]
    logged = summary["logged_count"]
    durations = [float(item["service_call_duration_ms"]) for item in attempts if item["service_call_duration_ms"] is not None]
    latency_missing = attempted - len(durations)
    errors_by_code: dict[str, Any] = {}
    error_counts = Counter(code for item in attempts for code in set(item["error_codes"]))
    for code in sorted(KNOWN_ERROR_CODES | _REPLAY_ERROR_CODES):
        count = error_counts[code]
        if count == 0:
            continue
        category = "expected_validation_or_gate" if (
            code in _VALIDATION_CODES or code in _GATING_CODES
        ) else "processing_or_audit"
        errors_by_code[code] = {
            "value": count,
            "count": count,
            "numerator": count,
            "denominator": attempted,
            "rate": count / attempted if attempted else None,
            "sample_count": attempted,
            "missing_count": max(0, scheduled - attempted),
            "availability": "not_measured" if attempted == 0 else "partial" if partial else "measured",
            "category": category,
            "unit": "cases per attempted case",
        }
    reviewer_events = [event for event in events if event["event_type"] == "reviewer_action_recorded"]
    source_by_id = {event["event_id"]: event for event in events if event["event_type"] == "case_processed"}
    valid_actions = reviewer_events
    prompted = [row for row in observations if row["feedback_prompted"] is True]
    received = [row for row in observations if row["feedback_received"] is True]
    attempted_case_ids = {item["pilot_case_id"] for item in attempts}
    legacy_by_case: dict[str, list[dict[str, Any]]] = {}
    for row in observations:
        legacy_by_case.setdefault(row["pilot_case_id"], []).append(row)
    operator_by_case: dict[str, list[dict[str, Any]]] = {}
    for row in operator_observations:
        operator_by_case.setdefault(row["pilot_case_id"], []).append(row)

    fully_tracked_case_ids: set[str] = set()
    intervention_observed_count = 0
    observed_case_ids: set[str] = set()
    for case_id in attempted_case_ids:
        legacy_rows = legacy_by_case.get(case_id, [])
        legacy_statuses = {row["intervention_tracking_status"] for row in legacy_rows}
        if len(legacy_statuses) > 1:
            raise MetricsInputError("metrics_intervention_tracking_conflict")
        legacy_complete = legacy_statuses == {"complete"}
        legacy_count = 0
        if legacy_complete:
            legacy_values = {
                (row["intervention_occurred"], row["intervention_reason_code"])
                for row in legacy_rows
            }
            if len(legacy_values) != 1:
                raise MetricsInputError("metrics_intervention_tracking_conflict")
            legacy_count = 1 if next(iter(legacy_values))[0] is True else 0

        op_rows = operator_by_case.get(case_id, [])
        op_interventions = [row for row in op_rows if row["event_type"] == "operator_intervention_recorded"]
        op_completed = any(row["event_type"] == "operator_tracking_completed" for row in op_rows)
        op_count = len(op_interventions)
        if op_rows:
            observed_case_ids.add(case_id)
            intervention_observed_count += op_count
        elif legacy_complete:
            observed_case_ids.add(case_id)
            intervention_observed_count += legacy_count

        if op_rows and legacy_complete:
            if not op_completed or op_count != legacy_count:
                raise MetricsInputError("metrics_intervention_tracking_conflict")
        if op_completed:
            fully_tracked_case_ids.add(case_id)
        elif legacy_complete and not op_rows:
            fully_tracked_case_ids.add(case_id)

    intervention_tracking_complete = bool(attempted_case_ids) and fully_tracked_case_ids == attempted_case_ids
    intervention_count = intervention_observed_count if intervention_tracking_complete else None
    escalations = sum(event["reviewer_action"] == "escalate" for event in valid_actions)
    overrides = sum(event["reviewer_action"] == "override_ignore_suggestion" for event in valid_actions)
    eligible_actions = sum(source_by_id[event["source_event_id"]]["output_status"] == "accepted_for_review" for event in valid_actions)
    missing_observations = max(0, len(reviewer_events) - len(observations))
    feedback_dist = Counter(row["understandability_feedback"] for row in received)
    reason_dist = Counter(event["reason_code"] for event in valid_actions if event.get("reason_code") is not None)
    missing_reason = sum(event.get("reason_code") is None for event in valid_actions)

    availability = {
        "scheduled_count": _metric(scheduled, sample_count=scheduled, unit="cases"),
        "attempted_count": _metric(attempted, sample_count=attempted, missing_count=max(0, scheduled-attempted), availability="partial" if partial else "measured", unit="cases"),
        "terminal_response_count": _metric(terminal, sample_count=terminal, missing_count=max(0, attempted-terminal), availability="partial" if partial else "measured", unit="responses"),
        "logged_count": _metric(logged, sample_count=logged, missing_count=max(0, attempted-logged), availability="partial" if partial else "measured", unit="events"),
        "remaining_count": _metric(summary["remaining_count"], sample_count=scheduled, unit="cases"),
        "completion_rate": _rate(
            valid_completed, scheduled, missing_count=max(0, scheduled-attempted), partial=partial,
            definition="logged terminal cases excluding processing_error / scheduled cases; operational completion, not acceptance or model success",
        ),
        "attempt_completion_rate": _rate(
            valid_completed, attempted, missing_count=max(0, attempted-valid_completed), partial=partial,
            definition="logged terminal cases excluding processing_error / attempted cases; operational completion, not acceptance or model success",
        ),
        "output_status_distribution": {
            status: {"count": statuses[status], "rate": statuses[status] / attempted if attempted else None,
                     "value": statuses[status], "numerator": statuses[status],
                     "denominator": attempted, "sample_count": attempted,
                     "missing_count": max(0, scheduled-attempted),
                     "availability": "not_measured" if attempted == 0 else "partial" if partial else "measured",
                     "unit": "ratio"}
            for status in sorted(OUTPUT_STATUSES)
        },
        "error_counts_by_code": errors_by_code,
        "latency_p50": _metric(_percentile(durations, .50) if durations else None, sample_count=len(durations),
                               missing_count=latency_missing, availability="not_measured" if not durations else "partial" if partial else "measured", unit="ms"),
        "latency_p95": _metric(_percentile(durations, .95) if durations else None, sample_count=len(durations),
                               missing_count=latency_missing, availability="not_measured" if not durations else "partial" if partial else "measured", unit="ms"),
        "operator_intervention_count": _metric(
            intervention_count,
            numerator=intervention_count,
            denominator=attempted,
            sample_count=len(fully_tracked_case_ids),
            missing_count=max(0, attempted-len(fully_tracked_case_ids)),
            availability="not_measured" if not intervention_tracking_complete else "partial" if partial else "measured",
            unit="events",
        ),
        "operator_intervention_observed_count": _metric(
            intervention_observed_count if observed_case_ids else None,
            numerator=intervention_observed_count if observed_case_ids else None,
            denominator=len(observed_case_ids),
            sample_count=len(observed_case_ids),
            missing_count=max(0, attempted-len(fully_tracked_case_ids)),
            availability="not_measured" if not observed_case_ids else "partial" if not intervention_tracking_complete or partial else "measured",
            unit="observed events",
        ),
        "operator_intervention_tracking_completeness": _rate(
            len(fully_tracked_case_ids), attempted,
            missing_count=max(0, attempted-len(fully_tracked_case_ids)),
            partial=partial,
            definition="attempted cases with complete intervention tracking / attempted cases",
        ),
        "operator_intervention_rate": _rate(
            intervention_count if intervention_count is not None else 0,
            attempted,
            missing_count=max(0, attempted-len(fully_tracked_case_ids)),
            partial=partial,
            unit="events/case",
            definition="valid intervention events / attempted cases; available only when every attempted case has complete tracking",
        ) if intervention_tracking_complete else _metric(
            None, numerator=None, denominator=attempted,
            sample_count=len(fully_tracked_case_ids),
            missing_count=max(0, attempted-len(fully_tracked_case_ids)),
            availability="not_measured", unit="events/case",
        ) | {"definition": "valid intervention events / attempted cases; available only when every attempted case has complete tracking"},
    }
    usefulness = {
        "review_duration_p50": _metric(_percentile([row["review_duration_ms"] for row in observations], .50) if observations else None,
            sample_count=len(observations), missing_count=missing_observations,
            availability="not_measured" if not observations else "partial" if partial else "measured", unit="ms"),
        "review_duration_p95": _metric(_percentile([row["review_duration_ms"] for row in observations], .95) if observations else None,
            sample_count=len(observations), missing_count=missing_observations,
            availability="not_measured" if not observations else "partial" if partial else "measured", unit="ms"),
        "understandability_feedback_distribution": {
            "value": dict(sorted(feedback_dist.items())), "numerator": len(received), "denominator": len(received),
            "sample_count": len(received), "missing_count": missing_observations + sum(row["feedback_prompted"] and not row["feedback_received"] for row in observations),
            "availability": "not_measured" if not received else "partial" if partial else "measured", "unit": "responses",
        },
        "feedback_response_rate": _rate(len(received), len(prompted),
            missing_count=missing_observations, partial=partial),
        "escalation_rate": _rate(escalations, len(valid_actions), missing_count=missing_observations, partial=partial),
        "override_rate": _rate(overrides, eligible_actions,
            missing_count=missing_observations, partial=partial),
        "reason_code_distribution": {
            "value": dict(sorted(reason_dist.items())), "numerator": sum(reason_dist.values()),
            "denominator": len(valid_actions), "sample_count": len(valid_actions), "missing_count": missing_reason + missing_observations,
            "availability": "not_measured" if not valid_actions else "partial" if partial else "measured", "unit": "actions",
        },
        "missing_reason_count": _metric(missing_reason, sample_count=len(valid_actions), missing_count=missing_observations,
            availability="not_measured" if not valid_actions else "partial" if partial else "measured", unit="actions"),
    }
    return {
        "metrics_schema_version": "s5.4-operational-metrics.v1",
        "run_id": run_id,
        "run_status": "partial" if partial else "completed",
        "run_mode": "synthetic_developer_preview",
        "provenance": {
            "schema_version": SCHEMA_VERSION,
            "model_version": FROZEN_MODEL_VERSION,
            "model_version_used": None,
            "config_version": FROZEN_CONFIG_VERSION,
            "artifact_verified": False,
            "inference_called": False,
        },
        "availability": availability,
        "usefulness": usefulness,
        "model_performance": {
            name: _metric(None, availability="not_measured", unit=None)
            for name in ("coverage", "calibration", "prediction_error", "risk_coverage")
        },
        "acceptance_thresholds": {"status": "not_set", "values": None},
    }
