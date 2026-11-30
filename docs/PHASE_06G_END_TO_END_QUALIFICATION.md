# Phase 06G end-to-end magazine qualification

The starting point is Phase 06F commit `427ee5f37a35ee9713b1f71e309d36cec4aeb0bb`. Phase 06G exercises synthetic development fixtures on disposable infrastructure. Owner decisions, representative editorial content, staff acceptance, approved recovery targets and production controls remain subject to Q05. [SRS](SRS.md) · [Permissions](PERMISSIONS.md) · [Q05](PHASE_05C3_RELEASE_EVIDENCE.md)

## Qualification architecture

The GitHub workflow builds application and renderer images from `git archive HEAD`. PostgreSQL, the web app and the admin frontend run in an isolated Compose project. A separate nonroot host dispatcher claims jobs and launches the pinned renderer image with the existing network and resource restrictions. The web container has a read-only custody mount, no Docker CLI and no Docker socket. The simulated receipt routes are available only under the disposable DEBUG configuration.

Playwright uses six independent browser contexts and real account sessions. UI actions cover Excel preview and commit, approved compilation, candidate rendering, publication preparation and recipient downloads. Scoped Playwright HTTP calls exercise the remaining business mutations with the same real cookies and CSRF contracts. The scenario does not install a network route or intercept a business response. A separate verifier reads PostgreSQL, validates custody and compares downloaded byte lengths and SHA-256 digests with the immutable manifest.

The recovery drill takes an age-encrypted PostgreSQL and custody snapshot after the second edition is released. It applies post-snapshot withdrawal, recipient revocation, editorial change and session invalidation to the source. A fresh database and custody root simulate an activation interruption, then resume from the authenticated archive. The restored edition remains quarantined. The drill replays the synthetic changes and checks denial of delivery, preservation of hashes and history, and session invalidation. Approved RPO and RTO remain an owner decision.

## Requirements traceability

PASS denotes an automatically checked synthetic criterion. A workflow exit failure supersedes a PASS classification for its checks. PARTIAL denotes a remaining gap listed in the row. BLOCKED denotes an owner, staff or target-infrastructure dependency. The workflow for the exact candidate SHA is the run record.

| Brief | Coverage and evidence | Classification |
|---|---|---|
| 1–4 | SRS FR-01, FR-04–FR-12; Phase 06A–06F contracts, models and permissions; this matrix; keyboard focus and confirmation handling in the publication workspace | PASS |
| 5–7 | Phase 06G Playwright with real PostgreSQL, nginx/Django, six sessions and separate Docker dispatcher | PASS |
| 8–11 | Workbook commit, occurrence verification, fresh editorial approval, compilation, revision and attempt binding, verified delivery and database reconciliation in `acceptance.json` | PASS |
| 12 | Existing focused browser job and all 13 browser scenarios retained | PASS |
| 13–16 | Synthetic Unicode, varied categories, 640×960 and 780×220 artwork, optional prices and sponsor omitted, and 5/6/7/58 pages. The existing roster and teaser caps bound the composed layout at 58 pages. PDF dimensions, PNG dimensions and text are checked automatically. Human review of clarity, orientation and typography remains open. | PARTIAL |
| 17–18 | Repeated fixed fixture PNGs compared against a run reference. Layout and overflow geometry, nonblank pages and decode checks run automatically. Cross-environment golden comparison and general overlap detection remain open. | PARTIAL |
| 19–20 | Synthetic workbook and generated illustrations only. Staff editorial and representative visual acceptance are recorded separately. | PASS |
| 21–23 | Real role boundaries and cross-account and cross-issue denial. Editorial self-approval, stale versions and account/authorizer changes across Playwright and PostgreSQL suites. | PASS |
| 24–27 | CSRF, malformed payloads, traversal, substitution, cache headers, disabled simulation, isolated renderer and 20 denied runtime SQL operations across dedicated and retained jobs | PASS |
| 28 | Parallel render, authorize, release and grant tests plus custody hold/expiry/deletion fencing. Compound multisystem concurrency is covered by the endurance profile. | PASS |
| 29–30 | Idempotency replay, duplicate authorization/grant prevention, interrupted jobs and stale attempt fences in gateway and publication suites | PASS |
| 31–33 | Real corrected edition uses a new approved revision, dispatcher attempt and independent decision. Prior receipt stops working. Publication references block deletion. | PASS |
| 34 | Bounded queue, renderer resource limits and custody capacity failures in existing focused tests. Infrastructure-level disk exhaustion drill remains open. | PARTIAL |
| 35–38 | Real coordinated encrypted snapshot, separate restored database/root, copied sessions cleared, quarantine, and post-snapshot changes in `recovery.json` | PASS |
| 39–42 | Incomplete reconciliation denied, trusted synthetic journal replayed, verified bytes/history retained. Corruption, missing bytes and interruption tested. Timing recorded for these fixtures. | PASS |
| 43–45 | Keyboard confirmation, Escape and focus restoration, labelled actions, narrow viewport, download progress and recovery messages. Systematic contrast, screen reader and broader mobile qualification remain open. | PARTIAL |
| 46 | Staff accessibility and editorial UAT require representative users and fixtures. | BLOCKED |
| 47 | Real browser Excel import plus retained workbook export/dashboard, browser and backend regression suites | PASS |
| 48–50 | Three original independent repetitions, original 24-second shared workload, and 120-second 24-wave simulated publication endurance on one scale runner | PASS |
| 51 | Endurance verifies smallest and largest produced files. A focused gateway check delivers exactly 64 MiB and rejects one byte over. Sustained transfers at that policy ceiling remain open. | PARTIAL |
| 52–53 | p50/p95/p99, successful status counts, throughput, queue and render duration, SQL and connection timing, PostgreSQL waits, runner CPU/memory and custody filesystem space. Historical root cause remains unresolved. | PARTIAL |
| 54 | Provisional objectives below require measured candidate evidence and owner approval. | PARTIAL |
| 55–57 | Original profiles and budgets retained. Counted commits and audit events, delivery digests and run-specific evidence retained on pass/fail. | PASS |
| 58–61 | Locked clean installation, retained editorial upgrades, historical migrations, HTTPS/runtime ACLs, transport and Q05 regressions | PASS |
| 62 | Frozen source and actual local renderer image ID retained. Base tag provenance, signed image distribution and target supply-chain qualification remain open. | PARTIAL |
| 63–68 | Added full-stack workflow, retained existing workflows, committed runbook, per-run sanitized JSON/reference images and this classification | PASS |
| 69 | Development and owner/operations prerequisites listed below. | PASS |
| K | Explicit staging and development-branch push. Build contexts use Git-tracked sources. Final delivery verifies all workflows against the exact SHA. | PASS |

## Visual and operational measurement

The fixed-page suite measures PDF and PNG dimensions against 810×1012.5 pt with a 0.6 pt PDF tolerance and exact 1080×1350 px PNGs. Text extraction checks page content and the controlled-edition footer. Every PNG must have a channel range of at least 100 and coarse standard deviation of at least 10. Two runs of the fixed five-page fixture compare normalized RGB pixels with a maximum mean channel delta of 0.1 and at most 0.2% changed pixels per channel. A 500-event, 30-teaser bundle exercises the 58-page content ceiling under the renderer's 60-page resource gate. A 501-event bundle must fail closed. The synthetic references and machine-readable results accompany the workflow run. Staff review alignment, legibility, image crops, and accessible appearance.

Performance keeps the 50,000-occurrence, 50-session profiles and original administrative latency budgets. The extra endurance segment runs 24 waves at five-second intervals (120 seconds, 50 concurrent sessions per wave). Its mix combines list, date filter and report reads, draft creation, approved compilation, custody inventory and verified downloads. Two normal candidate renders run during the existing burst; a corrected publication runs during endurance with real render, registration, authorization, release and audited grants. Downloads alternate between the smallest and largest files of that edition. Reports record actual file sizes, p50/p95/p99, committed write and delivery counts, and capacity diagnostics. [Performance baseline and historical misses](PHASE_06F_MAGAZINE_PUBLICATION.md)

The first 06G candidate recorded listing p95 of 326.45, 546.48 and 338.29 ms across its three repetitions. On the miss, listing SQL p95 was 135.53 ms and time outside WSGI reached 472.77 ms p95. The same four unloaded listing plans ran in about 6 ms in total, and the listing opened no new database connections during measurement. CPU pressure, SQL time and time outside WSGI increased. The evidence warrants tracing scheduling and server queueing separately, and the cause remains open. The first endurance fixture reused accounts whose burst downloads had already used their rolling allowance. The corrected fixture uses four other sessions from the same cohort, with the existing limits intact. Subsequent reports include per-request time to first byte, body-read time and correlated timings for the slowest requests. [First 06G candidate and all three measurements](https://github.com/jeresaf/mukyakazze/actions/runs/46419606467)

The second candidate completed endurance at 10 requests per second, with 120 committed drafts, 44 verified downloads and 522.52 ms download p95 for 51–149 kB files. Its second original repetition missed listing at 537.06 ms and mixed reporting at 511.83 ms. The slowest listing spent about 529 ms outside WSGI before headers and 28 ms in WSGI, including 15 ms in SQL. The next candidate recorded a 530.85 ms date-filter miss. These observations point to scheduling or admission delay as a contributor. The instrumentation still needs finer attribution across the runner, Gunicorn and PostgreSQL. [Second candidate measurements](https://github.com/jeresaf/mukyakazze/actions/runs/46420987306) · [Third candidate measurements](https://github.com/jeresaf/mukyakazze/actions/runs/46421762985)

For planning, use **p95 under one second** for simulated downloads of comparable synthetic files at 50 sessions, and **60 seconds from claim through custody registration** for a typical five-to-seven-page candidate. These are provisional investigation thresholds pending owner approval and representative measurements. Queue delay is tracked separately. Larger or policy-maximum artifacts, production traffic shape, and target storage performance require additional evidence.

## Operating procedure and evidence

Open **End-to-end magazine qualification** for the exact SHA and download the Phase 06G artifact. `acceptance.json` records independent state verification, edition identifiers by revision, file SHA-256 and pinned image ID. `visual.json` records image checks and renderer limits. `recovery.json` records recovery times and outcomes. Inspect **Admin performance baseline** for all repetitions and the new endurance measurements. Companion suites retain their own logs. Investigate a failed run using its preserved evidence before qualifying a changed commit.

The shell harness runs on a disposable Linux GitHub runner, with PostgreSQL bound to loopback and the UI at `http://127.0.0.1:8080`. A cleanup handler captures service diagnostics on failure, stops the dispatcher and tears down its isolated Compose project and volumes. Use the custody runbook for isolated restore, failed attempts, and reconciliation. Historical migration files are preserved. Recovery from an incompatible deployment should use the matching software and coordinated archive in an isolated environment. [Custody operations and recovery](PHASE_06E4_ARTIFACT_CUSTODY.md)

The initial harness failed before browser startup. Service diagnostics on the next candidate showed that the archive extraction inherited the private fixture umask, making application source unreadable by the nonroot web user. The candidate now keeps the temporary root private and preserves readable modes only for the source copied into the application image. [Initial startup failure](https://github.com/jeresaf/mukyakazze/actions/runs/46419606538) · [Permission diagnostics](https://github.com/jeresaf/mukyakazze/actions/runs/46420989672)

The first browser run that reached rendering failed the representative edition. A local synthetic Chromium reproduction measured the Full Week page at 1524 CSS pixels high against the 1350-pixel limit. The Full Week layout now uses compact spacing, preserves every listing field and hides empty descriptions. The qualification retains the original workbook and verifies the fixed page count. The original oversized-content rejection remains an explicit gate. [Browser-to-dispatcher failure](https://github.com/jeresaf/mukyakazze/actions/runs/46421763275)

A later browser run completed both isolated renders and exposed an ambiguous candidate selection during correction. Registration in the workspace now requires the candidate's revision and decision to match the approved binding. The browser verifies the exact attempt and custody ID submitted by the selection. Maximum-volume continuation headings use a fixed smaller title size so the 58-page fixture preserves all rows at the required dimensions. [Correction workflow evidence](https://github.com/jeresaf/mukyakazze/actions/runs/46423537971)

The next successful browser flow finished both releases and all four downloads. Its follow-up verifier initially expected the superseded job to remain succeeded after its custody withdrawal. The verifier now requires the original successful render audit, the later administrative withdrawal audit and the resulting expired job and withdrawn custody state. It continues to verify the retained bytes. [Genuine browser run and verifier diagnostics](https://github.com/jeresaf/mukyakazze/actions/runs/46426211489)

## Phase 07 boundary

Development can extend representative visual fixtures, qualify 64 MiB transfers, instrument latency tails by operation, and integrate keyboard, contrast and screen-reader checks. Owners still need to approve release scope, media rights and privacy evidence, service objectives, retention and capacity policy, RPO/RTO, roles, MFA and release authority. Staff need to complete editorial and accessibility UAT. The target stack needs pinned and signed deployment provenance, infrastructure and TLS verification, real backup recovery, and sustained workload evidence. The hosted result applies to synthetic development qualification.
