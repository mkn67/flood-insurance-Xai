"""Offline synthetic batch interface and minimal JSONL audit event log."""

from __future__ import annotations

import json
import math
import os
import re
import stat
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Protocol

from scripts.phase5_pilot_contract import FEATURE_SCHEMA, SCHEMA_VERSION, ValidationResult, validate_case
from scripts.phase5_pilot_wrapper import (
    FROZEN_CONFIG_VERSION,
    FROZEN_EXPECTED_HASHES,
    FROZEN_MODEL_VERSION,
    PilotV2CQRWrapper,
)


OUTPUT_STATUSES = {
    "accepted_for_review",
    "invalid_input",
    "research_output_unavailable",
    "processing_error",
}
MAX_BATCH_SIZE_PROVISIONAL = 20
SAFE_SYNTHETIC_CASE_ID = re.compile(r"^synthetic-case-[0-9A-Fa-f]{1,32}$")
SAFE_SYNTHETIC_RUN_ID = re.compile(r"^synthetic-run-[0-9A-Fa-f]{1,32}$")
_EVENT_LOCK = threading.Lock()
KNOWN_ERROR_CODES = frozenset({
    "invalid_envelope_type", "missing_required_field", "invalid_type", "null_not_allowed", "empty_string",
    "invalid_format", "out_of_domain", "unsupported_value", "non_finite_number", "unknown_field",
    "forbidden_field", "forbidden_target_field", "forbidden_split_field", "forbidden_cpi_field",
    "forbidden_payment_field", "forbidden_payment_reason_field", "forbidden_routing_metadata",
    "misplaced_routing_metadata", "sensitive_field_forbidden", "unsupported_schema_version",
    "unsupported_data_source", "invalid_county_fips", "feature_incomplete",
    "manifest_unavailable", "inference_input_incomplete", "inference_not_approved", "artifact_missing",
    "artifact_verification_failed", "artifact_schema_incompatible", "preprocessor_input_incompatible",
    "manifest_invalid", "manifest_version_invalid", "manifest_release_invalid", "manifest_artifact_version_invalid",
    "manifest_approval_gate_invalid", "manifest_policy_invalid", "manifest_shap_policy_invalid",
    "manifest_artifacts_invalid", "manifest_path_not_allowlisted", "manifest_hash_not_pinned",
    "artifact_hash_mismatch", "artifact_path_not_allowed", "artifact_symlink_not_allowed",
    "invalid_conformal_correction", "non_finite_prediction", "interval_invariant_failed", "policy_cap_invariant_failed",
    "bundle_key_schema_mismatch", "bundle_feature_order_mismatch", "bundle_frozen_config_mismatch",
    "locked_config_mismatch", "locked_tau_missing", "locked_tau_invalid", "preprocessor_feature_order_mismatch",
    "preprocessor_schema_invalid", "preprocessor_contract_type_mismatch", "tier_schema_invalid", "tier_map_invalid",
    "pooled_quantile_invalid", "v2_info_invalid", "predictor_invalid", "feature_set_mismatch",
    "numeric_feature_incompatible", "category_not_in_frozen_vocabulary", "predictor_output_invalid",
    "predictor_output_non_finite",
    "inference_processing_error", "wrapper_processing_error", "wrapper_result_invalid",
    "accepted_output_provenance_invalid", "research_output_schema_invalid", "research_output_not_json_safe",
    "processing_error", "event_log_write_failed", "batch_not_a_list", "empty_batch",
    "batch_size_limit_exceeded", "duplicate_pilot_case_id", "mixed_pilot_run_id", "batch_rejected",
    "inference_input_incomplete", "inference_not_approved", "artifact_verification_failed",
    "artifact_schema_incompatible", "preprocessor_input_incompatible",
})
ALLOWED_FIELD_PATHS = frozenset({"<unknown_field>", "<forbidden_field>", "<sensitive_field>"}) | frozenset(
    ["pilot_case_id", "pilot_run_id", "schema_version", "data_source", "county_fips", "features"]
    + [f"features.{name}" for name in FEATURE_SCHEMA]
)
RESEARCH_OUTPUT_KEYS = frozenset({
    "severity_usd_2020", "conformal_interval_usd_2020", "uncapped_width_usd_2020", "county_tier",
    "county_tier_fallback", "pooled_quantile_fallback", "review_suggestion", "shap_weight", "rq2_positive",
})


class WrapperProtocol(Protocol):
    def run(self, payload: Any) -> Mapping[str, Any]: ...


class JsonlEventLog:
    """Append-only JSONL writer. The event schema intentionally omits payloads."""

    def __init__(self, path: Path, *, trusted_root: Path) -> None:
        self.path = Path(path)
        self.trusted_root = Path(trusted_root)

    def append(self, event: Mapping[str, Any]) -> None:
        # allow_nan=False prevents invalid JSON numbers; one locked write per event.
        encoded = (json.dumps(event, ensure_ascii=True, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
        # Walk beneath the explicit trusted root without resolving through symlinks.
        root = self.trusted_root.absolute()
        target = self.path.absolute()
        try:
            relative = target.relative_to(root)
        except ValueError as exc:
            raise OSError("event_log_path_outside_trusted_root") from exc
        if not relative.parts:
            raise OSError("event_log_path_invalid")
        root.mkdir(parents=True, exist_ok=True)
        current = root
        for part in relative.parts[:-1]:
            current = current / part
            if current.is_symlink():
                raise OSError("event_log_symlink_not_allowed")
            current.mkdir(exist_ok=True)
        destination = current / relative.parts[-1]
        if destination.is_symlink():
            raise OSError("event_log_symlink_not_allowed")
        with _EVENT_LOCK:
            fd = os.open(destination, os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode):
                    raise OSError("event_log_not_regular_file")
                if info.st_nlink != 1:
                    raise OSError("event_log_hardlink_not_allowed")
                os.fchmod(fd, 0o600)
                offset = 0
                while offset < len(encoded):
                    offset += os.write(fd, encoded[offset:])
                os.fsync(fd)
            finally:
                os.close(fd)


class OfflinePilotService:
    """Single-case and small synthetic batch service; no caller model controls."""

    def __init__(
        self,
        *,
        wrapper: WrapperProtocol | None = None,
        event_log: JsonlEventLog | None = None,
    ) -> None:
        self._wrapper = wrapper if wrapper is not None else PilotV2CQRWrapper()
        self._event_log = event_log if event_log is not None else JsonlEventLog(
            Path(__file__).resolve().parents[1] / "output" / "phase5_pilot" / "events.jsonl",
            trusted_root=Path(__file__).resolve().parents[1],
        )
        self._max_batch_size = MAX_BATCH_SIZE_PROVISIONAL

    def process_case(self, payload: Any) -> dict[str, Any]:
        started = time.perf_counter()
        validation = validate_case(payload)
        if not validation.valid:
            result = self._result_from_validation(validation)
        else:
            try:
                raw = self._wrapper.run(payload)
                result = self._normalize_wrapper_result(raw, payload)
            except Exception:
                result = self._base_result("processing_error", validation_status="valid")
                result["errors"] = [{"error_code": "wrapper_processing_error"}]

        return self._record_result(payload, result, validation, started)

    def process_batch(self, cases: list[Any]) -> dict[str, Any]:
        if not isinstance(cases, list):
            return {"batch_status": "invalid_input", "errors": [{"error_code": "batch_not_a_list"}], "results": []}
        if not cases:
            return {"batch_status": "invalid_input", "errors": [{"error_code": "empty_batch"}], "results": []}

        # Validate before invoking any wrapper; batch-wide faults fail every member closed.
        if len(cases) > self._max_batch_size:
            return {"batch_status": "invalid_input", "errors": [{"error_code": "batch_size_limit_exceeded"}], "results": [], "stopped_early": True}
        # Envelope identifiers are checked independently from feature validation.
        safe_cases = [case for case in cases if isinstance(case, Mapping)]
        ids = [case.get("pilot_case_id") for case in safe_cases if self._safe_identifier(case.get("pilot_case_id"), SAFE_SYNTHETIC_CASE_ID)]
        runs = [case.get("pilot_run_id") for case in safe_cases if self._safe_identifier(case.get("pilot_run_id"), SAFE_SYNTHETIC_RUN_ID)]
        batch_error: str | None = "duplicate_pilot_case_id" if len(ids) != len(set(ids)) else None
        if batch_error is None and len(set(runs)) > 1:
            batch_error = "mixed_pilot_run_id"

        validations = [validate_case(case) for case in cases]

        results: list[dict[str, Any]] = []
        if batch_error:
            for case, validation in zip(cases, validations):
                started = time.perf_counter()
                if validation.valid:
                    result = self._base_result("invalid_input", validation_status="valid")
                    result["errors"] = [{"error_code": batch_error}]
                else:
                    result = self._result_from_validation(validation)
                    result["errors"].append({"error_code": batch_error})
                finalized = self._record_result(case, result, validation, started)
                results.append(finalized)
                if finalized.get("event_logged") is False:
                    return {
                        "batch_status": "processing_error",
                        "errors": [{"error_code": "event_log_write_failed"}],
                        "results": results,
                        "stopped_early": True,
                    }
            return {"batch_status": "rejected", "errors": [{"error_code": batch_error}], "results": results, "stopped_early": False}

        for case in cases:
            result = self.process_case(case)
            results.append(result)
            if result.get("event_logged") is False:
                return {
                    "batch_status": "processing_error",
                    "errors": [{"error_code": "event_log_write_failed"}],
                    "results": results,
                    "stopped_early": True,
                }
        return {"batch_status": "completed", "case_statuses_all_accepted": all(item["output_status"] == "accepted_for_review" for item in results), "results": results, "stopped_early": False}

    @staticmethod
    def _base_result(status: str, *, validation_status: str) -> dict[str, Any]:
        return {
            "output_status": status,
            "validation_status": validation_status,
            "provenance": {
                "schema_version": SCHEMA_VERSION,
                "configured_model_version": FROZEN_MODEL_VERSION,
                "model_version_used": None,
                "config_version": FROZEN_CONFIG_VERSION,
                "artifact_verified": False,
                "expected_artifact_hashes": dict(FROZEN_EXPECTED_HASHES),
                "verified_artifact_hashes": {},
                "inference_called": False,
            },
        }

    @classmethod
    def _result_from_validation(cls, validation: ValidationResult) -> dict[str, Any]:
        result = cls._base_result("invalid_input", validation_status="invalid")
        result["errors"] = [
            {"error_code": issue.error_code, "field_path": issue.field_path}
            for issue in validation.errors
        ]
        return result

    @classmethod
    def _normalize_wrapper_result(cls, raw: Any, payload: Any) -> dict[str, Any]:
        if not isinstance(raw, Mapping) or raw.get("output_status") not in OUTPUT_STATUSES:
            result = cls._base_result("processing_error", validation_status="valid")
            result["errors"] = [{"error_code": "wrapper_result_invalid"}]
            return result

        source_provenance = raw.get("provenance")
        source_provenance = source_provenance if isinstance(source_provenance, Mapping) else {}
        inference_called = source_provenance.get("inference_called") is True
        schema_matches = source_provenance.get("schema_version") == SCHEMA_VERSION
        model_matches = source_provenance.get("model_version") == FROZEN_MODEL_VERSION
        config_matches = source_provenance.get("config_version") == FROZEN_CONFIG_VERSION
        hashes_match = source_provenance.get("expected_artifact_hashes") == FROZEN_EXPECTED_HASHES
        verified_hashes_match = source_provenance.get("verified_artifact_hashes") in ({}, FROZEN_EXPECTED_HASHES)
        artifact_flag_matches = source_provenance.get("artifact_verified") is (source_provenance.get("verified_artifact_hashes") == FROZEN_EXPECTED_HASHES)
        provenance_valid = schema_matches and model_matches and config_matches and hashes_match and verified_hashes_match and artifact_flag_matches
        valid_evidence = provenance_valid and source_provenance.get("artifact_verified") is True
        source_inference_called = source_provenance.get("inference_called")
        provenance_valid = provenance_valid and type(source_inference_called) is bool and (not source_inference_called or valid_evidence)
        valid_evidence = provenance_valid and source_provenance.get("artifact_verified") is True
        inference_called = source_inference_called is True and valid_evidence
        prov = {
            "schema_version": SCHEMA_VERSION,
            "configured_model_version": FROZEN_MODEL_VERSION,
            "model_version_used": FROZEN_MODEL_VERSION if inference_called else None,
            "config_version": FROZEN_CONFIG_VERSION,
            "artifact_verified": valid_evidence,
            "expected_artifact_hashes": dict(FROZEN_EXPECTED_HASHES),
            "verified_artifact_hashes": dict(FROZEN_EXPECTED_HASHES) if valid_evidence else {},
            "inference_called": inference_called,
        }
        status = raw["output_status"]
        errors = cls._safe_errors(raw.get("errors"))
        if not provenance_valid:
            status = "processing_error"
            errors = [{"error_code": "accepted_output_provenance_invalid"}]
        if status == "accepted_for_review":
            output = raw.get("research_output")
            if not (
                prov["artifact_verified"]
                and inference_called
                and validate_case(payload).feature_complete
                and isinstance(payload, Mapping)
                and isinstance(payload.get("county_fips"), str)
            ):
                status = "processing_error"
                errors = [{"error_code": "accepted_output_provenance_invalid"}]
            else:
                try:
                    limit = payload.get("features", {}).get("total_limit_real_2020") if isinstance(payload, Mapping) else None
                    cls._validate_research_output(output, limit)
                    output = json.loads(json.dumps(output, allow_nan=False))
                except (TypeError, ValueError, OverflowError):
                    status = "processing_error"
                    errors = [{"error_code": "research_output_schema_invalid"}]
        result: dict[str, Any] = {
            "output_status": status,
            "validation_status": "valid",
            "provenance": prov,
        }
        if status == "accepted_for_review":
            result["research_output"] = output
        if errors:
            result["errors"] = errors
        return result

    @staticmethod
    def _validate_research_output(output: Any, policy_limit: Any) -> None:
        if not isinstance(output, Mapping) or set(output) != RESEARCH_OUTPUT_KEYS:
            raise ValueError("schema")
        interval = output["conformal_interval_usd_2020"]
        if not isinstance(interval, Mapping) or set(interval) != {"lower", "upper"}:
            raise ValueError("interval")
        numeric = (output["severity_usd_2020"], interval["lower"], interval["upper"], output["uncapped_width_usd_2020"], output["shap_weight"])
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) for value in numeric):
            raise ValueError("numeric")
        if output["severity_usd_2020"] < 0 or output["uncapped_width_usd_2020"] < 0 or interval["lower"] < 0 or interval["upper"] < interval["lower"]:
            raise ValueError("bounds")
        if isinstance(policy_limit, bool) or not isinstance(policy_limit, (int, float)) or not math.isfinite(policy_limit):
            raise ValueError("policy_limit")
        if policy_limit > 0 and (interval["lower"] > policy_limit or interval["upper"] > policy_limit):
            raise ValueError("policy_limit")
        if output["county_tier"] not in {"Dense", "Moderate", "Sparse"}:
            raise ValueError("tier")
        if type(output["county_tier_fallback"]) is not bool or type(output["pooled_quantile_fallback"]) is not bool:
            raise ValueError("fallback")
        if output["review_suggestion"] not in {"review normally", "escalate"} or output["shap_weight"] != 0.0 or output["rq2_positive"] is not False:
            raise ValueError("review policy")

    @staticmethod
    def _safe_errors(errors: Any) -> list[dict[str, str]]:
        if not isinstance(errors, list):
            return []
        safe: list[dict[str, str]] = []
        for error in errors:
            if not isinstance(error, Mapping):
                continue
            code = error.get("error_code")
            if not isinstance(code, str) or code not in KNOWN_ERROR_CODES:
                code = "processing_error"
            item = {"error_code": code}
            path = error.get("field_path")
            if isinstance(path, str) and path in ALLOWED_FIELD_PATHS:
                item["field_path"] = path
            safe.append(item)
        return safe

    @staticmethod
    def _safe_hash_map(value: Any) -> dict[str, str]:
        if not isinstance(value, Mapping):
            return {}
        if set(value) != set(FROZEN_EXPECTED_HASHES) or dict(value) != FROZEN_EXPECTED_HASHES:
            return {}
        return dict(FROZEN_EXPECTED_HASHES)

    def _record_result(
        self,
        payload: Any,
        result: dict[str, Any],
        validation: ValidationResult,
        started: float,
    ) -> dict[str, Any]:
        duration_ms = max(0.0, (time.perf_counter() - started) * 1000.0)
        safe_case_id = self._safe_identifier(payload.get("pilot_case_id"), SAFE_SYNTHETIC_CASE_ID) if isinstance(payload, Mapping) else None
        safe_run_id = self._safe_identifier(payload.get("pilot_run_id"), SAFE_SYNTHETIC_RUN_ID) if isinstance(payload, Mapping) else None
        provenance = result["provenance"]
        errors = self._safe_errors(result.get("errors"))
        event = {
            "event_id": str(uuid.uuid4()),
            "pilot_case_id": safe_case_id,
            "pilot_run_id": safe_run_id,
            "event_time_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "event_type": "case_processed",
            "validation_status": "valid" if validation.valid else "invalid",
            "output_status": result["output_status"],
            "schema_version": provenance["schema_version"],
            "model_version": provenance["configured_model_version"],
            "model_version_used": provenance["model_version_used"],
            "config_version": provenance["config_version"],
            "artifact_verified": provenance["artifact_verified"],
            "inference_called": provenance["inference_called"],
            "verified_artifact_hashes": provenance["verified_artifact_hashes"],
            "error_codes": sorted({error["error_code"] for error in errors}),
            "processing_duration_ms": duration_ms,
        }
        result["event_id"] = event["event_id"]
        result["event_time_utc"] = event["event_time_utc"]
        try:
            self._event_log.append(event)
        except Exception:
            failed = self._base_result("processing_error", validation_status="valid" if validation.valid else "invalid")
            failed["provenance"] = provenance
            failed["errors"] = [{"error_code": "event_log_write_failed"}]
            failed["event_logged"] = False
            failed["event_id"] = event["event_id"]
            failed["event_time_utc"] = event["event_time_utc"]
            failed["event_log_may_be_partial"] = True
            return failed
        result["event_logged"] = True
        return result

    @staticmethod
    def _safe_identifier(value: Any, pattern: re.Pattern[str]) -> str | None:
        if isinstance(value, str) and pattern.fullmatch(value):
            return value
        return None


def process_case(payload: Any, *, service: OfflinePilotService | None = None) -> dict[str, Any]:
    """Process one synthetic case. Default audit path is output/phase5_pilot/events.jsonl."""
    return (service or OfflinePilotService()).process_case(payload)


def process_batch(cases: list[Any], *, service: OfflinePilotService | None = None) -> dict[str, Any]:
    """Process one bounded synthetic batch with a consistent run ID."""
    return (service or OfflinePilotService()).process_batch(cases)
