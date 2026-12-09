# Phase 09D combined administrative publication management

Phase 09D starts with the delivered Phase 09C evidence commit `8c2c131d242bb9eb5f71460c199a6b822b86b9a1`. The qualified Phase 09C implementation was `5d6dcf103b4ab6e6b3db2464f8759193c95ab21a`. The combined workspace is part of the disposable public-publication scope. Q05, applicable Q06/Q07 requirements, production Q08 and Phase 07F remain open. [Phase 09A plan](PHASE_09A_OPERATIONAL_INTEGRATION_PLAN.md) · [Phase 09B record](PHASE_09B_OPERATIONAL_EVENT_PUBLICATION.md) · [Phase 09C record](PHASE_09C_OPERATIONAL_MAGAZINE_PUBLICATION.md)

## Staff workflow and authority

**Public publication management** shows the streams accessible under the actor's existing public publication permissions. Each stream has source-derived counts and queues for preparation, review, release and historical decisions. Search uses the source title and is bounded to 120 characters. Queues use a deterministic order, 25 rows and up to 400 pages. Preparation eligibility is a coarse queue signal based on verified occurrence state or current issue render inventory. The authoritative preview and command paths still check the exact source binding and can reject stale or unsuitable records.

Opening a row loads the exact source or historical revision. Staff reuse the existing event and magazine forms for preparation, evidence, approval, rejection, explicit release and withdrawal. Magazine emergency suspension and resumption use the existing scoped permission. Sensitive decisions use the workspace's focus-restoring confirmation dialog. Details show source digest or editorial and custody bindings, derivative hashes, rights and privacy review, and immutable decision history. Private magazine releases and named-recipient distribution remain in their own workspace.

The read API uses existing scoped permissions independently for each stream, including when loading a historical revision or probing availability. Commands continue through the existing object checks, MFA step-up, session fencing, contributor exclusions and atomic decision services. Available actions reflect recorded state and the actor's known eligibility. The command transaction remains authoritative for live dependencies and concurrent changes.

## Operational visibility

The overview reads source sequences, last authenticated acknowledgement and timestamp, outstanding entries, and magazine suspension and active source revision. An explicit, separately authenticated, read-only receiver probe reports the applied sequence, boot-bound lease verdict, verified signed watermark time when fresh, and recovery status. It neither renews freshness nor updates the source checkpoint. Observation uses a half-second loopback timeout. A stale or missing proof remains unavailable or unconfirmed. Phase 09B and 09C retain their existing 30-second leases and 60-second withdrawal objective.

Each revision can be checked against the disposable anonymous website API on loopback port 3191. The backend compares the returned public DTO to the reviewed payload and reports a sanitized verdict. An event history row with byte-identical public copy cannot be distinguished from its replacement by that response. Such a result remains unconfirmed. The public probe reads no private artifact content and follows no redirects. Publisher acknowledgements and staff source decisions remain separate from these observations.

## Magazine format boundary

The operational magazine continues to use semantic HTML and the verified public cover. Publishing a genuine PDF requires exact-byte sanitation, redistribution authority, independent privacy review, and accessibility assessment of the final bytes and reading experience. The synthetic PDF remains covered by its separate regression workflow.

## Preserved Phase 09C administrative evidence

Each entry below is a missed p95 against the unchanged **500 ms** budget. The **1,000 ms** creation/verification budget and all other scenario thresholds remain unchanged. PSI values are sampled percentages from the corresponding jobs and do not establish a cause.

| Failed job on Phase 09C qualified SHA | Baseline p95 misses | Mixed publication p95 misses | Endurance p95 misses | Sampled CPU / I/O / memory PSI some avg10 |
| --- | --- | --- | --- | --- |
| [Scale repetition 1](https://github.com/jeresaf/mukyakazze/actions/runs/48147043346/job/147763719148) | Listing 508.08 | Listing 544.35, date filter 513.99, report 589.71 | Listing 503.32, date filter 520.17, report 562.84 | 14.12 / 0.04 / 0.00 |
| [15-minute endurance](https://github.com/jeresaf/mukyakazze/actions/runs/48147042934/job/147763718633) | Listing 537.62 | Date filter 532.23, report 561.90 | Listing 522.56, date filter 522.26, report 577.07 | 26.97 / 0.01 / 0.00 |
| [60-minute endurance](https://github.com/jeresaf/mukyakazze/actions/runs/48147042934/job/147763718562) | — | — | Report 500.71 | 10.33 / 0.64 / 0.00 |
| [60-minute endurance repeat](https://github.com/jeresaf/mukyakazze/actions/runs/48147042934/job/147763718634) | Listing 520.38, date filter 501.58 | Listing 509.88, report 574.53 | Listing 544.46, date filter 537.37, report 592.52 | 13.77 / 0.01 / 0.00 |

The combined overview adds counts over preparation candidates and revision decisions plus one stream checkpoint read per authorized stream. Queue pagination bounds returned rows, while decision filtering and title search still require database work. Ordinary admin views do not call these endpoints. The genuine-engine harness records query count and elapsed time for the overview and both queues against the disposable fixture. Those samples cannot establish target-scale performance or discharge controlled Linux qualification.

## Qualification and Phase 09E entry

The existing operational magazine qualification workflow now runs the combined workspace browser scenario against the same disposable PostgreSQL, genuine isolated renderer, verified custody and independent projections used by the publication lifecycle. It checks role scoping, both queues, source and authenticated projection status, public confirmation, revision detail, keyboard confirmation dismissal and focus restoration, and automated accessibility. The lifecycle checks include rejection, replacement and withdrawal. Existing event, magazine, recovery and synthetic qualification lanes remain in the twenty-workflow inventory.

Hosted Phase 09D results belong to the exact delivered SHA. Before Phase 09E, record the genuine combined workflow result, the queue workload sample, and the separate administrative performance evidence. Confirm the owner-approved scope for the next milestone and keep controlled Linux, manual staff and assistive-technology acceptance, and all production gates open.

### Hosted genuine-engine result

The combined job passed on `2a5bb1f42c9d74820bce284eeb6417b68d9aec96`. It used the genuine compiler and two six-page isolated renders, independently verified PDF and PNG custody, and exercised both public authorities. The run covered authenticated acknowledgements and fresh projections, public website confirmation, an independently scoped role, rejection and stale render denial, concurrent idempotent release, revoked session denial, replacement and independent withdrawal, anchor failure, restored projection quarantine and private-data exclusion. Chromium exercised both admin queues, revision rendering, keyboard confirmation dismissal, focus restoration and the axe WCAG 2 A/AA assertions. Measured magazine withdrawal was **27 ms** against the **60-second** objective. [Hosted job](https://github.com/jeresaf/mukyakazze/actions/runs/48200759385/job/147952182757) · [Verified evidence archive](https://github.com/jeresaf/mukyakazze/actions/runs/48200759385/artifacts/16235432312)

| Disposable staff request | SQL queries | Single request elapsed |
| --- | ---: | ---: |
| Combined overview | 10 | 18.86 ms |
| Event queue | 5 | 6.39 ms |
| Magazine queue | 5 | 6.49 ms |

The archive SHA-256 is `341a69ae71b267a9baffeee4424cfdc935bf86003c645bc687a8214baf5da3c1`. The verified renderer is `sha256:692cb1e0410d3541b3daaf068aa1b4aac05afb6d8315d68bdd47689cd3bc1a98` and the selected private custody manifest is `d5b20d264f1b4c3079efc484aa13df222d55bd3d0c17dc5df8bc43d5732f5801`. These are fixture-bound observations. The other administrative performance workloads retain their independent criteria.

### Phase 09E entry checklist

- [x] Record the exact Phase 09D genuine combined run and its disposable workload sample.
- [x] Reconcile exact-SHA results for all twenty workflows and preserve the failed job and artifact references. [Phase 09E baseline](PHASE_09E_COMPREHENSIVE_REAL_ENGINE_QUALIFICATION.md#phase-09d-hosted-baseline)
- [x] Record the owner-approved disposable Phase 09E scope, staff acceptance preparation and representative workload design. New workload targets and named staff signoff remain pending. [Phase 09E acceptance preparation](PHASE_09E_COMPREHENSIVE_REAL_ENGINE_QUALIFICATION.md#integrated-workload-and-acceptance-preparation)
- [ ] Keep existing approvals for controlled Linux qualification, PDF delivery, actual staff acceptance and production deployment separate.

### Phase 09D administrative performance observation

On the delivered Phase 09D SHA, the unchanged administrative scale suite failed repetition 2. Baseline listing measured **539.47 ms**, mixed date filtering **526.82 ms**, and mixed reporting **512.22 ms** p95 against **500 ms**. Repetitions 1 and 3 passed. The scale workload did not exercise the new workspace endpoints. This is separate from the disposable workspace timings above. [Scale repetition 2](https://github.com/jeresaf/mukyakazze/actions/runs/48200759370/job/147952182928)

The unchanged 15-minute reliability job also failed its 500 ms budget. Baseline listing was **565.11 ms**, and mixed reporting was **502.00 ms**. In mixed publication traffic, listing was **594.12 ms**, date filtering **535.85 ms**, and reporting **647.42 ms**. During endurance, listing was **533.24 ms**, date filtering **530.77 ms**, and reporting **587.35 ms**. The longer reliability matrix was still running at this evidence checkpoint. No result from an unfinished job is included here. [15-minute job](https://github.com/jeresaf/mukyakazze/actions/runs/48200759435/job/147952182514) · [Delivered SHA checks](https://github.com/jeresaf/mukyakazze/commit/2a5bb1f42c9d74820bce284eeb6417b68d9aec96/checks)
