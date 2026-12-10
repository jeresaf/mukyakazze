# Phase 09E-R administrative performance closure

Phase 09E remains open. The verified control is `1dcc53dfe2e82f88de5e5eb2cce3a1a9577abcee` on `codex/phase-05-admin-production`. The remediation candidate adds measurement and changes one private receipt query. Worker settings, reporting predicates, advisory locks and mandatory workload gates retain their existing configuration. The genuine eleven-lane workload and the isolated PostgreSQL, custody and dual-anchor recovery rehearsal passed on the control. [Exact control checks](https://github.com/jeresaf/mukyakazze/commit/1dcc53dfe2e82f88de5e5eb2cce3a1a9577abcee/checks) · [Phase 09E evidence](PHASE_09E_COMPREHENSIVE_REAL_ENGINE_QUALIFICATION.md)

## Baseline failures

Scale repetition 2 failed at the original 500 ms p95 budget. Each column is a separate request distribution. Request-level measurements must be paired before estimating a residual.

| Cohort and route | Wall p95 ms | Before headers outside WSGI p95 ms | WSGI p95 ms | SQL wrapper p95 ms |
| --- | ---: | ---: | ---: | ---: |
| Baseline listing | 551.94 | 500.95 | 208.60 | 144.12 |
| Baseline date filter | 544.31 | 473.10 | 197.10 | 120.17 |
| Mixed statistics | 581.27 | 539.93 | 108.20 | 87.76 |
| Mixed listing | 541.89 | 495.45 | 157.29 | 93.61 |
| Mixed search | 517.78 | 481.50 | 138.08 | 99.27 |
| Mixed date filter | 503.88 | 467.99 | 149.44 | 77.41 |
| Mixed report | 552.71 | 428.90 | 267.13 | 244.61 |

Scale job `149245804373`, artifact `16419545340`, has ZIP SHA-256 `04f8ae877595334e02d3c10cb08821c16f6cd58b33322feb30c1762dbbacde56`. The locally reconstructed JSON has SHA-256 `80bbd7e7c377f9197769eccdedb2745bdfe95aec24287370c35f95cf87fdf4f1`. Connection p95 ranged from 20.45 to 26.05 ms in these cohorts. The scale lane did not instrument Gunicorn handoff or the time before socket acceptance. The outside-WSGI observations cannot assign the delay to either component. [Scale job](https://github.com/jeresaf/mukyakazze/actions/runs/48572988413/job/149245804373) · [Original archive](https://github.com/jeresaf/mukyakazze/actions/runs/48572988413/artifacts/16419545340)

The control's 15-minute job `149245800042` failed burst reporting at 519.49 ms and sustained date filtering and reporting at 506.86 and 565.10 ms. ZIP SHA-256 `a793771ff584d878ffb9b23fbe212b7f37332e64431b118feb81acdb31ef5c61`. The raw diagnostic JSON remains local. Both one-hour jobs were running when the candidate was prepared. [Reliability jobs](https://github.com/jeresaf/mukyakazze/actions/runs/48572988280) · [Original 15-minute archive](https://github.com/jeresaf/mukyakazze/actions/runs/48572988280/artifacts/16421267240)

## Request and database attribution

The fixture records client connection selection, newly established connections and reuse, request sends, time to headers and response body reads on the same request. The HTTPS connect interval includes TLS negotiation. The loopback proxy supplies its own forwarding and upstream time-to-headers intervals. Gunicorn records executor enqueue, thread entry and the interval from thread entry to WSGI. The overlapping intervals are reported independently. Kernel socket-accept timing and scheduler residency remain unmeasured. CPU and involuntary context-switch observations describe activity during WSGI and do not identify the cause of individual pre-WSGI delays.

The indexed report predicate and grouped counts remain in use. Matched plans found equivalent grouped results and less database work with the bounded outer date predicate. Matched worker and renderer arms turn on the existing advisory-lock instrumentation and retain SQL execution-wrapper, ORM evaluation and WSGI timing. The SQL wrapper includes client-observed waits. ORM evaluation includes result fetching and conversion, and the remainder includes application work and serialization. No index, report cache or transaction change was warranted by the available measurements. [Matched report plans](PHASE_09E_COMPREHENSIVE_REAL_ENGINE_QUALIFICATION.md#query-and-contention-analysis)

The qualified private PDF lane observed up to 104 queries. The receipt fixture now records count by the first matching SQL table family, with no statement text or parameters in evidence. The pre-transfer reservation and transactional delivery check each authorize the recipient. The latter rechecks current approval and custody binding under lock. Exact bytes are verified before the response. The remediation combines recipient and global quota counts within the existing advisory transaction with one filtered aggregate. Existing regression coverage checks both limits, receipt scoping and revocation. The stage breakdown and the amount of end-to-end improvement require hosted observation. [Private workload baseline](https://github.com/jeresaf/mukyakazze/actions/runs/48572988322/artifacts/16418237424)

## Matched experiments and selection

Prior four-by-four, eight-by-two distribution, bounded admission and dedicated-worker arms demonstrated local queue asymmetry. Bounded admission reduced some publication delays and worsened ordinary mixed reporting in both trial orders. Eight-by-two increased peak worker memory and mixed publication reporting in the first matched experiment. Both dedicated transfer splits worsened reporting in the longer publication arms. The controlled Linux qualification also requires its documented environment. The four-by-four shared layout remains the control. [Phase 07E-R findings](PHASE_07E_R_REMEDIATION.md#attribution-and-controlled-comparisons) · [Phase 07E-R2 matched comparisons](PHASE_07E_R2_PERFORMANCE_CLOSURE.md#matched-results) · [Controlled Linux prerequisites](PHASE_07E_R3_CONTROLLED_LINUX_QUALIFICATION.md)

The existing comparisons alternate control, alternative, alternative and control on the same hosted allocation with a fresh migration and deterministic fixture per trial. The renderer comparison uses the same four-by-four workers, 50,000 occurrences, 50 sessions, fixed cohort and loopback HTTPS proxy with persistent connections in all four arms. The idle arm completes the two renders before timed publication waves. The active arm schedules renders with the waves and requires observed overlap for each Docker container. The artifact records request intervals, Docker timestamps, results, actual per-route overlap, resource checks, queue and SQL observations, and downstream and upstream connection reuse. The measured windows also include different render-worker preparation and completion activity. The short comparison cannot establish capacity or full-hour reproducibility.

The diagnostic comparisons and mandatory workloads remain separate. The original three independent scale repetitions, 120-second control, 15-minute workload, two independent one-hour workloads and backup overlap remain in the existing hosted workflows, with 50,000 occurrences, 50 clients, applicable 500 ms read/report and 1,000 ms write budgets, and original transfer and correctness assertions. No successor worker configuration has been selected. Candidate comparison and mandatory outcomes require the exact candidate's hosted artifacts.

Phase 09F is gated by administrative performance. Controlled Linux, staff and accessibility acceptance, Q05, applicable Q06/Q07, Q08 and Phase 07F remain open.
