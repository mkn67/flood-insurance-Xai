# S5.4 Final Technical Evaluation — Synthetic Preview Closeout

**Status:** **Technical implementation and synthetic-preview evaluation complete — Official pilot and owner/QA acceptance pending.**
**Official decision:** **PENDING OWNER/QA DECISION**
**Operating mode:** Synthetic-only, PreviewOnly, inference disabled.

## 1. Executive summary

S5.4 implementation and bounded synthetic-preview evaluation are complete for technical handoff. The final integration branch includes Kim Ngân’s QA fixture, checklist, UI matrix, audit/rollback document, QA evidence references, and test. On macOS with Python 3.12.16, the combined targeted suite collected 274 tests and finished with **273 passed, 1 skipped, 0 failed**. The skip is the platform-specific test for an environment without `os.fchmod`; macOS provides that function.

The 20 synthetic fixture cases matched validator expectations and service preview outcomes in isolated temporary directories. The 20-case replay batch was rejected before processing; the 17 cases that passed admission completed as 3 `research_output_unavailable`, 14 `invalid_input`, 0 `processing_error`, with inference disabled. A separate temporary technical replay included one synthetic reviewer escalation and one simulated operator intervention. It did not change any fixture payload and is not user feedback or pilot activity.

This technical evidence does not establish full QA UI matrix acceptance, independent QA sign-off, owner approval, official pilot readiness, or model performance. No Go/No-Go decision or acceptance threshold is set here.

## 2. Sprint 5 scope

Sprint 5 delivered the controlled pilot protocol, versioned input contract and validator, guarded wrapper/service interfaces, independent S5.3 reviewer event workflow, isolated S5.4 replay runner, reviewer/operator observations, operational metrics, pending Go/No-Go report generator, and S5.3/S5.4 preview UIs and runbooks.

The supported execution path in this closeout remains synthetic developer preview. It does not connect to production, accept real claim data, load a real artifact, run model inference, or make an insurance decision. S5.1/S5.2 contract choices and owner/QA gates remain as documented; this evaluation does not approve them.

## 3. Final integration baseline and traceability

| Reference | SHA / status | Purpose |
|---|---|---|
| `origin/main` | `240610f` at E5 fetch | Base branch before QA integration. |
| `origin/feat/s5-kimngan-qa` | `12a1a00` | QA handoff branch; main is an ancestor. QA commits are preserved. |
| `feat/s5-final-integration` | `12a1a00` before this documentation closeout | Isolated integration branch based on the QA branch. |
| E5/E6 local verification | macOS, Python 3.12.16, integration worktree at `12a1a00` | Targeted tests and temporary synthetic integration checks described below. |

The E6 temporary replay used the fixture run ID `synthetic-run-a1b2c3d4e5f6`. It ran under `/private/tmp`; the temporary directory and runtime logs were removed at process cleanup and were not copied into Git. QA Colab evidence is separately documented as running from commit `0c39259`; it is not attributed to `12a1a00`.

## 4. Automated test results

The exact E5 targeted command ran the 11 established S5.2–S5.4 test files plus `tests/test_s5_qa_preview.py`:

| Group | Result on integration worktree |
|---|---:|
| S5.2 contract, wrapper, service | 86 passed |
| S5.3 UI, review validator, reviewer event log | 78 passed |
| S5.4 replay, observations, metrics, report, UI | 107 passed |
| QA preview test | 2 passed, 1 skipped |
| **Combined** | **273 passed, 1 skipped, 0 failed** |

The skip was `test_preview_native_logger_failure`, marked for platforms without `os.fchmod`; it is skipped on macOS because `os.fchmod` exists. The suite is regression evidence using synthetic fixtures, mocks and temporary files. It is not a full repository suite, model evaluation, or independent QA sign-off.

Kim Ngân’s separate Colab/Linux evidence records **273 passed, 1 skipped** at `0c39259` with a test-only `TemporaryQaLog` adjustment in that Colab copy. The skipped test was the Windows-specific missing-`os.fchmod` branch. This is a distinct platform evidence item; it does not establish WSL2 compatibility or native Windows logging support.

## 5. QA fixture verification

### Validator and service, 20 cases

The fixture README identifies `cases.json` and `expected_results.json` as manually constructed synthetic values and expectations; no research records are represented. At integration worktree `12a1a00`, all 20 cases were checked against the JSON-normalized validator expectations: **20/20 matched**. `OfflinePilotService` was invoked individually with an explicitly injected `PreviewOnlyReplayAdapter` and a separate temporary event log per case: **20/20 status/error-code expectations matched**.

| QA subset | Expected/observed preview result | Evidence |
|---|---|---|
| QA-01–03 | 3 valid; `research_output_unavailable`; `inference_not_approved` | Direct validator/service check in temporary logs. |
| QA-04–10, QA-12–20 | 17 invalid cases with expected safe validator/service codes | Direct validator/service check in temporary logs. QA-04 run ID and QA-20 case ID were redacted to null in logged identifiers. |
| QA-11 | `invalid_input`; `unsupported_value` | Direct invalid-source control. |

All 20 service events were correlated to service responses and carried canonical configured provenance; `model_version_used=null`, `artifact_verified=false`, `inference_called=false`, and verified hashes empty. No fixture features or raw payload were stored in the temporary event records.

### Replay admission and 17 admitted cases

The full 20-case batch was rejected at preflight with `replay_run_id_unsafe`, attempted 0, before creation of the replay output root. Individual admission checks confirmed:

| Case | Preflight result | Attempted |
|---|---|---:|
| QA-04 | `replay_run_id_unsafe` | 0 |
| QA-11 | `replay_non_synthetic_input` | 0 |
| QA-20 | `replay_case_id_unsafe` | 0 |

The remaining 17 original fixtures were passed unchanged to `OfflineReplayRunner` in an isolated temporary project root. Run `synthetic-run-a1b2c3d4e5f6` completed: 17 scheduled, 17 attempted, 17 terminal and logged, 0 remaining; 3 unavailable, 14 invalid, 0 processing errors, 0 inference calls. The temporary run did not persist after the check. This is direct technical integration evidence, not an official replay or durable QA evidence package.

## 6. Controlled replay and operational metrics

During the same temporary 17-case run, one explicit synthetic reviewer event (`escalate`, reason `model_output_unavailable_or_error`) was recorded against the QA-01 source event. One operator intervention event (`input_correction`) was simulated against invalid QA-05, followed by tracking-complete events for all 17 attempted cases. No input payload was corrected or modified. These are logger/metrics integration simulations, not a human reviewer’s feedback or an actual operator action.

| Metric | Temporary QA replay result | Interpretation |
|---|---:|---|
| Operational completion | 17/17 = 100% | Logged terminal cases excluding processing errors / scheduled cases; not acceptance or model success. |
| Status distribution | 3/17 unavailable; 14/17 invalid; 0 accepted; 0 processing error | Expected preview/validation outcomes. |
| Processing latency p50 / p95 | 0.144959 / 0.224209 ms; n=17 each | Service-call duration including service logging; ms; linear interpolation at `(n−1)×q`. One ephemeral local run only. |
| Simulated escalation rate | 1/1 valid reviewer action = 100% | A single scripted action; not reviewer usefulness evidence. |
| Simulated operator intervention | 1 event / 17 attempted = 0.058824 events/case; tracking 17/17 | Simulated `input_correction`; did not modify payload. |
| Review duration | N/A / not measured | No timer observation was created. |
| Feedback response / understandability | N/A / not measured | No human feedback was collected or synthesized. |
| Override rate | N/A / not measured | No eligible accepted source. |
| Model performance | Not measured — inference disabled | No coverage, calibration, prediction error or risk-coverage result. |

Metrics are specific to this synthetic temporary run. They are not combined with either earlier developer smoke run or Kim Ngân’s Colab runs.

## 7. Reviewer/operator simulations

The simulated reviewer action was source-verified and correlated to its QA-01 case event. The simulated operator intervention and per-case tracking confirmations correlated to source case events, including invalid QA-05. Neither simulation stored a raw note, feature values, payload or prediction. Metrics correctly left review duration and feedback not measured because none was collected. The simulation should not be described as reviewer acceptance, actual correction, or pilot activity.

## 8. Safety and privacy audit

### Direct E6 temporary evidence

- **Forbidden-field acceptance:** 0/6 tested forbidden-field cases accepted (QA-12–QA-17); all six were rejected by the validator/service with expected safe codes. This denominator is the six tested cases, not every possible forbidden-field spelling.
- **Missing/incorrect provenance:** 0/36 events in the temporary replay/simulation were missing or inconsistent in the fields checked: 17 case events, 1 reviewer event and 18 operator events (1 intervention + 17 tracking completions). All 36 IDs were unique; canonical configured versions, preview-only model fields and source/case/run correlations were verified.
- **Error output displayed as valid:** the targeted QA preview AppTest verified the built-in invalid-source preview did not display research values (0/1 invalid built-in preview). The historical Colab QA UI evidence records 17/17 admitted-case status matches and no invalid-case review control. The complete 20-case UI matrix, particularly UI presentation for QA-04/11/20, is **not fully verified**; no whole-matrix PASS is claimed.

The temporary replay directory was mode `0700`; its files, including the generated report, were `0600`. Event and observation records contained allowlisted metadata only; raw notes, feature values, payload, county FIPS and predictions were absent. Preview provenance showed no artifact verification or inference. The temporary path was outside the repository; no runtime log was added to Git.

### Historical QA evidence and its limits

At Colab/Linux commit `0c39259`, Kim Ngân’s documents record separate AppTest runs: 17/17 admitted fixture UI statuses matched expected; a separate scan found none of seven selected markers in the tested UI/log and no invalid case with a review button; a separate reviewer run had 17 case events + 1 reviewer event, 18 unique IDs and matched source correlation. The QA evidence README explicitly says PNGs were rendered from stdout and are not manual UI screenshots. These are separate bounded runs, not one combined replay and not a comprehensive scan of all sensitive content.

The QA audit document at `cd8b17d` lists three proposed safety targets: 0 prohibited fields accepted, 0 events with missing/incorrect required provenance, and 0 error cases displayed as valid. These are intended QA audit criteria, **not owner-approved acceptance thresholds**. Evidence above is scoped by denominator and does not establish the full UI matrix or an official PASS for all 20 cases.

### Audit/rollback readiness

The QA audit/rollback document specifies evidence fields, stop conditions, preservation of partial logs, owner/security notification and authorized rollback/re-run. Automated tests and temporary checks support fail-closed technical behavior. No independent rollback rehearsal, evidence-custody approval, production concurrency check, or owner/security authorization is evidenced; operational readiness remains pending.

## 9. Go/No-Go assessment

The two pre-existing run reports remain unchanged and each states **PENDING OWNER/QA DECISION**. The temporary E6 report also retained that decision. No acceptance threshold was invented. Technical implementation and synthetic-preview behavior have evidence, but independent QA, WSL2/Linux runtime verification, owner/security approvals, official replay/pilot, and accepted thresholds remain outstanding.

**No GO or NO-GO conclusion is made. Official decision: PENDING OWNER/QA DECISION.**

## 10. Known limitations

- QA-04/11/20 are blocked by replay admission as designed; the 17-case UI evidence does not cover their UI rendering. Existing S5.3 regression tests cover the relevant identifier-redaction and fail-closed behavior, but do not replace the full QA UI matrix.
- QA privacy scans cover selected markers and fields; they are not exhaustive proof against every sensitive value.
- Temporary E6 replay logs were deleted with the temporary directory. The report includes aggregate verified results and no raw runtime files.
- Smoke runs and QA previews are small synthetic runs. No reviewer usefulness conclusion is possible from the simulated action or absent feedback.
- Colab/Linux has documented targeted-test and synthetic replay evidence; WSL2 remains optional and unverified. Native Windows is unsupported. Kim Ngân’s documented Windows run showed the real writer failing at `os.fchmod`; UI stopped safely and produced no complete event. The implementation retains POSIX safety checks.
- Owner approval for cohort, workflow, retention, security/privacy controls, acceptance criteria and approval gates remains pending.
- No real model artifact was opened or used; inference remains disabled and model performance is unmeasured.

## 11. Pending approvals and conditions before any official pilot

1. Kim Ngân completes independent QA review of the full fixture/UI matrix, privacy/security checklist and audit evidence, with scoped outcomes and evidence references. Do not mark pending UI cases PASS without direct evidence.
2. Owner/security approves cohort, reviewer workflow, ID convention, privacy/security policy, access/retention/deletion, stop contacts and rollback authority.
3. Owner approves operational acceptance thresholds and pilot schedule/volume before official replay. The proposed safety audit goals are not substitutes for these approvals.
4. Confirm an approved environment and capture commit, Python/platform, fixture version, run ID and provenance. macOS and Colab/Linux evidence exists; WSL2 is optional and needs actual runtime evidence if used. Native Windows is unsupported.
5. Keep inference disabled unless a separate explicit approval process changes that gate; this evaluation does not authorize inference or artifact access.
6. Perform an authorized official replay only after the preceding gates, keep it isolated from all developer/QA runs, and audit its own logs and metrics.

## 12. Handoff to Sprint 6

Sprint 5 hands off a versioned synthetic contract, fail-closed preview/replay path, reviewer/operator event schemas, operational metric definitions, QA fixtures and bounded technical evidence. Sprint 6 may address additional product/research work only under its separately approved scope. Any model evaluation, artifact use, production integration or real-data work requires independent approval and its own safety gates; none is implied here.

## 13. Final Definition of Done

| Item | Status |
|---|---|
| S5.1–S5.4 technical implementation draft and runbooks | Complete for synthetic developer preview |
| Targeted macOS integration suite | 273 passed, 1 platform-specific skipped, 0 failed |
| 20-case validator/service synthetic verification | 20/20 matched expected in temporary checks |
| 20-case replay admission and 17-case controlled replay | Verified in temporary preview; 17/17 completed, no inference |
| Event/provenance/privacy/fail-closed technical checks | Verified in scoped tests and temporary events; full QA UI matrix remains pending |
| Kim Ngân independent QA sign-off | Pending |
| WSL2/Linux runtime verification | Pending/optional; Colab/Linux evidence exists; native Windows unsupported |
| Owner/security approvals and acceptance thresholds | Pending |
| Official pilot/replay | Pending |
| Model performance metrics | Not measured — inference disabled |
| Official Go/No-Go decision | **PENDING OWNER/QA DECISION** |

**Closeout status:** **Technical implementation and synthetic-preview evaluation complete — Official pilot and owner/QA acceptance pending.**
