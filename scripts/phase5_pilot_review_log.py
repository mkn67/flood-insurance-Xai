"""Fail-closed, single-process reviewer-action event logging for Sprint 5."""

from __future__ import annotations

import json
import math
import os
import stat
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from scripts.phase5_pilot_review import REASON_CODES, REVIEW_ACTIONS, ReviewActionValidation, SAFE_CASE_ID, SAFE_RUN_ID, SAFE_REVIEWER_ID
from scripts.phase5_pilot_service import JsonlEventLog
from scripts.phase5_pilot_wrapper import FROZEN_CONFIG_VERSION, FROZEN_EXPECTED_HASHES, FROZEN_MODEL_VERSION
from scripts.phase5_pilot_contract import SCHEMA_VERSION


_REVIEW_LOCK = threading.Lock()
_ROOT = Path(__file__).resolve().parents[1]
_DEFAULT_LOG = _ROOT / "output" / "phase5_pilot" / "events.jsonl"
_PROVENANCE_KEYS = {
    "schema_version", "model_version", "model_version_used", "config_version",
    "artifact_verified", "inference_called", "verified_artifact_hashes",
}
_CASE_EVENT_KEYS = {
    "event_id", "pilot_case_id", "pilot_run_id", "event_time_utc", "event_type",
    "validation_status", "output_status", "schema_version", "model_version", "model_version_used",
    "config_version", "artifact_verified", "inference_called", "verified_artifact_hashes",
    "error_codes", "processing_duration_ms",
}
_REVIEW_EVENT_KEYS = {
    "event_id", "event_type", "source_event_id", "pilot_case_id", "pilot_run_id", "reviewer_id",
    "event_time_utc", "validation_status", "output_status", "reviewer_action", "reason_code",
    "note_present", *_PROVENANCE_KEYS,
}


class ReviewerActionLogError(Exception):
    """Safe, non-payload-bearing refusal from reviewer event logging."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class ReviewerActionEventLogger:
    """Verify a case event and append one idempotent reviewer action event."""

    def __init__(self, event_log: JsonlEventLog | None = None) -> None:
        self.event_log = event_log or JsonlEventLog(_DEFAULT_LOG, trusted_root=_ROOT)

    def record(
        self,
        draft: ReviewActionValidation,
        *,
        source_output_status: Any = None,
        source_event_time_utc: Any = None,
    ) -> dict[str, Any]:
        self._verify_draft(draft)

        # Serializes source verification, idempotency lookup, and append among
        # reviewer writers in this offline single-process implementation.
        with _REVIEW_LOCK:
            events = self._read_events()
            matches = [event for event in events if event.get("event_id") == draft.source_event_id]
            if len(matches) != 1:
                raise ReviewerActionLogError("source_event_unavailable")
            source = matches[0]
            self._verify_source(source, draft, source_output_status, source_event_time_utc)

            existing = [
                event for event in events
                if event.get("event_type") == "reviewer_action_recorded"
                and event.get("source_event_id") == draft.source_event_id
                and event.get("reviewer_id") == draft.reviewer_id
            ]
            if existing:
                old = existing[0] if len(existing) == 1 else {}
                self._verify_review_event(old, source, draft)
                if all(old.get(key) == value for key, value in {
                    "reviewer_action": draft.action,
                    "reason_code": draft.reason_code,
                    "note_present": draft.note_present,
                }.items()):
                    return {"recorded": True, "already_recorded": True, "event_id": existing[0]["event_id"]}
                raise ReviewerActionLogError("review_action_conflict")

            event = {
                "event_id": str(uuid.uuid4()),
                "event_type": "reviewer_action_recorded",
                "source_event_id": source["event_id"],
                "pilot_case_id": source["pilot_case_id"],
                "pilot_run_id": source["pilot_run_id"],
                "reviewer_id": draft.reviewer_id,
                "event_time_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "validation_status": source["validation_status"],
                "output_status": source["output_status"],
                "reviewer_action": draft.action,
                "reason_code": draft.reason_code,
                "note_present": draft.note_present,
                **{key: source[key] for key in _PROVENANCE_KEYS},
            }
            try:
                self.event_log.append(event)
            except Exception as exc:
                del exc
                raise ReviewerActionLogError("review_event_log_write_failed") from None
            return {"recorded": True, "already_recorded": False, "event_id": event["event_id"]}

    def _read_events(self) -> list[dict[str, Any]]:
        path = Path(self.event_log.path).absolute()
        root = Path(self.event_log.trusted_root).absolute()
        try:
            relative = path.relative_to(root)
        except ValueError:
            raise ReviewerActionLogError("event_log_path_rejected") from None
        if not relative.parts or any(part in {"", ".", ".."} for part in relative.parts):
            raise ReviewerActionLogError("event_log_path_rejected")
        absolute_root = root
        for part in (root.anchor, *root.parts[1:]):
            absolute_root = Path(part) if part == root.anchor else absolute_root / part
            try:
                component_info = os.lstat(absolute_root)
            except OSError:
                raise ReviewerActionLogError("event_log_path_rejected") from None
            if stat.S_ISLNK(component_info.st_mode):
                raise ReviewerActionLogError("event_log_path_rejected")
        current = root
        for part in relative.parts[:-1]:
            current = current / part
            if current.is_symlink():
                raise ReviewerActionLogError("event_log_path_rejected")
            try:
                current_info = os.lstat(current)
            except FileNotFoundError:
                return []
            except OSError:
                raise ReviewerActionLogError("event_log_path_rejected") from None
            if stat.S_ISLNK(current_info.st_mode) or not stat.S_ISDIR(current_info.st_mode):
                raise ReviewerActionLogError("event_log_path_rejected")
        target = current / relative.parts[-1]
        try:
            target_info = os.lstat(target)
        except FileNotFoundError:
            return []
        except OSError:
            raise ReviewerActionLogError("event_log_path_rejected") from None
        if stat.S_ISLNK(target_info.st_mode) or not stat.S_ISREG(target_info.st_mode) or target_info.st_nlink != 1:
            raise ReviewerActionLogError("event_log_path_rejected")
        try:
            fd = os.open(target, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise ReviewerActionLogError("event_log_path_rejected")
                with os.fdopen(fd, "rb", closefd=False) as handle:
                    data = handle.read()
            finally:
                os.close(fd)
        except ReviewerActionLogError:
            raise
        except Exception:
            raise ReviewerActionLogError("event_log_unreadable") from None
        if data and not data.endswith(b"\n"):
            raise ReviewerActionLogError("event_log_malformed")
        events: list[dict[str, Any]] = []
        try:
            for line in data.splitlines():
                item = json.loads(line, parse_constant=lambda _value: (_ for _ in ()).throw(ValueError()))
                if not isinstance(item, dict):
                    raise ValueError
                self._validate_event_shape(item)
                events.append(item)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            raise ReviewerActionLogError("event_log_malformed") from None
        event_ids = [event["event_id"] for event in events]
        if len(event_ids) != len(set(event_ids)):
            raise ReviewerActionLogError("event_log_duplicate_event_id")
        return events

    @staticmethod
    def _verify_draft(draft: ReviewActionValidation) -> None:
        if not isinstance(draft, ReviewActionValidation) or draft.valid is not True:
            raise ReviewerActionLogError("review_action_invalid")
        if draft.action not in REVIEW_ACTIONS:
            raise ReviewerActionLogError("review_action_invalid")
        if draft.reason_code is not None and draft.reason_code not in REASON_CODES:
            raise ReviewerActionLogError("review_action_invalid")
        if draft.action in {"escalate", "override_ignore_suggestion"} and draft.reason_code is None:
            raise ReviewerActionLogError("review_action_invalid")
        if draft.reason_code == "other_non_sensitive" and draft.note_present is not True:
            raise ReviewerActionLogError("review_action_invalid")
        if type(draft.note_present) is not bool:
            raise ReviewerActionLogError("review_action_invalid")
        if not isinstance(draft.reviewer_id, str) or SAFE_REVIEWER_ID.fullmatch(draft.reviewer_id) is None:
            raise ReviewerActionLogError("review_action_invalid")
        if not isinstance(draft.pilot_case_id, str) or SAFE_CASE_ID.fullmatch(draft.pilot_case_id) is None:
            raise ReviewerActionLogError("review_action_invalid")
        if not isinstance(draft.pilot_run_id, str) or SAFE_RUN_ID.fullmatch(draft.pilot_run_id) is None:
            raise ReviewerActionLogError("review_action_invalid")
        if not ReviewerActionEventLogger._valid_uuid(draft.source_event_id):
            raise ReviewerActionLogError("review_action_invalid")

    @staticmethod
    def _verify_source(
        source: dict[str, Any], draft: ReviewActionValidation, expected_status: Any, expected_time: Any,
    ) -> None:
        if set(source) != _CASE_EVENT_KEYS or source.get("event_type") != "case_processed":
            raise ReviewerActionLogError("source_event_invalid")
        if source.get("event_id") != draft.source_event_id or not ReviewerActionEventLogger._valid_uuid(source.get("event_id")):
            raise ReviewerActionLogError("source_event_invalid")
        ReviewerActionEventLogger._valid_timestamp(source.get("event_time_utc"))
        if expected_status != source.get("output_status") or expected_time != source.get("event_time_utc"):
            raise ReviewerActionLogError("source_event_context_mismatch")
        if source.get("pilot_case_id") != draft.pilot_case_id or source.get("pilot_run_id") != draft.pilot_run_id:
            raise ReviewerActionLogError("source_event_correlation_invalid")
        if source.get("validation_status") != "valid" or source.get("output_status") not in {"accepted_for_review", "research_output_unavailable"}:
            raise ReviewerActionLogError("source_event_status_blocked")
        if source.get("output_status") == "accepted_for_review" and source.get("artifact_verified") is not True:
            raise ReviewerActionLogError("source_event_provenance_invalid")
        if source.get("output_status") == "research_output_unavailable" and source.get("artifact_verified") is not False:
            raise ReviewerActionLogError("source_event_provenance_invalid")
        if draft.action == "override_ignore_suggestion" and source.get("output_status") != "accepted_for_review":
            raise ReviewerActionLogError("review_action_unavailable")
        if source.get("schema_version") != SCHEMA_VERSION or source.get("model_version") != FROZEN_MODEL_VERSION or source.get("config_version") != FROZEN_CONFIG_VERSION:
            raise ReviewerActionLogError("source_event_provenance_invalid")
        verified = source.get("artifact_verified")
        inference = source.get("inference_called")
        hashes = source.get("verified_artifact_hashes")
        used = source.get("model_version_used")
        if type(verified) is not bool or type(inference) is not bool:
            raise ReviewerActionLogError("source_event_provenance_invalid")
        if verified:
            if inference is not True or used != FROZEN_MODEL_VERSION or hashes != FROZEN_EXPECTED_HASHES:
                raise ReviewerActionLogError("source_event_provenance_invalid")
        elif inference is not False or used is not None or hashes != {}:
            raise ReviewerActionLogError("source_event_provenance_invalid")

    @staticmethod
    def _verify_review_event(event: dict[str, Any], source: dict[str, Any], draft: ReviewActionValidation) -> None:
        if set(event) != _REVIEW_EVENT_KEYS or event.get("event_type") != "reviewer_action_recorded":
            raise ReviewerActionLogError("existing_review_event_invalid")
        if not ReviewerActionEventLogger._valid_uuid(event.get("event_id")):
            raise ReviewerActionLogError("existing_review_event_invalid")
        ReviewerActionEventLogger._valid_timestamp(event.get("event_time_utc"))
        if (
            event.get("source_event_id") != source.get("event_id")
            or event.get("pilot_case_id") != source.get("pilot_case_id")
            or event.get("pilot_run_id") != source.get("pilot_run_id")
            or event.get("reviewer_id") != draft.reviewer_id
            or event.get("validation_status") != source.get("validation_status")
            or event.get("output_status") != source.get("output_status")
            or any(event.get(key) != source.get(key) for key in _PROVENANCE_KEYS)
            or event.get("reviewer_action") not in REVIEW_ACTIONS
            or (event.get("reason_code") is not None and event.get("reason_code") not in REASON_CODES)
            or type(event.get("note_present")) is not bool
        ):
            raise ReviewerActionLogError("existing_review_event_invalid")

    @staticmethod
    def _validate_event_shape(event: dict[str, Any]) -> None:
        if not ReviewerActionEventLogger._valid_uuid(event.get("event_id")):
            raise ReviewerActionLogError("event_log_malformed")
        ReviewerActionEventLogger._valid_timestamp(event.get("event_time_utc"))
        event_type = event.get("event_type")
        if event_type == "case_processed":
            if set(event) != _CASE_EVENT_KEYS:
                raise ReviewerActionLogError("event_log_malformed")
            if event.get("validation_status") not in {"valid", "invalid"} or event.get("output_status") not in {
                "accepted_for_review", "invalid_input", "research_output_unavailable", "processing_error",
            }:
                raise ReviewerActionLogError("event_log_malformed")
            case_id, run_id = event.get("pilot_case_id"), event.get("pilot_run_id")
            if case_id is not None and (not isinstance(case_id, str) or SAFE_CASE_ID.fullmatch(case_id) is None):
                raise ReviewerActionLogError("event_log_malformed")
            if run_id is not None and (not isinstance(run_id, str) or SAFE_RUN_ID.fullmatch(run_id) is None):
                raise ReviewerActionLogError("event_log_malformed")
            codes = event.get("error_codes")
            duration = event.get("processing_duration_ms")
            if not isinstance(codes, list) or any(not isinstance(code, str) for code in codes):
                raise ReviewerActionLogError("event_log_malformed")
            if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration < 0:
                raise ReviewerActionLogError("event_log_malformed")
        elif event_type == "reviewer_action_recorded":
            if set(event) != _REVIEW_EVENT_KEYS:
                raise ReviewerActionLogError("event_log_malformed")
            if not isinstance(event.get("source_event_id"), str) or not ReviewerActionEventLogger._valid_uuid(event["source_event_id"]):
                raise ReviewerActionLogError("event_log_malformed")
            if not isinstance(event.get("reviewer_id"), str) or SAFE_REVIEWER_ID.fullmatch(event["reviewer_id"]) is None:
                raise ReviewerActionLogError("event_log_malformed")
            if (
                not isinstance(event.get("pilot_case_id"), str)
                or SAFE_CASE_ID.fullmatch(event["pilot_case_id"]) is None
                or not isinstance(event.get("pilot_run_id"), str)
                or SAFE_RUN_ID.fullmatch(event["pilot_run_id"]) is None
            ):
                raise ReviewerActionLogError("event_log_malformed")
            if (
                event.get("validation_status") != "valid"
                or event.get("output_status") not in {"accepted_for_review", "research_output_unavailable"}
                or event.get("reviewer_action") not in REVIEW_ACTIONS
                or (event.get("reason_code") is not None and event.get("reason_code") not in REASON_CODES)
                or type(event.get("note_present")) is not bool
            ):
                raise ReviewerActionLogError("event_log_malformed")
            if event["reviewer_action"] in {"escalate", "override_ignore_suggestion"} and event.get("reason_code") is None:
                raise ReviewerActionLogError("event_log_malformed")
            if event.get("reason_code") == "other_non_sensitive" and event.get("note_present") is not True:
                raise ReviewerActionLogError("event_log_malformed")
            if event["reviewer_action"] == "override_ignore_suggestion" and event["output_status"] != "accepted_for_review":
                raise ReviewerActionLogError("event_log_malformed")
        else:
            raise ReviewerActionLogError("event_log_malformed")
        if (
            event.get("schema_version") != SCHEMA_VERSION
            or event.get("model_version") != FROZEN_MODEL_VERSION
            or event.get("config_version") != FROZEN_CONFIG_VERSION
        ):
            raise ReviewerActionLogError("event_log_malformed")
        verified, inference = event.get("artifact_verified"), event.get("inference_called")
        if type(verified) is not bool or type(inference) is not bool:
            raise ReviewerActionLogError("event_log_malformed")
        hashes, used = event.get("verified_artifact_hashes"), event.get("model_version_used")
        if verified:
            if inference is not True or used != FROZEN_MODEL_VERSION or hashes != FROZEN_EXPECTED_HASHES:
                raise ReviewerActionLogError("event_log_malformed")
        elif inference is not False or used is not None or hashes != {}:
            raise ReviewerActionLogError("event_log_malformed")

    @staticmethod
    def _valid_uuid(value: Any) -> bool:
        if not isinstance(value, str):
            return False
        try:
            return str(uuid.UUID(value)) == value
        except (ValueError, AttributeError):
            return False

    @staticmethod
    def _valid_timestamp(value: Any) -> None:
        if not isinstance(value, str) or not value.endswith("Z"):
            raise ReviewerActionLogError("event_log_timestamp_invalid")
        try:
            parsed = datetime.fromisoformat(value[:-1] + "+00:00")
        except ValueError:
            raise ReviewerActionLogError("event_log_timestamp_invalid") from None
        if parsed.tzinfo != timezone.utc:
            raise ReviewerActionLogError("event_log_timestamp_invalid")
