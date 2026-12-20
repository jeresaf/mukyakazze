# Production readiness backlog

Release remains blocked. Work on `codex/phase-05-admin-production` and its review branches. Reconcile the active branch before each change. The default branch still represents Phase 01 at this review. [Requirements and gate register](PHASE_09E_RELEASE_READINESS.md) · [Phase 09F prerequisites](PHASE_09E_COMPREHENSIVE_REAL_ENGINE_QUALIFICATION.md#phase-09f-entry-checklist) · [Staff programme](PHASE_09E_OWNER_ACCEPTANCE.md)

## Open work in priority order

| Priority | Responsible group | Required evidence to close |
| --- | --- | --- |
| P0 | Engineering | Review the release evidence isolation change. Verify independent file identities for gate records, performance repetitions and magazine attachments. Require all applicable checks on the candidate and retain failed attempts. |
| P0 | Engineering and operations | Freeze the candidate and image identities. Run the complete controlled Linux suite, including both independent hours. Verify the original read, report and write budgets, reconciliation, 50 sessions and 50,000 occurrences. Repeat on the agreed target with backup overlap. Preserve historical misses. |
| P0 | Publication engineering | Complete FR-10 conflict coverage for writer and permission changes during publication, interruption and clock changes. Verify both streams deny stale data across rollback and that withdrawal survives recovery. Retain the exact fixtures and observed outcomes. |
| P0 | Infrastructure and recovery owners | Approve the private topology, principals, DNS, TLS renewal, keys, registry and backup custody. Verify least privilege, independent offsite restore, rollback, capacity, retention and incident alerts against agreed RPO and RTO. Record all 18 Q05 dispositions. |
| P1 | Staff and editorial leads | Execute the named weekly cycle against FR-01 through FR-13. Reconcile workbook inputs, fees and counts. Recheck recurrence after generation and history changes, denials, stale edits, approval and recovery. Attach signed observations and retests privately. |
| P1 | Product and accessibility owners | Decide historical workbook conversion and public HTML versus separately reviewed PDF. Review representative layouts, rights, notices, cancellation, withdrawal and audience policy. Complete keyboard, screen reader, zoom and mobile checks and Q06–Q08 acceptance. Keep optional public PDF disabled pending approval. |
| Release | Independent reviewers and release owner | Bind evidence to one source and target. Verify the complete release bundle, production privacy, indexing, cache invalidation and monitoring. Obtain separate written authorization before live data, migration or deployment. |

No paid provisioning, destructive cleanup or live distribution is implied. Keep raw evidence and personal information outside the public repository. Update this record with dated results, source and run links. Retain deferred scope in the requirements register.

## Development record

### 12 December 2026

- Reviewed `707645c`, a documentation update to [implementation 3d8e8b8](https://github.com/jeresaf/mukyakazze/commit/3d8e8b8915615504d9e96e0495eb15aa6004d571/checks). All 20 push workflows on the implementation succeeded. [Disaster recovery](https://github.com/jeresaf/mukyakazze/actions/runs/48732115575) passed both paired profiles and immutable offsite testing. [Operational reliability](https://github.com/jeresaf/mukyakazze/actions/runs/48732115628) passed monitoring and seven performance jobs including both hours. The optional worker layout and quota replay jobs were skipped. These results apply only to that implementation.
- Reproduced three evidence reuse cases with synthetic bundles. The proposed checker reserves raw performance files before gate review and checks filesystem identities for all records and attachments. The 24 offline tests passed locally. File identity cannot establish the authenticity of copied data or independent execution. Reviewers still need provenance and run records.
- Reproduced invalid wall clock reads on both operational streams in synthetic tests. The shared reader and ingestion path now reject invalid wall and monotonic samples. Both stream tests cover a future timestamp, expiry at 30 seconds, replay, stale proof quarantine and reconciliation. This covers injected clock samples only. Controlled clock changes and interruption drills remain open.
- Local verification used disposable PostgreSQL 17.12 with Python 3.12. Django checks, migration drift and migration execution passed. Pytest reported 307 passes and 11 skips. Admin and public builds and public type checking passed. Node reported 20 passes including loopback HTTP. Chromium passed 13 public, 13 admin, 1 recurrence and 4 staff scenarios. The hosted-only persisted issue case stayed skipped. The browser runs used an alternate Chromium binary, local Nginx with loopback upstream and synthetic fixtures. Docker, network namespace isolation, Firefox and WebKit were not qualified here.
- Local supporting suites passed 11 renderer queue, 5 backup and 4 monitoring tests. The controlled Linux harness passed 15 of 16 tests. The workspace denied Unix socket creation in the bridge test. Recheck in hosted CI. No dedicated Linux or production target result is claimed.
- GitHub denied integration writes. Apply the pending commits only after reconciling the remote head. Obtain fresh candidate checks before merging.

### Hosted push audit for 3d8e8b8915615504d9e96e0495eb15aa6004d571

All 20 workflow conclusions were successful. Of 37 jobs, 35 succeeded and two were skipped. No job was pending or failed at review. This inventory records conclusions only and does not replace the underlying artifacts.

| Workflow | Successful jobs | Skipped jobs |
| --- | ---: | ---: |
| [Integrated synthetic publication qualification](https://github.com/jeresaf/mukyakazze/actions/runs/48732115408) | 1 | 0 |
| [Production HTTPS candidate qualification](https://github.com/jeresaf/mukyakazze/actions/runs/48732115021) | 1 | 0 |
| [Synthetic public magazine qualification](https://github.com/jeresaf/mukyakazze/actions/runs/48732115046) | 1 | 0 |
| [Encrypted backup transport qualification](https://github.com/jeresaf/mukyakazze/actions/runs/48732115244) | 1 | 0 |
| [Disposable Django event publication qualification](https://github.com/jeresaf/mukyakazze/actions/runs/48732115132) | 1 | 0 |
| [End-to-end magazine qualification](https://github.com/jeresaf/mukyakazze/actions/runs/48732115419) | 1 | 0 |
| [Isolated magazine rendering job qualification](https://github.com/jeresaf/mukyakazze/actions/runs/48732115124) | 1 | 0 |
| [Phase 07B infrastructure qualification](https://github.com/jeresaf/mukyakazze/actions/runs/48732115795) | 2 | 0 |
| [Admin release evidence qualification](https://github.com/jeresaf/mukyakazze/actions/runs/48732115317) | 1 | 0 |
| [Admin backup and recovery qualification](https://github.com/jeresaf/mukyakazze/actions/runs/48732115347) | 1 | 0 |
| [Dependency security audit](https://github.com/jeresaf/mukyakazze/actions/runs/48732115360) | 2 | 0 |
| [Public publication connector qualification](https://github.com/jeresaf/mukyakazze/actions/runs/48732115426) | 1 | 0 |
| [Public prototype qualification](https://github.com/jeresaf/mukyakazze/actions/runs/48732115490) | 1 | 0 |
| [Offline magazine export qualification](https://github.com/jeresaf/mukyakazze/actions/runs/48732115413) | 1 | 0 |
| [Admin performance baseline](https://github.com/jeresaf/mukyakazze/actions/runs/48732115202) | 3 | 0 |
| [Disposable Phase 06 public magazine qualification](https://github.com/jeresaf/mukyakazze/actions/runs/48732115083) | 1 | 0 |
| [Phase 01 qualification](https://github.com/jeresaf/mukyakazze/actions/runs/48732115033) | 2 | 0 |
| [Admin browser qualification](https://github.com/jeresaf/mukyakazze/actions/runs/48732115937) | 2 | 0 |
| [Phase 07D disaster recovery qualification](https://github.com/jeresaf/mukyakazze/actions/runs/48732115575) | 3 | 0 |
| [Phase 07C operational reliability qualification](https://github.com/jeresaf/mukyakazze/actions/runs/48732115628) | 8 | 2 |

### Interrupted withdrawal follow-up

- Follow-up verification on 12 December 2026. GitHub access was restored and [PR #1](https://github.com/jeresaf/mukyakazze/pull/1) entered CI. An injected SQLite failure after the trusted event head advanced left older event bytes in storage but inaccessible to readers. Reopening the receiver and replaying a stale release preserved denial. The signed withdrawal reconciled twice without restoring the event. All seven operational wire and recovery tests passed locally. Magazine interruption and target recovery remain open.

### PR #1 qualification on 12 December 2026

Retain these failures from `eb9adbf7` when assessing the next candidate.

- [Python audit](https://github.com/jeresaf/mukyakazze/actions/runs/49005937166/job/150733406457) flagged nine advisories for Django 5.2.17. The 5.2.20 lock passed the same strict local audit and package compatibility check. Verify both hosted audits.
- [PR magazine rehearsal](https://github.com/jeresaf/mukyakazze/actions/runs/49005940986) and [push rehearsal](https://github.com/jeresaf/mukyakazze/actions/runs/49005937078) failed. The discovery fixture inherited an archived date outside the upcoming feed. The new overnight event starts three Kampala calendar days ahead. Five date regressions passed locally. The live filter and exact event count are unchanged.
- [Scale repetition 3](https://github.com/jeresaf/mukyakazze/actions/runs/49005937174/job/150733406678) returned 100 successful listing responses but p95 reached 516.68 ms against 500 ms. Repetitions 1 and 2 passed. [Retained artifact](https://github.com/jeresaf/mukyakazze/actions/runs/49005937174/artifacts/16630172963). This remains an open latency finding pending fresh measurements and controlled verification.

### PR #1 follow-up, 12 December 2026

On [c3f5449](https://github.com/jeresaf/mukyakazze/commit/c3f54497ae964212b5b6b48e2e846943a8ffcfd2) the push passed 17 of 20 workflows and the PR passed 18 of 20. The security and magazine checks passed for both events. Preserve the seven failed jobs below. Latencies are p95 in milliseconds against the unchanged 500 ms read budget. ZIP digests are from GitHub upload logs.

| Job | Missed gates or setup failure | Evidence |
| --- | --- | --- |
| [Push performance (4x4, off, 2)](https://github.com/jeresaf/mukyakazze/actions/runs/49006591988/job/150735528751) | standalone listing 519.96, standalone date_filter 531.86, mixed report 512.04 | [ZIP](https://github.com/jeresaf/mukyakazze/actions/runs/49006591988/artifacts/16630539091) `555c6959ed0520be54c6837fbc8a96161e979421cbfbba734932b62f68e86f18` |
| [Push performance (4x4, off, 1)](https://github.com/jeresaf/mukyakazze/actions/runs/49006591988/job/150735528800) | standalone listing 549.55, publication_mixed listing 525.59, publication_mixed report 563.12, publication_endurance report 550.04 | [ZIP](https://github.com/jeresaf/mukyakazze/actions/runs/49006591988/artifacts/16630748291) `af8e131cfa74628860a50fa99db747b9f258893604794e74826ddda9882121ec` |
| [Push paired-performance (07er)](https://github.com/jeresaf/mukyakazze/actions/runs/49006591645/job/150735527526) | Historical Django pin differed at lock line 5 before measurements | No trial artifact |
| [PR performance (4x4, off, 2)](https://github.com/jeresaf/mukyakazze/actions/runs/49006596270/job/150735542593) | standalone listing 526.23, mixed report 513.36 | [ZIP](https://github.com/jeresaf/mukyakazze/actions/runs/49006596270/artifacts/16630913257) `219c06cd4205f95655e04159065fc0da6050c6b24380f870fda15fcedb3399c6` |
| [PR performance (4x4, off, 3)](https://github.com/jeresaf/mukyakazze/actions/runs/49006596270/job/150735542619) | standalone listing 516.14, mixed statistics 500.9 | [ZIP](https://github.com/jeresaf/mukyakazze/actions/runs/49006596270/artifacts/16630768993) `d98a952b089f3b0d407d4a9c313016cab373e40b851e17f80f3ab3df9710323d` |
| [Push performance (endurance15)](https://github.com/jeresaf/mukyakazze/actions/runs/49006592028/job/150735529058) | standalone listing 536.58, publication_mixed listing 503.39, publication_mixed date_filter 510.58, publication_mixed report 605.45, publication_endurance listing 513.88, publication_endurance date_filter 515.27, publication_endurance report 593.77 | [ZIP](https://github.com/jeresaf/mukyakazze/actions/runs/49006592028/artifacts/16631763547) `ac80ff7a8c19d1a61736f78de131bf2af06532072fe7f4fdd2dc59f29e990d26` |
| [PR paired-performance (07er)](https://github.com/jeresaf/mukyakazze/actions/runs/49006596266/job/150735542604) | Historical Django pin differed at lock line 5 before measurements | No trial artifact |

The historical 07ER code stays at `0b6e344`. The disposable comparison applies just the two dependency manifest changes from `e191e13`, checking the input bytes against its parent and output bytes against the current candidate. The paired summary records the backport. Treat the result as a dependency-matched diagnostic on Django 5.2.20. Preserve the original 5.2.17 evidence separately.

The listing query loaded an unused city join and unrelated metadata. The report plan sorted occurrence IDs before the overflow check. The candidate narrows the listing fields and removes that sort. All accepted report cohorts still include every row. Overflow still rejects 5,001 occurrences. Local correctness tests cannot establish that these changes resolve the latency misses. Require fresh push and PR evidence and independent review before merging. Controlled and target qualification remain open.

### 14 December 2026 — publication permissions and report reconciliation

- [PR #1](https://github.com/jeresaf/mukyakazze/pull/1) at `9b66194` remained seven commits ahead of `707645c` with no independent review. All 20 push and 20 PR workflows succeeded. The two optional worker-layout and renderer-quota jobs skipped on each event. The [paired diagnostic](https://github.com/jeresaf/mukyakazze/actions/runs/49013351185/job/150757652638) still recorded candidate publication endurance report p95 of 535.10 and 526.78 ms against 500 ms. Controlled and target tests remain mandatory.
- [Recovery branch](https://github.com/jeresaf/mukyakazze/commit/7b77b958eb112deb5a52f32648c24a632fed3648) diverged at `c3f5449`. 17/20 push workflows succeeded. [Baseline](https://github.com/jeresaf/mukyakazze/actions/runs/49006972267) trials 1 and 3 missed five and four 500 ms gates respectively. [15-minute endurance](https://github.com/jeresaf/mukyakazze/actions/runs/49006972358/job/150736761984) missed seven, reaching 602.88 ms. [07ER](https://github.com/jeresaf/mukyakazze/actions/runs/49006972227/job/150736761690) stopped at dependency lock line 5. The sibling performance commit addresses the mismatch. On an isolated checkout of `9b66194` with only the recovery test delta, all 12 wire, recovery and magazine tests passed with Node 24. This does not replace hosted performance testing. Submit the incremental recovery change after PR #1 integrates.
- New FR-10 tests use separate PostgreSQL sessions to verify both publication commands fail with lock-not-available during direct or group permission removal. They check the permission epoch, rollback, regrant and absence of decision/outbox writes. Default installations omit the publishing app. Use the dedicated disposable magazine qualification script. Initial test teardown attempted a forbidden truncate. The final tests use committed synthetic setup and per-test rollback, preserving the append-only trigger. Both passed on PostgreSQL 17.12 with enforced MFA settings.
- 20 focused report, locking and date tests passed, including new editor and administrator API/XLSX checks against known counts, date boundaries, cancellation, paid disclosure and staff visibility. Disclosure counts are not fee amounts. Representative workbook fees, signed staff reconciliation, complete authenticated conflict scenarios, accessibility walkthrough and target restore remain open. No gate was closed by these tests.

### 20 December 2026 — recovery tooling and bounded reports

- Rechecked [PR #1](https://github.com/jeresaf/mukyakazze/pull/1) at `9b66194` against `707645c`. All 20 push and 20 pull request workflows succeeded. Independent review remains outstanding. Keep the incremental withdrawal test at `7b77b95` separate until integration.
- [Permission and reconciliation source](https://github.com/jeresaf/mukyakazze/commit/a058c7bbf3d425f7fef95842875c55bb272683c7) passed 18/20 push workflows, including [publication tests](https://github.com/jeresaf/mukyakazze/actions/runs/49317192811/job/151750321727). [Offsite rehearsal](https://github.com/jeresaf/mukyakazze/actions/runs/49317192670/job/151750320615) stopped on a Microsoft repository HTTP 403 before installing age and rclone. Limit both APT commands to the runner's Ubuntu sources and require successful refresh. Four recovery unit tests and three simulated installation paths passed locally. Actual hosted installation and restore remain unverified.
- [Reliability](https://github.com/jeresaf/mukyakazze/actions/runs/49317193031/job/151750320988) missed publication mixed date filter (505.83 ms), mixed report (514.18 ms) and endurance report (533.02 ms) at p95. Keep 500 ms. Optional worker layout and quota replay skipped. The candidate checks up to 5,001 scoped records under the existing shared lock before grouping without a self-join. An alternating PostgreSQL comparison on 50,000 additional synthetic occurrences with repeated dimensions returned identical grouped rows. Median for 4,004 matching rows fell from 15.004 to 9.950 ms across 30 measured pairs. This measures only the grouping operation including the new count probe.
- Corrected a new test's dictionary access after its first failure. All 21 report, lock and date tests and both dedicated publishing permission tests then passed locally. Next compare exact-source hosted results, investigate date-filter latency separately and retain both full hours. In parallel prepare staff accessibility and workbook acceptance using synthetic cases. No controlled host, target, owner or release gate closed.

### 20 December 2026 — operational workbook reconciliation

- [8f69221](https://github.com/jeresaf/mukyakazze/commit/8f69221441b780b6a25d897697369f64488380d3) passed [installation and immutable offsite rehearsal](https://github.com/jeresaf/mukyakazze/actions/runs/50639149511/job/156255152483). Interim push inventory at branch separation was 14 successful workflows and six in progress. [Reliability](https://github.com/jeresaf/mukyakazze/actions/runs/50639149505) control, capacity and attribution passed. Optional quota replay and layout comparison skipped. Endurance and paired measurements remain unqualified at this checkpoint.
- Isolated the Excel change on `codex/report-export-reconciliation` to preserve the running qualification. Removed repeated worksheet scans by setting literal string types before append. Three local builds per version using 5,000 synthetic venue groups took 1.684, 1.907 and 1.471 seconds before and 0.139, 0.098 and 0.157 seconds after. All workbooks were reopened to check every label and numeric count. This comparison excludes HTTP, database reads and concurrent load.
- 29 PostgreSQL-backed suite tests passed across reports, locking, publication dates and editorial workbooks. New cases compare repeated verification cycles, incomplete submissions, returns, rejections and cohort exclusions against known API and Excel totals for both roles. They check staff visibility, private reasons, literal formulas and error labels, control character cleaning, filters and all 5,000 venue groups.
- Next verify hosted results on both sources and reconcile before integration. Staff reconciliation, accessibility walkthroughs and independent acceptance remain open. Paid disclosure counts remain distinct from deferred payment accounting.

### 20 December 2026 — publication load follow-up

[8f69221 baseline trial 1](https://github.com/jeresaf/mukyakazze/actions/runs/50639149708/job/156255153014) failed the 500 ms reporting p95 budget in publication mixed (544.76 ms, 180/180 HTTP 200) and publication endurance (523.36 ms, 351/351 HTTP 200). Trials 2 and 3 passed. [Trial 1 artifact](https://github.com/jeresaf/mukyakazze/actions/runs/50639149708/artifacts/17370499600) has GitHub-reported ZIP SHA-256 `f11cfcdead0eda17e489b2779cf5cb431132fde788055bf2939baf9fca5ac25d`. Compare against the current 7bc19f4 repetitions. Profile query time, writer contention and worker wait separately before selecting a change. The timed endpoint returns JSON, so the Excel optimization cannot resolve this miss. Preserve scoped access, all locks, workload shape and budgets.

### 20 December 2026 — FR-10 authenticated requests

- At 18:00 EAT [PR #1](https://github.com/jeresaf/mukyakazze/pull/1) remained open on `9b66194` against `707645c`, with 20 successful workflows per event and no independent review. Keep [withdrawal recovery](https://github.com/jeresaf/mukyakazze/commit/7b77b958eb112deb5a52f32648c24a632fed3648) separate until integration. Its 17/20 historical result remains recorded above.
- `8f69221` finished 19/20. The failed baseline above stands. [Offsite recovery](https://github.com/jeresaf/mukyakazze/actions/runs/50639149511/job/156255152483) and both paired jobs passed. [07ER](https://github.com/jeresaf/mukyakazze/actions/runs/50639149511/job/156255152793) candidate endurance report p95 was 378.05 and 367.61 ms. [15-minute trial](https://github.com/jeresaf/mukyakazze/actions/runs/50639149505/job/156255152642) publication mixed date filter/report were 325.02/361.52 ms and endurance 343.51/393.13 ms.
- Parent [7bc19f4](https://github.com/jeresaf/mukyakazze/commit/7bc19f4b6834a5accafd4309420967f4a9e6c123) had 18/20 successful at inspection. [All three baseline trials](https://github.com/jeresaf/mukyakazze/actions/runs/50639633233) passed along with [offsite recovery](https://github.com/jeresaf/mukyakazze/actions/runs/50639633133/job/156256677500). [07ER](https://github.com/jeresaf/mukyakazze/actions/runs/50639633133/job/156256677634) and [15-minute reliability](https://github.com/jeresaf/mukyakazze/actions/runs/50639633135/job/156256677350) were pending. Both branches skipped optional layout and quota replay. Their push matrices omit both 60-minute runs and backup overlap. Verify those separately after reviewed integration. No threshold change.
- Extended the isolated publishing suite to exercise authenticated, CSRF-checked event and magazine approvals during direct and group grant removal. The competing session sees a busy response, the writer sees a denial, and rollback restores the expected source conflict. Added checks for session deletion, replaced step-up and expired step-up after authentication. All ten tests passed locally with enforced MFA settings on disposable PostgreSQL after correcting a fixture session update error. These tests seed session state and use missing revisions to exercise denial paths. Genuine approval and release, controlled Linux, staff accessibility and target sign-off still require separate evidence.
