# Phase 09E comprehensive real-engine qualification

Baseline `b84fab49281581e8301988e8effa29f6aa9dbc68` on `codex/phase-05-admin-production`. Phase 09D implementation `2a5bb1f42c9d74820bce284eeb6417b68d9aec96`. Scope is disposable development with invented records, separate PostgreSQL and projections, and hosted qualification. The release gates and the original MCP/AI deferral remain in force.

The first Phase 09E candidate was `6156bfc39df2d9cf3640c639441b8dfbc5174d92`. The second was `2cc5d6d4c59d94e6d78581af599e91c50179d046`. The recovery follow-up adds the media, stream fault and restore scenarios below and corrects the reporting import error exposed by the second candidate. Record hosted evidence against the immutable check page of the candidate that produced it. Requirements below identify the evidence scope for each verdict. PASS means an executed check passed within that scope. FAIL means a check missed its requirement. BLOCKED means an external dependency or authorization is outstanding. NOT EXECUTED means the required exercise has no verified execution here.

## Phase 09D hosted baseline

GitHub returned twenty completed push workflows on each exact SHA. The run links below identify the enclosing workflow and its individual jobs.

| Workflow | Implementation | Documentation baseline |
| --- | --- | --- |
| Admin backup and recovery qualification | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48200759477) | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48204217277) |
| Admin browser qualification | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48200759365) | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48204217078) |
| Admin performance baseline | [FAIL](https://github.com/jeresaf/mukyakazze/actions/runs/48200759370) | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48204217299) |
| Admin release evidence qualification | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48200759437) | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48204217206) |
| Dependency security audit | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48200759407) | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48204216989) |
| Disposable Django event publication qualification | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48200759420) | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48204217095) |
| Disposable Phase 06 public magazine qualification | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48200759385) | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48204217194) |
| Encrypted backup transport qualification | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48200759341) | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48204217105) |
| End-to-end magazine qualification | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48200759346) | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48204217257) |
| Integrated synthetic publication qualification | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48200759421) | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48204217174) |
| Isolated magazine rendering job qualification | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48200759392) | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48204217051) |
| Offline magazine export qualification | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48200759319) | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48204217409) |
| Phase 01 qualification | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48200759320) | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48204217101) |
| Phase 07B infrastructure qualification | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48200759388) | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48204217351) |
| Phase 07C operational reliability qualification | [FAIL](https://github.com/jeresaf/mukyakazze/actions/runs/48200759435) | [FAIL](https://github.com/jeresaf/mukyakazze/actions/runs/48204217136) |
| Phase 07D disaster recovery qualification | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48200759372) | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48204217093) |
| Production HTTPS candidate qualification | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48200759335) | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48204217139) |
| Public prototype qualification | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48200759429) | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48204217028) |
| Public publication connector qualification | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48200759424) | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48204217162) |
| Synthetic public magazine qualification | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48200759411) | [PASS](https://github.com/jeresaf/mukyakazze/actions/runs/48204217062) |

The implementation passed 18 of 20. Scale repetition 2 and the 15-minute job failed. Both 60-minute jobs passed. The documentation baseline passed 19 of 20. All three scale repetitions, the 15-minute job and the first 60-minute job passed. The repeated 60-minute job failed.

## Requirements traceability matrix

| Requirement | Evidence scope and check | Verdict | Outstanding qualification |
| --- | --- | --- | --- |
| FR-01 Accounts, roles and revocation | Phase 09D genuine stream fixture denied an invalidated session and independently scoped event-only staff. | PASS | Owner-operated provisioning and MFA recovery in the same weekly cycle |
| FR-02 Directories and history | Catalog permission and data-integrity requirements in the original SRS | NOT EXECUTED | Repeat category seed, inactive record history and directory permissions |
| FR-03 Event intake and evidence | Phase 09D genuine fixture submitted and verified an invented occurrence with private canaries. | PASS | Full draft validation, contacts and representative price fixtures |
| FR-04 Exceptions and history | Phase 09D genuine replacement and withdrawal ran for both streams. | PASS | End-to-end event return, rejection, cancellation, archival and restoration |
| FR-05 Recurrence and overnight | SRS occurrence lifecycle and editorial-day boundaries | NOT EXECUTED | Exercise recurrence preview, midnight boundary and per-occurrence approval |
| FR-06 Issues and editorial | Phase 09D genuine six-page editions compiled and rendered through the Phase 06G fixture. | PASS | All workbook inputs and rank/layout validation in one owner exercise |
| FR-07 Workbook operations | Existing import and export tests and scale evidence provide separate lanes. | NOT EXECUTED | Integrate preview, formula safety, errors, import replay and export reconciliation into the weekly exercise |
| FR-08 Reporting and totals | Administrative scale and endurance gates exercised actual read/reporting paths. | FAIL | Correctness and budget must hold on every mandatory cohort |
| FR-09 Media | Phase 09D verified PDF and PNG custody and the public magazine cover. | PASS | Broader staff upload, MIME, rights expiry and media correction coverage |
| FR-10 Audit and command concurrency | Phase 09D covered concurrent idempotent magazine release and stale approval binding. | PASS | Complete the full conflicting-request, permission change and event/magazine epoch matrix |
| FR-11 Readiness and queues | Phase 09D exercised combined queue and exact review bindings. | PASS | Larger preparation fixture and grouped counts require candidate execution |
| FR-12 Snapshot and artifacts | Phase 09D exercised genuine compiler, isolated rendering, and verified source bindings. | PASS | Review remaining Q06 requirements across all templates and accessibility |
| FR-13 Help and settings | Staff guide, dates and deadlines, operational help and acceptance materials | NOT EXECUTED | Owner walk-through and operational policy approval |
| Private magazine publication | Phase 06G fixtures exercise private authorized downloads and receipts. Phase 09D exercised independent public release from verified custody. | PASS | Complete same-cycle named-recipient delivery and revocation acceptance |
| Anonymous event and magazine serving | Phase 09D checked public event/edition projections, genuine cover digest and withdrawal. | PASS | Wider canary, public navigation, metadata, expiry and failure matrix |
| Administrative latency and contention | Exact Phase 09D scale and reliability results below | FAIL | Paired controlled measurements and all mandatory cohorts passing |
| Hosted integrated Phase 09E workload | Representative workload defined below | NOT EXECUTED | Measure concurrent real operations and verify reconciliation |
| Full accessibility and owner acceptance | Phase 09D Chromium keyboard and axe evidence applies to the exercised workflow. | BLOCKED | Named staff, assistive-technology users and exact candidate in the approved exercise environment |
| Controlled migration and rollout | Q05, applicable Q06/Q07, Q08 and Phase 07F | BLOCKED | Target prerequisites, authorized rehearsal and separate release decisions |

## Weekly lifecycle, security and recovery evidence

The [Phase 09D record](PHASE_09D_COMBINED_PUBLICATION_MANAGEMENT.md) identifies the hosted genuine run, renderer image, custody manifest and archive digest. It links two six-page isolated renders, verified PDF and PNG custody, event registration and verification, independent public authorizers, private/public isolation, authenticated acknowledgements, revision detail, public visibility and replacement. The same workflow passed on the documentation baseline. The hosted result does not establish that MFA enrollment, recurrence, overnight dates, tiering, Excel reconciliation and the whole editorial and named-recipient delivery sequence ran as one cycle.

The genuine workflow starts with the Phase 06G browser fixture. It enrolls privileged staff in MFA, imports eleven workbook drafts, verifies them, creates and independently approves an issue, compiles and renders two genuine editions, and verifies both PDF and PNG downloads through a named recipient. The operational extension reuses the corrected edition and checks independent publication and withdrawal for both streams. The new intake scenario adds the real recurrence and pricing endpoints, verifies an overnight series and its unknown-price sibling independently, cancels that sibling, and reconciles exported rows and report totals with PostgreSQL before adding the larger queue inventory.

The second candidate's genuine job reached the new report request and failed with a missing `Occurrence` import. The recovery follow-up fixes the import. It also exercises a genuine poster upload with a private metadata canary, delivery of the verified derivative, the event detail HTML and the disappearance of the prior derivative after replacement. [Second candidate job](https://github.com/jeresaf/mukyakazze/actions/runs/48252755327/job/148126930968)

The genuine combined run rejected unaffiliated reads, stale magazine custody and a revoked session. It rejected contributor approval and the wrong snapshot digest, handled duplicate concurrent release idempotently, excluded private canaries from checked public responses and enforced the cover byte digest. Each receiver had its own anchor and projection. Anchor failure and restored projection quarantine were exercised and magazine withdrawal measured 27 ms in the implementation fixture. See the independent [event evidence](PHASE_09B_OPERATIONAL_EVENT_PUBLICATION.md), [magazine evidence](PHASE_09C_OPERATIONAL_MAGAZINE_PUBLICATION.md) and [combined run](https://github.com/jeresaf/mukyakazze/actions/runs/48200759385/job/147952182757).

The 30-second lease and 60-second controlled-surface withdrawal objective apply to both streams. The recovery follow-up adds fault cases for lost acknowledgements, duplicate and conflicting entries, missing entries in signed withdrawal batches, real lease expiry, old and future timestamps, and earlier source and projection restores. It snapshots the disposable PostgreSQL source after both releases, restores to a separate database and tests the restored state against the unchanged later receiver anchors. It also restores both projections and checks that replay retains the later withdrawals. These new checks require hosted verification. Phase 09D already exercised missing anchors and the magazine derivative corruption and restore path. A controlled host clock change and full interruption matrix remain outstanding.

Genuine public PDF delivery remains blocked pending exact-byte sanitation, redistribution authority, independent privacy review and accessibility review of the final bytes and reading experience. The public magazine fixture serves semantic HTML and a verified cover. The private delivery flow retains named-recipient permissions and receipts.

## Query and contention analysis

The workspace overview previously emitted one filtered count per status, each containing its own correlated last-decision expression. This candidate groups by the latest action and reduces the small result to the existing status counts. The query no longer needs source title joins for summaries or candidate exclusion. Magazine suspend/resume decisions retain their existing exclusion. The event preparation read-side fixture adds 253 verified rows, one draft and one cancelled row. It checks exact count delta, case-insensitive search, all 11 result pages, response shape, stable order and a five-query ceiling. These test thresholds characterize the existing request path. They are separate from timing budgets or production capacity.

The previous reporting plan shows two scans of the same date-index cohort in its bounded aggregate. The follow-up candidate applies the scoped date selection once inside the limited ID subquery and groups just those IDs. The 5,000-record cap, grouping and shared transaction fences still apply. Event source validation now reads each price tier and its dependency ID together, removing the second price query without changing which fields enter the binding.

The event engine uses an indexed dependency table and a source epoch. An epoch change currently causes revalidation of active subjects. The magazine engine fences source tables and directory/custody changes, validates the current authorization epoch and re-verifies custody and derivative content before renewing freshness. Keep these guarantees while evaluating narrower approaches. Selective invalidation requires complete fan-out for shared sources and permission changes, durable dirty work recorded in the same transaction as source changes, and a served watermark that cannot advance past remaining work. A digest cache needs trusted immutable input or revalidated evidence robust against byte substitution and must fail closed on restoration, partial reads and missing evidence. No evidence here supports replacing the existing fences or digest reads.

### Preserved administrative failures

| SHA | Job | Baseline p95 misses | Mixed p95 misses | Sustained p95 misses | Original evidence |
| --- | --- | --- | --- | --- | --- |
| `2a5bb1f` | Scale rep 2 | Listing 539.47 | Date 526.82, report 512.22 | — | [Job](https://github.com/jeresaf/mukyakazze/actions/runs/48200759370/job/147952182928) · [Raw artifact](https://github.com/jeresaf/mukyakazze/actions/runs/48200759370/artifacts/16236765957) |
| `2a5bb1f` | 15 minutes | Listing 565.11 | Ordinary report 502.00. Publication listing 594.12, date 535.85, report 647.42 | Listing 533.24, date 530.77, report 587.35 | [Job](https://github.com/jeresaf/mukyakazze/actions/runs/48200759435/job/147952182514) · [Raw artifact](https://github.com/jeresaf/mukyakazze/actions/runs/48200759435/artifacts/16235788764) |
| `b84fab4` | Repeated 60 minutes | Listing 568.51, date 516.01 | Publication listing 537.58, date 535.86, report 535.24 | Listing 541.66, date 536.56, report 596.62 | [Job](https://github.com/jeresaf/mukyakazze/actions/runs/48204217136/job/147963891073) · [Raw artifact](https://github.com/jeresaf/mukyakazze/actions/runs/48204217136/artifacts/16242661868) |
| `6156bfc` | Scale rep 2 | Listing 535.64 | — | — | [Job](https://github.com/jeresaf/mukyakazze/actions/runs/48251596240/job/148123058701) · [Raw artifact](https://github.com/jeresaf/mukyakazze/actions/runs/48251596240/artifacts/16259466771) |

Times are milliseconds against the unchanged 500 ms gate. The workloads still require 50,000 occurrences, 50 sessions, applicable 1,000 ms write limits, all required durations and the original correctness checks. Earlier failures and evidence remain in the [Phase 09D record](PHASE_09D_COMBINED_PUBLICATION_MANAGEMENT.md), [Phase 07E-R2 investigation](PHASE_07E_R2_PERFORMANCE_CLOSURE.md), [Phase 07E-R3 qualification](PHASE_07E_R3_CONTROLLED_LINUX_QUALIFICATION.md) and the earlier scale investigation records linked there.

The original ZIP checksums below are the digests emitted by the GitHub Actions upload steps. The local JSON checksums identify complete performance reports reconstructed from the corresponding hosted console output after removing timestamp prefixes and interleaved tracebacks. Each JSON identifies its exact source, 50,000 occurrences, 50 sessions and the failed latency gate. The raw JSON files are retained locally.

| Exact source commit | Job ID | GitHub Actions artifact ZIP SHA-256 | Local JSON SHA-256 |
| --- | ---: | --- | --- |
| `2a5bb1f42c9d74820bce284eeb6417b68d9aec96` | 147952182928 | `54482e67608cf90359698fdf18b9213ae8d11868521cd35695ec2965b86aa28f` | `6e6715e935c172880bc33cdd85f1053e825efbb08d844d8d0c3b3a2a020972d8` |
| `2a5bb1f42c9d74820bce284eeb6417b68d9aec96` | 147952182514 | `e5cb039b01f757b9c0eba0cb27b43b2de30e52af111b5aa96e3dd68147991f4d` | `17eebe93fbbe367add412ce38cfc4525518b64f6649e0d7b5d7c5c217c42f6e5` |
| `b84fab49281581e8301988e8effa29f6aa9dbc68` | 147963891073 | `b1feec76cb676de6442a1a19efc86f77e7ed173af1a11c71f8fd6bf5294c1eb5` | `9f7b8711b8b7713ca601dbea8f602e1f8be582b2c3b1f05fd392d10152432756` |

First Phase 09E scale failure job 148123058701 ran on `6156bfc39df2d9cf3640c639441b8dfbc5174d92`. Its artifact ZIP digest was `6981ab2cc48844abb2869fe58a6746137a9294f88fc3b4491d0268c590ebc778`. The same candidate passed the expanded combined workspace workflow. [Combined job](https://github.com/jeresaf/mukyakazze/actions/runs/48251596488/job/148123057886)

| Failed hour route | Requests | Wall p95 | WSGI p95 | SQL wrapper p95 | SQL count p95 | Worker queue p95 | New DB connections |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Listing | 8,281 | 541.66 | 160.24 | 119.34 | 9 | 479.38 | 217 |
| Date filter | 10,802 | 536.56 | 157.06 | 99.44 | 9 | 474.11 | 272 |
| Reporting | 10,443 | 596.62 | 285.81 | 264.18 | 8 | 468.60 | 284 |

Each column is a separate distribution. Differences between p95 columns do not isolate materialization time. The SQL wrapper measures elapsed client execution, including potential database waits. The runner reported a peak of 15 active lock waits, zero deadlocks, zero TCP listen drops, zero database temporary bytes and 18 database connections at the final checkpoint. The report includes execution plans for listing, search, date filter and reporting, and resource checkpoints. The failure is consistent with substantial queue time and a reporting SQL contribution. The measurements do not attribute these effects to rendering or separate ORM materialization from serialization.

The fixture WSGI diagnostics now report outermost queryset evaluation time, SQL execute-wrapper time inside those evaluations, and per-request non-SQL elapsed time. The ORM non-SQL observation includes driver result fetching, conversion and Python work inside queryset evaluation. It is not a standalone measurement of model instantiation, and the SQL wrapper excludes client-side fetch work.

For the same SHA, the first hosted hour observed 425.01 / 420.13 / 477.76 ms wall p95 for listing, date and report, with 374.13 / 370.52 / 371.49 ms worker queue p95 and 92.18 / 79.85 / 218.08 ms SQL wrapper p95. Both worker waits and SQL timings rose in the failed hour. These are two hosted allocations with the same code and workload, without controlled runner placement or paired render overlap. [First hour](https://github.com/jeresaf/mukyakazze/actions/runs/48204217136/job/147963890695)

Evaluate two hypotheses in controlled, alternating matched arms before changing the administrative request path. For reporting, measure transaction and advisory-lock hold time, server execution, driver fetch, ORM materialization and serialization for the same filters and concurrent writes. For admission, compare matched render-active and render-idle windows using the same release sequence, resource allocation, database snapshot, sessions, workload and HTTPS connection reuse. Record request-level queue, connection and application timings with PID-free correlation, the PostgreSQL plans and lock state, CPU pressure, RSS and I/O. Preserve all arms, including losses and failed correctness checks. Finish the full mandatory workload separately from diagnostics. Prior Phase 07E comparisons found tradeoffs when changing worker topology. No new controlled basis for infrastructure changes is established here.

## Integrated workload and acceptance preparation

Use one disposable weekly edition and invented staff accounts with distinct collector, verifier, editor, approver, publisher, release and recovery duties. Seed ordinary administrative inventory and schedule separate cohorts for browsing/reporting, registration and verification, editorial revisions, both approval queues, a pinned isolated render, authorized private transfers, event discovery, edition reads and verified cover transfers. Include synchronized withdrawal and a concurrent recovery window. Record actual per-class counts and correctness, p50/p95/p99, failures, SQL counts, application and queue timings, resource utilization, source-to-projection lag and lease freshness. Publish the fixture seed, operation mix, topology, image digests and exact SHA with the evidence. Any new targets require owner approval. Hosted outcomes are evidence for their disposable configuration. Integrated measurements remain NOT EXECUTED for this candidate.

The follow-up candidate adds a concurrent seven-lane smoke exercise with 12 requests per lane for listing, reporting, preparation queue, public event list, edition detail and verified cover. A separate lane streams four genuine private PDFs to the named recipient and checks the exact digest. The artifact records p50/p95/p99, request statuses, maximum SQL query counts for staff lanes, runner counters and lost-checkpoint recovery latency for each stream. The smoke exercise runs around explicit synchronization. The renderer and editorial writes run in the preceding stages. The fully overlapping schedule and measured queue depth remain outstanding.

For staff acceptance use the [UAT matrix](UAT_ACCEPTANCE_MATRIX.md), [staff form](STAFF_ACCEPTANCE_FORM.md) and [accessibility matrix](ACCESSIBILITY_CONFORMANCE_MATRIX.md). Assign each named participant an independent account. Use separate session and browser profiles for role denial, MFA step-up, revocation and authorized handoffs. Run the intake, recurrence, overnight, pricing, workbook, media, reports, issue, approval, renderer, custody, receipts, public and correction scenarios in order. Record expected and observed values, timestamps, pass/fail, affected access scopes and defects with sanitized evidence.

For manual assistive technology test keyboard-only flow, navigation order, skip links, visible focus, dialog initial focus, Escape and confirmation behavior, focus restoration, form labels and instructions, error association and recovery, headings and landmarks, live announcements, zoom and reflow at 320 CSS px, and touch target use. Run representative admin forms, reports, queues, revision details, confirmation dialogs, public search, event detail, magazine index and semantic reading with desktop and mobile assistive technology. Record browser, screen reader, device and exact candidate, and obtain named reviewer signoff. The Phase 09D automated evidence covers Chromium, keyboard dismissal and focus restoration and the configured axe rules. Phase 09E adds a keyboard pagination check for focus on the queue heading and the page status announcement target, and mobile-width axe and overflow checks for public event search, event detail and magazine reading. Manual acceptance remains outstanding.

## Phase 09F entry checklist

- [ ] Archive exact candidate workflow outcomes and the raw evidence for each failed job. Complete the representative genuine weekly and mixed workloads.
- [ ] Close required security, concurrency, recovery and stream isolation tests. Rehearse restore of older disposable databases and projections against later trusted anchors.
- [ ] Write the migration and rollback rehearsal against isolated copies with the same migration graph, versions and principals. Capture pre-change database, verified custody and both independent trusted anchors. Record fingerprints and permission checks. Rehearse forward upgrade, application rollback with schema compatibility, recovery credentials, independent projection rebuild and withdrawal replay before opening access. Stop on mismatched provenance or sequence gaps. Rollback evidence needs data, custody and journal reconciliation and proof that withdrawn content stays unavailable.
- [ ] Close the [18 Q05 gates](PHASE_07D_DISASTER_RECOVERY_AND_STORAGE.md#eighteen-q05-gates), including controlled Linux, target topology, actual operator and staff acceptance, privacy and retention, and target recovery. Complete applicable Q06/Q07 renderer and publication governance, and Q08 production privacy, accessibility, SEO, cache/invalidation and approval requirements.
- [ ] Keep Phase 07F pending until the release gates and separate deployment authorization are satisfied. Preserve retained dashboard, data, custody and anchors.

## Verification recorded with this change

Python compilation, Node syntax validation, the admin TypeScript check and Git diff whitespace validation passed locally. The first candidate was pushed through authorized direct Git access and registered all twenty workflows. The follow-up PostgreSQL, browser and performance additions require hosted results on their own SHA.
