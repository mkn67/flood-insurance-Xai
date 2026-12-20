# S5.2 — Offline Batch Interface Runbook (Draft)

**Status:** S5.2 Part C implementation draft · owner and QA approval pending. This is not a pilot run or production service.

## 1. Backend pieces

- `configs/pilot_contract_v1.yaml` and `scripts/phase5_pilot_contract.py` define/validate the synthetic-only `pilot-input.v1` envelope and 50-feature allowlist.
- `configs/pilot_artifacts_v1.yaml` is the frozen manifest. It remains `approval_status: pending` and `inference_enabled: false`.
- `scripts/phase5_pilot_wrapper.py` is the gated V2 Mondrian CQR wrapper. It fails closed while approval is pending.
- `scripts/phase5_pilot_service.py` provides `process_case` and `process_batch`, normalizes provenance/output, and writes a minimal JSONL event per case.

The default audit path is fixed at `output/phase5_pilot/events.jsonl` (ignored generated output); the normal interface does not accept a caller-selected path. From the trusted project root, the writer checks each directory component and the file for symlinks, opens with no-follow semantics, checks the opened descriptor is a regular file with exactly one hardlink, then sets owner-only permissions (`0600`) before writing. Temporary paths are supplied only through test dependency injection with an explicit temporary trusted root. The service accepts neither an artifact path, approval flag, model configuration, nor county tier from the payload.

## 2. Python interfaces

```python
from scripts.phase5_pilot_service import OfflinePilotService

service = OfflinePilotService()  # default output/phase5_pilot/events.jsonl
single_result = service.process_case(synthetic_case)
batch_result = service.process_batch([synthetic_case_1, synthetic_case_2])
```

Tests can inject a mock wrapper and temporary `JsonlEventLog`; this is test dependency injection and does not change the normal path or production manifest. `process_batch` has a proposed hard cap of 20 cases and checks the cap before validation or per-case logging. It checks duplicate safe-format case IDs and mixed safe-format run IDs even when feature validation fails. Duplicate IDs and mixed runs reject the batch; oversized input is rejected with no record validation or event writes. The uniqueness scope is one call to `process_batch` only; calls from separate batches/processes are not coordinated and require an operator-managed run ledger if cross-batch uniqueness is needed. `batch_status=completed` means processing finished, not that every case was accepted; `case_statuses_all_accepted` reports that separate condition.

## 3. Synthetic input and output examples

Minimal synthetic input (features omitted here to keep this example short; a real contract-valid input must provide all 50 values to be feature-complete):

```python
case = {
    "pilot_case_id": "synthetic-case-001",
    "pilot_run_id": "synthetic-run-001",
    "schema_version": "pilot-input.v1",
    "data_source": "synthetic",
    "county_fips": "01001",  # optional metadata, not a model feature
    "features": {},
}
```

With incomplete features or the checked-in pending manifest, a result is shaped like:

```json
{
  "output_status": "research_output_unavailable",
  "validation_status": "valid",
  "provenance": {
    "schema_version": "pilot-input.v1",
    "configured_model_version": "v1.0-pretest-freeze-v2-mondrian-cqr",
    "model_version_used": null,
    "config_version": "v1.0-pretest-freeze-s4.2-locked",
    "artifact_verified": false,
    "expected_artifact_hashes": {"...": "registered digest ..."},
    "verified_artifact_hashes": {},
    "inference_called": false
  },
  "errors": [{"error_code": "inference_input_incomplete"}],
  "event_logged": true
}
```

Only `accepted_for_review` may contain `research_output`. Every response and event uses canonical frozen schema/model/config versions; caller-provided version strings are never copied through. Invalid provenance fails closed, with `artifact_verified=false`, no `model_version_used`, and no research output. Acceptance requires exact frozen versions and hashes, valid artifact evidence, `feature_complete=true`, and a county FIPS. The service validates the exact wrapper output fields and types, finite numeric values, interval ordering/nonnegative bounds, nonnegative severity and width, and positive policy-limit cap. It does not recompute predictions or routing.

## 4. Status handling for a future UI

| Status | Future UI behavior |
|---|---|
| `accepted_for_review` | Display verified research support and provenance as advisory information; reviewer remains responsible for the independent claim review. |
| `invalid_input` | Show safe error codes and sanitized field paths. Do not call inference. |
| `research_output_unavailable` | Allow manual review without prediction fields; explain that no research output is available. |
| `processing_error` | Show a generic safe error code, clear any prior result, and stop the affected batch on event-log failure. |

No status is an insurance approval/denial or payment decision. The service does not impute missing data or reuse an earlier case output.

## 5. Minimal event log

One JSON object per line at `output/phase5_pilot/events.jsonl` includes:

`event_id`, safe `pilot_case_id`/`pilot_run_id` or null when their values do not match the conservative synthetic-ID logging pattern, `event_time_utc`, `event_type`, `validation_status`, `output_status`, `schema_version`, configured `model_version`, `model_version_used`, `config_version`, `artifact_verified`, `inference_called`, `verified_artifact_hashes`, `error_codes`, and `processing_duration_ms`.

It excludes raw payload/features, `county_fips`, prediction values, PII, raw exceptions, and stack traces. Error codes are copied only from the fixed contract/wrapper/service allowlist, and field paths only from the fixed safe path allowlist. Every response returns `event_id`, `event_time_utc`, and `event_logged` to correlate reviewer events. On append/fsync failure the response becomes `processing_error`, has no research output, sets `event_logged=false`, and marks `event_log_may_be_partial=true`: a partial append may exist. No retry occurs and the batch stops. Operator must stop and inspect the log before any further run; the service does not claim the failed event is absent. The final pilot ID format remains coordinated with Kim Ngân/QA.

## 6. Targeted verification on MacBook

From the repository root:

```sh
.venv312/bin/python -m pytest tests/test_s5_2_contract.py tests/test_s5_2_wrapper.py tests/test_s5_2_service.py -v
```

Tests use synthetic fixtures, mock wrappers and temporary files only. They do not open or hash real model artifacts or access datasets/lockbox.

## 7. Approvals before enabling inference or a pilot

Owner and QA must approve the contract/domain and missing policy, official `pilot_case_id` format, provisional batch cap, privacy/security and event-log retention/access controls, artifact release/hash, manifest owner+QA approval state, inference enablement, cohort/calendar/volume and Go/No-Go/stop criteria. Until those approvals are recorded in the trusted release process, keep the manifest pending and inference disabled. Synthetic tests are not pilot approval or QA sign-off.
