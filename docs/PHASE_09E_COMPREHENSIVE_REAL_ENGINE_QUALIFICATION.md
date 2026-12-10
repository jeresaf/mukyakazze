# Phase 09E comprehensive real-engine qualification

Baseline `b84fab49281581e8301988e8effa29f6aa9dbc68` on `codex/phase-05-admin-production`. Phase 09D implementation `2a5bb1f42c9d74820bce284eeb6417b68d9aec96`. Scope is disposable development with invented records, separate PostgreSQL and projections, and hosted qualification. The release gates and the original MCP/AI deferral remain in force.

Phase 09E exercised `6156bfc39df2d9cf3640c639441b8dfbc5174d92`, `2cc5d6d4c59d94e6d78581af599e91c50179d046`, `423cd214534db8318cdb2f4aafef24dd089bace7` and `f1cf6644931350f59cd779f92bb487b47419b061` before the candidate containing this update. Record hosted evidence against the immutable check page of the candidate that produced it. Requirements below identify the evidence scope for each verdict. PASS means an executed check passed within that scope. FAIL means a check missed its requirement. BLOCKED means an external dependency or authorization is outstanding. NOT EXECUTED means the required exercise has no verified execution here.

The implementation candidate `090c057ec7d006170378c355082741d85b868e3d` registered all twenty workflows. Its genuine integrated workload and disposable clone rehearsal passed. The administrative scale workflow failed repetition 2. The reliability matrix was still running when this evidence was recorded. Phase 09F remains gated by the mandatory performance cohorts and the outstanding controlled acceptance checks. [Exact candidate checks](https://github.com/jeresaf/mukyakazze/commit/090c057ec7d006170378c355082741d85b868e3d/checks) · [Reliability matrix](https://github.com/jeresaf/mukyakazze/actions/runs/48569796684)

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
| Hosted integrated Phase 09E workload | `090c057` genuine fixture, with measured overlap in every sampled lane and PostgreSQL write reconciliation | PASS | Controlled admission and capacity comparisons remain separate |
| Disposable migration and source/projection recovery | `090c057` genuine publishing expansion, clone and prior-application probe, and replay against later trusted anchors | PASS | Repeat with target-equivalent credentials and topology under release authorization |
| Full accessibility and owner acceptance | Phase 09D Chromium keyboard and axe evidence applies to the exercised workflow. | BLOCKED | Named staff, assistive-technology users and exact candidate in the approved exercise environment |
| Controlled migration and rollout | Q05, applicable Q06/Q07, Q08 and Phase 07F | BLOCKED | Target prerequisites, authorized rehearsal and separate release decisions |

## Weekly lifecycle, security and recovery evidence

The [Phase 09D record](PHASE_09D_COMBINED_PUBLICATION_MANAGEMENT.md) identifies the hosted genuine run, renderer image, custody manifest and archive digest. It links two six-page isolated renders, verified PDF and PNG custody, event registration and verification, independent public authorizers, private/public isolation, authenticated acknowledgements, revision detail, public visibility and replacement. The same workflow passed on the documentation baseline. The hosted result does not establish that MFA enrollment, recurrence, overnight dates, tiering, Excel reconciliation and the whole editorial and named-recipient delivery sequence ran as one cycle.

The genuine workflow starts with the Phase 06G browser fixture. It enrolls privileged staff in MFA, imports eleven workbook drafts, verifies them, creates and independently approves an issue, compiles and renders two genuine editions, and verifies both PDF and PNG downloads through a named recipient. The operational extension reuses the corrected edition and checks independent publication and withdrawal for both streams. The new intake scenario adds the real recurrence and pricing endpoints, verifies an overnight series and its unknown-price sibling independently, cancels that sibling, and reconciles exported rows and report totals with PostgreSQL before adding the larger queue inventory.

The second candidate's genuine job reached the new report request and failed with a missing `Occurrence` import. The recovery follow-up fixes the import. It also exercises a genuine poster upload with a private metadata canary, delivery of the verified derivative, the event detail HTML and the disappearance of the prior derivative after replacement. [Second candidate job](https://github.com/jeresaf/mukyakazze/actions/runs/48252755327/job/148126930968)

The recovery follow-up reached the fourth magazine preparation after the older source and projection checks and failed on the service's HTTP 503 busy response. The final fixture records these responses and allows up to three seconds for the exact same command ID to complete, following the service's retry contract. The database fence and withdrawal assertions remain in place. [Recovery follow-up job](https://github.com/jeresaf/mukyakazze/actions/runs/48254088840/job/148131382613)

The genuine workflow passed on `f1cf6644931350f59cd779f92bb487b47419b061`. The weekly fixture verified two recurring occurrences, cancelled one, and reconciled five workbook rows with four active and one cancelled report occurrence. The dual-stream test confirmed lost-acknowledgement recovery in 12.77 ms for events and 98.04 ms for the magazine. It measured withdrawal at 58 ms and 69 ms respectively, covered conflicting replay, sequence gaps, old and future timestamps, and kept withdrawn content unavailable after restoring the older PostgreSQL source and both older projections against later anchors. The 253-row event queue used five queries per page over eleven pages, with single-request times from 24.35 to 27.28 ms. The combined summary used ten queries and took 18.02 ms. The job's ZIP digest is `19e503d75022195a3d4396ba0275e0fbfd32de30b7d997b86266cc84ff79293a`. [Genuine job](https://github.com/jeresaf/mukyakazze/actions/runs/48255370281/job/148135661435) · [Evidence archive](https://github.com/jeresaf/mukyakazze/actions/runs/48255370281/artifacts/16260387896)

The genuine combined run rejected unaffiliated reads, stale magazine custody and a revoked session. It rejected contributor approval and the wrong snapshot digest, handled duplicate concurrent release idempotently, excluded private canaries from checked public responses and enforced the cover byte digest. Each receiver had its own anchor and projection. Anchor failure and restored projection quarantine were exercised and magazine withdrawal measured 27 ms in the implementation fixture. See the independent [event evidence](PHASE_09B_OPERATIONAL_EVENT_PUBLICATION.md), [magazine evidence](PHASE_09C_OPERATIONAL_MAGAZINE_PUBLICATION.md) and [combined run](https://github.com/jeresaf/mukyakazze/actions/runs/48200759385/job/147952182757).

The 30-second lease and 60-second controlled-surface withdrawal objective apply to both streams. The recovery follow-up adds fault cases for lost acknowledgements, duplicate and conflicting entries, missing entries in signed withdrawal batches, real lease expiry, old and future timestamps, and earlier source and projection restores. It snapshots the disposable PostgreSQL source after both releases, restores to a separate database and tests the restored state against the unchanged later receiver anchors. It also restores both projections and checks that replay retains the later withdrawals. These new checks require hosted verification. Phase 09D already exercised missing anchors and the magazine derivative corruption and restore path. A controlled host clock change and full interruption matrix remain outstanding.

Genuine public PDF delivery remains blocked pending exact-byte sanitation, redistribution authority, independent privacy review and accessibility review of the final bytes and reading experience. The public magazine fixture serves semantic HTML and a verified cover. The private delivery flow retains named-recipient permissions and receipts.

## Query and contention analysis

The workspace overview previously emitted one filtered count per status, each containing its own correlated last-decision expression. This candidate groups by the latest action and reduces the small result to the existing status counts. The query no longer needs source title joins for summaries or candidate exclusion. Magazine suspend/resume decisions retain their existing exclusion. The event preparation read-side fixture adds 253 verified rows, one draft and one cancelled row. It checks exact count delta, case-insensitive search, all 11 result pages, response shape, stable order and a five-query ceiling. These test thresholds characterize the existing request path. They are separate from timing budgets or production capacity.

The Phase 09D reporting plan used two date-index scans in the bounded aggregate. Applying the date restriction only in the ID subquery replaced the outer index access with a 50,000-row scan on the recovery follow-up. The candidate restores the outer date predicate and replaces three issue roster counts with one filtered aggregate. The 5,000-record cap, grouping and shared transaction fences still apply. The scale diagnostics compare both outer predicates in an alternating four-arm plan probe on the same read-only snapshot and verify grouped result equivalence. Event source validation reads each price tier and its dependency ID together, removing the second price query while preserving the fields in the binding.

The event engine uses an indexed dependency table and a source epoch. An epoch change currently causes revalidation of active subjects. The magazine engine fences source tables and directory/custody changes, validates the current authorization epoch and re-verifies custody and derivative content before renewing freshness. Keep these guarantees while evaluating narrower approaches. Selective invalidation requires complete fan-out for shared sources and permission changes, durable dirty work recorded in the same transaction as source changes, and a served watermark that cannot advance past remaining work. A digest cache needs trusted immutable input or revalidated evidence robust against byte substitution and must fail closed on restoration, partial reads and missing evidence. No evidence here supports replacing the existing fences or digest reads.

### Preserved administrative failures

GitHub reports 19 of 20 successful workflows on `f1cf6644931350f59cd779f92bb487b47419b061`. Operational reliability passed 12 of 13 jobs. The repeated 60-minute job failed the sustained p95 gate with listing at 520.03 ms, date filtering at 514.88 ms and reporting at 575.75 ms against the unchanged 500 ms budget. The original archive SHA-256 is `0ea825147b1286221e31bee49de891fa818a3b2125437b142adc7aa77f4df219`. [Exact baseline checks](https://github.com/jeresaf/mukyakazze/commit/f1cf6644931350f59cd779f92bb487b47419b061/checks) · [Reliability workflow](https://github.com/jeresaf/mukyakazze/actions/runs/48255370068) · [Failed job](https://github.com/jeresaf/mukyakazze/actions/runs/48255370068/job/148135661259) · [Original archive](https://github.com/jeresaf/mukyakazze/actions/runs/48255370068/artifacts/16265323358)

| Baseline repeated hour route | Wall p95 | Worker queue p95 | WSGI p95 | SQL wrapper p95 | SQL count p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Listing | 520.03 | 464.07 | 142.41 | 107.53 | 9 |
| Date filter | 514.88 | 457.50 | 143.71 | 92.59 | 9 |
| Reporting | 575.75 | 463.85 | 272.49 | 251.45 | 8 |

The repeated hour showed similar worker queue p95 across all three reads and a larger SQL component for reporting. These component p95s come from separate distributions. The matched query arms below isolate the indexed reporting predicate on a shared snapshot. The repeated hour supplies no matched renderer-active arm and cannot attribute admission delays to rendering. [Failed job diagnostics](https://github.com/jeresaf/mukyakazze/actions/runs/48255370068/job/148135661259)

The same SHA's first passing hour used the same four-worker, four-thread configuration and measured listing, date and reporting wall p95 of 376.54, 378.12 and 420.79 ms. Queue p95 was 332.60, 337.35 and 336.87 ms. Reporting SQL wrapper p95 was 182.78 ms. The repeat completed all 720 waves and correctness checks, with 1,436 transfers, 3,600 writes, up to 16 active lock waits and zero deadlocks or database temporary bytes. Both runs ended with 18 PostgreSQL connections. The evidence supports investigating worker admission and reporting SQL under contention. It does not isolate a worker layout or lock change that would reliably meet every gate. The reconstructed repeat report was retained locally with SHA-256 `4dffdb03ee6f7844fd5275c49a80f855fe86827acf329ebd1dfc94c98282d50f`. [Passing first hour](https://github.com/jeresaf/mukyakazze/actions/runs/48255370068/job/148135661049) · [Repeated hour diagnostics](https://github.com/jeresaf/mukyakazze/actions/runs/48255370068/job/148135661259)

The passing hour and failed repeat registered about 129 and 183 seconds of CPU pressure stall time respectively, with no cgroup CPU throttling or TCP listen drops in either run. Peak active PostgreSQL lock waits were 14 and 16. These runner-wide counters and sampled lock states provide context for the higher queue and SQL timings. They cannot identify which individual requests waited for CPU or for a database lock. [Passing hour diagnostics](https://github.com/jeresaf/mukyakazze/actions/runs/48255370068/job/148135661049) · [Failed repeat diagnostics](https://github.com/jeresaf/mukyakazze/actions/runs/48255370068/job/148135661259)

| SHA | Job | Baseline p95 misses | Mixed p95 misses | Sustained p95 misses | Original evidence |
| --- | --- | --- | --- | --- | --- |
| `2a5bb1f` | Scale rep 2 | Listing 539.47 | Date 526.82, report 512.22 | — | [Job](https://github.com/jeresaf/mukyakazze/actions/runs/48200759370/job/147952182928) · [Raw artifact](https://github.com/jeresaf/mukyakazze/actions/runs/48200759370/artifacts/16236765957) |
| `2a5bb1f` | 15 minutes | Listing 565.11 | Ordinary report 502.00. Publication listing 594.12, date 535.85, report 647.42 | Listing 533.24, date 530.77, report 587.35 | [Job](https://github.com/jeresaf/mukyakazze/actions/runs/48200759435/job/147952182514) · [Raw artifact](https://github.com/jeresaf/mukyakazze/actions/runs/48200759435/artifacts/16235788764) |
| `b84fab4` | Repeated 60 minutes | Listing 568.51, date 516.01 | Publication listing 537.58, date 535.86, report 535.24 | Listing 541.66, date 536.56, report 596.62 | [Job](https://github.com/jeresaf/mukyakazze/actions/runs/48204217136/job/147963891073) · [Raw artifact](https://github.com/jeresaf/mukyakazze/actions/runs/48204217136/artifacts/16242661868) |
| `6156bfc` | Scale rep 2 | Listing 535.64 | — | — | [Job](https://github.com/jeresaf/mukyakazze/actions/runs/48251596240/job/148123058701) · [Raw artifact](https://github.com/jeresaf/mukyakazze/actions/runs/48251596240/artifacts/16259466771) |
| `6156bfc` | 15 minutes | Listing 545.23, date 556.03 | Publication listing 528.91, date 580.94, report 757.65 | Listing 509.26, date 512.16, report 578.18 | [Job](https://github.com/jeresaf/mukyakazze/actions/runs/48251596361/job/148123058645) · [Raw artifact](https://github.com/jeresaf/mukyakazze/actions/runs/48251596361/artifacts/16260416174) |
| `423cd21` | Scale rep 1 | Listing 574.09 | — | — | [Job](https://github.com/jeresaf/mukyakazze/actions/runs/48254088916/job/148131383075) · [Raw artifact](https://github.com/jeresaf/mukyakazze/actions/runs/48254088916/artifacts/16261075343) |
| `8cadfdd` | 15 minutes | — | — | Report 501.16 | [Job](https://github.com/jeresaf/mukyakazze/actions/runs/48563986552/job/149213597880) · [Raw artifact](https://github.com/jeresaf/mukyakazze/actions/runs/48563986552/artifacts/16416935012) |
| `0bf9a6b` | Scale rep 1 | Listing 521.63 | — | — | [Job](https://github.com/jeresaf/mukyakazze/actions/runs/48565886741/job/149220384508) · [Raw artifact](https://github.com/jeresaf/mukyakazze/actions/runs/48565886741/artifacts/16415366840) |
| `0a15e7e` | Scale rep 3 | Listing 527.79 | — | — | [Job](https://github.com/jeresaf/mukyakazze/actions/runs/48567640195/job/149226682124) · [Raw artifact](https://github.com/jeresaf/mukyakazze/actions/runs/48567640195/artifacts/16416119304) |
| `090c057` | Scale rep 2 | Listing 515.34 | — | — | [Job](https://github.com/jeresaf/mukyakazze/actions/runs/48569796651/job/149234367596) · [Raw artifact](https://github.com/jeresaf/mukyakazze/actions/runs/48569796651/artifacts/16417347367) |

Times are milliseconds against the unchanged 500 ms gate. The workloads still require 50,000 occurrences, 50 sessions, applicable 1,000 ms write limits, all required durations and the original correctness checks. Earlier failures and evidence remain in the [Phase 09D record](PHASE_09D_COMBINED_PUBLICATION_MANAGEMENT.md), [Phase 07E-R2 investigation](PHASE_07E_R2_PERFORMANCE_CLOSURE.md), [Phase 07E-R3 qualification](PHASE_07E_R3_CONTROLLED_LINUX_QUALIFICATION.md) and the earlier scale investigation records linked there.

The original ZIP checksums below are the digests emitted by the GitHub Actions upload steps. The local JSON checksums identify complete performance reports reconstructed from the corresponding hosted console output after removing timestamp prefixes and interleaved tracebacks. Each JSON identifies its exact source, 50,000 occurrences, 50 sessions and the failed latency gate. The raw JSON files are retained locally.

| Exact source commit | Job ID | GitHub Actions artifact ZIP SHA-256 | Local JSON SHA-256 |
| --- | ---: | --- | --- |
| `2a5bb1f42c9d74820bce284eeb6417b68d9aec96` | 147952182928 | `54482e67608cf90359698fdf18b9213ae8d11868521cd35695ec2965b86aa28f` | `6e6715e935c172880bc33cdd85f1053e825efbb08d844d8d0c3b3a2a020972d8` |
| `2a5bb1f42c9d74820bce284eeb6417b68d9aec96` | 147952182514 | `e5cb039b01f757b9c0eba0cb27b43b2de30e52af111b5aa96e3dd68147991f4d` | `17eebe93fbbe367add412ce38cfc4525518b64f6649e0d7b5d7c5c217c42f6e5` |
| `b84fab49281581e8301988e8effa29f6aa9dbc68` | 147963891073 | `b1feec76cb676de6442a1a19efc86f77e7ed173af1a11c71f8fd6bf5294c1eb5` | `9f7b8711b8b7713ca601dbea8f602e1f8be582b2c3b1f05fd392d10152432756` |

First Phase 09E scale failure job 148123058701 ran on `6156bfc39df2d9cf3640c639441b8dfbc5174d92`. Its artifact ZIP digest was `6981ab2cc48844abb2869fe58a6746137a9294f88fc3b4491d0268c590ebc778`. The same candidate passed the expanded combined workspace workflow. [Combined job](https://github.com/jeresaf/mukyakazze/actions/runs/48251596488/job/148123057886)

Its 15-minute failure ZIP digest was `012eed263593b7beed1fe255459cfa423240b4d6114d3cfca0c59e38fde24e11`. The recovery follow-up scale failure job 148131383075 ran on `423cd214534db8318cdb2f4aafef24dd089bace7`, ZIP digest `4b8a5a5f2d9f6f51c0f17a67533b050e937ae7aed2f52f0a6f36f5675e36f3db`. The second candidate's report error also affected the production-candidate, Phase 01, scale, disaster recovery and operational reliability workflows. See their exact candidate checks for execution details. [Second candidate checks](https://github.com/jeresaf/mukyakazze/commit/2cc5d6d4c59d94e6d78581af599e91c50179d046/checks)

| Failed hour route | Requests | Wall p95 | WSGI p95 | SQL wrapper p95 | SQL count p95 | Worker queue p95 | New DB connections |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Listing | 8,281 | 541.66 | 160.24 | 119.34 | 9 | 479.38 | 217 |
| Date filter | 10,802 | 536.56 | 157.06 | 99.44 | 9 | 474.11 | 272 |
| Reporting | 10,443 | 596.62 | 285.81 | 264.18 | 8 | 468.60 | 284 |

Each column is a separate distribution. Differences between p95 columns do not isolate materialization time. The SQL wrapper measures elapsed client execution, including potential database waits. The runner reported a peak of 15 active lock waits, zero deadlocks, zero TCP listen drops, zero database temporary bytes and 18 database connections at the final checkpoint. The report includes execution plans for listing, search, date filter and reporting, and resource checkpoints. The failure is consistent with substantial queue time and a reporting SQL contribution. The measurements do not attribute these effects to rendering or separate ORM materialization from serialization.

The fixture WSGI diagnostics now report outermost queryset evaluation time, SQL execute-wrapper time inside those evaluations, and per-request non-SQL elapsed time. The ORM non-SQL observation includes driver result fetching, conversion and Python work inside queryset evaluation. It is not a standalone measurement of model instantiation, and the SQL wrapper excludes client-side fetch work.

The recovery follow-up's scale rep 1 measured listing p95 of 574.09 ms with 193.36 ms WSGI, 137.82 ms SQL wrapper, 60.10 ms ORM non-SQL and 509.05 ms before headers outside WSGI. The slowest five requests had 61.59–80.44 ms inside WSGI. Its listing count plan took 6.07 ms in the separate query probe. This job supports investigating HTTP admission and scheduling further. Baseline report plan time was 2.996 ms on `b84fab4`; the recovery follow-up measured 7.682–10.289 ms across the three scale jobs, and the two passing repetitions had 3,027 shared blocks versus 2,510 in the baseline report probe. The cross-run times have hosted variability, and the full outer scan is visible in the plans. [Scale run and plan artifacts](https://github.com/jeresaf/mukyakazze/actions/runs/48254088916)

The later `0bf9a6b` scale miss had 171.47 ms WSGI p95, 120.76 ms SQL wrapper p95 and 458.19 ms before headers outside WSGI at p95. The five slowest individual listing requests spent 36.66–69.26 ms in WSGI and 457.05–525.93 ms before headers outside WSGI. This scale lane does not emit direct worker queue observations. The result supports investigating admission and scheduling separately from listing SQL. [Scale repetition 1](https://github.com/jeresaf/mukyakazze/actions/runs/48565886741/job/149220384508)

The matched plan arms on `f1cf6644931350f59cd779f92bb487b47419b061` returned equivalent grouped results. Every arm used the same read-only snapshot within each repetition.

| Scale repetition | Indexed outer date plan times | Outer ID-only plan times | Shared hits, indexed / ID-only | Job |
| --- | ---: | ---: | ---: | --- |
| 2 | 2.284 / 2.251 ms | 7.345 / 7.285 ms | 2,515 / 3,058 | [148135661096](https://github.com/jeresaf/mukyakazze/actions/runs/48255370013/job/148135661096) |
| 3 | 2.256 / 2.225 ms | 7.847 / 7.480 ms | 2,515 / 3,062 | [148135660997](https://github.com/jeresaf/mukyakazze/actions/runs/48255370013/job/148135660997) |

The paired plans support retaining the outer date restriction. They measure database execution in the fixture and do not attribute HTTP tail latency or qualify capacity.

For the same SHA, the first hosted hour observed 425.01 / 420.13 / 477.76 ms wall p95 for listing, date and report, with 374.13 / 370.52 / 371.49 ms worker queue p95 and 92.18 / 79.85 / 218.08 ms SQL wrapper p95. Both worker waits and SQL timings rose in the failed hour. These are two hosted allocations with the same code and workload, without controlled runner placement or paired render overlap. [First hour](https://github.com/jeresaf/mukyakazze/actions/runs/48204217136/job/147963890695)

Evaluate two hypotheses in controlled, alternating matched arms before changing the administrative request path. For reporting, measure transaction and advisory-lock hold time, server execution, driver fetch, ORM materialization and serialization for the same filters and concurrent writes. For admission, compare matched render-active and render-idle windows using the same release sequence, resource allocation, database snapshot, sessions, workload and HTTPS connection reuse. Record request-level queue, connection and application timings with PID-free correlation, the PostgreSQL plans and lock state, CPU pressure, RSS and I/O. Preserve all arms, including losses and failed correctness checks. Finish the full mandatory workload separately from diagnostics. Prior Phase 07E comparisons found tradeoffs when changing worker topology. No new controlled basis for infrastructure changes is established here.

The baseline admission comparison ran alternating control and alternative arms. Publication-mixed p95 for listing, date and reporting was 327.79 / 331.17 / 357.20 ms and 375.65 / 380.42 / 443.00 ms in the control arms. The alternative arms measured 303.05 / 270.95 / 334.28 ms and 262.89 / 284.35 / 324.35 ms. These short arms ran on a single hosted allocation. The results justify further sustained testing of admission. They do not establish that the alternative meets every mandatory hour or isolate the effect of renderer overlap. [Admission job](https://github.com/jeresaf/mukyakazze/actions/runs/48255370068/job/148135661441) · [Four-arm evidence](https://github.com/jeresaf/mukyakazze/actions/runs/48255370068/artifacts/16261913087)

## Integrated workload and acceptance preparation

Use one disposable weekly edition and invented staff accounts with distinct collector, verifier, editor, approver, publisher, release and recovery duties. Seed ordinary administrative inventory and schedule separate cohorts for browsing/reporting, registration and verification, editorial revisions, both approval queues, a pinned isolated render, authorized private transfers, event discovery, edition reads and verified cover transfers. Include synchronized withdrawal and a concurrent recovery window. Record actual per-class counts and correctness, p50/p95/p99, failures, SQL counts, application and queue timings, resource utilization, source-to-projection lag and lease freshness. Publish the fixture seed, operation mix, topology, image digests and exact SHA with the evidence. Any new targets require owner approval. Hosted outcomes are evidence for their disposable configuration.

The workload samples twelve requests per lane for listing, reporting, event preparation, both released queues, public event list, edition detail and verified cover. A separate lane streams four genuine private PDFs to the named recipient and checks the exact digest. The write lanes exercise four event registration and verification cycles and four editorial updates to a separate draft. They reconcile the verified occurrence IDs and the final draft version and text against PostgreSQL. The artifact records p50/p95/p99, request statuses, maximum staff SQL query counts, runner counters, render queue depth, overlap in milliseconds and lost-checkpoint recovery latency for each stream. Each lane counts operations whose measured interval intersects Docker's recorded container lifetime. Synchronization brackets the workload and the later withdrawal exercises reconcile both controlled surfaces. The lane sizes characterize this fixture. The administrative scale, endurance and write targets remain independently binding.

The genuine job on `8cadfdd273a3ded56296b4fe78e4e56a09a8e0d7` completed the fixture and both-stream recovery. Docker recorded 1,577.76 ms of container lifetime and 1,491.64 ms of intersection with the workload window. The job verified six rendered pages and the resulting custody bytes. All 108 measured operations intersected the Docker lifetime. The eight 12-request lanes and private PDF lane returned HTTP 200. The two write lanes passed their expected endpoint statuses and database assertions. Each p95 and p99 in this table is the lane maximum. Staff API samples use in-process Django requests. Public reads use the loopback HTTP API. Recovery and browser checks ran in separate stages. The archive SHA-256 is `4f23a529d27af4b3008bacc60328c3e4e28503b62dcbccb6544b16aa3953277f`. [Genuine job](https://github.com/jeresaf/mukyakazze/actions/runs/48563986538/job/149213597809) · [Verified evidence archive](https://github.com/jeresaf/mukyakazze/actions/runs/48563986538/artifacts/16414731061)

| Lane | Overlapping operations | p50 ms | p95 and p99 ms | Max SQL queries |
| --- | ---: | ---: | ---: | ---: |
| Admin listing | 12/12 | 50.58 | 122.56 | 8 |
| Admin reporting | 12/12 | 18.95 | 267.18 | 9 |
| Event preparation queue | 12/12 | 32.92 | 104.12 | 5 |
| Released event queue | 12/12 | 31.23 | 69.30 | 5 |
| Released magazine queue | 12/12 | 27.22 | 85.18 | 5 |
| Public events | 12/12 | 24.63 | 44.32 | — |
| Public edition | 12/12 | 18.18 | 57.86 | — |
| Public cover | 12/12 | 28.20 | 52.16 | — |
| Private PDF | 4/4 | 108.48 | 569.05 | 104 |
| Event write and verification cycle | 4/4 | 64.00 | 67.65 | 93 |
| Editorial update | 4/4 | 8.87 | 8.95 | 11 |

The exact implementation candidate `090c057ec7d006170378c355082741d85b868e3d` repeated all 108 overlapping operations. Docker recorded 1,725.25 ms of container lifetime, with 1,659.50 ms intersecting the workload window. The new render passed six-page custody verification. PostgreSQL confirmed all four verified occurrences and all four version increments on the draft. All endpoint status and transfer digest checks passed. The artifact includes the request intervals and overlap durations for each operation, plus resource snapshots. Archive SHA-256 `9a2273dbded87f1c8ddd4c628ffd6b149e118c7b8a901f2149b854c920ac7ec5`. [Exact-candidate job](https://github.com/jeresaf/mukyakazze/actions/runs/48569796640/job/149234366647) · [Verified archive](https://github.com/jeresaf/mukyakazze/actions/runs/48569796640/artifacts/16415909965)

| Lane | Overlapping operations | p50 ms | p95 and p99 ms | Max SQL queries |
| --- | ---: | ---: | ---: | ---: |
| Admin listing | 12/12 | 40.56 | 142.42 | 8 |
| Admin reporting | 12/12 | 29.56 | 230.38 | 9 |
| Event preparation queue | 12/12 | 29.29 | 70.43 | 5 |
| Released event queue | 12/12 | 33.19 | 93.76 | 5 |
| Released magazine queue | 12/12 | 33.37 | 54.12 | 5 |
| Public events | 12/12 | 16.27 | 44.82 | — |
| Public edition | 12/12 | 20.31 | 47.31 | — |
| Public cover | 12/12 | 26.35 | 38.15 | — |
| Private PDF | 4/4 | 125.61 | 509.00 | 104 |
| Event write and verification cycle | 4/4 | 69.99 | 84.42 | 93 |
| Editorial update | 4/4 | 8.87 | 11.66 | 11 |

The `f1cf664` build ran the earlier read and private-download version of this workload. All 76 requests returned HTTP 200. The small sample makes p95 and p99 the maximum per lane. The in-process staff timings exclude HTTP admission. Public traffic used the anonymous loopback HTTP API.

| Lane | Requests | p50 ms | p95 ms | p99 ms | Max SQL queries |
| --- | ---: | ---: | ---: | ---: | ---: |
| Admin listing | 12 | 35.34 | 87.92 | 87.92 | 8 |
| Admin report | 12 | 31.64 | 199.57 | 199.57 | 9 |
| Publication queue | 12 | 25.89 | 53.58 | 53.58 | 5 |
| Public event list | 12 | 13.93 | 27.33 | 27.33 | — |
| Public edition | 12 | 16.26 | 25.18 | 25.18 | — |
| Public cover | 12 | 17.58 | 33.80 | 33.80 | — |
| Private PDF | 4 | 145.48 | 417.75 | 417.75 | 104 |

Private download validates the recipient before reserving the transfer and rechecks authorization and custody binding under the delivery transaction before emitting the response. The 104-query sample identifies that path for further attribution. Reducing the repeated work requires measuring which validations dominate and demonstrating unchanged authorization across revocation and byte substitution.

For staff acceptance use the [UAT matrix](UAT_ACCEPTANCE_MATRIX.md), [staff form](STAFF_ACCEPTANCE_FORM.md) and [accessibility matrix](ACCESSIBILITY_CONFORMANCE_MATRIX.md). Assign each named participant an independent account. Use separate session and browser profiles for role denial, MFA step-up, revocation and authorized handoffs. Run the intake, recurrence, overnight, pricing, workbook, media, reports, issue, approval, renderer, custody, receipts, public and correction scenarios in order. Record expected and observed values, timestamps, pass/fail, affected access scopes and defects with sanitized evidence.

For manual assistive technology test keyboard-only flow, navigation order, skip links, visible focus, dialog initial focus, Escape and confirmation behavior, focus restoration, form labels and instructions, error association and recovery, headings and landmarks, live announcements, zoom and reflow at 320 CSS px, and touch target use. Run representative admin forms, reports, queues, revision details, confirmation dialogs, public search, event detail, magazine index and semantic reading with desktop and mobile assistive technology. Record browser, screen reader, device and exact candidate, and obtain named reviewer signoff. The Phase 09D automated evidence covers Chromium, keyboard dismissal and focus restoration and the configured axe rules. Phase 09E adds a keyboard pagination check for focus on the queue heading and the page status announcement target, and mobile-width axe and overflow checks for public event search, event detail and magazine reading. Manual acceptance remains outstanding.

## Disposable migration and rollback rehearsal

1. Record the previous and candidate application and renderer image digests, PostgreSQL and migration tool versions, expected migration graph, sanitized principal grants, and the isolated database, custody, receiver and anchor locations. Use invented records. Establish one available and one withdrawn subject per stream, with a verified private magazine artifact and a named recipient.
2. Pause dispatch, record each source sequence and digest and both receiver anchor sequences and digests, then capture the database, verified custody manifest and independent anchors. Record SHA-256 fingerprints for the captured inputs and migration plan. Resume writes only on the source fixture to make a later withdrawal and preserve the new trusted anchor for each stream.
3. Restore the pre-change data and custody into isolated destinations. Validate the input fingerprints, existing migrations, required principals and artifact digests. Apply the candidate migrations with the migration principal and record the resulting migration graph. Exercise staff authorization, named-recipient access and revocation with the application principal.
4. Start the pinned previous application against the upgraded copy with dispatch and public ingress closed. Verify startup, reports, privileged authorization and custody access. If this compatibility exercise fails, keep ingress closed and recover through a coordinated isolated restore using the authorized recovery principal.
5. Rebuild each projection independently against its latest trusted anchor. Verify the older source cannot authorize freshness, then supply the complete verified later journal and replay withdrawals before reopening the controlled surfaces. Stop on provenance mismatches, missing custody bytes or sequence gaps. Reconcile source data, custody receipts, journal digests and receiver anchors and record public responses for withdrawn subjects and their assets.

Record the exact candidate, named operator, timestamps, recovery duration, commands with secrets removed, expected and observed outcomes, and retained evidence for each step. The hosted fixture applies the publishing expansion to the initial disposable database and then checks the candidate and pinned previous application against a restored disposable clone. The previous application shares the current migration graph. The restored-clone checks compare schema fingerprints, verify the same release principal's permissions and custody bytes in each application, and exercise earlier source and projection restores against later receiver anchors. This uses the hosted fixture database principal and the existing disposable custody. Separate migration and recovery principals and target-equivalent compatibility remain outstanding.

On `a89d2821ca62d2d8cf3981e19023845bc207c9d2`, all 108 operations again intersected the renderer lifetime and the workload verification passed. The clone rehearsal failed on the raw schema dump fingerprint assertion immediately after restore. The previous-application probe did not run on that candidate. The follow-up fingerprints ordered catalog definitions for relations, columns, constraints, indexes, triggers, functions, sequences and views, and reports changed object identities if the source and clone differ. The failed archive SHA-256 is `52ebdd7f0eefb7b3a36fe9d3ef7539cbe0ad6b4ec91ba12a6947dc170627aa13`. [Failed rehearsal job](https://github.com/jeresaf/mukyakazze/actions/runs/48564477960/job/149215378572) · [Retained evidence archive](https://github.com/jeresaf/mukyakazze/actions/runs/48564477960/artifacts/16414212226)

On `0bf9a6bc7f469433e60bc0815b66e4068b777d1f`, PostgreSQL returned the catalog definitions, but the publication wire serializer rejected punctuation in the schema keys before restore. The follow-up uses sorted JSON for the catalog fingerprint. The previous-application probe remained unexecuted on this candidate. The failed archive SHA-256 is `2f38e09bd204ded9b47b4e0edd94a2a834c39aa0edb0be8007ef8d174b3c83d1`. [Failed rehearsal job](https://github.com/jeresaf/mukyakazze/actions/runs/48565886814/job/149220384246) · [Retained evidence archive](https://github.com/jeresaf/mukyakazze/actions/runs/48565886814/artifacts/16414458840)

On `0a15e7e17faeeb867d018a07a901766b654cf143`, the after-restore fingerprint rejected the deparsed definitions of seven check constraints and one partial unique index. All eight use `IN` predicates. The follow-up compares PostgreSQL's planned expression for each predicate alongside the underlying constraint or index metadata. It also retains exact comparison of the remaining catalog objects. The failed archive SHA-256 is `128ae3052645e246ea6a2b37c420b3a4e2e470f26a23dd11360dcedcc15c9c3d`. [Failed rehearsal job](https://github.com/jeresaf/mukyakazze/actions/runs/48567640212/job/149226681865) · [Retained evidence archive](https://github.com/jeresaf/mukyakazze/actions/runs/48567640212/artifacts/16417710234)

`090c057ec7d006170378c355082741d85b868e3d` passed the hosted disposable rehearsal. The PostgreSQL logical archive SHA-256 was `1a7e5e6bbffd122ddd3a93f29ce5488367dd2a1b720c122ed5beded2516a3159`. The pre-change and restored schema inventories matched across 638 objects at SHA-256 `20947596d5fb98dff27504ccd7e42f88b09ebc0946fe31d7276f3a6b77043801`. The job checked consistent migration history and no unapplied leaf migrations. The candidate and pinned previous application agreed on the two release permissions and independently verified the same private custody bytes. The source restore held sequence 1 in both streams and failed closed against later trusted sequences 3 and 5. Independently recovered projections replayed those later withdrawals. Event and magazine withdrawal measured 44 ms and 51 ms, and the recovered public surfaces continued to suppress withdrawn content. [Exact-candidate job](https://github.com/jeresaf/mukyakazze/actions/runs/48569796640/job/149234366647) · [Schema, custody and recovery evidence](https://github.com/jeresaf/mukyakazze/actions/runs/48569796640/artifacts/16415909965)

## Phase 09F entry checklist

- [ ] Archive exact candidate workflow outcomes and the raw evidence for each failed job. Complete the representative genuine weekly and mixed workloads.
- [ ] Close required security, concurrency, recovery and stream isolation tests. Rehearse restore of older disposable databases and projections against later trusted anchors.
- [x] Execute the hosted disposable migration and rollback rehearsal and retain exact-candidate evidence.
- [ ] Close the [18 Q05 gates](PHASE_07D_DISASTER_RECOVERY_AND_STORAGE.md#eighteen-q05-gates), including controlled Linux, target topology, actual operator and staff acceptance, privacy and retention, and target recovery. Complete applicable Q06/Q07 renderer and publication governance, and Q08 production privacy, accessibility, SEO, cache/invalidation and approval requirements.
- [ ] Keep Phase 07F pending until the release gates and separate deployment authorization are satisfied. Preserve retained dashboard, data, custody and anchors.

## Verification recorded with this change

Python compilation, Node syntax validation, the admin TypeScript check and Git diff whitespace validation passed locally. The first candidate was pushed through authorized direct Git access and registered all twenty workflows. The follow-up PostgreSQL, browser and performance additions require hosted results on their own SHA.
