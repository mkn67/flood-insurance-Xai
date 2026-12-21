# S5.4 Controlled Offline Replay and Operational Evaluation Runbook

**Status:** **Technical Implementation Draft Complete — Pending Owner/QA Sign-off and Official Replay.** The current implementation is synthetic-only developer preview. It does not enable inference or constitute an official pilot.

## Architecture

S5.4 adds three layers on top of the S5.2/S5.3 contracts:

1. `scripts/phase5_pilot_replay.py` accepts only in-memory synthetic cases, preflights IDs/run consistency/cap, injects its fixed preview-only adapter, and creates an isolated directory under `output/phase5_replay/<synthetic-run-id>/`.
2. `scripts/phase5_replay_observations.py` writes two independent schemas: legacy-compatible reviewer observations in `review_observations.jsonl`, correlated with case and reviewer-action events; and operator tracking in `operator_observations.jsonl`, correlated directly with any actual `case_processed` event, including `invalid_input`. Operator interventions are individual reason-coded events, followed by an explicit per-case tracking-complete event. Several intervention events can be recorded for one case before completion. The provisional reason vocabulary is not owner/QA approved.
3. `scripts/phase5_operational_metrics.py` validates the run's allowlisted files and their cross-file counters, IDs, provenance, and correlations before calculating operational metrics. `scripts/phase5_gonogo_report.py` calls that aggregator and renders a fixed Markdown report. It cannot accept caller-supplied metrics or prose.
4. `app/phase5_replay_review_app.py` exposes the isolated preview workflow. Its operator tracking section is independent from reviewer actions and remains available for valid, incomplete, and invalid case events. Invalid cases still hide features and cannot receive reviewer actions.

The runner writes `run_manifest.json`, `events.jsonl`, `case_attempts.jsonl`, and `run_summary.json`. Reviewer observations are stored in `review_observations.jsonl`; independent operator events and explicit tracking-complete markers are stored in `operator_observations.jsonl`; the report is stored as `go_no_go_report.md`. All runtime files stay under the run directory and are covered by the repository's ignored `output/` path. The report is exclusive-create, owner-only (`0600`) and is never overwritten. Existing runs without the operator log remain readable.

## Interfaces

Use only a trusted run directory returned by the offline runner:

```python
from scripts.phase5_operational_metrics import aggregate_operational_metrics
from scripts.phase5_gonogo_report import generate_gonogo_report

metrics = aggregate_operational_metrics(run_dir)
report = generate_gonogo_report(run_dir)
```

`generate_gonogo_report` validates through the aggregator again before writing. It returns only `run_id`, the fixed report path, and `pending_owner_qa_decision`. It raises a safe report error and creates no report if audit integrity fails. Do not pass payloads, notes, arbitrary labels, or precomputed metrics to the report generator.

## Controlled synthetic replay workflow

1. Confirm the run uses synthetic developer fixtures with a single safe run ID, unique safe case IDs, `data_source=synthetic`, and no more than the runner's provisional 20-case cap. The cap and ID convention still need owner/QA approval.
2. Run the preview-only `OfflineReplayRunner` in memory. The fixed adapter does not read a manifest or artifact and never calls a model. Inference remains disabled and approval remains pending.
3. Reviewer actions remain limited by the S5.3 contract. Start the review timer when the operator starts reviewing the case; confirm the reviewer action explicitly. Review duration is measured from **Start review timer** to reviewer confirmation, excludes case preview time, and must not be described as total review time. Reviewer observations never determine operator intervention status.
4. Independently, for every attempted case with a valid case event, including `invalid_input`, record each operator intervention with a provisional reason enum and explicitly confirm tracking completion when all interventions for that case have been recorded. Do not infer zero interventions from an empty log. Do not record after a case is marked complete. Operator tracking does not require a reviewer event.
5. Run the metrics aggregator and report generator for that run directory only. Intervention count/rate are official only when every attempted case has explicit tracking completion. Rate = intervention events / attempted cases (`events/case`). A separately labeled observed-event count may be available while full tracking is incomplete. Reviewer metrics use only reviewer events/observations and are not affected by operator events. A complete run is reported as `completed`; a stopped run with valid, consistent logs is explicitly reported as `partial`.
6. If any logger, correlation, provenance, path, or integrity check fails, stop. Do not retry a partial append or treat an absent observation as zero. Preserve the run directory for operator/QA inspection; do not alter or repair evidence before review.

Do not combine developer-preview metrics from separate runs, the S5.3 manual smoke-test log, or any future official replay. QA fixture JSON pinned at commit `cd8b17d` was verified read-only via `git show` and exercised with the validator/service and isolated replay in temporary directories. That technical verification is not QA sign-off, an official replay, or acceptance of the UI QA matrix; the fixture JSON was not copied into the working tree.

## Metric definitions and missing policy

Every metric includes a value, relevant numerator/denominator, sample count, missing count, availability, and unit. `null` with `not_measured` is used when no valid denominator or observation exists.

### Operational availability

- Scheduled, attempted, terminal response, logged, and remaining counts are cross-checked against manifest, attempts, summary, and case events.
- Completion rate = logged terminal cases excluding `processing_error` / scheduled cases. Attempt completion rate uses attempted cases as denominator. These are operational processing completion measures, not acceptance rates or model success rates. `invalid_input` and `research_output_unavailable` remain separate statuses and neither is labeled accepted.
- Error count/rate is reported per safe code, with each code counted at most once per attempted case; rate denominator is attempted cases. Validation and expected gating outcomes are categorized separately from processing/audit errors.
- Service-call latency p50/p95 uses measured `service_call_duration_ms`, including service event logging. Percentiles use linear interpolation at position `(n - 1) * q`, in milliseconds. Missing duration is excluded and counted as missing.
- Intervention count is the number of valid events in `operator_observations.jsonl`. Each attempted case needs an explicit `operator_tracking_completed` event before the official count/rate is available. Rate = intervention events / attempted cases, unit `events/case`. A separately labeled observed-event count may be shown while some cases remain untracked. No tracking does not mean zero intervention. Legacy `review_observations.jsonl` intervention fields remain readable; when both schemas report a complete case, counts must agree or aggregation fails closed. Legacy and new counts are never added together.

### Operational usefulness

- Review duration p50/p95 comes only from B1 monotonic-clock observations from **Start review timer** through reviewer confirmation. It excludes case preview time and is not total review time. Event timestamps are never used to infer duration. Percentiles use the same linear interpolation rule and milliseconds.
- Understandability distribution includes received structured feedback only. Feedback response rate = received responses / prompted reviews. Not prompted and prompted-but-not-received remain distinct; missing feedback is not negative feedback.
- Escalation rate = valid `escalate` events / valid reviewer actions.
- Override rate = override events / eligible actions whose source status is `accepted_for_review`. A zero eligible denominator produces `not_measured`, not 0%.
- Reason-code distribution uses logged reviewer reason codes. Missing reasons are separately counted.
- B1 understandability values and operator intervention reason values are provisional and not owner/QA approved.

No Go/No-Go acceptance thresholds are defined by the implementation. Coverage, calibration, prediction error, and risk-coverage are always `not measured — inference disabled` and remain separate from operational metrics.

## Report interpretation

The report includes run identity/status, frozen schema/model/config provenance, operational availability/usefulness, safety evidence, unavailable model-performance fields, a pending owner/QA decision, and outstanding dependencies. The report does not assert that Kim Ngân's QA audit passed. A `partial` run is not presented as completed. The default decision remains **PENDING OWNER/QA DECISION**; the generator does not decide Go or No-Go.

## Run the Streamlit replay UI

From the repository root, use the project Python 3.12 environment:

```bash
.venv312/bin/streamlit run app/phase5_replay_review_app.py
```

The app uses built-in developer-preview synthetic fixtures. It creates a fresh isolated run only after the explicit replay action. Do not upload or point it at external data. Reviewer actions, observations, metric calculation, and report finalization each require explicit user actions. Inference stays disabled; do not modify the manifest or pass model/artifact settings to the app.

## Deployment guidance and runtime limits

Both Streamlit Community Cloud entrypoints target **Linux with Python 3.12** and use the repository-root `requirements.txt`. The manifest was retained because review found no proven missing dependency or version conflict. The successful local regression run used macOS/Python 3.12.16. Cloud startup and the smoke flows below were observed, but this is not a comprehensive Linux dependency/runtime verification. The prior statement that no online URL existed describes the pre-deployment review state; the current deployment evidence is recorded below.

Entry points, if deployment is authorized after those checks:

```text
app/phase5_pilot_app.py
app/phase5_replay_review_app.py
```

S5.3 writes to a UUID-scoped session path under `output/phase5_pilot/sessions/`; its case and reviewer events share that session's JSONL file. S5.4 generates a new safe run ID after explicit start and writes beneath `output/phase5_replay/<run-id>/`. Runner directory creation is exclusive; it does not reuse an existing run directory. Both apps retain audit evidence and do not automatically delete it. Runtime persistence/retention on Community Cloud is unknown; do not treat local runtime files as durable evidence without a separately approved retention design.

AppTest verifies independent sessions sequentially, not simultaneous writes from multiple processes or replicas. S5.3 reviewer-log synchronization remains scoped to offline single-process use. Do not claim production concurrency safety. Before a controlled demo, exercise both entrypoints on the actual hosting runtime with synthetic-only cases; verify directory/file permissions, per-session/per-run correlation, fail-closed behavior and access controls. Stop if log creation, append/fsync, provenance or correlation checks fail. Keep inference disabled. These checks do not constitute official pilot approval.

## Streamlit Community Cloud deployment evidence (2026-12-21)

Both apps were deployed from branch `main` of the deployment fork [`hoangaimy/flood-insurance-Xai`](https://github.com/hoangaimy/flood-insurance-Xai), targeting Python 3.12. The repository-root import-path fix is commit `89b3b2e`.

- S5.4 app: [https://flood-insurance-replay.streamlit.app](https://flood-insurance-replay.streamlit.app)
- Manual smoke: app started; built-in synthetic replay completed with 3 scheduled, 3 attempted, 0 remaining and 100% operational completion. The UI confirmed the run was finalized and no further review events could be written in that session. Synthetic-only and inference-disabled banners remained visible.
- Latest targeted local regression suite: **277 passed, 1 skipped, 0 failed**. The skipped platform-specific test concerns absence of `os.fchmod`; the local macOS environment provides it.

The cloud smoke test was minimal and did not directly inspect the report file, raw JSONL, filesystem permissions, retention, reviewer metrics, access control, or multi-session concurrency. It is not full independent QA or an official pilot. Do not infer durability or production concurrency from the UI result. Owner/QA approval and official pilot acceptance remain pending. Future upstream changes must be synced from the team repository into the deployment fork `hoangaimy/flood-insurance-Xai` before redeployment; inspect the sync diff and rerun targeted tests. Keep inference disabled.

## Recorded synthetic smoke tests

These were separate technical smoke-test runs and their metrics must not be combined:

- **Before independent operator tracking fix — `synthetic-run-d048fa57145b4817`:** 3/3 cases completed (2 unavailable, 1 invalid), 2 reviewer actions (1 continue, 1 escalate), completion 100%, escalation 50%, feedback response 50%; processing latency p50 **0.189084 ms**, p95 **1.974421 ms**; review-duration p50 **193573.275604 ms**, p95 **210437.073398 ms**; intervention/override N/A; read-only audit **8/8 PASS**. This run exposed that an invalid case had no independent intervention-tracking control.
- **After independent operator tracking fix — `synthetic-run-98a19f5761584abd`:** 3/3 cases completed and tracking completeness 3/3; one simulated `input_correction` intervention linked to the invalid case; rate **1/3 events/case**; processing latency p50 **0.993 ms**, p95 **2.793 ms**; reviewer metrics N/A; read-only audit **7/7 PASS**. The simulated intervention did not alter the payload and does not represent pilot activity.

QA fixture verification at `cd8b17d`: validator **20/20 PASS**, service with explicit PreviewOnly injection **20/20 PASS**. The full 20-case batch was rejected at admission before output creation. The 17 admitted fixtures completed in an isolated temporary replay with 3 `research_output_unavailable`, 14 `invalid_input`, 0 `processing_error`, 100% completion, and zero inference calls. This is technical verification only, not QA sign-off or official replay. Reviewer/intervention metrics were not measured in that replay.

## QA coordination and outstanding dependencies

Kim Ngân's responsibilities remain independent of this technical implementation:

- Confirm and sign off the pinned synthetic QA fixtures and expected cases; validator/service/replay checks do not complete the QA UI matrix.
- Confirm the `pilot_case_id` format and synthetic QA fixtures.
- Complete privacy/security checklist review.
- Review event-log integrity and observation/report outputs; record QA findings separately.
- Review the provisional feedback scale and intervention reason taxonomy.

Owner/QA decisions are also needed for cohort, operational acceptance thresholds, review workflow, and approval gates. None of these approvals is inferred from passing tests. No instruction in this runbook enables real inference.

## Stop conditions

Stop the run or report generation on malformed/partial reviewer or operator JSONL, duplicate event IDs/submission IDs, intervention events after tracking completion, unsafe/symlink/hardlinked/non-regular paths, permission mismatch, unsafe identifiers, schema/provenance mismatch, uncorrelated case/reviewer/operator observations, disagreement between legacy and new completed intervention counts, inconsistent counters, unexpected inference/model provenance, or write/fsync failure. Do not retry an append that may be partial. A report is not created when aggregator integrity validation fails.

## Targeted tests

From the repository root on the MacBook, run the targeted Sprint 5 suite with Python 3.12.16:

```bash
.venv312/bin/python -m pytest \
  tests/test_s5_2_contract.py \
  tests/test_s5_2_wrapper.py \
  tests/test_s5_2_service.py \
  tests/test_s5_3_ui.py \
  'tests/test_s5_3_review.py' \
  tests/test_s5_3_review_log.py \
  tests/test_s5_4_replay.py \
  tests/test_s5_4_observations.py \
  tests/test_s5_4_metrics.py \
  tests/test_s5_4_report.py \
  tests/test_s5_4_replay_ui.py -v
```

The suite uses temporary directories, synthetic fixtures, and mock clocks. Passing it is technical regression evidence, not an official replay, pilot result, QA sign-off, or model-performance result.

For the final QA integration verification, append the fixture preview test to the 11-file command above:

```bash
.venv312/bin/python -m pytest \
  tests/test_s5_2_contract.py tests/test_s5_2_wrapper.py tests/test_s5_2_service.py \
  tests/test_s5_3_ui.py tests/test_s5_3_review.py tests/test_s5_3_review_log.py \
  tests/test_s5_4_replay.py tests/test_s5_4_observations.py tests/test_s5_4_metrics.py \
  tests/test_s5_4_report.py tests/test_s5_4_replay_ui.py tests/test_s5_qa_preview.py -v
```

The macOS integration run recorded **273 passed, 1 skipped, 0 failed**. The skipped branch is specifically for a platform without `os.fchmod`; do not interpret that skip as Windows-native support.

## Cross-platform QA environment

The verified environments include macOS/Python 3.12.16 and Kim Ngân's Google Colab/Linux Python 3.12 evidence within the recorded targeted-test and synthetic-replay scopes. WSL2 is optional and its runtime behavior remains unverified. Native Windows is unsupported because the current event writers rely on POSIX security primitives including `os.fchmod`; do not skip or replace those checks with `chmod` and claim equivalent ACL protection. If WSL2 is used, use Ubuntu 24.04/Python 3.12 with the clone and virtual environment inside the Linux home filesystem. Do not use `/mnt/c` or Windows-mounted repository paths.

Use the WSL2 setup and dependency steps in [`S5_3_UI_RUNBOOK.md`](./S5_3_UI_RUNBOOK.md#posix-and-wsl2-support). After the branch is available, run the combined targeted command there; separately exercise the S5.4 UI with:

```bash
.venv312/bin/python -m pytest tests/test_s5_4_replay_ui.py -v
.venv312/bin/streamlit run app/phase5_replay_review_app.py
```

For S5.4 smoke inspection, check only the synthetic run directory. Confirm event UUID uniqueness, case/run/source-event correlation, frozen version provenance and preview-only fields. Check runtime permissions with `stat -c '%a %n' output/phase5_replay/<run-id>/events.jsonl`; expected Linux mode is `600`. Review counts and safe allowlisted fields without pasting raw JSONL into reports. If path safety, provenance, correlation, permissions or event append/fsync validation fails, stop and preserve the run for QA review.

No WSL2 runtime test is recorded as passing. Colab/Linux evidence is recorded separately and does not imply WSL2 compatibility. Do not download datasets, run pipelines, use research/Final Test data, load artifacts or enable inference as part of this compatibility check. Kim Ngân's independent QA sign-off, owner/security approval and official pilot approval remain pending. The separate S5.4 prototype files `scripts/phase5_secure_io.py` and `tests/test_s5_secure_io.py` are unintegrated experiments and are not part of the current supported backend or handoff.

## Final QA integration and temporary synthetic replay

The integration branch `feat/s5-final-integration` is based on Kim Ngân's QA branch `12a1a00`, which includes main `240610f`. On macOS/Python 3.12.16, the 11 S5.2–S5.4 targeted files plus `tests/test_s5_qa_preview.py` produced **273 passed, 1 skipped, 0 failed**. The skip is the platform-only `os.fchmod`-absence test; macOS has `os.fchmod`. Kim Ngân separately recorded **273 passed, 1 skipped** on Colab/Linux from `0c39259` with a test-only `TemporaryQaLog` change in that Colab copy. These results are distinct platform evidence and not independent sign-off.

In a temporary `/private/tmp` project root, validator/service checks matched all 20 fixture expectations. The 20-case batch was rejected before processing (`replay_run_id_unsafe`, attempted 0). QA-04, QA-11 and QA-20 were individually blocked with `replay_run_id_unsafe`, `replay_non_synthetic_input` and `replay_case_id_unsafe`. The unchanged 17 admitted cases completed with 17/17 terminal/logged, 3 unavailable, 14 invalid, 0 processing errors and inference disabled. One synthetic escalation and one simulated operator `input_correction` plus 17 tracking completions were recorded for integration checks; the input was not changed. Latency p50/p95 was 0.144959/0.224209 ms (n=17); simulated escalation was 1/1; intervention was 1/17 events/case. Feedback and timed review duration were not measured; override was unavailable. These temporary logs were not retained or added to Git, and simulated actions are not user/pilot outcomes.

The complete QA UI matrix is still pending. Historical Colab AppTest covered 17 admitted fixture cases in separate runs; QA-04/11/20 were preflight rejected and were not exercised through that UI run. Keep every outcome scoped to its source and do not infer a full-matrix PASS.
