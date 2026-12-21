# S5.4 Preliminary Operational Evaluation

**Evaluation status:** **PRELIMINARY DEVELOPER OPERATIONAL EVALUATION — PENDING INDEPENDENT QA AND OWNER APPROVAL**
**Decision:** **PENDING OWNER/QA DECISION**
**Mode:** Synthetic developer preview; inference disabled.

## 1. Executive summary and scope

This report summarizes the operational evidence inventoried for two separate S5.4 developer synthetic smoke runs, the historical QA-fixture verification recorded in Sprint 5 documentation, and the S5.2–S5.4 automated regression suite. It evaluates replay completion, service latency, reviewer workflow observations, audit/provenance controls, and evidence gaps.

The smoke runs each contain three cases and are reported independently. Their samples are not pooled. Operational completion means a terminal case response was logged without `processing_error`; it is not model success, acceptance rate, or model accuracy. No model performance metric was measured because inference remains disabled. These results do not establish official pilot readiness or a Go/No-Go decision.

## 2. Evaluation environment, evidence sources, and traceability

### Direct runtime evidence inventoried

The two named runtime directories were read using the S5.4 metrics aggregator and its allowlisted run files. The aggregator accepted both runs and validated the run schemas, counters, event relationships, and provenance. No raw JSONL or payload is reproduced here.

| Run | Runtime mode and frozen provenance | Environment/commit traceability |
|---|---|---|
| `synthetic-run-d048fa57145b4817` | `developer_preview`; schema `pilot-input.v1`; model version `v1.0-pretest-freeze-v2-mondrian-cqr`; config version `v1.0-pretest-freeze-s4.2-locked`; approval pending; inference disabled | Runtime manifest has no environment or commit field. Do not attribute this historical run to the current baseline commit. |
| `synthetic-run-98a19f5761584abd` | Same developer-preview mode and canonical schema/model/config versions; approval pending; inference disabled | Runtime manifest has no environment or commit field. Do not attribute this historical run to the current baseline commit. |

Sprint 5 handoff documentation associates the manual smoke testing with a local MacBook/Streamlit environment and Python 3.12.16. The run manifests themselves do not capture platform, Python version, or commit; therefore that environment association is documented history, not runtime-manifest evidence.

### Evidence sources

- Direct runtime evidence: the exact two S5.4 replay directories named above, including their manifests, summaries, case events, attempts, applicable reviewer/operator observations, and reports.
- Historical documentation: [S5.4 Runbook](./S5_4_RUNBOOK.md), [Sprint 5 Log](./SPRINT_5_LOG.md), and [Project Log](../PROJECT_LOG.md).
- Implementation definitions: [operational metrics aggregator](../../scripts/phase5_operational_metrics.py), [replay runner](../../scripts/phase5_pilot_replay.py), [observation recorder](../../scripts/phase5_replay_observations.py), and [Go/No-Go report generator](../../scripts/phase5_gonogo_report.py).

The historical QA fixture and test results in Sections 6–7 are reported from the documents, not rerun as part of this evaluation.

## 3. Operational availability evaluation

Completion formula is logged terminal cases excluding `processing_error`, divided by scheduled cases. Status counts and error-code counts use attempted cases as denominator. Latency is service-call duration, including service logging. p50 and p95 use linear interpolation at `(n - 1) × q`; each latency sample has `n=3`.

| Availability metric | `synthetic-run-d048fa57145b4817` | `synthetic-run-98a19f5761584abd` | Status and interpretation |
|---|---:|---:|---|
| Scheduled / attempted / terminal / logged / remaining | 3 / 3 / 3 / 3 / 0 | 3 / 3 / 3 / 3 / 0 | Direct runtime evidence; counters consistent in each run. |
| Output status distribution | `research_output_unavailable` 2/3; `invalid_input` 1/3; `accepted_for_review` 0/3; `processing_error` 0/3 | `research_output_unavailable` 2/3; `invalid_input` 1/3; `accepted_for_review` 0/3; `processing_error` 0/3 | Direct runtime evidence. Invalid and unavailable outcomes are terminal but are not accepted outputs. |
| Operational completion | 3/3 = 100% | 3/3 = 100% | Direct runtime evidence; preliminary only. Not accuracy, model success, or acceptance. |
| `inference_not_approved` | 2 cases / 3 attempted | 2 cases / 3 attempted | Safe expected gating code, not a processing error. |
| `invalid_type` | 1 case / 3 attempted | 1 case / 3 attempted | Safe expected validation code, not a processing error. |
| Service-call latency p50 / p95 | 0.189084 / 1.974421 ms; n=3 | 0.992917 / 2.792767 ms; n=3 | Direct runtime evidence; milliseconds; each percentile calculated separately per run using `(n−1)×q` linear interpolation. Tiny samples are not representative of stable operational latency. |

## 4. Operational usefulness evaluation

| Usefulness metric | `synthetic-run-d048fa57145b4817` | `synthetic-run-98a19f5761584abd` | Status and interpretation |
|---|---:|---:|---|
| Escalation rate | 1 escalate / 2 valid reviewer actions = 50% | N/A; 0 reviewer actions | Direct runtime evidence. The denominator is valid reviewer actions, not cases. Missing actions do not imply a zero rate. |
| Feedback response rate | 1 response / 2 prompted reviews = 50% | N/A; no prompt/response observed | Direct runtime evidence. Feedback distribution has one `partly_clear` response in the first run only. Missing feedback is not negative feedback. |
| Understandability feedback distribution | `partly_clear`: 1 response | N/A; no responses | Direct runtime evidence; one response is insufficient to establish reviewer understandability. The feedback scale is provisional. |
| Timed review interval p50 / p95 | 193573.275604 / 210437.073398 ms; n=2 | N/A; no review observations | Direct runtime evidence. This is monotonic time from Start review timer to reviewer-action confirmation. It excludes case preview and is not total review time or productivity. |
| Override rate | N/A; 0 eligible accepted-source actions | N/A; 0 eligible accepted-source actions | Direct runtime evidence. No eligible accepted source exists; do not report 0% override. |
| Intervention tracking | 0/3 cases tracked; count/rate not measured | 3/3 cases tracked; 1 intervention event / 3 attempted = 1/3 events/case | Direct runtime evidence. The first run predates independent tracking and its missing tracking is not zero intervention. The second run’s single `input_correction` was simulated; it did not modify payload and does not represent an actual pilot correction. |

The second run’s operator intervention is independent of reviewer actions. Reviewer metrics are not inferred from operator observations.

## 5. Audit integrity, provenance, and privacy/security evidence

Direct runtime inventory found both run directories were private (`0700`); present run files were regular files with one link and owner-only mode (`0600`). The run directories are Git-ignored. The S5.4 aggregator accepted both runs after validating their schemas and cross-file counters. Event IDs were unique; reviewer actions in the first run correlated to source case events. Both runs carried canonical configured provenance and showed `model_version_used=null`, `artifact_verified=false`, and `inference_called=false`.

The reports present in both run directories retain **PENDING OWNER/QA DECISION** and state that model performance is not measured. Historical manual audit outcomes recorded in the Runbook are 8/8 PASS for the first run and 7/7 PASS for the second. Those audit outcomes do not constitute independent QA sign-off. The reports and this evaluation make no claim that Kim Ngân’s QA audit passed.

Runtime events and observations are not included in this report or Git. The second run contains a simulated intervention reason, not raw input correction. No model prediction or inference evidence is represented as an operational result.

## 6. Synthetic QA fixture verification

The following is **documented historical verification**, not a direct runtime verification in this evaluation:

- At QA fixture reference commit `cd8b17d`, validator checks passed for 20/20 cases.
- Service checks passed for 20/20 cases using explicit PreviewOnly injection.
- The full 20-case batch was rejected at replay admission as expected; it was not partially processed.
- The 17 fixtures that passed admission were exercised in an isolated temporary replay: 17/17 attempted, with 3 `research_output_unavailable`, 14 `invalid_input`, 0 `processing_error`, 0 inference calls, and 100% operational completion (17/17).
- QA-04, QA-11, and QA-20 were blocked at admission as designed. This technical verification is not QA sign-off, official replay, or acceptance of the UI QA matrix.

Reviewer and intervention metrics were not measured for the admitted fixture replay.

## 7. Automated regression verification

The Sprint 5 handoff records **271 passed, 0 failed** for the combined targeted S5.2–S5.4 suite on macOS/Python 3.12.16:

| Group | Passed |
|---|---:|
| S5.2 contract, wrapper, service | 86 |
| S5.3 UI, review validator, reviewer event log | 78 |
| S5.4 replay, observations, metrics, report, UI | 107 |
| **Total** | **271 passed, 0 failed** |

This is documented regression evidence for implementation behavior under tests, including synthetic/mock and temporary-directory scenarios. It is not an operational sample, independent QA sign-off, or model evaluation. Tests were not rerun for this report.

## 8. Limitations and evidence gaps

- Each developer smoke run has only three cases; the two run samples are kept separate and are not pooled.
- Runtime manifests do not record the host environment or commit, so exact run-to-commit traceability is unavailable.
- The first run had no independent operator tracking. The second had complete tracking, but its one intervention was simulated and did not change input.
- Reviewer evidence is sparse: only two actions and two prompted reviews in the first run; none in the second. No eligible accepted source exists for override measurement.
- Timed review observations cover only a specific interval and do not represent total review time or productivity.
- No official replay, production concurrency verification, or independent QA audit has been completed.
- Owner/QA approval, operational thresholds, cohort, retention, privacy/security decisions, reviewer workflow approval, and approval gates remain pending.
- macOS is the documented tested environment. Linux/WSL2 runtime verification is pending; native Windows is not supported by the current POSIX logger implementation.
- Coverage, calibration, prediction error, risk-coverage, and all other model-performance metrics are **not measured — inference disabled**.

## 9. Pending QA/owner actions

Evidence to add after Kim Ngân completes independent QA:

1. QA sign-off for the synthetic fixture set and UI test matrix, including the required privacy/security checklist and safe case/run ID convention.
2. Independent review of replay event correlation, provenance, privacy redaction, file permissions, run isolation, and stop/fail-closed behavior.
3. QA-approved replay evidence kept separate from these developer smoke runs, with manifest/run traceability and explicit counts.
4. Reviewer feedback and timed observations from the approved process; state denominators and missing observations explicitly.
5. Explicit operator tracking completion for every attempted case before reporting official intervention count/rate.
6. WSL2/Linux runtime verification using Ubuntu 24.04, Python 3.12, and a Linux-home filesystem. Do not mark it passed until actually run and audited.
7. Owner/QA decisions on cohort, workflow, reason/feedback vocabularies, retention, privacy/security, thresholds, and approval gates.

No replay, pipeline, real inference, or data access is enabled by this report.

## 10. Preliminary conclusion

The evidence supports a narrow conclusion: the S5.4 developer-preview implementation completed the two small synthetic smoke runs with internally consistent counters, recorded operational observations where configured, preserved preview-only provenance, and generated reports that keep the decision pending. The documented 20-case validator/service and 17-case admitted replay checks, plus 271 targeted regression passes, provide separate technical evidence for synthetic-path behavior.

This evidence does not establish independent QA acceptance, official pilot readiness, reviewer usefulness at scale, or model performance. No acceptance threshold is set and no GO/NO-GO conclusion is made.

**PRELIMINARY DEVELOPER OPERATIONAL EVALUATION — PENDING INDEPENDENT QA AND OWNER APPROVAL**
**Decision remains: PENDING OWNER/QA DECISION.**

## 11. Preliminary Go/No-Go decision evidence matrix

Evidence status labels below describe evidence maturity, not acceptance. “Verified technical evidence” covers bounded technical checks (for example, tests or schema/integrity validation); it does not mean independent QA or owner acceptance. The safety targets recorded in Kim Ngân’s QA audit/rollback document at `cd8b17d` are intended audit criteria for its 20-case QA replay. They are not owner-approved pilot acceptance thresholds and are not marked as passed by the smoke runs.

| Evaluation criterion | Required evidence | Current evidence | Evidence status | Remaining action | Responsible party |
|---|---|---|---|---|---|
| Technical implementation and regression verification | Targeted regression suite for contract, wrapper, service, UI, replay, observations, metrics and report; isolated synthetic/mock coverage | Documented 271 passed, 0 failed on macOS/Python 3.12.16: S5.2 86, S5.3 78, S5.4 107. This is implementation regression evidence, not operational or model evidence. | **Verified technical evidence** | Preserve test command/output reference and rerun the agreed suite for the final handoff if requested; do not convert test pass into pilot acceptance. | Ái Mỹ (implementation); Kim Ngân (independent QA review) |
| Synthetic validator/service and replay admission | QA fixture validator/service outcomes, full-batch admission behavior, admitted-case outcomes and safe provenance; QA matrix reviewed independently | Historical documentation: validator 20/20, service 20/20; full 20-case batch rejected at admission; 17 admitted cases yielded 3 unavailable, 14 invalid, 0 processing errors, 0 inference calls. Not rerun for this report. | **Verified technical evidence** (documented historical verification; not QA sign-off) | Kim Ngân to compare all QA IDs, expected/actual statuses, error codes and UI matrix evidence; attach independent result references. | Kim Ngân (QA); Ái Mỹ (integration evidence) |
| Operational completion and processing latency | Isolated run counters, terminal/logged cases, output-status counts, measured service durations and documented percentile method | Each named developer run separately: 3 scheduled/3 attempted/3 terminal/3 logged/0 remaining; operational completion 3/3. Latency p50/p95: first 0.189084/1.974421 ms; second 0.992917/2.792767 ms; n=3 per run, linear interpolation `(n−1)×q`. | **Preliminary developer-preview evidence** | Obtain separately traceable QA-approved replay evidence and assess latency with the approved scope; do not pool the smoke runs. | Ái Mỹ (replay); Kim Ngân (audit) |
| Event integrity, provenance, privacy and fail-closed behavior | Independent event/source correlation, unique IDs, schema/time/provenance checks, privacy review, permissions, and evidence for stop behavior | Direct runtime inventory accepted both runs; unique event IDs, expected correlation, canonical configured versions, no model used, `artifact_verified=false`, `inference_called=false`; directories `0700`, files `0600`, Git ignored. Historical run audits recorded 8/8 and 7/7 PASS. | **Preliminary developer-preview evidence** plus **verified technical evidence** from aggregator/regression checks; independent QA remains pending | Kim Ngân to audit the complete approved QA run and record denominators, missing evidence, and PASS/FAIL by scope. Confirm no disallowed data and verify stop/partial-log handling. | Kim Ngân (independent QA); owner/security as assigned |
| Reviewer usefulness, feedback and timed review interval | Actual reviewer actions, prompted/received feedback, eligible action denominators and monotonic timed intervals from Start review to confirmation | First run: escalation 1/2 actions; feedback 1/2 prompted, one `partly_clear`; timed interval p50/p95 193573.275604/210437.073398 ms, n=2. Second run: no reviewer observations/actions, so N/A. | **Preliminary developer-preview evidence** | Collect approved reviewer observations and feedback without imputing missing responses. Keep timed interval labeled as such, not total review time or productivity. | Owner/product lead (workflow); reviewers; Kim Ngân (QA) |
| Operator intervention tracking | Explicit per-case tracking completion for all attempted cases; event count/attempted denominator; correlation and safe reason codes | First run: 0/3 tracked, count/rate unavailable. Second run: 3/3 tracked, one simulated `input_correction`, 1/3 events/case; payload unchanged. | **Preliminary developer-preview evidence** | In an approved replay, confirm tracking complete for every attempted case before reporting official count/rate; report gaps as not measured. | Pilot operator; Kim Ngân (audit) |
| Independent QA and WSL2/Linux runtime verification | Independent QA review of fixture/UI matrix and privacy checklist; actual Linux/WSL2 run with environment, commit, fixture and audit references | Independent QA and Linux/WSL2 runtime verification are pending. macOS/Python 3.12.16 is documented; no WSL2 pass is claimed. | **Pending/Not measured** | Complete and record independent QA; verify WSL2 Ubuntu 24.04/Python 3.12 on Linux filesystem, run agreed targeted tests/UI smoke checks, and audit evidence. | Kim Ngân (QA); Ái Mỹ (WSL2 support); owner/security as assigned |
| Audit/rollback readiness | Confirmed run metadata and event boundaries, evidence retention, stop criteria, escalation contacts, and authorized rollback/re-run procedure | QA audit/rollback document at `cd8b17d` defines evidence fields, safety checks and stop/rollback procedure. Smoke runs show local fail-closed/integrity behavior only; no independent operational rollback rehearsal is evidenced here. | **Pending/Not measured** for operational readiness; documented procedure is available | Kim Ngân/owner to confirm the procedure, evidence custody, contacts and authorized rollback target; perform a controlled rehearsal if required and record results. | Kim Ngân (QA); owner/operator/security |
| Owner-approved cohort, retention, security policy and approval gates | Written owner/security decisions on cohort, access, retention, privacy/security, workflow and inference/approval gates | Decisions remain pending. Preview manifests remain approval pending and inference disabled. | **Pending/Not measured** | Obtain and record explicit approvals before any official pilot or inference enablement. No approval is inferred from technical tests. | Product/underwriting owner; data/security owner; QA |
| Official pilot and acceptance thresholds | Approved pilot protocol, cohort/schedule/cap, owner-approved operational thresholds, QA sign-off and official replay evidence | No official pilot or approved acceptance thresholds. Existing Go/No-Go reports remain pending. The QA document’s proposed safety targets are audit criteria, not approved acceptance thresholds. | **Pending/Not measured** | Approve scope and thresholds first; then conduct an authorized official replay/pilot with traceable evidence and obtain an explicit decision. | Product/underwriting owner; Kim Ngân; pilot operator |
| Model performance | Authorized inference and approved evaluation design/data, with model metrics separated from operational measures | Not measured: inference disabled; no coverage, calibration, prediction error or risk-coverage evidence in these runs. | **Pending/Not measured** | Only if separately authorized, define the approved model evaluation path and evidence controls. This report does not enable or recommend inference. | Model/data owner; product owner; QA |

### Interpretation of the matrix

The S5.4 technical implementation is complete as a draft, and bounded technical behavior has evidence. The matrix does not establish independent QA, platform verification, official pilot readiness, or owner approval. There is no authorized GO or NO-GO conclusion; the decision remains **PENDING OWNER/QA DECISION**.

## 12. Finalization checklist after Kim Ngân completes work item 2

Complete this checklist only after the independent QA audit is performed. Add exact evidence references and actual results; do not replace missing evidence with assumptions or preliminary smoke-run values.

- [ ] Record QA run ID, UTC window, fixture revision/commit, application commit, schema/model/config versions and environment. Keep the QA run separate from both developer smoke runs.
- [ ] Link the integration-test command and captured result; record counts by test group and any failure, skip, or untested scope.
- [ ] Add a QA-ID matrix reference with expected and actual validator/service/UI outcomes, safe error codes, event IDs, and correlation results. Do not include raw payloads, sentinels, PII, or runtime JSONL in this report or Git.
- [ ] Record the three QA audit indicators from the QA document with their actual numerator, denominator, evidence availability, and scoped PASS/FAIL or N/A. Do not treat their target values as owner-approved acceptance thresholds.
- [ ] Record replay scheduled/attempted/terminal/logged/remaining counts, output-status distribution, error counts/rates, completion formula, latency p50/p95, sample sizes, units and percentile method.
- [ ] Record reviewer actions, eligible denominators, prompted/received feedback, understandability distribution and timed review intervals. Label missing observations N/A/not measured; do not describe timed intervals as total review time or productivity.
- [ ] Record intervention event count/rate only if every attempted case has explicit tracking completion; state simulated versus actual operator activity and confirm whether input changed.
- [ ] Record audit findings for event integrity, provenance, privacy, permissions, run isolation and stop/rollback behavior, including gaps and responsible follow-up. Do not assert QA PASS beyond the audited scope.
- [ ] Attach actual WSL2/Linux runtime verification evidence, or leave that item explicitly pending.
- [ ] Record written owner/security approvals for cohort, retention, privacy/security policy, workflow, thresholds and approval gates, or leave each pending.
- [ ] Keep model performance as not measured while inference is disabled; do not blend it with operational metrics.
- [ ] Obtain an explicit authorized Go/No-Go decision and cite its approver/date/evidence. Until then retain **PENDING OWNER/QA DECISION**.
