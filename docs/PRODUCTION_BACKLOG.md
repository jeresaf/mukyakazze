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

### Both publication streams under interruption

The event and magazine receivers now share an interruption test. It verifies the original snapshot remains on disk after an injected transaction failure but cannot be served after a withdrawal advances the trusted record. Reopening the receiver and replaying the old release must preserve denial. Replaying the approved withdrawal twice must leave the snapshot empty. All 12 local wire, recovery and magazine tests passed. This covers disposable projection state only. Target restore, derivative storage and concurrent permission changes remain open.
