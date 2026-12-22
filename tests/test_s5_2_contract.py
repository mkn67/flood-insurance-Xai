"""Synthetic-only tests for the S5.2 input contract validator."""

from __future__ import annotations

import copy
import math
from pathlib import Path

import yaml

from scripts.phase5_pilot_contract import (
    ENVELOPE_FIELDS,
    FEATURE_SCHEMA,
    REQUIRED_ENVELOPE_FIELDS,
    SCHEMA_VERSION,
    validate_case,
)


ROOT = Path(__file__).resolve().parents[1]


def complete_case() -> dict:
    features = {}
    for name, spec in FEATURE_SCHEMA.items():
        if spec["type"] == "string":
            features[name] = "synthetic-value"
        elif spec["type"] == "integer":
            features[name] = int(spec.get("minimum", 1))
        else:
            lower = spec.get("minimum", 0)
            upper = spec.get("maximum", lower + 10)
            features[name] = float((lower + upper) / 2)
    return {
        "pilot_case_id": "synthetic-case-001",
        "pilot_run_id": "synthetic-run-001",
        "schema_version": SCHEMA_VERSION,
        "data_source": "synthetic",
        "features": features,
    }


def error_codes(result) -> set[str]:
    return {issue.error_code for issue in result.errors}


def test_synthetic_complete_case_is_valid_but_does_not_claim_inference() -> None:
    result = validate_case(complete_case())
    assert result.valid
    assert result.feature_complete
    assert result.manual_review_allowed
    assert result.output_status == "research_output_unavailable"
    assert not result.inference_called
    assert not result.research_output_eligible


def test_missing_required_envelope_field_is_invalid() -> None:
    case = complete_case()
    del case["pilot_run_id"]
    result = validate_case(case)
    assert not result.valid
    assert "missing_required_field" in error_codes(result)
    assert any(issue.field_path == "pilot_run_id" for issue in result.errors)


def test_wrong_schema_version_is_invalid() -> None:
    case = complete_case()
    case["schema_version"] = "pilot-input.v999"
    result = validate_case(case)
    assert not result.valid
    assert "unsupported_value" in error_codes(result)


def test_wrong_type_and_domain_are_invalid() -> None:
    wrong_type = complete_case()
    wrong_type["features"]["elevationDifference"] = "12.5"
    assert "invalid_type" in error_codes(validate_case(wrong_type))

    wrong_domain = complete_case()
    wrong_domain["features"]["latitude"] = 91.0
    assert "out_of_domain" in error_codes(validate_case(wrong_domain))


def test_post_loss_and_target_fields_are_rejected_without_echoing_values() -> None:
    for field, code in (
        ("waterDepth", "forbidden_field"),
        ("core_net_loss_real_2020", "forbidden_target_field"),
    ):
        case = complete_case()
        case["features"][field] = "DO_NOT_ECHO_THIS"
        result = validate_case(case)
        assert not result.valid
        assert code in error_codes(result)
        assert all("DO_NOT_ECHO_THIS" not in issue.field_path for issue in result.errors)


def test_unknown_split_and_sensitive_fields_are_rejected() -> None:
    for field, code in (
        ("unrecognized_input", "unknown_field"),
        ("split_4way", "forbidden_split_field"),
        ("email", "sensitive_field_forbidden"),
    ):
        case = complete_case()
        case["features"][field] = "synthetic-value"
        assert code in error_codes(validate_case(case))


def test_only_synthetic_data_source_is_accepted() -> None:
    case = complete_case()
    case["data_source"] = "historical"
    result = validate_case(case)
    assert not result.valid
    assert "unsupported_value" in error_codes(result)


def test_missing_feature_and_explicit_null_are_distinct_and_reviewable() -> None:
    missing = complete_case()
    del missing["features"]["latitude"]
    missing_result = validate_case(missing)
    assert missing_result.valid
    assert "features.latitude" in missing_result.missing_feature_paths
    assert "features.latitude" not in missing_result.explicit_null_feature_paths
    assert missing_result.output_status == "research_output_unavailable"

    explicit_null = complete_case()
    explicit_null["features"]["latitude"] = None
    null_result = validate_case(explicit_null)
    assert null_result.valid
    assert "features.latitude" in null_result.explicit_null_feature_paths
    assert "features.latitude" not in null_result.missing_feature_paths
    assert null_result.output_status == "research_output_unavailable"


def test_nan_infinity_and_boolean_numeric_values_are_rejected() -> None:
    for bad in (math.nan, math.inf, -math.inf, True):
        case = complete_case()
        case["features"]["elevationDifference"] = bad
        result = validate_case(case)
        assert not result.valid
        assert "non_finite_number" in error_codes(result) if isinstance(bad, float) else "invalid_type" in error_codes(result)


def test_validator_does_not_mutate_input() -> None:
    case = complete_case()
    before = copy.deepcopy(case)
    validate_case(case)
    assert case == before


def test_contract_has_exactly_the_frozen_50_features() -> None:
    frozen = yaml.safe_load((ROOT / "configs" / "config.yaml").read_text(encoding="utf-8"))["features"]
    frozen_names = set(frozen["openfema_features"] + frozen["svi_features"] + frozen["noaa_features"])
    assert len(frozen_names) == 50
    assert set(FEATURE_SCHEMA) == frozen_names


def test_missing_null_and_wrong_type_features_object_are_invalid() -> None:
    missing = complete_case()
    del missing["features"]
    missing_result = validate_case(missing)
    assert not missing_result.valid
    assert "missing_required_field" in error_codes(missing_result)
    assert not missing_result.feature_complete

    for bad_features in (None, [], "not-an-object"):
        case = complete_case()
        case["features"] = bad_features
        result = validate_case(case)
        assert not result.valid
        assert not result.feature_complete
        assert "invalid_type" in error_codes(result) or "null_not_allowed" in error_codes(result)


def test_invalid_input_never_reports_feature_complete() -> None:
    case = complete_case()
    case["data_source"] = "not-synthetic"
    result = validate_case(case)
    assert not result.valid
    assert not result.feature_complete


def test_unknown_sensitive_key_is_not_echoed() -> None:
    secret_key = "person_email_for_test_private@example.invalid"
    case = complete_case()
    case["features"][secret_key] = "synthetic-value"
    result = validate_case(case)
    assert not result.valid
    assert secret_key not in repr(result)
    assert all(issue.field_path == "features.<unknown_field>" for issue in result.errors)


def test_forbidden_prefixes_and_case_variants_are_rejected_without_key_echo() -> None:
    for field in ("amountPaidOnMadeUp", "AMOUNTPAIDONMADEUP", "nonPaymentReasonOther", "NONPAYMENTREASONOTHER"):
        case = complete_case()
        case["features"][field] = "sensitive-value"
        result = validate_case(case)
        assert not result.valid
        assert field not in repr(result)
        assert result.errors[0].error_code in {"forbidden_payment_field", "forbidden_payment_reason_field"}


def test_extremely_large_integer_is_rejected_as_non_finite() -> None:
    case = complete_case()
    case["features"]["elevationDifference"] = 10**10000
    result = validate_case(case)
    assert not result.valid
    assert "non_finite_number" in error_codes(result)


def test_county_fips_is_optional_routing_metadata_only() -> None:
    case = complete_case()
    no_county = validate_case(case)
    assert no_county.valid
    assert no_county.manual_review_allowed
    assert no_county.output_status == "research_output_unavailable"

    case["county_fips"] = "01001"
    assert validate_case(case).valid

    bad_format = complete_case()
    bad_format["county_fips"] = "1001"
    assert "invalid_format" in error_codes(validate_case(bad_format))

    misplaced = complete_case()
    misplaced["features"]["county_fips"] = "01001"
    result = validate_case(misplaced)
    assert not result.valid
    assert "misplaced_routing_metadata" in error_codes(result)
    assert "county_fips" not in repr(result)


def test_forbidden_target_case_variants_are_classified_as_target_fields() -> None:
    for field in ("Y_LOG_CORE_REAL", "Core_Net_Loss_Real_2020"):
        case = complete_case()
        case["features"][field] = 123.0
        result = validate_case(case)
        assert not result.valid
        assert field not in repr(result)
        assert result.errors[0].error_code == "forbidden_target_field"


def test_envelope_implementation_is_derived_from_contract_schema() -> None:
    assert set(REQUIRED_ENVELOPE_FIELDS) <= set(ENVELOPE_FIELDS)
    assert "features" in REQUIRED_ENVELOPE_FIELDS
