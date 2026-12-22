"""S5.4B1 safe operational observations for synthetic replay runs.

The feedback vocabulary and intervention taxonomy are provisional. This module
records only explicit reviewer/operator observations and never synthesizes
feedback, durations, or model outputs.
"""

from __future__ import annotations

import json
import math
import os
import re
import stat
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from scripts.phase5_file_perms import is_private_dir, is_private_file
from scripts.phase5_pilot_contract import SCHEMA_VERSION
from scripts.phase5_pilot_review import SAFE_CASE_ID, SAFE_REVIEWER_ID, SAFE_RUN_ID
from scripts.phase5_pilot_review_log import ReviewerActionEventLogger, ReviewerActionLogError
from scripts.phase5_pilot_service import JsonlEventLog
from scripts.phase5_pilot_service import OUTPUT_STATUSES
from scripts.phase5_pilot_wrapper import FROZEN_CONFIG_VERSION, FROZEN_MODEL_VERSION


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPLAY_ROOT = PROJECT_ROOT / "output" / "phase5_replay"
OBSERVATION_FILENAME = "review_observations.jsonl"
OBSERVATION_SCHEMA_VERSION = "s5.4-observation.v1"
OPERATOR_OBSERVATION_FILENAME = "operator_observations.jsonl"
OPERATOR_OBSERVATION_SCHEMA_VERSION = "s5.4-operator-observation.v1"

# Provisional choices for owner/QA review; not approved scales or policy.
UNDERSTANDABILITY_VALUES = frozenset({"clear", "partly_clear", "unclear"})
OPERATOR_INTERVENTION_REASONS = frozenset({
    "input_correction",
    "manual_reprocessing",
    "audit_log_check",
    "workflow_recovery",
})
FEEDBACK_AVAILABILITY = frozenset({"not_prompted", "not_received", "measured"})
INTERVENTION_TRACKING = frozenset({"complete", "unavailable"})
_OBSERVATION_LOCK = threading.Lock()
_OBSERVATION_KEYS = {
    "observation_id", "observation_schema_version", "event_type", "pilot_run_id",
    "pilot_case_id", "reviewer_id", "source_event_id", "reviewer_event_id",
    "observed_at_utc", "review_duration_ms", "feedback_prompted", "feedback_received",
    "feedback_availability", "understandability_feedback", "intervention_tracking_status",
    "intervention_occurred", "intervention_reason_code", "schema_version", "model_version",
    "model_version_used", "config_version", "artifact_verified", "inference_called",
}
_OPERATOR_OBSERVATION_KEYS = {
    "event_id", "operator_observation_schema_version", "submission_id", "event_type",
    "pilot_run_id", "pilot_case_id", "source_event_id", "observed_at_utc",
    "reason_code", "schema_version", "model_version", "model_version_used",
    "config_version", "artifact_verified", "inference_called", "verified_artifact_hashes",
}
_OPERATOR_LOCK = threading.Lock()


class ObservationError(RuntimeError):
    """Safe observation refusal without payload or exception details."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class ReviewObservationHandle:
    """Opaque in-process token returned when a synthetic case is presented."""

    token: str


@dataclass(frozen=True)
class _ReviewStart:
    run_id: str
    case_id: str
    reviewer_id: str
    source_event_id: str
    started_ns: int


class ReplayObservationRecorder:
    """Record one observation for a real reviewer event inside one replay run."""

    def __init__(
        self,
        run_dir: str | Path,
        *,
        clock_ns: Callable[[], int] = time.monotonic_ns,
        utc_now: Callable[[], str] | None = None,
    ) -> None:
        self.run_dir = Path(run_dir).absolute()
        self.run_id = self.run_dir.name
        self._clock_ns = clock_ns
        self._utc_now = utc_now or self._system_utc_now
        self._starts: dict[str, _ReviewStart] = {}
        self._stopped = False
        self._validate_run_directory()

    @property
    def observation_path(self) -> Path:
        return self.run_dir / OBSERVATION_FILENAME

    def begin_review(
        self,
        *,
        pilot_case_id: Any,
        reviewer_id: Any,
        source_event_id: Any,
        **unknown_fields: Any,
    ) -> ReviewObservationHandle:
        if self._stopped:
            raise ObservationError("observation_recorder_stopped")
        if unknown_fields:
            raise ObservationError("observation_unknown_field")
        if not self._safe_id(self.run_id, SAFE_RUN_ID):
            raise ObservationError("observation_run_id_invalid")
        if not self._safe_id(pilot_case_id, SAFE_CASE_ID):
            raise ObservationError("observation_case_id_invalid")
        if not self._safe_id(reviewer_id, SAFE_REVIEWER_ID):
            raise ObservationError("observation_reviewer_id_invalid")
        if not self._valid_uuid(source_event_id):
            raise ObservationError("observation_source_event_invalid")
        source = self._verified_source_event(source_event_id, pilot_case_id)
        if source is None:
            raise ObservationError("observation_source_event_unavailable")
        started_ns = self._read_clock()
        token = str(uuid.uuid4())
        self._starts[token] = _ReviewStart(
            self.run_id, pilot_case_id, reviewer_id, source_event_id, started_ns,
        )
        return ReviewObservationHandle(token)

    def confirm_review(
        self,
        handle: ReviewObservationHandle,
        *,
        reviewer_event_id: Any,
        feedback_prompted: Any,
        feedback_received: Any,
        understandability_feedback: Any = None,
        intervention_tracking_status: Any,
        intervention_occurred: Any = None,
        intervention_reason_code: Any = None,
        **unknown_fields: Any,
    ) -> dict[str, Any]:
        if self._stopped:
            raise ObservationError("observation_recorder_stopped")
        if unknown_fields:
            self._starts.pop(handle.token, None) if isinstance(handle, ReviewObservationHandle) else None
            raise ObservationError("observation_unknown_field")
        if not isinstance(handle, ReviewObservationHandle) or not isinstance(handle.token, str):
            raise ObservationError("observation_handle_invalid")
        start = self._starts.get(handle.token)
        if start is None:
            raise ObservationError("observation_handle_unavailable")
        if not self._valid_uuid(reviewer_event_id):
            self._starts.pop(handle.token, None)
            raise ObservationError("observation_reviewer_event_invalid")
        self._validate_observation_values(
            feedback_prompted, feedback_received, understandability_feedback,
            intervention_tracking_status, intervention_occurred, intervention_reason_code,
        )
        finished_ns = self._read_clock()
        duration_ns = finished_ns - start.started_ns
        if duration_ns < 0:
            self._starts.pop(handle.token, None)
            raise ObservationError("observation_duration_invalid")
        duration_ms = duration_ns / 1_000_000.0
        if not math.isfinite(duration_ms):
            self._starts.pop(handle.token, None)
            raise ObservationError("observation_duration_invalid")

        with _OBSERVATION_LOCK:
            source, review = self._verified_review_correlation(start, reviewer_event_id)
            if source is None or review is None:
                self._starts.pop(handle.token, None)
                raise ObservationError("observation_review_correlation_invalid")
            existing = self._read_observations()
            for row in existing:
                if row["reviewer_event_id"] == reviewer_event_id:
                    self._starts.pop(handle.token, None)
                    raise ObservationError("observation_duplicate")
                if row["source_event_id"] == start.source_event_id and row["reviewer_id"] == start.reviewer_id:
                    self._starts.pop(handle.token, None)
                    raise ObservationError("observation_conflict")
            observed_at = self._read_utc()
            record = {
                "observation_id": str(uuid.uuid4()),
                "observation_schema_version": OBSERVATION_SCHEMA_VERSION,
                "event_type": "review_observation_recorded",
                "pilot_run_id": start.run_id,
                "pilot_case_id": start.case_id,
                "reviewer_id": start.reviewer_id,
                "source_event_id": start.source_event_id,
                "reviewer_event_id": reviewer_event_id,
                "observed_at_utc": observed_at,
                "review_duration_ms": duration_ms,
                "feedback_prompted": feedback_prompted,
                "feedback_received": feedback_received,
                "feedback_availability": (
                    "measured" if feedback_received else "not_received" if feedback_prompted else "not_prompted"
                ),
                "understandability_feedback": understandability_feedback,
                "intervention_tracking_status": intervention_tracking_status,
                "intervention_occurred": intervention_occurred,
                "intervention_reason_code": intervention_reason_code,
                "schema_version": SCHEMA_VERSION,
                "model_version": FROZEN_MODEL_VERSION,
                "model_version_used": None,
                "config_version": FROZEN_CONFIG_VERSION,
                "artifact_verified": False,
                "inference_called": False,
            }
            self._validate_record(record)
            self._starts.pop(handle.token, None)
            self._append_record(record)
            # Return a fresh safe dict: the persisted record contains no note or payload.
            return dict(record)

    @staticmethod
    def not_measured() -> dict[str, Any]:
        """Explicit unavailable shape for a run with no recorded observation."""
        return {
            "measurement_status": "not_measured",
            "review_duration_ms": None,
            "feedback_availability": "unavailable",
            "understandability_feedback": None,
            "intervention_tracking_status": "unavailable",
            "intervention_occurred": None,
            "intervention_reason_code": None,
        }

    def _validate_run_directory(self) -> None:
        if SAFE_RUN_ID.fullmatch(self.run_id) is None:
            raise ObservationError("observation_run_id_invalid")
        root = REPLAY_ROOT.absolute()
        try:
            relative = self.run_dir.relative_to(root)
        except ValueError:
            raise ObservationError("observation_path_outside_replay_root") from None
        if len(relative.parts) != 1:
            raise ObservationError("observation_path_outside_replay_root")
        self._check_components(self.run_dir)
        try:
            info = os.lstat(self.run_dir)
        except OSError:
            raise ObservationError("observation_run_directory_unavailable") from None
        if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode) or not is_private_dir(self.run_dir, info.st_mode):
            raise ObservationError("observation_run_directory_rejected")
        self._validate_manifest()

    def _validate_manifest(self) -> None:
        path = self.run_dir / "run_manifest.json"
        data = self._read_regular_file(path, missing_ok=False)
        try:
            manifest = json.loads(data, parse_constant=lambda _value: (_ for _ in ()).throw(ValueError()))
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            raise ObservationError("observation_manifest_invalid") from None
        if not isinstance(manifest, dict) or (
            manifest.get("run_id") != self.run_id
            or manifest.get("run_mode") != "developer_preview"
            or manifest.get("approval_status") != "pending"
            or manifest.get("inference_enabled") is not False
            or manifest.get("artifact_verified") is not False
            or manifest.get("inference_called") is not False
            or manifest.get("model_version_used") is not None
            or manifest.get("schema_version") != SCHEMA_VERSION
            or manifest.get("model_version") != FROZEN_MODEL_VERSION
            or manifest.get("config_version") != FROZEN_CONFIG_VERSION
        ):
            raise ObservationError("observation_manifest_invalid")

    def _verified_source_event(self, source_event_id: str, case_id: str) -> dict[str, Any] | None:
        events = self._read_verified_audit_events()
        matches = [
            event for event in events
            if event.get("event_type") == "case_processed" and event.get("event_id") == source_event_id
        ]
        if len(matches) != 1:
            return None
        source = matches[0]
        if (
            source.get("pilot_case_id") != case_id
            or source.get("pilot_run_id") != self.run_id
            or source.get("validation_status") != "valid"
            or source.get("output_status") != "research_output_unavailable"
            or not self._canonical_provenance(source)
        ):
            return None
        return source

    def _verified_review_correlation(
        self, start: _ReviewStart, reviewer_event_id: str,
    ) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        events = self._read_verified_audit_events()
        sources = [
            event for event in events
            if event.get("event_type") == "case_processed" and event.get("event_id") == start.source_event_id
        ]
        reviews = [
            event for event in events
            if event.get("event_type") == "reviewer_action_recorded" and event.get("event_id") == reviewer_event_id
        ]
        if len(sources) != 1 or len(reviews) != 1:
            return None, None
        source, review = sources[0], reviews[0]
        if (
            source.get("pilot_case_id") != start.case_id
            or source.get("pilot_run_id") != start.run_id
            or source.get("output_status") != "research_output_unavailable"
            or source.get("validation_status") != "valid"
            or review.get("source_event_id") != source.get("event_id")
            or review.get("pilot_case_id") != start.case_id
            or review.get("pilot_run_id") != start.run_id
            or review.get("reviewer_id") != start.reviewer_id
            or review.get("validation_status") != source.get("validation_status")
            or review.get("output_status") != source.get("output_status")
            or any(review.get(key) != source.get(key) for key in (
                "schema_version", "model_version", "model_version_used", "config_version",
                "artifact_verified", "inference_called", "verified_artifact_hashes",
            ))
            or not self._canonical_provenance(source)
            or not self._canonical_provenance(review)
        ):
            return None, None
        return source, review

    def _read_verified_audit_events(self) -> list[dict[str, Any]]:
        event_path = self.run_dir / "events.jsonl"
        self._check_target(event_path, missing_ok=False)
        log = JsonlEventLog(event_path, trusted_root=self.run_dir)
        try:
            return ReviewerActionEventLogger(log)._read_events()
        except ReviewerActionLogError:
            raise ObservationError("observation_audit_log_invalid") from None

    def _read_observations(self) -> list[dict[str, Any]]:
        path = self.observation_path
        data = self._read_regular_file(path, missing_ok=True)
        if not data:
            return []
        if not data.endswith(b"\n"):
            raise ObservationError("observation_log_malformed")
        rows: list[dict[str, Any]] = []
        try:
            for line in data.splitlines():
                row = json.loads(line, parse_constant=lambda _value: (_ for _ in ()).throw(ValueError()))
                if not isinstance(row, dict):
                    raise ValueError
                self._validate_record(row)
                rows.append(row)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            raise ObservationError("observation_log_malformed") from None
        if len({row["observation_id"] for row in rows}) != len(rows):
            raise ObservationError("observation_duplicate")
        if len({row["reviewer_event_id"] for row in rows}) != len(rows):
            raise ObservationError("observation_duplicate")
        if len({(row["source_event_id"], row["reviewer_id"]) for row in rows}) != len(rows):
            raise ObservationError("observation_conflict")
        for row in rows:
            if row["pilot_run_id"] != self.run_id:
                raise ObservationError("observation_record_invalid")
            start = _ReviewStart(
                row["pilot_run_id"], row["pilot_case_id"], row["reviewer_id"],
                row["source_event_id"], 0,
            )
            source, review = self._verified_review_correlation(start, row["reviewer_event_id"])
            if source is None or review is None:
                raise ObservationError("observation_review_correlation_invalid")
        return rows

    def _append_record(self, record: dict[str, Any]) -> None:
        path = self.observation_path
        self._check_target(path, missing_ok=True)
        try:
            JsonlEventLog(path, trusted_root=self.run_dir).append(record)
        except Exception:
            self._stopped = True
            raise ObservationError("observation_write_failed") from None

    @classmethod
    def _validate_record(cls, row: dict[str, Any]) -> None:
        if set(row) != _OBSERVATION_KEYS or (
            not cls._valid_uuid(row.get("observation_id"))
            or row.get("observation_schema_version") != OBSERVATION_SCHEMA_VERSION
            or row.get("event_type") != "review_observation_recorded"
            or not isinstance(row.get("pilot_run_id"), str) or SAFE_RUN_ID.fullmatch(row["pilot_run_id"]) is None
            or not isinstance(row.get("pilot_case_id"), str) or SAFE_CASE_ID.fullmatch(row["pilot_case_id"]) is None
            or not isinstance(row.get("reviewer_id"), str) or SAFE_REVIEWER_ID.fullmatch(row["reviewer_id"]) is None
            or not cls._valid_uuid(row.get("source_event_id"))
            or not cls._valid_uuid(row.get("reviewer_event_id"))
            or not cls._valid_utc(row.get("observed_at_utc"))
        ):
            raise ObservationError("observation_record_invalid")
        duration = row.get("review_duration_ms")
        if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration < 0:
            raise ObservationError("observation_duration_invalid")
        try:
            cls._validate_observation_values(
                row.get("feedback_prompted"), row.get("feedback_received"), row.get("understandability_feedback"),
                row.get("intervention_tracking_status"), row.get("intervention_occurred"),
                row.get("intervention_reason_code"),
            )
        except ObservationError as exc:
            raise ObservationError("observation_record_invalid") from None
        if (
            row.get("schema_version") != SCHEMA_VERSION
            or row.get("model_version") != FROZEN_MODEL_VERSION
            or row.get("model_version_used") is not None
            or row.get("config_version") != FROZEN_CONFIG_VERSION
            or row.get("artifact_verified") is not False
            or row.get("inference_called") is not False
        ):
            raise ObservationError("observation_provenance_invalid")
        expected_feedback_availability = (
            "measured" if row.get("feedback_received") else
            "not_received" if row.get("feedback_prompted") else "not_prompted"
        )
        if row.get("feedback_availability") != expected_feedback_availability:
            raise ObservationError("observation_record_invalid")

    @staticmethod
    def _validate_observation_values(
        feedback_prompted: Any,
        feedback_received: Any,
        understandability_feedback: Any,
        intervention_tracking_status: Any,
        intervention_occurred: Any,
        intervention_reason_code: Any,
    ) -> None:
        if type(feedback_prompted) is not bool or type(feedback_received) is not bool:
            raise ObservationError("observation_feedback_invalid")
        if feedback_received:
            if not feedback_prompted or not isinstance(understandability_feedback, str) or understandability_feedback not in UNDERSTANDABILITY_VALUES:
                raise ObservationError("observation_feedback_invalid")
        elif understandability_feedback is not None:
            raise ObservationError("observation_feedback_invalid")
        if not isinstance(intervention_tracking_status, str) or intervention_tracking_status not in INTERVENTION_TRACKING:
            raise ObservationError("observation_intervention_tracking_invalid")
        if intervention_tracking_status == "complete":
            if type(intervention_occurred) is not bool:
                raise ObservationError("observation_intervention_tracking_invalid")
            if intervention_occurred:
                if not isinstance(intervention_reason_code, str) or intervention_reason_code not in OPERATOR_INTERVENTION_REASONS:
                    raise ObservationError("observation_intervention_reason_invalid")
            elif intervention_reason_code is not None:
                raise ObservationError("observation_intervention_reason_invalid")
        elif intervention_occurred is not None or intervention_reason_code is not None:
            raise ObservationError("observation_intervention_tracking_invalid")

    def _read_clock(self) -> int:
        try:
            value = self._clock_ns()
        except Exception:
            raise ObservationError("observation_clock_unavailable") from None
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ObservationError("observation_clock_invalid")
        return value

    def _read_utc(self) -> str:
        try:
            value = self._utc_now()
        except Exception:
            raise ObservationError("observation_timestamp_unavailable") from None
        if not self._valid_utc(value):
            raise ObservationError("observation_timestamp_invalid")
        return value

    @staticmethod
    def _system_utc_now() -> str:
        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    @staticmethod
    def _safe_id(value: Any, pattern: re.Pattern[str]) -> bool:
        return isinstance(value, str) and pattern.fullmatch(value) is not None

    @staticmethod
    def _valid_uuid(value: Any) -> bool:
        if not isinstance(value, str):
            return False
        try:
            return str(uuid.UUID(value)) == value
        except (ValueError, AttributeError):
            return False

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
    def _canonical_provenance(event: dict[str, Any]) -> bool:
        return (
            event.get("schema_version") == SCHEMA_VERSION
            and event.get("model_version") == FROZEN_MODEL_VERSION
            and event.get("model_version_used") is None
            and event.get("config_version") == FROZEN_CONFIG_VERSION
            and event.get("artifact_verified") is False
            and event.get("inference_called") is False
            and event.get("verified_artifact_hashes") == {}
        )

    @classmethod
    def _check_components(cls, path: Path) -> None:
        current = Path(path.anchor)
        for part in path.parts[1:]:
            current = current / part
            try:
                info = os.lstat(current)
            except OSError:
                raise ObservationError("observation_path_unavailable") from None
            if stat.S_ISLNK(info.st_mode):
                raise ObservationError("observation_symlink_rejected")

    def _check_target(self, path: Path, *, missing_ok: bool) -> None:
        self._check_components(path.parent)
        try:
            info = os.lstat(path)
        except FileNotFoundError:
            if missing_ok:
                return
            raise ObservationError("observation_file_unavailable") from None
        except OSError:
            raise ObservationError("observation_path_unavailable") from None
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ObservationError("observation_file_rejected")
        if not is_private_file(path, info.st_mode):
            raise ObservationError("observation_file_permissions_invalid")

    def _read_regular_file(self, path: Path, *, missing_ok: bool) -> bytes:
        self._check_target(path, missing_ok=missing_ok)
        try:
            fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        except FileNotFoundError:
            if missing_ok:
                return b""
            raise ObservationError("observation_file_unavailable") from None
        except OSError:
            raise ObservationError("observation_file_unavailable") from None
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not is_private_file(path, info.st_mode):
                raise ObservationError("observation_file_rejected")
            with os.fdopen(fd, "rb", closefd=False) as stream:
                return stream.read()
        except ObservationError:
            raise
        except OSError:
            raise ObservationError("observation_file_unavailable") from None
        finally:
            os.close(fd)


class OperatorObservationRecorder:
    """Independently record explicit operator intervention tracking per case.

    Several intervention events may be appended before one tracking-complete
    event. A completed case is immutable. This log is separate from reviewer
    actions and legacy ``review_observations.jsonl`` records.
    """

    def __init__(self, run_dir: str | Path, *, utc_now: Callable[[], str] | None = None) -> None:
        self.run_dir = Path(run_dir).absolute()
        self.run_id = self.run_dir.name
        self._utc_now = utc_now or ReplayObservationRecorder._system_utc_now
        self._stopped = False
        self._guard = ReplayObservationRecorder(self.run_dir)

    @property
    def observation_path(self) -> Path:
        return self.run_dir / OPERATOR_OBSERVATION_FILENAME

    def read_events(self) -> list[dict[str, Any]]:
        if self._stopped:
            raise ObservationError("operator_recorder_stopped")
        with _OPERATOR_LOCK:
            return [dict(row) for row in self._read_operator_events()]

    def record_intervention(
        self, *, pilot_case_id: Any, source_event_id: Any, reason_code: Any,
        submission_id: Any,
    ) -> dict[str, Any]:
        if not isinstance(reason_code, str) or reason_code not in OPERATOR_INTERVENTION_REASONS:
            raise ObservationError("operator_intervention_reason_invalid")
        return self._record(
            event_type="operator_intervention_recorded", pilot_case_id=pilot_case_id,
            source_event_id=source_event_id, reason_code=reason_code, submission_id=submission_id,
        )

    def complete_tracking(
        self, *, pilot_case_id: Any, source_event_id: Any, submission_id: Any,
    ) -> dict[str, Any]:
        return self._record(
            event_type="operator_tracking_completed", pilot_case_id=pilot_case_id,
            source_event_id=source_event_id, reason_code=None, submission_id=submission_id,
        )

    def _record(
        self, *, event_type: str, pilot_case_id: Any, source_event_id: Any,
        reason_code: Any, submission_id: Any,
    ) -> dict[str, Any]:
        if self._stopped:
            raise ObservationError("operator_recorder_stopped")
        if event_type not in {"operator_intervention_recorded", "operator_tracking_completed"}:
            raise ObservationError("operator_event_type_invalid")
        if not isinstance(pilot_case_id, str) or SAFE_CASE_ID.fullmatch(pilot_case_id) is None:
            raise ObservationError("operator_case_id_invalid")
        if not isinstance(source_event_id, str) or not ReplayObservationRecorder._valid_uuid(source_event_id):
            raise ObservationError("operator_source_event_invalid")
        if not isinstance(submission_id, str) or not ReplayObservationRecorder._valid_uuid(submission_id):
            raise ObservationError("operator_submission_id_invalid")
        source = self._verified_case_event(pilot_case_id, source_event_id)
        if source is None:
            raise ObservationError("operator_source_event_unavailable")

        with _OPERATOR_LOCK:
            rows = self._read_operator_events()
            prior_submission = next((row for row in rows if row["submission_id"] == submission_id), None)
            if prior_submission is not None:
                same = all(prior_submission.get(key) == value for key, value in {
                    "event_type": event_type, "pilot_case_id": pilot_case_id,
                    "source_event_id": source_event_id, "reason_code": reason_code,
                }.items())
                if same:
                    return {**prior_submission, "already_recorded": True}
                raise ObservationError("operator_submission_conflict")

            matching_case = [row for row in rows if row["source_event_id"] == source_event_id]
            if any(row["event_type"] == "operator_tracking_completed" for row in matching_case):
                raise ObservationError("operator_tracking_already_complete")
            if event_type == "operator_tracking_completed" and any(
                row["event_type"] == "operator_tracking_completed" for row in matching_case
            ):
                raise ObservationError("operator_tracking_duplicate")

            try:
                observed_at = self._utc_now()
            except Exception:
                raise ObservationError("operator_timestamp_unavailable") from None
            if not ReplayObservationRecorder._valid_utc(observed_at):
                raise ObservationError("operator_timestamp_invalid")
            record = {
                "event_id": str(uuid.uuid4()),
                "operator_observation_schema_version": OPERATOR_OBSERVATION_SCHEMA_VERSION,
                "submission_id": submission_id,
                "event_type": event_type,
                "pilot_run_id": self.run_id,
                "pilot_case_id": pilot_case_id,
                "source_event_id": source_event_id,
                "observed_at_utc": observed_at,
                "reason_code": reason_code,
                "schema_version": SCHEMA_VERSION,
                "model_version": FROZEN_MODEL_VERSION,
                "model_version_used": None,
                "config_version": FROZEN_CONFIG_VERSION,
                "artifact_verified": False,
                "inference_called": False,
                "verified_artifact_hashes": {},
            }
            self._validate_record(record)
            try:
                self._guard._check_target(self.observation_path, missing_ok=True)
                JsonlEventLog(self.observation_path, trusted_root=self.run_dir).append(record)
            except Exception:
                self._stopped = True
                raise ObservationError("operator_observation_write_failed") from None
            return dict(record)

    def _verified_case_event(self, case_id: str, source_event_id: str) -> dict[str, Any] | None:
        try:
            events = self._read_case_events()
        except Exception:
            raise ObservationError("operator_case_event_log_invalid") from None
        matches = [row for row in events if row.get("event_id") == source_event_id]
        if len(matches) != 1:
            return None
        source = matches[0]
        if (
            source.get("event_type") != "case_processed"
            or source.get("pilot_case_id") != case_id
            or source.get("pilot_run_id") != self.run_id
            or source.get("output_status") not in OUTPUT_STATUSES
            or source.get("validation_status") not in {"valid", "invalid"}
            or not self._canonical_provenance(source)
            or not ReplayObservationRecorder._valid_utc(source.get("event_time_utc"))
        ):
            return None
        return source

    def _read_case_events(self) -> list[dict[str, Any]]:
        path = self.run_dir / "events.jsonl"
        self._guard._check_target(path, missing_ok=False)
        return ReviewerActionEventLogger(JsonlEventLog(path, trusted_root=self.run_dir))._read_events()

    def _read_operator_events(self) -> list[dict[str, Any]]:
        data = self._guard._read_regular_file(self.observation_path, missing_ok=True)
        if not data:
            if self.observation_path.exists():
                raise ObservationError("operator_observation_log_partial")
            return []
        if not data.endswith(b"\n"):
            raise ObservationError("operator_observation_log_partial")
        try:
            rows = [json.loads(line, parse_constant=lambda _value: (_ for _ in ()).throw(ValueError())) for line in data.splitlines()]
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            raise ObservationError("operator_observation_log_malformed") from None
        if any(not isinstance(row, dict) for row in rows):
            raise ObservationError("operator_observation_log_malformed")
        ids: set[str] = set()
        submissions: set[str] = set()
        complete_sources: set[str] = set()
        for row in rows:
            self._validate_record(row)
            if row["event_id"] in ids or row["submission_id"] in submissions:
                raise ObservationError("operator_observation_duplicate")
            if row["source_event_id"] in complete_sources:
                raise ObservationError("operator_tracking_already_complete")
            ids.add(row["event_id"])
            submissions.add(row["submission_id"])
            if row["event_type"] == "operator_tracking_completed":
                if row["source_event_id"] in complete_sources:
                    raise ObservationError("operator_tracking_duplicate")
                complete_sources.add(row["source_event_id"])
        for row in rows:
            if self._verified_case_event(row["pilot_case_id"], row["source_event_id"]) is None:
                raise ObservationError("operator_case_correlation_invalid")
        return rows

    @classmethod
    def _validate_record(cls, row: dict[str, Any]) -> None:
        event_type = row.get("event_type")
        reason = row.get("reason_code")
        valid_reason = (event_type == "operator_intervention_recorded" and isinstance(reason, str) and reason in OPERATOR_INTERVENTION_REASONS) or (
            event_type == "operator_tracking_completed" and reason is None
        )
        if (
            set(row) != _OPERATOR_OBSERVATION_KEYS
            or event_type not in {"operator_intervention_recorded", "operator_tracking_completed"}
            or not valid_reason
            or row.get("operator_observation_schema_version") != OPERATOR_OBSERVATION_SCHEMA_VERSION
            or not ReplayObservationRecorder._valid_uuid(row.get("event_id"))
            or not ReplayObservationRecorder._valid_uuid(row.get("submission_id"))
            or not isinstance(row.get("pilot_run_id"), str)
            or SAFE_RUN_ID.fullmatch(row["pilot_run_id"]) is None
            or not isinstance(row.get("pilot_case_id"), str)
            or SAFE_CASE_ID.fullmatch(row["pilot_case_id"]) is None
            or not ReplayObservationRecorder._valid_uuid(row.get("source_event_id"))
            or not ReplayObservationRecorder._valid_utc(row.get("observed_at_utc"))
            or row.get("schema_version") != SCHEMA_VERSION
            or row.get("model_version") != FROZEN_MODEL_VERSION
            or row.get("model_version_used") is not None
            or row.get("config_version") != FROZEN_CONFIG_VERSION
            or row.get("artifact_verified") is not False
            or row.get("inference_called") is not False
            or row.get("verified_artifact_hashes") != {}
        ):
            raise ObservationError("operator_observation_record_invalid")

    @staticmethod
    def _canonical_provenance(source: dict[str, Any]) -> bool:
        return (
            source.get("schema_version") == SCHEMA_VERSION
            and source.get("model_version") == FROZEN_MODEL_VERSION
            and source.get("model_version_used") is None
            and source.get("config_version") == FROZEN_CONFIG_VERSION
            and source.get("artifact_verified") is False
            and source.get("inference_called") is False
            and source.get("verified_artifact_hashes") == {}
        )
