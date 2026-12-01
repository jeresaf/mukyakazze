# Phase 07C operational reliability and performance

The qualified input is `2805b3602e906c48f8ce610af6515e5c84f3fe71` from Phase 07B. This phase retains the isolated proxy, web, PostgreSQL, dispatcher, renderer and backup boundaries. It adds a dedicated monitoring host and keeps the 4×4 Gunicorn production envelope. The SRS proposed a 500 ms indexed read p95 and 1 s ordinary write p95. Scale qualification exercises 50 authenticated sessions and 50,000 occurrences. [SRS](SRS.md) · [Phase 07B runbook](PHASE_07B_DEPLOYMENT_INFRASTRUCTURE.md)

## Monitoring architecture and operation

Use the dedicated `deploy/operations/compose.yaml` on an approved Linux host. Import the attested digest references for Prometheus, Grafana and Alertmanager together with the signed backend digest for the read-only aggregate exporter and local receiver. Run `verify-monitoring.py` from the clean reviewed checkout with the commit, release bundle, signed security review and protected Compose environment. Separately apply the target monitor database grant and a verified TLS connection with the dedicated login, CA, PGPASSFILE and `PGSSLMODE=verify-full`. Keep DB telemetry away from application tables and avoid collecting statement text. Review findings for all seven image digests. Preserve the four application image roles in the release inventory and retain the separate monitoring evidence in the same signed manifest.

Provision protected sample and notification directories. `MUK_OPS_SAMPLES_DIR` must allow read access to UID 10001. Assign the receiver's UID 10001 write access only to `MUK_OPS_NOTIFICATIONS_DIR`. Keep `MUK_GRAFANA_PASSWORD_FILE` readable by UID 472 and protect it with host ACLs. Set `MUK_PROMETHEUS_IMAGE`, `MUK_ALERTMANAGER_IMAGE`, `MUK_GRAFANA_IMAGE` and `MUK_OPS_AGENT_IMAGE` to the preloaded digest references. Grafana disables anonymous access and listens on host loopback. Use an approved operator SSH tunnel or private identity gateway. Prometheus, Alertmanager, exporter and receiver have no host-published ports. The monitoring network has no route into application or database networks. The collector holds no Docker socket. Limit Docker log reads to the existing host operator context.

Run each sample producer every 30–60 seconds through the site's service manager. Use `collect-web.sh` for bounded structured edge and backend log ingestion, the verification filesystem and the existing `magazine_health` probe. Inventory is bounded and read-only. For heavily utilized custody, schedule inventory independently at the approved reconciliation cadence and reserve the online sample for queue and physical headroom. Run the worker and backup host node probes against their dedicated scratch or staging partitions. Transport the resulting numeric JSON snapshots through a restricted host file relay using fixed file names and atomic renames. Use distinct sample targets per host when measuring per-host resource pressure. Collect the `https` probe from a separate network vantage point. Run `agent.py database` with the dedicated DB login and `agent.py backup` with the verified backup and restore records. Backup inputs carry the verified backup ID, ciphertext bytes and hash, format, kind and verification timestamp. Restore freshness requires an authority-verified `independent_restore` record with `status=verified`. Missing or stale snapshots become unavailable after 150 seconds. [Phase 07A alert and receipt contracts](PHASE_07A_OPERATIONAL_READINESS.md#monitoring-and-incident-response)

| Dashboard area | Measurements |
|---|---|
| Availability and TLS | Independent liveness, readiness, certificate validity, TCP and TLS durations, first response header and transfer |
| HTTP and scheduling | One-minute throughput and response classes, sampled active workers and waiting connections, worker starts and exits, fixed operation p50/p95/p99 timings |
| PostgreSQL and host | Connections, oldest transaction, commits and rollbacks, lock waits, deadlocks, cache hits and reads, WAL bytes, SQL wrapper time, CPU/memory/IO pressure, available memory and network bytes/drops |
| Rendering and custody | Queue depth and age, active and stale attempts, failures, bounded completion p95, reconciliation integrity, logical/physical usage, free bytes and inodes, scratch and spool headroom |
| Backup and security | Verified backup and restore age, auth response classes, source freshness and independent notification heartbeat |

## Alert catalogue and response

The checked-in rules are engineering thresholds. Owners must review thresholds, routes, staffing and maintenance handling before approving a deployment. The local receiver groups and deduplicates notifications through Alertmanager, records a separate escalation tier, and keeps at most two bounded journal files. It persists alert name, severity, status and receive time. Run `receiver.py PRIVATE_NOTIFICATION_DIR --check-heartbeat 180` from an independent scheduler and route its exit status through approved operator channels. Local notification records are the synthetic delivery destination.

| Alert | Engineering threshold | Severity and first action |
|---|---|---|
| `https_unavailable`, `tls_expiry` | 30 s failed readiness, 14 days to expiry for 1 minute | Critical availability to web on-call. Warning expiry to certificate operator for renewal and trust-chain check. |
| `monitor_silence` | 1 minute scrape or source failure | Critical to monitoring owner. Check independent heartbeat and sample freshness. |
| `queue_age`, `stale_attempt`, `render_failures` | 300 s oldest for 1 minute, one stale attempt, three failures per hour for 1 minute | Warning queues and repeated failures to dispatcher operator. Critical stale attempt requires hold, fence and reconcile. |
| `custody_integrity`, `custody_capacity` | Any mismatch, or 80% physical or logical use for 5 minutes | Critical integrity to custody authority. Hold dispatcher and investigate before reopening. Warning capacity to storage operator to preserve headroom. |
| `backup_freshness`, `restore_drill_age` | Missing/24-hour-old backup for 1 minute, missing/30-day-old restore for 5 minutes | Critical backup freshness and warning restore age to independent backup authority. Verify receipt and investigate transport or restore scheduling. |
| `application_errors`, `sustained_latency` | At least 3 HTTP 5xx and over 2% for 2 minutes, 500 ms p95 header latency for 5 minutes at minimum traffic | Warning to web on-call. Compare request queue, CPU, SQL and proxy times and review readiness. |
| `resource_exhaustion`, `failed_startup`, `database_contention` | 90% block/inode use or below 10% memory headroom for 2 minutes, no workers/failed readiness for 2 minutes, over 3 lock waiters or 60 s oldest transaction for 2 minutes | Capacity and startup critical to host operator. DB contention warning to database operator. Stop admission as needed and follow the approved recovery playbook. |

## Latency evidence and controlled profiles

| Stage | Preserved evidence |
|---|---|
| Phase 06G | Listing p95 546.48 ms. Time outside WSGI 472.77 ms p95. [Original run](https://github.com/jeresaf/mukyakazze/actions/runs/46419606467) |
| Phase 07A | Listing p95 525.50 ms. Pre-header outside WSGI 461.34 ms p95. [Original run](https://github.com/jeresaf/mukyakazze/actions/runs/46437061231) |
| Early Phase 07B | Listing p95 532.39 ms. TCP connection 30.12 ms p95 and pre-header residual 445.75 ms p95. Zero listen drops or overflows. [Failed run](https://github.com/jeresaf/mukyakazze/actions/runs/46561062835) |
| Qualified Phase 07B | Listing maximum p95 343.76 ms. Sustained reporting p95 380.79 ms, 120 writes and 44 verified downloads over 120 seconds. [Passing run](https://github.com/jeresaf/mukyakazze/actions/runs/46562379539) |
| Initial Phase 07C comparison | 4×4 listing p95 was 382.90 ms in the control and 524.44 ms with boundary observation on another runner. In the miss, executor queue p95 was 449.02 ms, TCP connect p95 was 29.61 ms and the remaining per-request pre-header residual p95 was 15.63 ms. This identifies where requests waited in that run. It warrants a thread-count experiment and leaves the underlying contention and instrumentation effect open. [Preserved comparison](https://github.com/jeresaf/mukyakazze/actions/runs/46567922367) |

Use the proxy-generated request ID across Nginx and the backend. Only the fixed proxy peer can supply the backend request ID. A server-generated job reference bridges render submission and dispatcher events. Store request and job correlations only in restricted rotated logs. Authentication, path and account contents, SQL text, cookies and request bodies are excluded. Docker keeps three 10 MiB logs per production service by default, with a bounded nonblocking buffer. The aggregate exporter ignores arbitrary labels and caps its input window. Check missing data and saturation before using a percentile for incident decisions.

Use monotonic clocks for spans within each component and UTC event timestamps only to find related records. The probe distinguishes TCP and TLS. Nginx logs upstream connect, header and response intervals plus total downstream request time. Gunicorn observes the interval from executor submission to worker thread entry. Django observes WSGI headers and SQL time. The client measures time to first header and body read. Some intervals overlap. The Nginx figures begin with the HTTP request and cannot individually time each client's TLS handshake. The remaining gap includes socket accept/read readiness, request parsing, transport and scheduling. Compare per-request spans before subtracting or attributing a tail. Existing query plans, GIN measurements and PostgreSQL wait counters remain in the original evidence. No worker or index change is justified from those observations alone.

The dedicated workflow retains both 4×4 comparison samples with and without executor attribution and a 4×8 comparison, recording the configured variables and CPU affinity. Different hosted runners remain a source of uncertainty. The original three acceptance repetitions and 120-second sustained profile retain their thresholds. The separate 15-minute profile mixes authenticated reads and writes, workbook exports, editorial compilation, genuine rendering, publication decisions and verified downloads. A disposable padded PDF is measured at 64 MiB alongside realistic files. The release-branch workflow runs an independent 60-minute profile on the same exact SHA. The capacity run ramps 50, 75 and 100 distinct sessions through read waves and measures successful responses and the dataset invariant. These results establish synthetic behavior. Retain each attempt's JSON and check its source SHA, workload duration, flags, file sizes, writes, ledger counts and latency budgets before using it. [Operational workflow and retained artifacts](https://github.com/jeresaf/mukyakazze/actions/workflows/operational-reliability.yml)

## Recovery runbooks and provisional objectives

Use the HTTPS fixture's proxy restart, certificate rollback, PostgreSQL restart and backend process recovery evidence. Check restored readiness, restricted authentication and expected records before admitting traffic. The monitored stack rehearses local firing, escalation, deduplication, resolution and loss of the collector and notification heartbeat. Custody and renderer workflows continue to exercise interrupted attempts, stale recovery fencing, invalid output and protected references. Use a controlled dispatcher hold and independent backup verification when storage or custody integrity is in doubt. Export and retain the machine-readable reports from successful and failed runs. Use observed recovery durations as engineering measurements.

For target planning, start with the Phase 07B estimates of 4–8 web vCPU and 8 GiB, 4 DB vCPU and 8 GiB, and 4 dispatcher vCPU and 8 GiB. The monitoring template reserves up to 1.7 GiB across all services. Start monitoring with at least 2 vCPU, 3 GiB RAM and a dedicated bounded TSDB volume. Leave at least 20% steady-state storage and inode headroom and room for a render, concurrent verification spools and a protected recovery archive. Measure private-link throughput with 64 MiB transfers before endorsing the 100 Mbps planning assumption. Admin-only sizes exclude rendering and custody. Preview requires independent scratch, custody, verification and backup headroom. Trigger review on persistent 70% worker utilization, CPU pressure with queue growth, sustained DB waits, diminishing disk/inode headroom or exhausted backup window.

Propose 99.9% monthly private HTTPS availability, 500 ms admin reads and 1 s writes at the defined p95 workload, p95 60 seconds queue admission under approved renderer concurrency, and p95 15 seconds to retrieve a verified 64 MiB artifact on the approved private link. Finalize SLI populations, error treatment, maintenance allowances, render completion targets and recovery objectives during target testing. Obtain owner decisions for real infrastructure, spending, thresholds, recipients, retention, incident staffing and target UAT.

## Q05 eighteen-gate traceability

| Gate | Phase 07C evidence and required follow-up |
|---|---|
| `functional_ci` | All thirteen workflows on the exact SHA, including independent 15- and 60-minute endurance jobs. |
| `https_and_runtime_acl` | HTTPS/restart and restricted PostgreSQL fixtures. Confirm real tenant and role configuration on target. |
| `dependency_and_image_supply_chain` | Signed application and monitoring digests, SBOMs and scans. Security owner reviews actual dispositions. |
| `controlled_performance` | Original three scale reports and sustained run, comparison, overload and extended reports. Preserve misses. |
| `target_topology_performance` | Qualify target latency, scheduler, connection headroom, network and endurance. |
| `migration_and_rollback_rehearsal` | Compatible cloned rollback and protected release state. Repeat on the approved topology. |
| `offsite_backup_and_independent_restore` | Synthetic verified backup/restore and age signals. Verify remote immutability and actual recovery authority. |
| `tls_renewal_and_network_policy` | Synthetic certificate failure/reload/recovery and private monitor access. Approve real CA/DNS and ACLs. |
| `privileged_mfa_and_account_recovery` | Existing MFA, step-up, key rotation and recovery fixtures. Approve target staff enrollment and key custody. |
| `accessibility_and_staff_uat` | Existing private browser automation. Obtain named target UAT. |
| `privacy_retention_and_media_rights` | Aggregate telemetry and protected synthetic evidence. Approve privacy, retention and media rights. |
| `operations_monitoring_and_incident_response` | Real private alert routing, bounded journal, source freshness and watchdog. Approve recipients and incident owners. |
| `magazine_qualification` | Existing isolated browser/render/restore plus duration and 64 MiB verification results. |
| `magazine_runtime` | Synthetic queue, pressure, custody and reconciliation. Prove target limits and capacity under concurrent real cost. |
| `magazine_monitoring` | Ten required plus five engineering alert rules, dashboard and interruption rehearsal. Approve and independently test target delivery. |
| `magazine_backup_retention` | Stale/failed receipt signal and coordinated restore evidence. Review measured targets, RPO/RTO and retention. |
| `magazine_rollback` | Fenced synthetic recovery and compatible rollback. Approve and rehearse tenant-specific recovery. |
| `magazine_governance` | Private preview and simulated authenticated delivery. Obtain independent release, infrastructure, security and editorial decisions. |
