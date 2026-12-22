"""Offline validator for the S5.2 synthetic pilot input contract.

This module reads only configs/pilot_contract_v1.yaml. It does not read data,
load artifacts, or call a model. Domain rules marked provisional remain subject
to owner/QA review.
"""

from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping

import yaml


CONTRACT_PATH = Path(__file__).resolve().parents[1] / "configs" / "pilot_contract_v1.yaml"
with CONTRACT_PATH.open("r", encoding="utf-8") as contract_file:
    CONTRACT = yaml.safe_load(contract_file)

SCHEMA_VERSION = CONTRACT["contract"]["schema_version"]
ENVELOPE_SCHEMA = CONTRACT["envelope"]
REQUIRED_ENVELOPE_FIELDS = tuple(CONTRACT["contract"]["envelope_required"])
OPTIONAL_ENVELOPE_FIELDS = tuple(CONTRACT["contract"]["envelope_optional"])
ENVELOPE_FIELDS = frozenset((*REQUIRED_ENVELOPE_FIELDS, *OPTIONAL_ENVELOPE_FIELDS))
FEATURE_SCHEMA = CONTRACT["features"]
FORBIDDEN_FIELDS = frozenset(CONTRACT["contract"]["caller_forbidden_fields"])
FORBIDDEN_CASEFOLD = frozenset(field.casefold() for field in FORBIDDEN_FIELDS)
SENSITIVE_TOKENS = ("name", "email", "phone", "telephone", "address", "ssn", "account", "policy_number", "claim_number")
FIELD_PATHS = frozenset((*ENVELOPE_FIELDS, *FEATURE_SCHEMA.keys()))


@dataclass(frozen=True)
class ValidationIssue:
    error_code: str
    field_path: str


@dataclass(frozen=True)
class ValidationResult:
    valid: bool
    output_status: str
    feature_complete: bool
    missing_feature_paths: tuple[str, ...]
    explicit_null_feature_paths: tuple[str, ...]
    manual_review_allowed: bool
    inference_called: bool
    research_output_eligible: bool
    errors: tuple[ValidationIssue, ...]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _safe_path(key: object, prefix: str = "") -> str:
    """Return schema-known paths only; never copy caller-controlled keys."""
    if not isinstance(key, str) or key not in FIELD_PATHS:
        return f"{prefix}.<unknown_field>" if prefix else "<unknown_field>"
    return f"{prefix}.{key}" if prefix else key


def _type_ok(value: Any, expected: str) -> bool:
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "object":
        return isinstance(value, Mapping)
    return False


def _field_category(name: str) -> str:
    lowered = name.casefold()
    if lowered == "split_4way":
        return "forbidden_split_field"
    if lowered in {"county_tier", "density_tier"}:
        return "forbidden_routing_metadata"
    if lowered == "county_fips":
        return "misplaced_routing_metadata"
    if lowered.startswith("amountpaidon"):
        return "forbidden_payment_field"
    if lowered.startswith("nonpaymentreason"):
        return "forbidden_payment_reason_field"
    if lowered in {"cpi_u", "cpi_factor_2020"} or "cpi" in lowered:
        return "forbidden_cpi_field"
    if lowered in {
        "y_log_core_real", "core_net_loss_real_2020", "total_net_loss_real_2020",
        "core_net_loss_nom", "total_net_loss_nom", "total_limit_nom", "building_damage_ratio",
    } or "target" in lowered:
        return "forbidden_target_field"
    if lowered in FORBIDDEN_CASEFOLD:
        return "forbidden_field"
    if any(token in lowered for token in SENSITIVE_TOKENS):
        return "sensitive_field_forbidden"
    return "unknown_field"


def _validate_scalar(value: Any, spec: Mapping[str, Any], path: str, errors: list[ValidationIssue]) -> None:
    expected = spec["type"]
    if value is None:
        if not spec.get("nullable", False):
            errors.append(ValidationIssue("null_not_allowed", path))
        return

    if not _type_ok(value, expected):
        errors.append(ValidationIssue("invalid_type", path))
        return

    if expected == "string":
        if not value.strip():
            errors.append(ValidationIssue("empty_string", path))
            return
        if "pattern" in spec and re.fullmatch(spec["pattern"], value) is None:
            errors.append(ValidationIssue("invalid_format", path))
        if "max_length" in spec and len(value) > spec["max_length"]:
            errors.append(ValidationIssue("out_of_domain", path))
        if "const" in spec and value != spec["const"]:
            errors.append(ValidationIssue("unsupported_value", path))
        if "enum" in spec and value not in spec["enum"]:
            errors.append(ValidationIssue("unsupported_value", path))
        return

    if expected in {"number", "integer"}:
        try:
            finite = math.isfinite(float(value))
        except (OverflowError, ValueError):
            finite = False
        if not finite:
            errors.append(ValidationIssue("non_finite_number", path))
            return
        if "minimum" in spec and value < spec["minimum"]:
            errors.append(ValidationIssue("out_of_domain", path))
        if "maximum" in spec and value > spec["maximum"]:
            errors.append(ValidationIssue("out_of_domain", path))


def validate_case(payload: Any) -> ValidationResult:
    """Validate one caller input without mutating it or performing inference."""
    errors: list[ValidationIssue] = []
    missing_features: list[str] = []
    null_features: list[str] = []

    if not isinstance(payload, Mapping):
        return ValidationResult(
            valid=False, output_status="invalid_input", feature_complete=False,
            missing_feature_paths=(), explicit_null_feature_paths=(),
            manual_review_allowed=False, inference_called=False,
            research_output_eligible=False,
            errors=(ValidationIssue("invalid_envelope_type", "<root>"),),
        )

    for key in payload:
        if key not in ENVELOPE_FIELDS:
            errors.append(ValidationIssue(_field_category(str(key)), "<unknown_field>"))

    for field in REQUIRED_ENVELOPE_FIELDS:
        spec = ENVELOPE_SCHEMA[field]
        path = _safe_path(field)
        if field not in payload:
            errors.append(ValidationIssue("missing_required_field", path))
        else:
            _validate_scalar(payload[field], spec, path, errors)

    for field in OPTIONAL_ENVELOPE_FIELDS:
        if field in payload:
            _validate_scalar(payload[field], ENVELOPE_SCHEMA[field], _safe_path(field), errors)

    features_value = payload.get("features")
    features_is_mapping = isinstance(features_value, Mapping)
    if features_is_mapping:
        supplied_features = features_value
        for field in supplied_features:
            if field not in FEATURE_SCHEMA:
                errors.append(ValidationIssue(_field_category(str(field)), "features.<unknown_field>"))
        for field, spec in FEATURE_SCHEMA.items():
            path = _safe_path(field, "features")
            if field not in supplied_features:
                missing_features.append(path)
                continue
            value = supplied_features[field]
            if value is None:
                null_features.append(path)
            _validate_scalar(value, spec, path, errors)
    valid = not errors
    feature_complete = valid and features_is_mapping and not missing_features and not null_features
    output_status = "invalid_input" if not valid else "research_output_unavailable"
    return ValidationResult(
        valid=valid,
        output_status=output_status,
        feature_complete=feature_complete,
        missing_feature_paths=tuple(missing_features),
        explicit_null_feature_paths=tuple(null_features),
        manual_review_allowed=valid,
        inference_called=False,
        research_output_eligible=False,
        errors=tuple(errors),
    )
