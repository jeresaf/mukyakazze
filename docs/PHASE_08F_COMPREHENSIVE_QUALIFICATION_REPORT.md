# Phase 08F comprehensive synthetic platform qualification report

Qualification started from `9efe7d014c41be460a0b6af6c9ce26aa7de781f1` on `codex/phase-05-admin-production`. The original 08E-B delivery `78cbe4bfcf9590d94ab5171d5b362e5252b4cf41` remains in history. All runs below are push runs on the starting candidate. The Phase 08F hosted run uses Node 22.22.0, locked npm dependencies, Chromium and the workflow's private network namespace. Its synthetic fixture is generated through the staff forms, including the synthetic event and the invented one-page PDF. [Qualification plan](PHASE_08F_COMPREHENSIVE_QUALIFICATION_PLAN.md) · [Earlier delivery evidence](PHASE_08E_B_SYNTHETIC_MAGAZINE_DELIVERY.md)

## Starting candidate hosted evidence

| Workflow | Run | Attempt | Conclusion at capture | Job IDs and recorded conclusions |
| --- | --- | ---: | --- | --- |
| browser-qualification | [48040061976](https://github.com/jeresaf/mukyakazze/actions/runs/48040061976) | 1 | success | 147386738721 success, 147386739490 success |
| dependency-audit | [48040062039](https://github.com/jeresaf/mukyakazze/actions/runs/48040062039) | 1 | success | 147386738724 success, 147386739305 success |
| disaster-recovery-qualification | [48040062277](https://github.com/jeresaf/mukyakazze/actions/runs/48040062277) | 1 | in_progress | 147386739880 in_progress, 147386740379 success, 147386740555 success |
| encrypted-backup-qualification | [48040062264](https://github.com/jeresaf/mukyakazze/actions/runs/48040062264) | 1 | success | 147386739293 success |
| infrastructure-qualification | [48040062108](https://github.com/jeresaf/mukyakazze/actions/runs/48040062108) | 1 | success | 147386740442 success, 147386740894 success |
| integrated-publication-qualification | [48040062068](https://github.com/jeresaf/mukyakazze/actions/runs/48040062068) | 1 | success | 147386739158 success |
| magazine-end-to-end-qualification | [48040062218](https://github.com/jeresaf/mukyakazze/actions/runs/48040062218) | 1 | success | 147386739148 success |
| magazine-export-qualification | [48040062438](https://github.com/jeresaf/mukyakazze/actions/runs/48040062438) | 1 | success | 147386740151 success |
| operational-reliability | [48040061983](https://github.com/jeresaf/mukyakazze/actions/runs/48040061983) | 1 | in_progress | 147386738616 in_progress, 147386738969 success, 147386739049 in_progress, 147386739118 success, 147386739129 in_progress, 147386739189 in_progress, 147386739204 success, 147386739234 in_progress, 147386739251 success, 147386739281 success, 147386739307 in_progress, 147386739338 in_progress, 147386739355 success |
| performance-qualification | [48040061591](https://github.com/jeresaf/mukyakazze/actions/runs/48040061591) | 1 | failure | 147386737669 failure, 147386738039 success, 147386738187 success |
| phase01 | [48040061958](https://github.com/jeresaf/mukyakazze/actions/runs/48040061958) | 1 | success | 147386738715 success, 147386739127 success |
| production-candidate | [48040062175](https://github.com/jeresaf/mukyakazze/actions/runs/48040062175) | 1 | success | 147386738776 success |
| public-connector-qualification | [48040063340](https://github.com/jeresaf/mukyakazze/actions/runs/48040063340) | 1 | success | 147386743577 success |
| public-magazine-qualification | [48040061814](https://github.com/jeresaf/mukyakazze/actions/runs/48040061814) | 1 | success | 147386738311 success |
| public-prototype-qualification | [48040061964](https://github.com/jeresaf/mukyakazze/actions/runs/48040061964) | 1 | success | 147386738397 success |
| recovery-qualification | [48040062054](https://github.com/jeresaf/mukyakazze/actions/runs/48040062054) | 1 | success | 147386738681 success |
| release-evidence-qualification | [48040062148](https://github.com/jeresaf/mukyakazze/actions/runs/48040062148) | 1 | success | 147386739985 success |
| renderer-job-qualification | [48040061986](https://github.com/jeresaf/mukyakazze/actions/runs/48040061986) | 1 | success | 147386738237 success |

The starting candidate's administrative baseline failed repetition 1 of 3. Its scale listing p95 was **530.17 ms**. Other misses included date filtering at **512.48 ms**, listing at **531.17 ms**, and reporting at **541.10 ms** and **517.26 ms**, all against 500 ms. The failed job logged CPU PSI some avg10 up to at least 12.73%, I/O PSI some avg10 at 10.02% in one sample and memory PSI some avg10 of 0.00% in the sampled records. These snapshots show pressure and coexist with the misses. They do not establish causation. The original delivery's performance failure remains separately visible, and the existing thresholds and workflows are preserved. [Starting candidate failure](https://github.com/jeresaf/mukyakazze/actions/runs/48040061591/job/147386737669) · [Original 08E-B failure](https://github.com/jeresaf/mukyakazze/actions/runs/48038956473) · [Historical failures](PHASE_07E_R_REMEDIATION.md#preserved-performance-failures)

## Requirements traceability

The first expanded browser run on `72b43a59d9ddfdee450eddd638b6d309b7214469` timed out before verification. The verifier form had loaded before event registration. The follow-up refreshes each staff view after the upstream state change and adds bounded Playwright action and navigation timeouts. [First expanded browser run](https://github.com/jeresaf/mukyakazze/actions/runs/48043031530)

PASS denotes executed evidence on the stated candidate or a reviewed control where noted. Evidence awaiting a new run stays NOT EXECUTED on the new candidate. BLOCKED identifies an external prerequisite.

| Requirement | Classification | Evidence and scope |
| --- | --- | --- |
| A. Exact baseline, 18 workflows and preserved history | PASS | Run and attempt inventory above. The disaster-recovery and reliability jobs marked in progress had no conclusion at capture. |
| A. Administrative thresholds | FAIL | Original thresholds retained. The named administrative workload misses remain open. |
| B. Staff and public event lifecycle, discovery and guarded media | PASS | Starting candidate integrated browser and public prototype. Synthetic staff and disposable public records. |
| B. Magazine lifecycle, reading, guarded PDF, replacement and withdrawal | PASS | Starting candidate magazine browser and focused suite. |
| B/C. Linked event visibility, paired suspension and stream independence | NOT EXECUTED | Extended combined hosted lifecycle exercises both streams with separate authority and recovery anchors. |
| C. Authentication, role and audience separation | PASS | Review of staff and both synthetic authorities plus the integrated and focused suites. The magazine authority binds public approval to the edition revision and authorizer generation. |
| C. Origin, CSRF and session revocation after body receipt | NOT EXECUTED | Staff flow now rechecks the current session and authorization generation after reading a POST body. The hosted lane adds origin and token denial checks. |
| C. Transactional decisions, signed transport, replay and expiry | PASS | Starting candidate connector and focused tests cover outbox atomicity, ordered authenticated operations, duplicates, conflicting messages and monotonic fencing. |
| C. Revision-bound derivatives, integrity, privacy, rate and concurrency bounds | PASS | Starting candidate browser, connector and focused magazine checks cover guard checks, content hash, cancellation and limiting. Public readers consume projections and guarded derivative files. |
| D. Automated responsive and accessibility coverage | NOT EXECUTED | Hosted lane covers a six-width by eight-route matrix, axe on each representative rendered surface, keyboard, navigation, text spacing and reduced motion. |
| D. Desktop/mobile assistive technology and real accessible PDF | BLOCKED | Requires actual device and assistive-technology sessions and separately approved PDF bytes. The synthetic PDF carries no accessibility qualification. |
| E. Combined browser/download workload, availability and withdrawal | NOT EXECUTED | Hosted lane collects a 48-response mixed sample, PDF hashes, publication lag, freshness and host CPU/memory. These are synthetic smoke measurements. |
| E. Production capacity and throughput | BLOCKED | Requires representative workload, owner-approved objectives and target deployment equipment. |
| F. Replay, missed ACK, clock correction, boot fencing and old event projection | PASS | Starting candidate integrated and connector suites. Clock/boot changes are simulated. |
| F. Missing anchors in either stream, damaged PDF and pre-withdrawal magazine restore | NOT EXECUTED | Extended hosted lane runs against disposable stores. The event-only launcher still requires event recovery evidence. |
| F. Operational rollback and restore at production scale | BLOCKED | Requires qualified target topology, retained-data authorization and operational recovery objectives. |
| G. Real Phase 06 engine readiness | PASS | Readiness steps below. Operational records and private custody artifacts remain excluded from this qualification. |
| H. Final exact-SHA hosted acceptance | NOT EXECUTED | Results are recorded against the pushed qualification candidate. |

## Trust boundary review

The staff server checks local Host and POST Origin, uses expiring role sessions and verifies CSRF at the command boundary. The POST session is rechecked after body receipt. The source authorities independently validate current roles, publication evidence and allowed transitions under database transactions. The magazine authority has its own audit trail, publication state and derivative manifest. Phase 06 named-recipient grants have no entry point into that authority.

Each transport stream has its own key, signed batches, sequence chain, acknowledgement and recovery anchor. The reader compares the projection and trusted watermark and enforces the 30-second signed wall-clock and boot-bound monotonic deadline. The combined launcher can now keep a healthy reader available when the other recovery anchor is missing. The affected ingestion rejects further writes while the anchor is missing. An actual common transport, server, clock platform or shared staff identity failure still belongs to the shared failure domain. Current fixture process ownership is a synthetic local restriction. Production identity, permissions and networking need separate qualification.

Guarded PDF access checks the active revision, verifies bounded bytes and type, and releases admission on completion or cancellation. Existing rate, concurrency, integrity and cache controls retain their original limits. The representative workload intentionally uses one concurrent PDF per wave and does not establish target serving capacity.

## Owner-operated accessibility checklist

1. On desktop, test keyboard-only and one screen reader such as NVDA with Firefox or VoiceOver with Safari. On mobile, use VoiceOver with Safari or TalkBack with Chrome. Record device, OS, browser and assistive technology versions.
2. Navigate from the home skip link through events, category/search filters, the calendar, event details, magazine details, table of contents and reading. Verify visible focus, order, menu open/close and focus return.
3. Confirm headings, landmarks, language, link names, alternatives, table or calendar structure and status messages in the screen reader. Read an entire representative edition and check headings and paragraph order.
4. Repeat at browser zoom, narrow reflow and increased text spacing. Check reduced motion and test empty, withdrawn and temporarily unavailable states.
5. Test any real PDF independently for tags, language, title, reading order, alternatives and keyboard operation against the approved PDF policy. Log findings, severity and retest dates. Manual acceptance remains outstanding.

## Future authorized Phase 06 connector

1. Define a reviewed publication-purpose export in the private service. Bind the immutable issue revision, approved editorial input, custody inventory and exact candidate content to an independent public decision. Keep named-audience decisions separate.
2. Map approved fields into the existing public schema. Sanitize and reverify derivative bytes, classify privacy and rights dependencies, and stage in a scoped delivery store. Project only reviewed identifiers and hashes.
3. Persist the explicit lifecycle decision and ordered outbox atomically. Carry role changes, source withdrawal, rights invalidation and artifact replacement through revocations. Reconcile through a separate trusted anchor on restore.
4. Qualify using disposable real-engine-generated test artifacts before considering real records. Exercise mismatched inventory, stale authority, cross-audience denial, checksum and private canaries, browser accessibility, recovery and workload. Require separately approved operational scope before connecting real records or custody.

## Readiness and decisions

Synthetic qualification provides scoped evidence for the development platform. Before production, obtain owner decisions on audience, publication cadence, rights, privacy, accessibility policy, retention, capacity, incident coverage and recovery objectives. Keep Q05, applicable Q06/Q07 production requirements and Phase 07F open. The retained dashboard, PostgreSQL database, publication records, credentials and recovery anchors are outside the test lifecycle. External publication, retained migrations, a default-branch merge and production deployment are outside scope.
