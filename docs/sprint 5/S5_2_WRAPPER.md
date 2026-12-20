# S5.2 — Isolated Pre-Test V2 Mondrian CQR Wrapper (Draft)

**Status:** implementation draft; owner/QA approval pending; inference disabled in checked-in manifest.
**Purpose:** isolated wrapper design for a later approved offline synthetic run. Not a batch service, UI, or production integration.

## Manifest and release gate

`configs/pilot_artifacts_v1.yaml` declares release `v1.0-pretest-freeze` and exactly two allowlisted artifacts:

| Role | Relative path | Expected SHA-256 |
|---|---|---|
| V2 CQR bundle | `output/phase3_conformal_shap/models/final_conformal_bundle_pretest.joblib` | `E365B1ABD12A9AF4716C85E4A2D7017EDE8E5BEFA0B12691D83027F3151A8260` |
| Locked fixed-tau config | `output/phase4_selective/tables/s4_2_locked_config_pretest.json` | `215EA9C862C3A2CB76746EC2F2B1B0BCAFFB0D563B211F28A19C595BCCDD3A60` |

The manifest is `manifest_version: pilot-artifacts.v1`, `approval_status: pending`, `inference_enabled: false`, with exact frozen release/model/config versions and owner/QA approval pending. Runtime code pins both registered SHA-256 values independently of the manifest; changing a manifest hash is rejected. No caller payload field can set approval or provide artifact paths. Input validation runs before even reading the manifest, so invalid input remains `invalid_input` with sanitized validator codes/field paths if the manifest is absent or corrupt. For valid input, the wrapper returns `research_output_unavailable` before touching artifact paths unless the trusted manifest and both approval gates enable inference. It accepts only the two exact relative paths, rejects traversal and symlinks, reads each artifact once, verifies the pinned hashes over those bytes, then parses/deserializes those same verified bytes. This implementation has not opened or hashed the real artifacts.

## Runtime checks and inference adapter

When separately approved, the wrapper requires the exact bundle schema emitted by the Sprint 3 source, including `maturity_days=180`, the exact ordered 50-feature tuple, compatible frozen preprocessors, predictors, tier map, `v2_info`, and pooled correction. It checks seed `42`, nominal coverage `0.90`, alpha `0.10`, `n_min_stratum=200`, and locked config `test_accessed=false`, `rq2_positive=false`, `shap_weight=0.0`. The exact `locked_fixed_tau_80pct["CQR USD-width"]` is used; no approximate value is substituted.

The adapter transforms a synthetic contract object directly with the frozen preprocessor vocabulary and numeric/categorical partition. It does not call the old split-guarded `.transform()` and does not forge `split_4way`. Missing features or county, incompatible categories, or schema mismatch fail closed before model calls. No value is silently converted to NULL. It uses `point_model`, `q05_model`, `q95_model` and their respective frozen preprocessors. Quantile outputs are sorted to handle crossing; the wrapper reuses `apply_cqr_bounds_and_cap` for CQR correction, log-to-USD conversion, and positive-limit-only upper capping. CQR corrections may be negative when finite, consistent with `max(q_low-y, y-q_high)`; an inverted interval, negative uncapped width, or non-finite result fails as `processing_error`. With a positive limit both lower and upper bounds must be at or below the limit or the output is rejected. Zero/nonpositive limit is not capped.

County lookup uses the separate optional `county_fips` contract metadata, never a feature and never caller-supplied `county_tier`. Unknown county falls back to the `Sparse` tier. This **county-tier fallback** is reported separately from **pooled-quantile fallback**: unknown county alone does not mean the pooled correction was used if Sparse has its own quantile. The pooled correction is used only when the selected tier's frozen `v2_info` marks fallback (or tier info is absent); no quantile is recomputed. Missing county is `research_output_unavailable`. County routing remains provisional and owner approval pending.

The point prediction is `max(expm1(point_log), 0)` in USD 2020. Routing uses uncapped interval width: `review normally` when width `<=` the exact locked tau, otherwise `escalate`. SHAP is not computed; output records `shap_weight=0` and `rq2_positive=false`. These are reviewer suggestions only and never insurance decisions.

## Output contract

Every result contains exactly one `output_status` and provenance (`schema_version`, `model_version`, `config_version`, `artifact_verified`, expected/verified pinned hashes, `inference_called`). Only `accepted_for_review` contains `research_output`: severity, conformal interval, uncapped width, county tier, separate county-tier/pooled-quantile fallback flags, review suggestion, and locked SHAP decision fields. `invalid_input`, `research_output_unavailable`, and `processing_error` contain no prediction fields and never reuse stale output. Invalid-input errors preserve validator error codes and sanitized field paths. Other error objects contain safe codes only; stack traces and raw caller values are not returned.

## Failure modes

| Condition | Result |
|---|---|
| Validator rejects input, including when manifest missing/corrupt | `invalid_input` with safe validator codes/paths; no manifest/artifact/model operation |
| Missing feature or county; pending approval; artifact absent/hash/path failure | `research_output_unavailable` |
| Bundle/preprocessor/frozen config schema mismatch | `research_output_unavailable` |
| Model exception, non-finite prediction, or interval invariant failure | `processing_error`; no prediction fields |
| Successful approved and hash-verified inference | `accepted_for_review` with provenance and research output |

## Verification and limits

`tests/test_s5_2_wrapper.py` uses mock predictors, generated mock bundles and temporary files only. Test-only digest injection is implemented by a test subclass; the production class retains pinned hashes and SHA-256 verification. Tests must not touch real artifacts or research data. Passing synthetic tests does not approve owner/QA use and does not authorize real-artifact inference. This draft still needs independent review of frozen bundle assumptions, preprocessor compatibility, county routing, artifact release controls, privacy/security and the owner approval process. No inference has been run against a real bundle.
