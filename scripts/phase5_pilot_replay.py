"""Fail-closed S5.4A offline replay over in-memory synthetic developer fixtures.

The runner never accepts a wrapper/model, reads a fixture file, or uses the
S5.3 runtime event log. Every replay uses a private run-scoped event log.
"""

from __future__ import annotations

import json
import math
import os
import re
import stat
import time
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.phase5_file_perms import restrict_private_dir, restrict_private_file
from scripts.phase5_pilot_contract import SCHEMA_VERSION, validate_case
from scripts.phase5_pilot_service import (
    KNOWN_ERROR_CODES,
    OUTPUT_STATUSES,
    JsonlEventLog,
    OfflinePilotService,
)
from scripts.phase5_pilot_wrapper import FROZEN_CONFIG_VERSION, FROZEN_EXPECTED_HASHES, FROZEN_MODEL_VERSION


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPLAY_ROOT = PROJECT_ROOT / "output" / "phase5_replay"
MAX_REPLAY_CASES = 20
SAFE_CASE_ID = re.compile(r"^synthetic-case-[0-9A-Fa-f]{1,32}$")
SAFE_RUN_ID = re.compile(r"^synthetic-run-[0-9A-Fa-f]{1,32}$")
_CASE_EVENT_KEYS = {
    "event_id", "pilot_case_id", "pilot_run_id", "event_time_utc", "event_type",
    "validation_status", "output_status", "schema_version", "model_version", "model_version_used",
    "config_version", "artifact_verified", "inference_called", "verified_artifact_hashes",
    "error_codes", "processing_duration_ms",
}
_REPLAY_ERROR_CODES = frozenset({
    "replay_audit_failure_unmarked", "replay_case_cap_exceeded", "replay_case_id_unsafe",
    "replay_case_invalid", "replay_cases_invalid", "replay_correlation_invalid",
    "replay_duplicate_case_ids", "replay_event_correlation_mismatch", "replay_event_id_duplicate",
    "replay_event_log_malformed", "replay_event_log_rejected", "replay_event_log_unreadable",
    "replay_event_malformed", "replay_event_provenance_mismatch", "replay_file_create_failed",
    "replay_file_open_failed", "replay_file_rejected", "replay_file_write_failed", "replay_input_invalid",
    "replay_invalid_input_status_mismatch", "replay_mixed_run_ids", "replay_non_synthetic_input",
    "replay_path_create_failed", "replay_path_rejected", "replay_path_unavailable",
    "replay_provenance_mismatch", "replay_response_malformed", "replay_root_outside_project",
    "replay_run_already_exists", "replay_run_id_unsafe", "replay_service_call_failed",
    "replay_symlink_rejected", "replay_unexpected_accepted_status", "replay_unexpected_research_output",
    "replay_validation_mismatch", "replay_counter_invariant_failed", "replay_summary_write_failed",
})


class ReplaySafetyError(RuntimeError):
    """A safe, non-payload-bearing replay failure."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class PreviewOnlyReplayAdapter:
    """Inference-incapable adapter; does not import/read the manifest or artifacts."""

    def run(self, payload: Any) -> dict[str, Any]:
        del payload
        return {
            "output_status": "research_output_unavailable",
            "provenance": {
                "schema_version": SCHEMA_VERSION,
                "model_version": FROZEN_MODEL_VERSION,
                "config_version": FROZEN_CONFIG_VERSION,
                "artifact_verified": False,
                "expected_artifact_hashes": dict(FROZEN_EXPECTED_HASHES),
                "verified_artifact_hashes": {},
                "inference_called": False,
            },
            "errors": [{"error_code": "inference_not_approved"}],
        }


class OfflineReplayRunner:
    """Run a small synthetic fixture batch with a fixed preview-only adapter."""

    def run(self, cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        run_id, preflight_error = self._preflight(cases)
        if preflight_error is not None or run_id is None:
            return {
                "run_status": "preflight_rejected",
                "run_id": run_id,
                "scheduled_count": len(cases) if isinstance(cases, Sequence) else 0,
                "attempted_count": 0,
                "terminal_response_count": 0,
                "logged_count": 0,
                "processing_error_count": 0,
                "remaining_count": len(cases) if isinstance(cases, Sequence) else 0,
                "error_codes": [preflight_error or "replay_input_invalid"],
                "run_dir": None,
            }

        run_dir = self._create_run_dir(run_id)
        events_path = run_dir / "events.jsonl"
        attempts_path = run_dir / "case_attempts.jsonl"
        manifest_path = run_dir / "run_manifest.json"
        summary_path = run_dir / "run_summary.json"
        self._create_private_file(events_path)
        self._create_private_file(attempts_path)
        manifest = {
            "run_id": run_id,
            "run_mode": "developer_preview",
            "schema_version": SCHEMA_VERSION,
            "model_version": FROZEN_MODEL_VERSION,
            "model_version_used": None,
            "config_version": FROZEN_CONFIG_VERSION,
            "approval_status": "pending",
            "inference_enabled": False,
            "artifact_verified": False,
            "inference_called": False,
            "scheduled_count": len(cases),
            "created_at_utc": self._utc_now(),
        }
        self._write_private_json(manifest_path, manifest)

        event_log = JsonlEventLog(events_path, trusted_root=run_dir)
        service = OfflinePilotService(wrapper=PreviewOnlyReplayAdapter(), event_log=event_log)
        results: list[dict[str, Any]] = []
        error_counts: Counter[str] = Counter()
        terminal_count = 0
        logged_count = 0
        processing_error_count = 0
        stop_code: str | None = None

        for payload in cases:
            case_id = payload["pilot_case_id"]
            validation = validate_case(payload)
            started = time.perf_counter()
            try:
                result = service.process_case(payload)
            except Exception:
                stop_code = "replay_service_call_failed"
                duration_ms = max(0.0, (time.perf_counter() - started) * 1000.0)
                attempt = self._attempt_record(
                    run_id, case_id, None, "processing_error", "invalid", [stop_code],
                    duration_ms, "service_exception", None,
                )
                results.append(attempt)
                processing_error_count += 1
                error_counts[stop_code] += 1
                if not self._try_append_attempt(attempts_path, attempt):
                    stop_code = "replay_file_write_failed"
                    error_counts[stop_code] += 1
                break
            duration_ms = max(0.0, (time.perf_counter() - started) * 1000.0)

            response_code = self._validate_response(result, payload, validation.valid)
            if response_code is not None:
                # An untrusted/malformed response is never represented as a
                # successful terminal status in the attempt summary.
                status = "processing_error"
                raw_codes = self._safe_response_errors(result)
                codes = sorted(set((*raw_codes, response_code)))
                attempt = self._attempt_record(
                    run_id, case_id, self._safe_uuid(result.get("event_id")) if isinstance(result, Mapping) else None,
                    status, "valid" if validation.valid else "invalid", codes, duration_ms,
                    "response_rejected", self._safe_provenance(result),
                )
                results.append(attempt)
                error_counts.update(codes)
                if status == "processing_error":
                    processing_error_count += 1
                stop_code = response_code
                if not self._try_append_attempt(attempts_path, attempt):
                    stop_code = "replay_file_write_failed"
                    error_counts[stop_code] += 1
                break

            status = result["output_status"]
            terminal_count += 1
            codes = self._safe_response_errors(result)
            error_counts.update(codes)
            if status == "processing_error":
                processing_error_count += 1
            logged = result["event_logged"] is True
            if logged:
                logged_count += 1
            correlation_error = self._verify_logged_event(events_path, result, payload, validation.valid) if logged else None
            if correlation_error is not None:
                stop_code = correlation_error
                error_counts[correlation_error] += 1
            attempt_codes = sorted(set((*codes, *((correlation_error,) if correlation_error else ()))))
            attempt = self._attempt_record(
                run_id, case_id, result["event_id"], status, result["validation_status"],
                attempt_codes, duration_ms,
                "audit_failure" if not logged or correlation_error else "logged",
                self._safe_provenance(result),
            )
            results.append(attempt)
            if not self._try_append_attempt(attempts_path, attempt):
                stop_code = "replay_file_write_failed"
                error_counts[stop_code] += 1
                break
            if not logged:
                stop_code = "event_log_write_failed"
                break
            if correlation_error is not None:
                break

        attempted = len(results)
        remaining = len(cases) - attempted
        if attempted + remaining != len(cases) or terminal_count > attempted or logged_count > attempted:
            raise ReplaySafetyError("replay_counter_invariant_failed")
        run_status = "completed" if stop_code is None and remaining == 0 else "stopped_early"
        summary = {
            "run_id": run_id,
            "run_status": run_status,
            "scheduled_count": len(cases),
            "attempted_count": attempted,
            "terminal_response_count": terminal_count,
            "logged_count": logged_count,
            "processing_error_count": processing_error_count,
            "remaining_count": remaining,
            "output_status_counts": dict(Counter(item["output_status"] for item in results)),
            "error_counts": dict(sorted(error_counts.items())),
            "stop_error_code": stop_code,
            "provenance": {
                "schema_version": SCHEMA_VERSION,
                "model_version": FROZEN_MODEL_VERSION,
                "model_version_used": None,
                "config_version": FROZEN_CONFIG_VERSION,
                "artifact_verified": False,
                "inference_called": False,
            },
            "finished_at_utc": self._utc_now(),
        }
        try:
            self._write_private_json(summary_path, summary)
        except Exception:
            raise ReplaySafetyError("replay_summary_write_failed") from None
        return {**summary, "run_dir": str(run_dir)}

    @staticmethod
    def _preflight(cases: Sequence[Mapping[str, Any]]) -> tuple[str | None, str | None]:
        if not isinstance(cases, (list, tuple)) or not cases:
            return None, "replay_cases_invalid"
        if len(cases) > MAX_REPLAY_CASES:
            return None, "replay_case_cap_exceeded"
        if any(not isinstance(case, Mapping) for case in cases):
            return None, "replay_case_invalid"
        run_ids = [case.get("pilot_run_id") for case in cases]
        case_ids = [case.get("pilot_case_id") for case in cases]
        if any(not isinstance(value, str) or SAFE_RUN_ID.fullmatch(value) is None for value in run_ids):
            return None, "replay_run_id_unsafe"
        if any(not isinstance(value, str) or SAFE_CASE_ID.fullmatch(value) is None for value in case_ids):
            return None, "replay_case_id_unsafe"
        if len(set(run_ids)) != 1:
            return None, "replay_mixed_run_ids"
        if len(set(case_ids)) != len(case_ids):
            return None, "replay_duplicate_case_ids"
        if any(case.get("data_source") != "synthetic" for case in cases):
            return None, "replay_non_synthetic_input"
        return run_ids[0], None

    @staticmethod
    def _validate_response(result: Any, payload: Mapping[str, Any], input_valid: bool) -> str | None:
        if not isinstance(result, Mapping):
            return "replay_response_malformed"
        status = result.get("output_status")
        if not isinstance(status, str) or status not in OUTPUT_STATUSES:
            return "replay_response_malformed"
        validation_status = "valid" if input_valid else "invalid"
        response_validation = result.get("validation_status")
        if not isinstance(response_validation, str) or response_validation != validation_status:
            return "replay_validation_mismatch"
        if not input_valid and status != "invalid_input":
            return "replay_invalid_input_status_mismatch"
        if input_valid and status == "accepted_for_review":
            return "replay_unexpected_accepted_status"
        if result.get("research_output") is not None or "research_output" in result:
            return "replay_unexpected_research_output"
        provenance = result.get("provenance")
        if not isinstance(provenance, Mapping) or (
            provenance.get("schema_version") != SCHEMA_VERSION
            or provenance.get("configured_model_version") != FROZEN_MODEL_VERSION
            or provenance.get("config_version") != FROZEN_CONFIG_VERSION
            or provenance.get("model_version_used") is not None
            or provenance.get("artifact_verified") is not False
            or provenance.get("inference_called") is not False
            or provenance.get("expected_artifact_hashes") != FROZEN_EXPECTED_HASHES
            or provenance.get("verified_artifact_hashes") != {}
        ):
            return "replay_provenance_mismatch"
        if type(result.get("event_logged")) is not bool:
            return "replay_response_malformed"
        if OfflineReplayRunner._safe_uuid(result.get("event_id")) is None:
            return "replay_correlation_invalid"
        if not OfflineReplayRunner._valid_utc(result.get("event_time_utc")):
            return "replay_correlation_invalid"
        if not result["event_logged"] and result.get("event_log_may_be_partial") is not True:
            return "replay_audit_failure_unmarked"
        if result["event_logged"] and result.get("event_log_may_be_partial", False) is not False:
            return "replay_correlation_invalid"
        errors = result.get("errors", [])
        if not isinstance(errors, list):
            return "replay_response_malformed"
        for error in errors:
            if (
                not isinstance(error, Mapping)
                or not isinstance(error.get("error_code"), str)
                or error.get("error_code") not in KNOWN_ERROR_CODES
            ):
                return "replay_response_malformed"
        if status == "accepted_for_review":
            return "replay_unexpected_accepted_status"
        return None

    @staticmethod
    def _verify_logged_event(path: Path, result: Mapping[str, Any], payload: Mapping[str, Any], input_valid: bool) -> str | None:
        try:
            events = OfflineReplayRunner._read_jsonl(path)
        except ReplaySafetyError as exc:
            return exc.code
        matches = [event for event in events if event.get("event_id") == result.get("event_id")]
        if len(matches) != 1:
            return "replay_event_correlation_mismatch"
        event = matches[0]
        expected_status = result["output_status"]
        expected_validation = "valid" if input_valid else "invalid"
        if (
            set(event) != _CASE_EVENT_KEYS
            or event.get("event_type") != "case_processed"
            or event.get("pilot_case_id") != payload.get("pilot_case_id")
            or event.get("pilot_run_id") != payload.get("pilot_run_id")
            or event.get("event_time_utc") != result.get("event_time_utc")
            or event.get("output_status") != expected_status
            or event.get("validation_status") != expected_validation
            or event.get("schema_version") != SCHEMA_VERSION
            or event.get("model_version") != FROZEN_MODEL_VERSION
            or event.get("model_version_used") is not None
            or event.get("config_version") != FROZEN_CONFIG_VERSION
            or event.get("artifact_verified") is not False
            or event.get("inference_called") is not False
            or event.get("verified_artifact_hashes") != {}
            or event.get("error_codes") != OfflineReplayRunner._safe_response_errors(result)
        ):
            return "replay_event_provenance_mismatch"
        duration = event.get("processing_duration_ms")
        if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration < 0:
            return "replay_event_malformed"
        codes = event.get("error_codes")
        if not isinstance(codes, list) or any(not isinstance(code, str) or code not in KNOWN_ERROR_CODES for code in codes):
            return "replay_event_malformed"
        return None

    @staticmethod
    def _attempt_record(
        run_id: str,
        case_id: str,
        event_id: str | None,
        output_status: str,
        validation_status: str,
        error_codes: list[str],
        duration_ms: float,
        outcome: str,
        provenance: dict[str, Any] | None,
    ) -> dict[str, Any]:
        return {
            "pilot_run_id": run_id,
            "pilot_case_id": case_id,
            "event_id": event_id,
            "output_status": output_status,
            "validation_status": validation_status,
            "error_codes": sorted(set(
                code for code in error_codes
                if isinstance(code, str) and (code in KNOWN_ERROR_CODES or code in _REPLAY_ERROR_CODES)
            )),
            "service_call_duration_ms": duration_ms,
            "attempt_outcome": outcome,
            "provenance": provenance or {
                "schema_version": SCHEMA_VERSION,
                "model_version": FROZEN_MODEL_VERSION,
                "model_version_used": None,
                "config_version": FROZEN_CONFIG_VERSION,
                "artifact_verified": False,
                "inference_called": False,
            },
        }

    @staticmethod
    def _safe_response_errors(result: Mapping[str, Any]) -> list[str]:
        errors = result.get("errors", [])
        if not isinstance(errors, list):
            return []
        return sorted({
            entry["error_code"] for entry in errors
            if isinstance(entry, Mapping)
            and isinstance(entry.get("error_code"), str)
            and entry.get("error_code") in KNOWN_ERROR_CODES
        })

    @classmethod
    def _try_append_attempt(cls, path: Path, attempt: Mapping[str, Any]) -> bool:
        try:
            cls._append_private_jsonl(path, attempt)
        except Exception:
            return False
        return True

    @staticmethod
    def _safe_provenance(result: Mapping[str, Any]) -> dict[str, Any] | None:
        provenance = result.get("provenance")
        if not isinstance(provenance, Mapping):
            return None
        return {
            "schema_version": SCHEMA_VERSION,
            "model_version": FROZEN_MODEL_VERSION,
            "model_version_used": None,
            "config_version": FROZEN_CONFIG_VERSION,
            "artifact_verified": False,
            "inference_called": False,
        }

    @staticmethod
    def _safe_uuid(value: Any) -> str | None:
        if not isinstance(value, str):
            return None
        try:
            return value if str(uuid.UUID(value)) == value else None
        except (ValueError, AttributeError):
            return None

    @staticmethod
    def _valid_utc(value: Any) -> bool:
        if not isinstance(value, str) or not value.endswith("Z"):
            return False
        try:
            parsed = datetime.fromisoformat(value[:-1] + "+00:00")
        except ValueError:
            return False
        return parsed.tzinfo == timezone.utc

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    @staticmethod
    def _assert_no_symlink_components(path: Path) -> None:
        absolute = path.absolute()
        current = Path(absolute.anchor)
        for part in absolute.parts[1:]:
            current = current / part
            try:
                info = os.lstat(current)
            except FileNotFoundError:
                continue
            except OSError:
                raise ReplaySafetyError("replay_path_unavailable") from None
            if stat.S_ISLNK(info.st_mode):
                raise ReplaySafetyError("replay_symlink_rejected")

    @classmethod
    def _create_run_dir(cls, run_id: str) -> Path:
        root = REPLAY_ROOT.absolute()
        try:
            relative = root.relative_to(PROJECT_ROOT.absolute())
        except ValueError:
            raise ReplaySafetyError("replay_root_outside_project") from None
        if any(part in {".", ".."} for part in relative.parts):
            raise ReplaySafetyError("replay_root_outside_project")
        cls._assert_no_symlink_components(PROJECT_ROOT.absolute())
        current = PROJECT_ROOT.absolute()
        for part in relative.parts:
            current = current / part
            try:
                info = os.lstat(current)
                if stat.S_ISLNK(info.st_mode):
                    raise ReplaySafetyError("replay_symlink_rejected")
                if not stat.S_ISDIR(info.st_mode):
                    raise ReplaySafetyError("replay_path_rejected")
            except FileNotFoundError:
                try:
                    os.mkdir(current, 0o700)
                except OSError:
                    raise ReplaySafetyError("replay_path_create_failed") from None
                restrict_private_dir(current)
        run_dir = root / run_id
        try:
            os.mkdir(run_dir, 0o700)
        except FileExistsError:
            raise ReplaySafetyError("replay_run_already_exists") from None
        except OSError:
            raise ReplaySafetyError("replay_path_create_failed") from None
        info = os.lstat(run_dir)
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise ReplaySafetyError("replay_path_rejected")
        restrict_private_dir(run_dir)
        return run_dir

    @classmethod
    def _create_private_file(cls, path: Path) -> None:
        cls._assert_no_symlink_components(path.parent)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        try:
            fd = os.open(path, flags, 0o600)
        except OSError:
            raise ReplaySafetyError("replay_file_create_failed") from None
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ReplaySafetyError("replay_file_rejected")
            restrict_private_file(fd, path)
            os.fsync(fd)
        finally:
            os.close(fd)

    @classmethod
    def _write_private_json(cls, path: Path, value: Mapping[str, Any]) -> None:
        encoded = (json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()
        cls._append_bytes(path, encoded, create=True)

    @classmethod
    def _append_private_jsonl(cls, path: Path, value: Mapping[str, Any]) -> None:
        encoded = (json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()
        cls._append_bytes(path, encoded, create=False)

    @classmethod
    def _append_bytes(cls, path: Path, encoded: bytes, *, create: bool) -> None:
        cls._assert_no_symlink_components(path.parent)
        flags = os.O_WRONLY | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        if create:
            flags |= os.O_CREAT | os.O_EXCL
        try:
            fd = os.open(path, flags, 0o600)
        except OSError:
            raise ReplaySafetyError("replay_file_open_failed") from None
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ReplaySafetyError("replay_file_rejected")
            restrict_private_file(fd, path)
            offset = 0
            while offset < len(encoded):
                written = os.write(fd, encoded[offset:])
                if written <= 0:
                    raise ReplaySafetyError("replay_file_write_failed")
                offset += written
            os.fsync(fd)
        except OSError:
            raise ReplaySafetyError("replay_file_write_failed") from None
        finally:
            os.close(fd)

    @classmethod
    def _read_jsonl(cls, path: Path) -> list[dict[str, Any]]:
        cls._assert_no_symlink_components(path.parent)
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        try:
            fd = os.open(path, flags)
        except OSError:
            raise ReplaySafetyError("replay_event_log_unreadable") from None
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ReplaySafetyError("replay_event_log_rejected")
            with os.fdopen(fd, "rb", closefd=False) as stream:
                data = stream.read()
        finally:
            os.close(fd)
        if data and not data.endswith(b"\n"):
            raise ReplaySafetyError("replay_event_log_malformed")
        rows: list[dict[str, Any]] = []
        try:
            for line in data.splitlines():
                row = json.loads(line, parse_constant=lambda _value: (_ for _ in ()).throw(ValueError()))
                if not isinstance(row, dict) or set(row) != _CASE_EVENT_KEYS:
                    raise ValueError
                event_id = cls._safe_uuid(row.get("event_id"))
                case_id, run_id = row.get("pilot_case_id"), row.get("pilot_run_id")
                duration = row.get("processing_duration_ms")
                codes = row.get("error_codes")
                if (
                    event_id is None
                    or row.get("event_type") != "case_processed"
                    or not isinstance(case_id, str) or SAFE_CASE_ID.fullmatch(case_id) is None
                    or not isinstance(run_id, str) or SAFE_RUN_ID.fullmatch(run_id) is None
                    or not cls._valid_utc(row.get("event_time_utc"))
                    or not isinstance(row.get("validation_status"), str)
                    or row.get("validation_status") not in {"valid", "invalid"}
                    or not isinstance(row.get("output_status"), str)
                    or row.get("output_status") not in OUTPUT_STATUSES
                    or row.get("schema_version") != SCHEMA_VERSION
                    or row.get("model_version") != FROZEN_MODEL_VERSION
                    or row.get("model_version_used") is not None
                    or row.get("config_version") != FROZEN_CONFIG_VERSION
                    or row.get("artifact_verified") is not False
                    or row.get("inference_called") is not False
                    or row.get("verified_artifact_hashes") != {}
                    or not isinstance(codes, list)
                    or any(not isinstance(code, str) or code not in KNOWN_ERROR_CODES for code in codes)
                    or isinstance(duration, bool)
                    or not isinstance(duration, (int, float))
                    or not math.isfinite(duration)
                    or duration < 0
                ):
                    raise ValueError
                rows.append(row)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            raise ReplaySafetyError("replay_event_log_malformed") from None
        ids = [row.get("event_id") for row in rows]
        if len(ids) != len(set(ids)):
            raise ReplaySafetyError("replay_event_id_duplicate")
        return rows
