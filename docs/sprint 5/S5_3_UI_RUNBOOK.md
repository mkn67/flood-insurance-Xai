# S5.3 — Controlled Audit Explorer and Reviewer Actions (Draft)

**Status:** **Technical Implementation Draft Complete — Pending Owner/QA Review** · inference disabled. This remains a synthetic developer preview, not a pilot run.

## UI and flow

`app/phase5_pilot_app.py` is a standalone Streamlit app, separate from the Sprint 4 app. It presents one case-review flow with the fixed advisory banner “Research support only — Not an insurance decision”, synthetic-only developer preview, owner approval pending, and inference disabled. There is no upload or free-form payload entry.

The developer preview offers complete, incomplete and invalid-source synthetic fixtures. Case IDs follow the service `synthetic-case-[hex]` pattern, differ within a run, and share a `synthetic-run-[hex]` ID generated once per Streamlit session. These examples are local contract-shaped fixtures only and do not replace Kim Ngân’s synthetic QA dataset. They contain no mock prediction. The user must click **Process case** to invoke `OfflinePilotService.process_case`; Streamlit reruns and case selection changes do not call the backend. The selected case and result are held in session state; changing selection or processing a new result clears the prior result first.

The default UI backend constructs `OfflinePilotService` with a `PreviewOnlyWrapper`. That wrapper always returns `research_output_unavailable`, never reads the manifest or artifact path, and cannot call a predictor. Thus an accidental manifest change cannot enable inference through this developer preview. Tests may inject a mock backend and temporary event log.

The screen shows the synthetic case ID, validation status, exactly one output status, safe error codes and canonical provenance. After local validation succeeds, it shows only an allowlisted synthetic profile summary (building/contents coverage limits, building age, floor count and rated flood zone); it never shows raw payload, invalid input feature values, unknown error strings, raw county, coordinates, exception or stack trace.

It shows severity, conformal interval and review suggestion only when status and validation status match; frozen provenance/hashes, feature completeness, county FIPS and research output schema pass; and a canonical event UUID/time is present with `event_logged=true` and no partial-log flag. Event UUID/time and logged state are retained in the normalized result for future reviewer-action correlation; untrusted identifiers or arbitrary event metadata are not copied.

## Status behavior

- `accepted_for_review`: show verified severity, interval and advisory review suggestion only with valid event correlation and a confirmed logged event.
- `invalid_input`: show validation status and allowlisted error codes; no prediction fields.
- `research_output_unavailable`: state that manual review may continue without prediction values.
- `processing_error`: clear old research output and show a safe error message. If event logging failed, correlation is invalid, or the append may be partial, set a session stop flag, disable **Process case**, and tell the operator to inspect the event log. Changing case or rerunning does not clear the stop flag; there is no in-app retry/reset.

No state is an insurance approval/denial or payment decision.

## S5.3 Part B — reviewer action draft (provisional)

The review form is available only for a locally valid case with a logged, correlated source event and no active operator stop. For `accepted_for_review`, it offers `continue_review`, `escalate` and `override_ignore_suggestion`. For `research_output_unavailable`, it offers only continue and escalate because no suggestion exists to override. Invalid input, processing error, missing event correlation or stop state blocks the form. These availability rules are technical proposals pending owner/QA approval.

The reason dropdown uses only the eight codes from S5.1: `missing_or_unclear_input`, `out_of_scope_or_unusual_case`, `model_output_unavailable_or_error`, `interval_or_signal_needs_review`, `contradicts_available_case_context`, `policy_or_process_requires_manual_review`, `reviewer_disagrees_with_suggestion`, and `other_non_sensitive`. Escalate and override require a reason; continue may omit it. `other_non_sensitive` requires a note. Notes are limited to 240 characters with a warning not to enter sensitive data. Reviewer IDs use a session-scoped synthetic pseudonym matching the review validator pattern.

On explicit form submit, pure validation creates a transient draft linked to the current `pilot_case_id`, `pilot_run_id`, reviewer ID and source `event_id`. The draft stores action, reason code, and a `note_present` boolean only; it never stores the raw note. Part C now appends a reviewer event only after source verification. A successful append shows the new reviewer event ID. An exact resubmission is idempotent and returns the existing event ID; a conflicting action for that source/reviewer is rejected. Changing case or processing a new case clears draft and form state. Streamlit reruns do not submit again.

## Reviewer event schema and safety

`scripts/phase5_pilot_review_log.py` appends through the existing `JsonlEventLog` interface to the current Streamlit session's log at `output/phase5_pilot/sessions/session-<session-uuid>/events.jsonl`. The session UUID is generated by the app, checked against a fixed lowercase-hex format and held in session state across reruns; no user-provided path is accepted. The case service and reviewer logger use the same log object/path for that session. Before append the logger reads only that log beneath its trusted root, rejects symlinks at each path component, hardlinks, non-regular targets (including FIFO, without blocking), malformed/partial lines, duplicate event IDs and invalid event metadata. It verifies that `source_event_id` identifies exactly one `case_processed` event with the same case/run IDs, UTC event time, frozen provenance and reviewable status (`accepted_for_review` or `research_output_unavailable`, with valid input). Draft fields are revalidated independently; `override_ignore_suggestion` is rejected unless the verified source itself is `accepted_for_review`. The UI/session cannot supply provenance.

Reviewer event fields are `event_id`, `event_type=reviewer_action_recorded`, `source_event_id`, `pilot_case_id`, `pilot_run_id`, synthetic `reviewer_id`, `event_time_utc`, source `validation_status` and `output_status`, `reviewer_action`, `reason_code`, `note_present`, plus schema/model/config and artifact/inference provenance. Raw notes, case payload, features, county FIPS, predictions, PII and exception details are never written.

The provisional idempotency key is `(source_event_id, reviewer_id)`: an identical action/reason/note-present submission returns its prior event ID without another JSONL row; a conflicting submission is blocked. Existing reviewer events are checked for exact schema, UUID/time, case/run/reviewer/source correlation, action/reason and matching provenance before idempotent success. Source verification, idempotency check and append are serialized for offline single-process use. This does not claim cross-process or production concurrency safety. If verification, append, or logger response validation fails, the UI discards the displayed result, sets a persistent session stop, reruns without resubmitting and disables case processing/reviewer actions. It shows a safe operator message; the operator must stop and inspect the log. The UI does not retry.

## Run locally

From the repository root on the MacBook:

```sh
.venv312/bin/python -m streamlit run app/phase5_pilot_app.py
```

Targeted Sprint 5 checks (contract, wrapper, service, UI and reviewer logging):

```sh
.venv312/bin/python -m pytest tests/test_s5_2_contract.py tests/test_s5_2_wrapper.py tests/test_s5_2_service.py tests/test_s5_3_ui.py tests/test_s5_3_review.py tests/test_s5_3_review_log.py -v
```

Final targeted command and result for this safety-fix pass:

```sh
.venv312/bin/python -m pytest tests/test_s5_2_contract.py tests/test_s5_2_wrapper.py tests/test_s5_2_service.py tests/test_s5_3_ui.py tests/test_s5_3_review.py tests/test_s5_3_review_log.py -v
# 149 passed, 0 failed
```

Test groups: S5.2 contract 18, wrapper 29, service 39; S5.3 UI 22, review validator 19, reviewer event log 22. Tests use Streamlit AppTest, synthetic preview records, injected mock backends and temporary event logs. They do not load a model bundle, open/hash artifacts, read datasets or call inference. The default `PreviewOnlyWrapper` does not read the checked-in manifest; mock output is fixture data, not model evidence.

## Manual local smoke test and read-only audit

Manual Streamlit local smoke test on the MacBook, **2026-12-20**, Python **3.12.16**: **5/5 steps PASS**.

1. Streamlit UI started successfully at localhost.
2. Complete synthetic preview: validation `valid`, output `research_output_unavailable`, error `inference_not_approved`.
3. Reviewer escalation recorded: action `escalate`, reason `model_output_unavailable_or_error`, `note_present=true`; UI displayed **Reviewer action recorded**.
4. Invalid source preview: validation `invalid`, output `invalid_input`, error `unsupported_value`; reviewer actions unavailable.
5. Incomplete synthetic preview: validation `valid`, output `research_output_unavailable`; manual review available and override disabled.

Historical read-only audit, before Part A session isolation, checked `output/phase5_pilot/events.jsonl`: **10/10 criteria PASS**. It contained 3 `case_processed` events and 1 reviewer action event for the checked session; 2 cases had `research_output_unavailable` and 1 had `invalid_input`. There were 0 malformed lines and 0 duplicate event IDs. Source-event and case/run/reviewer correlations were valid. Checked events contained no raw note, raw payload, feature or prediction fields. Model was unused: `model_version_used` was null, `artifact_verified=false`, and `inference_called=false`. File permissions were `0600`, and Git ignored the runtime log. This historical audit path is not the new default for sessions created by the hardened UI.

These checks exercise the developer preview with built-in synthetic fixtures. They are not an official pilot and do not evaluate model performance. The official synthetic QA dataset owned by Kim Ngân was not used. `PreviewOnlyWrapper` remains active and inference remains disabled. Production concurrency and real model inference have not been verified. The runtime event log is not tracked by Git.

## Cross-platform QA handoff — B1/B2/B3

### Regression history

- **Part B1 reproduction:** the S5.3 UI suite reported **26 passed, 3 failed**. Failures reproduced QA-04 (missing `pilot_run_id`), QA-20 (unsafe `pilot_case_id`), and a response-ID mismatch. QA-04/20 became `processing_error` even though the service produced valid `invalid_input` events with the required redaction; the UI also ignored response IDs when they disagreed with the request/event.
- **Part B2:** UI identifier handling was made status-aware. For `invalid_input`, only IDs redacted by the service contract may be null, and the remaining request/event correlation is checked. Valid/unavailable and accepted states require safe IDs. The UI now verifies response correlation against the actual logged case event. Result: **29/29 S5.3 UI tests passed** and **263/263 combined S5.2–S5.4 targeted tests passed** on macOS/Python 3.12.16.
- **Part B3 reproduction and fix:** new provenance regressions initially produced **34 passed, 3 failed** in 37 UI tests. The failures showed that an unavailable or invalid response could carry a consistent event while claiming a non-null `model_version_used`, or inference-enabled provenance, without being rejected. Preview provenance is now checked against trusted execution mode derived from the configured `PreviewOnlyWrapper`, not from response claims. In preview mode both response and logged event must have `model_version_used=null`, `artifact_verified=false`, `inference_called=false`, and `verified_artifact_hashes={}`. A mismatch yields `processing_error`, activates audit stop, clears/hides research output, and blocks review actions. Existing accepted-output mock tests remain intact.
- Final B3 result: **37/37 S5.3 UI tests passed** and **271/271 combined S5.2–S5.4 targeted tests passed, 0 failed**, on macOS/Python 3.12.16. This is synthetic/mock regression evidence only.

### POSIX and WSL2 support

S5.2–S5.4 event writers retain their POSIX `os.fchmod` and descriptor/file safety checks. They do not have a Windows-native ACL backend; do not remove or bypass `fchmod` to claim native Windows support. Native Windows is unsupported. macOS and Google Colab/Linux Python 3.12 now have documented targeted synthetic test evidence. **WSL2 with Ubuntu 24.04** is an optional, unverified route for Windows-hosted QA, using Python 3.12 and a repository on the Linux home filesystem. It is not a Sprint 5 completion gate. No WSL2 PASS is claimed.

Kim Ngân setup checklist (run in Windows PowerShell, then inside Ubuntu):

```powershell
wsl --install -d Ubuntu-24.04
wsl --list --verbose
# If Ubuntu-24.04 is listed with VERSION 1, convert it:
wsl --set-version Ubuntu-24.04 2
```

Confirm the Ubuntu distribution shows WSL `VERSION 2`. In Ubuntu, install the OS tools and check Python:

```bash
sudo apt update
sudo apt install -y git python3.12 python3.12-venv build-essential
wsl.exe --list --verbose
python3.12 --version
```

Clone into the Linux home filesystem, never `/mnt/c`, `/mnt/<drive>`, or another Windows-mounted directory. Use the team-approved repository URL and check out the QA branch after it is available through the approved handoff:

```bash
mkdir -p ~/src
cd ~/src
git clone https://github.com/mkn67/flood-insurance-Xai.git
cd flood-insurance-Xai
git switch fix/s5-cross-platform-qa
```

Create a WSL-only environment and install the repository dependencies; this does not download datasets or run a pipeline:

```bash
python3.12 -m venv .venv312
source .venv312/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python --version
```

Targeted commands from the repository root:

```bash
python -m pytest tests/test_s5_3_ui.py -v
python -m pytest tests/test_s5_4_replay_ui.py -v
python -m pytest \
  tests/test_s5_2_contract.py tests/test_s5_2_wrapper.py tests/test_s5_2_service.py \
  tests/test_s5_3_ui.py tests/test_s5_3_review.py tests/test_s5_3_review_log.py \
  tests/test_s5_4_replay.py tests/test_s5_4_observations.py tests/test_s5_4_metrics.py \
  tests/test_s5_4_report.py tests/test_s5_4_replay_ui.py -v
```

Run either synthetic-only UI explicitly:

```bash
streamlit run app/phase5_pilot_app.py
streamlit run app/phase5_replay_review_app.py
```

After a synthetic smoke run, check the relevant runtime log without copying or publishing its contents. For S5.3, inspect only the current session's `output/phase5_pilot/sessions/session-<session-uuid>/events.jsonl`; on Linux, `stat -c '%a %n' <session-log-path>` should show mode `600`. Verify synthetic event IDs are unique, response/source IDs and case/run IDs correlate, and configured provenance matches the event. For S5.4, use only the isolated `output/phase5_replay/<run-id>/` directory and check each case event, reviewer/operator event and summary against the runbook schemas. Confirm preview mode has `model_version_used=null`, `artifact_verified=false`, `inference_called=false`, and no prediction fields. Malformed correlation or provenance must stop processing and hide output. Do not paste raw event logs into tickets.

Do not download or mount research datasets, run any pipeline, inspect Test/Final Test data, load artifacts, enable inference, or call the synthetic checks an official pilot. Independent QA review of the full UI matrix, owner/security approval and official pilot approval remain pending. WSL2 runtime verification is optional and still unverified.

## Gates and limits

Owner/QA approval remains pending for input contract domains/nullability, artifact release/hashes, inference enablement, privacy/security checklist and event retention/access controls, official pilot ID rules, cohort/calendar/volume, reviewer workflow and Go/No-Go criteria. The app is a developer preview only: no production connection, upload, real claim input, official pilot, or automatic insurance decision. Reviewer event logging is implemented only for synthetic developer preview events. The earlier statement that S5.4 had not started reflects the runbook's original drafting point; S5.4 implementation and current status are recorded in `S5_4_RUNBOOK.md` and `SPRINT_5_LOG.md`.

## Deployment hardening — session logs

Part A gives each S5.3 Streamlit session a system-generated UUID and fixed log path `output/phase5_pilot/sessions/session-<session-uuid>/events.jsonl`. The ID remains in that session's state across reruns. Case processing and reviewer action logging share the same session log; unsafe session-ID state is replaced before constructing the path. The UI accepts no path input. Existing `JsonlEventLog` path checks, append behavior, fail-closed handling and owner-only file mode `0600` remain in use. Audit evidence is not automatically deleted when a browser session ends.

The regression checks establish distinct logs for independent synthetic sessions and case/reviewer event correlation within each log. They do not establish multi-process, multi-replica or production concurrency safety. Runtime filesystem availability, retention, and hosting access controls are not verified. Streamlit Community Cloud target is Linux/Python 3.12; no online app URL exists and Linux dependency resolution/hosting runtime remain unverified. Inference remains disabled and owner/QA approval remains pending.

## Streamlit Community Cloud smoke evidence (2026-12-21)

The S5.3 app was deployed from the `main` branch of the deployment fork [`hoangaimy/flood-insurance-Xai`](https://github.com/hoangaimy/flood-insurance-Xai), targeting Python 3.12:

- App URL: [https://flood-insurance-audit.streamlit.app](https://flood-insurance-audit.streamlit.app)
- Import-path fix: commit `89b3b2e` bootstraps the repository root before importing `scripts.*`.
- Manual smoke observations: app started; complete built-in synthetic case showed `valid`, `research_output_unavailable`, `inference_not_approved`; invalid-source case showed `invalid_input`, `unsupported_value`. Synthetic-only and inference-disabled banners remained visible.

This was a minimal cloud smoke test. It did not verify raw JSONL contents, report contents, filesystem permissions, retention, reviewer metrics, access control, or concurrent sessions. It is not independent QA or an official pilot. Owner/QA approval and official pilot acceptance remain pending. Future upstream changes must be synced from the team repository into this deployment fork before redeployment; review the diff and rerun the targeted tests after syncing.

### Final QA integration evidence (2026-12-21)

The QA branch handoff added the 20-case synthetic fixture, expected results, privacy checklist, UI matrix, audit/rollback procedure and evidence index. At integration branch `feat/s5-final-integration` / `12a1a00`, the E5 targeted suite including `tests/test_s5_qa_preview.py` recorded **273 passed, 1 skipped, 0 failed** on macOS/Python 3.12.16. The skip is the test for a platform without `os.fchmod` and is expected on macOS.

The final QA fixture was checked at validator/service level in temporary roots: all 20 cases matched expected validation/output statuses and safe error codes with explicit PreviewOnly injection. This is not a 20-case UI result. Historical Colab AppTest evidence covers 17 admitted cases in separate runs; QA-04/11/20 were rejected at replay preflight and were not exercised through that UI run. The complete UI matrix and independent QA sign-off remain pending. Colab/Linux is documented as tested within its recorded scope; WSL2 is optional and unverified; Windows native remains unsupported.
