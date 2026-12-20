"""Wrapper tests use only temporary files, mock bundle objects and synthetic inputs."""

from __future__ import annotations

import io
import json
from pathlib import Path

import numpy as np
import pytest
import yaml

from scripts.phase5_pilot_contract import FEATURE_SCHEMA
from scripts.phase5_pilot_wrapper import (
    EXPECTED_ARTIFACT_PATHS,
    FROZEN_CONFIG_VERSION,
    FROZEN_EXPECTED_HASHES,
    FROZEN_MODEL_VERSION,
    PilotV2CQRWrapper,
)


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
        "schema_version": "pilot-input.v1",
        "data_source": "synthetic",
        "features": features,
    }


class MockPreprocessor:
    def __init__(self) -> None:
        self.features = tuple(FEATURE_SCHEMA)
        self.numeric = [name for name, spec in FEATURE_SCHEMA.items() if spec["type"] in {"number", "integer"}]
        self.categories = {
            name: ["synthetic-value"]
            for name, spec in FEATURE_SCHEMA.items()
            if spec["type"] == "string"
        }


class MockPredictor:
    def __init__(self, value: float, fail: bool = False) -> None:
        self.value = value
        self.fail = fail
        self.calls = 0

    def predict(self, frame):
        self.calls += 1
        if self.fail:
            raise RuntimeError("private predictor details")
        return np.asarray([self.value], dtype=float)


def make_bundle(*, order=None, q05=1.0, q95=2.0, predictor_fail=False, maturity_days=180):
    features = tuple(FEATURE_SCHEMA) if order is None else tuple(order)
    pre = MockPreprocessor()
    pre.features = features
    return {
        "features": features,
        "seed": 42,
        "alpha": 0.10,
        "nominal_coverage": 0.90,
        "n_min_stratum": 200,
        "maturity_days": maturity_days,
        "locked_v3_half_life_days": 730.0,
        "locked_v4_gamma": 0.02,
        "tier_map": {"01001": "Moderate"},
        "point_preprocessor": pre,
        "point_model": MockPredictor(2.0, predictor_fail),
        "q05_preprocessor": pre,
        "q05_model": MockPredictor(q05, predictor_fail),
        "q95_preprocessor": pre,
        "q95_model": MockPredictor(q95, predictor_fail),
        "v0_quantile": 0.2,
        "v1_info": {},
        "v2_pooled_quantile": 0.1,
        "v2_info": {
            "Dense": {"quantile": 0.12, "n_cal": 500, "used_fallback": False},
            "Moderate": {"quantile": 0.1, "n_cal": 500, "used_fallback": False},
            "Sparse": {"quantile": 0.1, "n_cal": 100, "used_fallback": True},
        },
        "v3_pooled_quantile": 0.2,
        "v3_info": {},
        "cal_cqr_scores": np.asarray([0.1]),
        "cal_tiers": np.asarray(["Sparse"], dtype=object),
    }


class MockPinnedDigestWrapper(PilotV2CQRWrapper):
    """Test-only digest injection for mock bytes; production class stays pinned."""

    def _digest_bytes(self, content: bytes) -> str:
        if content == b"synthetic mock bundle bytes":
            return FROZEN_EXPECTED_HASHES["cqr_bundle"]
        return FROZEN_EXPECTED_HASHES["locked_config"]


def setup_wrapper(tmp_path: Path, *, approved=True, loader=None, bundle=None, locked=None, bad_hash=None, wrapper_cls=PilotV2CQRWrapper):
    locked_payload = {
        "test_accessed": False,
        "rq2_positive": False,
        "shap_weight": 0.0,
        "locked_fixed_tau_80pct": {"CQR USD-width": 5.706},
    }
    if locked is not None:
        locked_payload.update(locked)
    payloads = {
        "cqr_bundle": b"synthetic mock bundle bytes",
        "locked_config": json.dumps(locked_payload).encode(),
    }
    paths = {}
    for name, relative in EXPECTED_ARTIFACT_PATHS.items():
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payloads[name])
        paths[name] = path
    manifest = {
        "manifest_version": "pilot-artifacts.v1",
        "release": "v1.0-pretest-freeze",
        "model_version": FROZEN_MODEL_VERSION,
        "config_version": FROZEN_CONFIG_VERSION,
        "approval_status": "approved" if approved else "pending",
        "inference_enabled": bool(approved),
        "policy": {
            "nominal_coverage": 0.90,
            "seed": 42,
            "n_min_stratum": 200,
            "rq2_positive": False,
            "shap_weight": 0.0,
            "owner_approval": "approved" if approved else "pending",
            "qa_approval": "approved" if approved else "pending",
        },
        "artifacts": {
            name: {
                "path": relative,
                "expected_sha256": bad_hash if bad_hash and name == "cqr_bundle" else FROZEN_EXPECTED_HASHES[name],
            }
            for name, relative in EXPECTED_ARTIFACT_PATHS.items()
        },
    }
    manifest_path = tmp_path / "manifest.yaml"
    manifest_path.write_text(yaml.safe_dump(manifest), encoding="utf-8")
    events = []

    def mock_loader(content):
        events.append(("deserialize", content))
        if loader:
            return loader(content)
        return bundle or make_bundle()

    return wrapper_cls(
        manifest_path=manifest_path,
        project_root=tmp_path,
        artifact_loader=mock_loader,
    ), events, paths


def test_invalid_input_never_calls_loader_or_predictor(tmp_path):
    model = make_bundle()
    wrapper, events, _ = setup_wrapper(tmp_path, bundle=model)
    payload = complete_case()
    payload["features"]["split_4way"] = "train"
    result = wrapper.run(payload)
    assert result["output_status"] == "invalid_input"
    assert not events
    assert model["point_model"].calls == 0


@pytest.mark.parametrize("manifest_state", ["missing", "corrupt"])
def test_invalid_input_has_priority_over_missing_or_corrupt_manifest(tmp_path, manifest_state):
    wrapper, events, _ = setup_wrapper(tmp_path)
    if manifest_state == "missing":
        wrapper._manifest_path = tmp_path / "does-not-exist.yaml"
    else:
        wrapper._manifest_path.write_text("not: [valid", encoding="utf-8")
    payload = complete_case()
    del payload["features"]
    result = wrapper.run(payload)
    assert result["output_status"] == "invalid_input"
    assert result["errors"]
    assert all(set(error) == {"error_code", "field_path"} for error in result["errors"])
    assert any(error["field_path"] == "features" for error in result["errors"])
    assert not events


@pytest.mark.parametrize("missing", ["feature", "county_fips"])
def test_missing_feature_or_county_does_not_infer(tmp_path, missing):
    model = make_bundle()
    wrapper, events, _ = setup_wrapper(tmp_path, bundle=model)
    payload = complete_case()
    payload["county_fips"] = "01001"
    if missing == "feature":
        del payload["features"]["latitude"]
    else:
        del payload["county_fips"]
    result = wrapper.run(payload)
    assert result["output_status"] == "research_output_unavailable"
    assert not events
    assert model["point_model"].calls == 0


def test_pending_approval_does_not_touch_artifact_paths(tmp_path, monkeypatch):
    wrapper, events, _ = setup_wrapper(tmp_path, approved=False)
    monkeypatch.setattr(wrapper, "_digest_bytes", lambda _: pytest.fail("artifact read while approval pending"))
    payload = complete_case()
    payload["county_fips"] = "01001"
    result = wrapper.run(payload)
    assert result["output_status"] == "research_output_unavailable"
    assert result["errors"][0]["error_code"] == "inference_not_approved"
    assert not events


def test_missing_artifact_fails_closed_without_loader(tmp_path):
    wrapper, events, paths = setup_wrapper(tmp_path)
    paths["locked_config"].unlink()
    payload = complete_case()
    payload["county_fips"] = "01001"
    result = wrapper.run(payload)
    assert result["output_status"] == "research_output_unavailable"
    assert result["errors"][0]["error_code"] == "artifact_missing"
    assert not events


def test_manifest_hash_replacement_fails_closed_without_deserialization(tmp_path):
    wrapper, events, _ = setup_wrapper(tmp_path, bad_hash="0" * 64)
    payload = complete_case()
    payload["county_fips"] = "01001"
    result = wrapper.run(payload)
    assert result["output_status"] == "research_output_unavailable"
    assert result["errors"][0]["error_code"] == "manifest_unavailable"
    assert not events


@pytest.mark.parametrize("field,value", [
    ("manifest_version", "pilot-artifacts.v999"),
    ("release", "other-release"),
    ("model_version", "other-model"),
    ("config_version", "other-config"),
])
def test_manifest_identity_mismatch_fails_closed(tmp_path, field, value):
    wrapper, events, _ = setup_wrapper(tmp_path)
    manifest = yaml.safe_load(wrapper._manifest_path.read_text(encoding="utf-8"))
    manifest[field] = value
    wrapper._manifest_path.write_text(yaml.safe_dump(manifest), encoding="utf-8")
    payload = complete_case()
    payload["county_fips"] = "01001"
    result = wrapper.run(payload)
    assert result["output_status"] == "research_output_unavailable"
    assert not events


def test_artifact_hash_mismatch_fails_closed_without_deserialization(tmp_path):
    wrapper, events, _ = setup_wrapper(tmp_path)
    payload = complete_case()
    payload["county_fips"] = "01001"
    result = wrapper.run(payload)
    assert result["output_status"] == "research_output_unavailable"
    assert result["errors"][0]["error_code"] == "artifact_verification_failed"
    assert not events


def test_both_hashes_are_verified_before_deserialization(tmp_path):
    sequence = []

    class OrderTrackingWrapper(MockPinnedDigestWrapper):
        def _digest_bytes(self, content):
            sequence.append(("hash", len(content)))
            return super()._digest_bytes(content)

    def tracked_loader(path):
        sequence.append(("deserialize", path))
        assert isinstance(path, io.BytesIO)
        assert path.getvalue() == b"synthetic mock bundle bytes"
        return make_bundle()

    wrapper, events, _ = setup_wrapper(tmp_path, wrapper_cls=OrderTrackingWrapper, loader=tracked_loader)
    payload = complete_case()
    payload["county_fips"] = "01001"
    wrapper.run(payload)
    assert [event[0] for event in sequence] == ["hash", "hash", "deserialize"]


def test_frozen_bundle_feature_order_mismatch_is_blocked(tmp_path):
    wrong_order = tuple(reversed(tuple(FEATURE_SCHEMA)))
    bundle = make_bundle(order=wrong_order)
    wrapper, events, _ = setup_wrapper(tmp_path, bundle=bundle, wrapper_cls=MockPinnedDigestWrapper)
    payload = complete_case()
    payload["county_fips"] = "01001"
    result = wrapper.run(payload)
    assert result["output_status"] == "research_output_unavailable"
    assert result["errors"][0]["error_code"] == "artifact_schema_incompatible"
    assert result["provenance"]["artifact_verified"]
    assert bundle["point_model"].calls == 0


def test_bundle_maturity_days_is_required_and_must_be_180(tmp_path):
    bundle = make_bundle(maturity_days=179)
    wrapper, _, _ = setup_wrapper(tmp_path, bundle=bundle, wrapper_cls=MockPinnedDigestWrapper)
    payload = complete_case()
    payload["county_fips"] = "01001"
    result = wrapper.run(payload)
    assert result["output_status"] == "research_output_unavailable"
    assert result["provenance"]["artifact_verified"]
    assert bundle["point_model"].calls == 0


def test_locked_config_requires_test_accessed_false(tmp_path):
    wrapper, _, _ = setup_wrapper(
        tmp_path,
        locked={
            "test_accessed": True,
            "rq2_positive": False,
            "shap_weight": 0.0,
            "locked_fixed_tau_80pct": {"CQR USD-width": 5.706},
        },
        wrapper_cls=MockPinnedDigestWrapper,
    )
    payload = complete_case()
    payload["county_fips"] = "01001"
    result = wrapper.run(payload)
    assert result["output_status"] == "research_output_unavailable"
    assert result["errors"][0]["error_code"] == "artifact_schema_incompatible"
    assert not result["provenance"]["inference_called"]


def test_frozen_vocabulary_mismatch_fails_before_model_calls(tmp_path):
    bundle = make_bundle()
    categorical = next(name for name, spec in FEATURE_SCHEMA.items() if spec["type"] == "string")
    bundle["point_preprocessor"].categories[categorical] = ["other-synthetic-category"]
    wrapper, _, _ = setup_wrapper(tmp_path, bundle=bundle, wrapper_cls=MockPinnedDigestWrapper)
    payload = complete_case()
    payload["county_fips"] = "01001"
    result = wrapper.run(payload)
    assert result["output_status"] == "research_output_unavailable"
    assert result["errors"][0]["error_code"] == "preprocessor_input_incompatible"
    assert not result["provenance"]["inference_called"]
    assert bundle["point_model"].calls == 0


def test_mondrian_lookup_and_unknown_county_sparse_fallback(tmp_path):
    bundle = make_bundle()
    bundle["v2_info"]["Sparse"] = {"quantile": 0.07, "n_cal": 500, "used_fallback": False}
    wrapper, _, _ = setup_wrapper(tmp_path / "bundle", bundle=bundle, wrapper_cls=MockPinnedDigestWrapper)
    known = complete_case()
    known["county_fips"] = "01001"
    known_result = wrapper.run(known)
    assert known_result["output_status"] == "accepted_for_review"
    assert known_result["research_output"]["county_tier"] == "Moderate"
    assert not known_result["research_output"]["county_tier_fallback"]
    assert not known_result["research_output"]["pooled_quantile_fallback"]

    unseen = complete_case()
    unseen["county_fips"] = "99999"
    unseen_result = wrapper.run(unseen)
    assert unseen_result["research_output"]["county_tier"] == "Sparse"
    assert unseen_result["research_output"]["county_tier_fallback"]
    assert not unseen_result["research_output"]["pooled_quantile_fallback"]


def test_quantile_crossing_is_sorted_and_pooled_fallback_is_used(tmp_path):
    wrapper, _, _ = setup_wrapper(tmp_path, bundle=make_bundle(q05=2.0, q95=1.0), wrapper_cls=MockPinnedDigestWrapper)
    payload = complete_case()
    payload["county_fips"] = "99999"
    payload["features"]["total_limit_real_2020"] = 0.0
    result = wrapper.run(payload)
    interval = result["research_output"]["conformal_interval_usd_2020"]
    assert interval["lower"] <= interval["upper"]
    assert interval["lower"] == pytest.approx(float(np.expm1(0.9)))
    assert interval["upper"] == pytest.approx(float(np.expm1(2.1)))
    assert result["research_output"]["county_tier_fallback"]
    assert result["research_output"]["pooled_quantile_fallback"]


def test_finite_negative_cqr_correction_is_allowed(tmp_path):
    bundle = make_bundle()
    bundle["v2_info"]["Moderate"] = {"quantile": -0.05, "n_cal": 500, "used_fallback": False}
    wrapper, _, _ = setup_wrapper(tmp_path, bundle=bundle, wrapper_cls=MockPinnedDigestWrapper)
    payload = complete_case()
    payload["county_fips"] = "01001"
    payload["features"]["total_limit_real_2020"] = 0.0
    result = wrapper.run(payload)
    interval = result["research_output"]["conformal_interval_usd_2020"]
    assert interval["lower"] == pytest.approx(float(np.expm1(1.05)))
    assert interval["upper"] == pytest.approx(float(np.expm1(1.95)))


def test_negative_correction_that_reverses_interval_fails_closed(tmp_path):
    bundle = make_bundle()
    bundle["v2_info"]["Moderate"] = {"quantile": -1.0, "n_cal": 500, "used_fallback": False}
    wrapper, _, _ = setup_wrapper(tmp_path, bundle=bundle, wrapper_cls=MockPinnedDigestWrapper)
    payload = complete_case()
    payload["county_fips"] = "01001"
    payload["features"]["total_limit_real_2020"] = 0.0
    result = wrapper.run(payload)
    assert result["output_status"] == "processing_error"
    assert "research_output" not in result


def test_zero_limit_is_not_capped_and_positive_limit_is_capped(tmp_path):
    wrapper, _, _ = setup_wrapper(tmp_path, wrapper_cls=MockPinnedDigestWrapper)
    no_limit = complete_case()
    no_limit["county_fips"] = "01001"
    no_limit["features"]["total_limit_real_2020"] = 0.0
    no_limit_result = wrapper.run(no_limit)
    assert no_limit_result["research_output"]["conformal_interval_usd_2020"]["upper"] > 3.0

    capped = complete_case()
    capped["county_fips"] = "01001"
    capped["features"]["total_limit_real_2020"] = 3.0
    capped_result = wrapper.run(capped)
    assert capped_result["research_output"]["conformal_interval_usd_2020"]["upper"] == 3.0
    assert capped_result["research_output"]["uncapped_width_usd_2020"] > 0

    route_wrapper, _, _ = setup_wrapper(
        tmp_path / "route",
        locked={"rq2_positive": False, "shap_weight": 0.0, "locked_fixed_tau_80pct": {"CQR USD-width": 5.0}},
        wrapper_cls=MockPinnedDigestWrapper,
    )
    routed = route_wrapper.run(capped)
    assert routed["research_output"]["review_suggestion"] == "escalate"


def test_lower_bound_over_positive_limit_fails_closed(tmp_path):
    bundle = make_bundle(q05=2.0, q95=2.5)
    wrapper, _, _ = setup_wrapper(tmp_path, bundle=bundle, wrapper_cls=MockPinnedDigestWrapper)
    payload = complete_case()
    payload["county_fips"] = "01001"
    payload["features"]["total_limit_real_2020"] = 1.0
    result = wrapper.run(payload)
    assert result["output_status"] == "processing_error"
    assert "research_output" not in result


def test_routing_uses_uncapped_width_and_exact_tau_boundary(tmp_path):
    no_cap_wrapper, _, _ = setup_wrapper(tmp_path / "nocap", wrapper_cls=MockPinnedDigestWrapper)
    no_cap = complete_case()
    no_cap["county_fips"] = "01001"
    no_cap["features"]["total_limit_real_2020"] = 0.0
    result = no_cap_wrapper.run(no_cap)
    width = result["research_output"]["uncapped_width_usd_2020"]
    boundary_wrapper, _, _ = setup_wrapper(
        tmp_path / "boundary",
        locked={"rq2_positive": False, "shap_weight": 0.0, "locked_fixed_tau_80pct": {"CQR USD-width": width}},
        wrapper_cls=MockPinnedDigestWrapper,
    )
    boundary = boundary_wrapper.run(no_cap)
    assert boundary["research_output"]["review_suggestion"] == "review normally"
    above_wrapper, _, _ = setup_wrapper(
        tmp_path / "above",
        locked={"rq2_positive": False, "shap_weight": 0.0, "locked_fixed_tau_80pct": {"CQR USD-width": width - 1e-9}},
        wrapper_cls=MockPinnedDigestWrapper,
    )
    above = above_wrapper.run(no_cap)
    assert above["research_output"]["review_suggestion"] == "escalate"


def test_success_has_provenance_and_only_accepted_contains_output(tmp_path):
    wrapper, _, _ = setup_wrapper(tmp_path, wrapper_cls=MockPinnedDigestWrapper)
    payload = complete_case()
    payload["county_fips"] = "01001"
    result = wrapper.run(payload)
    assert result["output_status"] == "accepted_for_review"
    assert result["provenance"]["artifact_verified"]
    assert result["provenance"]["inference_called"]
    assert set(result["provenance"]["verified_artifact_hashes"]) == {"cqr_bundle", "locked_config"}
    assert result["research_output"]["rq2_positive"] is False
    assert result["research_output"]["shap_weight"] == 0.0


def test_inference_exception_has_no_prediction_or_sensitive_error(tmp_path):
    wrapper, _, _ = setup_wrapper(tmp_path, bundle=make_bundle(predictor_fail=True), wrapper_cls=MockPinnedDigestWrapper)
    payload = complete_case()
    payload["county_fips"] = "01001"
    result = wrapper.run(payload)
    assert result["output_status"] == "processing_error"
    assert "research_output" not in result
    assert "private predictor details" not in repr(result)
    assert result["provenance"]["inference_called"]


def test_wrapper_does_not_mutate_input(tmp_path):
    wrapper, _, _ = setup_wrapper(tmp_path, wrapper_cls=MockPinnedDigestWrapper)
    payload = complete_case()
    payload["county_fips"] = "01001"
    before = json.dumps(payload, sort_keys=True)
    wrapper.run(payload)
    assert json.dumps(payload, sort_keys=True) == before


def test_wrapper_test_artifacts_are_confined_to_temporary_directory(tmp_path):
    wrapper, _, paths = setup_wrapper(tmp_path)
    assert all(path.is_relative_to(tmp_path) for path in paths.values())
    assert wrapper._project_root == tmp_path
