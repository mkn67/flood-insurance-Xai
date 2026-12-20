"""Fail-closed, opt-in V2 Mondrian CQR pilot wrapper.

The checked-in manifest is pending and inference-disabled. This module never
reads a data file. Tests may supply temporary manifests and mock loaders; a
caller payload cannot change approval, artifact paths, or manifest settings.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import re
from pathlib import Path
from typing import Any, Callable, Mapping

import joblib
import numpy as np
import pandas as pd
import yaml

from scripts.phase3_cqr import apply_cqr_bounds_and_cap
from scripts.phase5_pilot_contract import FEATURE_SCHEMA, SCHEMA_VERSION, ValidationResult, validate_case


ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "configs" / "pilot_artifacts_v1.yaml"
EXPECTED_ARTIFACT_PATHS = {
    "cqr_bundle": "output/phase3_conformal_shap/models/final_conformal_bundle_pretest.joblib",
    "locked_config": "output/phase4_selective/tables/s4_2_locked_config_pretest.json",
}
FROZEN_EXPECTED_HASHES = {
    "cqr_bundle": "E365B1ABD12A9AF4716C85E4A2D7017EDE8E5BEFA0B12691D83027F3151A8260",
    "locked_config": "215EA9C862C3A2CB76746EC2F2B1B0BCAFFB0D563B211F28A19C595BCCDD3A60",
}
FROZEN_RELEASE = "v1.0-pretest-freeze"
FROZEN_MODEL_VERSION = "v1.0-pretest-freeze-v2-mondrian-cqr"
FROZEN_CONFIG_VERSION = "v1.0-pretest-freeze-s4.2-locked"
TIERS = ("Dense", "Moderate", "Sparse")
EXPECTED_BUNDLE_KEYS = frozenset({
    "features", "seed", "alpha", "nominal_coverage", "n_min_stratum", "maturity_days", "locked_v3_half_life_days",
    "locked_v4_gamma", "tier_map", "point_preprocessor", "point_model", "q05_preprocessor", "q05_model",
    "q95_preprocessor", "q95_model", "v0_quantile", "v1_info", "v2_pooled_quantile", "v2_info",
    "v3_pooled_quantile", "v3_info", "cal_cqr_scores", "cal_tiers",
})


def _sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest().upper()


def _finite_number(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(float(value))
    except (OverflowError, ValueError):
        return False


def _safe_artifact_path(root: Path, relative_path: str) -> Path:
    relative = Path(relative_path)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("artifact_path_not_allowed")
    base = root.resolve(strict=True)
    candidate = base / relative
    # Reject symlinks in every path component, including a final-file symlink.
    current = base
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("artifact_symlink_not_allowed")
    resolved = candidate.resolve(strict=True)
    if not resolved.is_relative_to(base) or not resolved.is_file():
        raise ValueError("artifact_path_not_allowed")
    return resolved


def _empty_result(
    status: str,
    manifest: Mapping[str, Any],
    *,
    error_code: str | None = None,
    inference_called: bool = False,
    verified_hashes: Mapping[str, str] | None = None,
    validation_errors: tuple[Any, ...] | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "output_status": status,
        "provenance": {
            "schema_version": SCHEMA_VERSION,
            "model_version": FROZEN_MODEL_VERSION,
            "config_version": FROZEN_CONFIG_VERSION,
            "artifact_verified": bool(verified_hashes) and len(verified_hashes) == 2,
            "expected_artifact_hashes": dict(FROZEN_EXPECTED_HASHES),
            "verified_artifact_hashes": dict(verified_hashes or {}),
            "inference_called": inference_called,
        },
    }
    if error_code:
        result["errors"] = [{"error_code": error_code}]
    if validation_errors is not None:
        result["errors"] = [
            {"error_code": issue.error_code, "field_path": issue.field_path}
            for issue in validation_errors
        ]
    return result


class PilotV2CQRWrapper:
    """V2 inference gate; approval is read only from a trusted manifest file."""

    def __init__(
        self,
        *,
        manifest_path: Path = MANIFEST_PATH,
        project_root: Path = ROOT,
        artifact_loader: Callable[[Any], Any] = joblib.load,
    ) -> None:
        self._manifest_path = Path(manifest_path)
        self._project_root = Path(project_root)
        self._artifact_loader = artifact_loader

    @staticmethod
    def _digest_bytes(content: bytes) -> str:
        """Production SHA-256 implementation; tests may subclass for fake bytes."""
        return _sha256_bytes(content)

    def _read_manifest(self) -> Mapping[str, Any]:
        with self._manifest_path.open("r", encoding="utf-8") as stream:
            manifest = yaml.safe_load(stream)
        if not isinstance(manifest, Mapping):
            raise ValueError("manifest_invalid")
        if manifest.get("manifest_version") != "pilot-artifacts.v1":
            raise ValueError("manifest_version_invalid")
        if manifest.get("release") != FROZEN_RELEASE:
            raise ValueError("manifest_release_invalid")
        if manifest.get("model_version") != FROZEN_MODEL_VERSION or manifest.get("config_version") != FROZEN_CONFIG_VERSION:
            raise ValueError("manifest_artifact_version_invalid")
        if manifest.get("approval_status") not in {"pending", "approved"} or not isinstance(manifest.get("inference_enabled"), bool):
            raise ValueError("manifest_approval_gate_invalid")
        policy = manifest.get("policy")
        if not isinstance(policy, Mapping) or policy.get("nominal_coverage") != 0.90 or policy.get("seed") != 42 or policy.get("n_min_stratum") != 200:
            raise ValueError("manifest_policy_invalid")
        if policy.get("rq2_positive") is not False or policy.get("shap_weight") != 0.0:
            raise ValueError("manifest_shap_policy_invalid")
        if policy.get("owner_approval") not in {"pending", "approved"} or policy.get("qa_approval") not in {"pending", "approved"}:
            raise ValueError("manifest_approval_gate_invalid")
        if manifest.get("inference_enabled") and (
            manifest.get("approval_status") != "approved"
            or policy.get("owner_approval") != "approved"
            or policy.get("qa_approval") != "approved"
        ):
            raise ValueError("manifest_approval_gate_invalid")
        artifacts = manifest.get("artifacts")
        if not isinstance(artifacts, Mapping) or set(artifacts) != set(EXPECTED_ARTIFACT_PATHS):
            raise ValueError("manifest_artifacts_invalid")
        for name, expected_path in EXPECTED_ARTIFACT_PATHS.items():
            entry = artifacts.get(name)
            if not isinstance(entry, Mapping) or entry.get("path") != expected_path:
                raise ValueError("manifest_path_not_allowlisted")
            expected_hash = entry.get("expected_sha256")
            if expected_hash != FROZEN_EXPECTED_HASHES[name]:
                raise ValueError("manifest_hash_not_pinned")
        return manifest

    def run(self, payload: Any) -> dict[str, Any]:
        # Validation precedes manifest or artifact file access.
        validation: ValidationResult = validate_case(payload)
        if not validation.valid:
            return _empty_result(
                "invalid_input", {}, validation_errors=validation.errors,
            )
        try:
            manifest = self._read_manifest()
        except Exception:
            # The checked-in manifest is trusted deployment configuration; no details leak.
            return _empty_result("research_output_unavailable", {"artifacts": {}}, error_code="manifest_unavailable")

        if not validation.feature_complete or payload.get("county_fips") is None:
            return _empty_result("research_output_unavailable", manifest, error_code="inference_input_incomplete")
        if manifest.get("approval_status") != "approved" or manifest.get("inference_enabled") is not True:
            return _empty_result("research_output_unavailable", manifest, error_code="inference_not_approved")
        policy = manifest.get("policy", {})
        if policy.get("owner_approval") != "approved" or policy.get("qa_approval") != "approved":
            return _empty_result("research_output_unavailable", manifest, error_code="inference_not_approved")

        verified: dict[str, str] = {}
        try:
            resolved: dict[str, Path] = {}
            verified_bytes: dict[str, bytes] = {}
            # Validate exact allowlisted relative paths and check both files/hashes first.
            for name, expected_relative in EXPECTED_ARTIFACT_PATHS.items():
                entry = manifest["artifacts"][name]
                if entry["path"] != expected_relative:
                    raise ValueError("manifest_path_not_allowlisted")
                resolved[name] = _safe_artifact_path(self._project_root, entry["path"])
            for name, path in resolved.items():
                content = path.read_bytes()
                actual = self._digest_bytes(content)
                expected = FROZEN_EXPECTED_HASHES[name]
                if actual != expected:
                    raise ValueError("artifact_hash_mismatch")
                verified_bytes[name] = content
                verified[name] = actual
        except FileNotFoundError:
            return _empty_result("research_output_unavailable", manifest, error_code="artifact_missing")
        except Exception:
            return _empty_result("research_output_unavailable", manifest, error_code="artifact_verification_failed")

        # Both hashes have been verified; only now parse config and deserialize bundle.
        try:
            locked_config = json.loads(verified_bytes["locked_config"].decode("utf-8"))
            bundle = self._artifact_loader(io.BytesIO(verified_bytes["cqr_bundle"]))
            tau = self._validate_frozen_runtime(bundle, locked_config)
        except Exception:
            return _empty_result(
                "research_output_unavailable", manifest, error_code="artifact_schema_incompatible",
                verified_hashes=verified,
            )

        inference_called = False
        try:
            row = payload["features"]
            point_frame = self._transform(bundle["point_preprocessor"], row)
            q05_frame = self._transform(bundle["q05_preprocessor"], row)
            q95_frame = self._transform(bundle["q95_preprocessor"], row)
        except Exception:
            return _empty_result(
                "research_output_unavailable", manifest, error_code="preprocessor_input_incompatible",
                verified_hashes=verified,
            )

        try:
            inference_called = True
            point_log = self._predict_one(bundle["point_model"], point_frame)
            raw_q05 = self._predict_one(bundle["q05_model"], q05_frame)
            raw_q95 = self._predict_one(bundle["q95_model"], q95_frame)
            q_low, q_high = sorted((raw_q05, raw_q95))

            county_fips = payload["county_fips"]
            tier_map = bundle["tier_map"]
            known_county = county_fips in tier_map
            tier = tier_map.get(county_fips, "Sparse")
            info = bundle["v2_info"].get(tier)
            if info is None:
                correction = float(bundle["v2_pooled_quantile"])
            else:
                used_fallback = info["used_fallback"]
                correction = float(bundle["v2_pooled_quantile"] if used_fallback else info["quantile"])

            if not _finite_number(correction):
                raise ValueError("invalid_conformal_correction")
            limit = float(row["total_limit_real_2020"])
            lower, upper, uncapped_width = apply_cqr_bounds_and_cap(
                [q_low], [q_high], correction, [limit]
            )
            point_usd = max(float(np.expm1(point_log)), 0.0)
            lower_usd, upper_usd, width_usd = float(lower[0]), float(upper[0]), float(uncapped_width[0])
            if not all(_finite_number(v) for v in (point_usd, lower_usd, upper_usd, width_usd)):
                raise ValueError("non_finite_prediction")
            if lower_usd > upper_usd or width_usd < 0:
                raise ValueError("interval_invariant_failed")
            if limit > 0 and (lower_usd > limit or upper_usd > limit):
                raise ValueError("policy_cap_invariant_failed")
            suggestion = "review normally" if width_usd <= tau else "escalate"
        except Exception:
            return _empty_result(
                "processing_error", manifest, error_code="inference_processing_error",
                inference_called=inference_called, verified_hashes=verified,
            )

        result = _empty_result("accepted_for_review", manifest, inference_called=True, verified_hashes=verified)
        result["research_output"] = {
            "severity_usd_2020": point_usd,
            "conformal_interval_usd_2020": {"lower": lower_usd, "upper": upper_usd},
            "uncapped_width_usd_2020": width_usd,
            "county_tier": tier,
            "county_tier_fallback": not known_county,
            "pooled_quantile_fallback": bool(info is None or info["used_fallback"]),
            "review_suggestion": suggestion,
            "shap_weight": 0.0,
            "rq2_positive": False,
        }
        return result

    @staticmethod
    def _validate_frozen_runtime(bundle: Any, locked: Any) -> float:
        if not isinstance(bundle, Mapping) or set(bundle) != EXPECTED_BUNDLE_KEYS:
            raise ValueError("bundle_key_schema_mismatch")
        expected_features = tuple(FEATURE_SCHEMA)
        if tuple(bundle["features"]) != expected_features:
            raise ValueError("bundle_feature_order_mismatch")
        if bundle["seed"] != 42 or bundle["nominal_coverage"] != 0.90 or bundle["alpha"] != 0.10 or bundle["n_min_stratum"] != 200 or bundle["maturity_days"] != 180:
            raise ValueError("bundle_frozen_config_mismatch")
        if (
            not isinstance(locked, Mapping)
            or locked.get("test_accessed") is not False
            or locked.get("rq2_positive") is not False
            or isinstance(locked.get("shap_weight"), bool)
            or locked.get("shap_weight") != 0.0
        ):
            raise ValueError("locked_config_mismatch")
        tau_map = locked.get("locked_fixed_tau_80pct")
        if not isinstance(tau_map, Mapping) or "CQR USD-width" not in tau_map or not _finite_number(tau_map["CQR USD-width"]):
            raise ValueError("locked_tau_missing")
        tau = float(tau_map["CQR USD-width"])
        if tau < 0:
            raise ValueError("locked_tau_invalid")
        for name in ("point_preprocessor", "q05_preprocessor", "q95_preprocessor"):
            pre = bundle[name]
            if tuple(getattr(pre, "features", ())) != expected_features:
                raise ValueError("preprocessor_feature_order_mismatch")
            numeric = tuple(getattr(pre, "numeric", ()))
            categories = getattr(pre, "categories", None)
            if not isinstance(categories, Mapping) or len(set(numeric)) != len(numeric):
                raise ValueError("preprocessor_schema_invalid")
            if set(numeric).intersection(categories) or set(numeric).union(categories) != set(expected_features):
                raise ValueError("preprocessor_schema_invalid")
            for feature in expected_features:
                contract_type = FEATURE_SCHEMA[feature]["type"]
                if (feature in numeric) != (contract_type in {"number", "integer"}):
                    raise ValueError("preprocessor_contract_type_mismatch")
        if not isinstance(bundle["tier_map"], Mapping) or not isinstance(bundle["v2_info"], Mapping):
            raise ValueError("tier_schema_invalid")
        if any(not isinstance(county, str) or re.fullmatch(r"[0-9]{5}", county) is None or tier not in TIERS for county, tier in bundle["tier_map"].items()):
            raise ValueError("tier_map_invalid")
        pooled = bundle["v2_pooled_quantile"]
        if not _finite_number(pooled):
            raise ValueError("pooled_quantile_invalid")
        for tier in TIERS:
            info = bundle["v2_info"].get(tier)
            if not isinstance(info, Mapping) or not isinstance(info.get("used_fallback"), bool):
                raise ValueError("v2_info_invalid")
            if not _finite_number(info.get("quantile")):
                raise ValueError("v2_info_invalid")
        if not all(callable(getattr(bundle[name], "predict", None)) for name in ("point_model", "q05_model", "q95_model")):
            raise ValueError("predictor_invalid")
        return tau

    @staticmethod
    def _transform(preprocessor: Any, feature_values: Mapping[str, Any]) -> pd.DataFrame:
        expected = tuple(preprocessor.features)
        if set(feature_values) != set(expected):
            raise ValueError("feature_set_mismatch")
        output = pd.DataFrame(index=[0])
        numeric = set(preprocessor.numeric)
        for name in expected:
            value = feature_values[name]
            if name in numeric:
                if not _finite_number(value):
                    raise ValueError("numeric_feature_incompatible")
                output[name] = [float(value)]
            else:
                if not isinstance(value, str) or value != value.strip() or value not in preprocessor.categories[name]:
                    raise ValueError("category_not_in_frozen_vocabulary")
                output[name] = pd.Categorical([value], categories=preprocessor.categories[name])
        return output.loc[:, list(expected)]

    @staticmethod
    def _predict_one(model: Any, frame: pd.DataFrame) -> float:
        values = np.asarray(model.predict(frame))
        if values.shape != (1,) or values.dtype.kind not in "iuf":
            raise ValueError("predictor_output_invalid")
        value = float(values[0])
        if not math.isfinite(value):
            raise ValueError("predictor_output_non_finite")
        return value
