# Phase 07E-R3 controlled Linux qualification

Engineering qualification remains open and Phase 07F remains blocked. The starting candidate was `518d0cf3918ba1605fd625b9bd936179f0101747`. The last fully qualified baseline was `876c67c556342eed5f9be38735cb7f799e27d87a`. Both commit objects were available locally and the fetched branch matched the candidate.

## WSL preflight

| Resource | Observed |
| --- | --- |
| Linux | Ubuntu 24.04.5 LTS, x86-64, kernel 6.18.58.1-microsoft-standard-WSL2 |
| CPU | Two visible logical CPUs. The session cgroup reported `cpu.max = max 100000`. |
| Memory | 1.8 GiB visible, roughly 624 MiB available at inspection, 1.0 GiB swap |
| Docker Engine | Two CPUs and 1,902,116,864 bytes of memory |
| Workspace filesystem | 950 GiB available on the WSL filesystem at inspection |
| Retained application | All three `mukyakazze-wsl` containers exited. Port 8081 refused connections. |
| Retained PostgreSQL volume | `mukyakazze-wsl_postgres_data` exists with the local driver. |

The four-vCPU preflight stopped before starting any workload. WSL scheduling and backing storage depend on Windows host activity. This session has no dedicated host activity trace or isolated I/O evidence. The CPU and memory observations are sufficient to disqualify this allocation for performance acceptance. The retained stack was inspected read-only. Starting its existing backend command would run migrations and role provisioning against the retained database.

## Controlled scale runner

`scripts/qualify-linux-performance.py` supports a read-only resource preflight, three independent ordinary scale rehearsals, and an exploratory baseline–candidate–candidate–baseline scale series. Supply the full candidate at HEAD using `--commit`, four CPU IDs using `--cpuset`, and an evidence directory outside the repository using `--evidence-root`. Add `--preflight` to check the allocation before building, or `--compare` for the alternating series.

The runner builds the exact tracked backend tree at each revision using its pinned Python base and locked dependencies. It pulls the operational workflow's digest-pinned PostgreSQL 17 image. The containers share a private network namespace with no external interface, published ports or host binds. Each arm gets a fresh synthetic database and anonymous Docker storage. The application and PostgreSQL share the same four logical CPU IDs and four-CPU quota. Their memory caps are 4 GiB and 2 GiB respectively, with no container swap and 256 MiB of PostgreSQL shared memory. The runner verifies the effective CPU list and cgroup limits and records CPU, memory and I/O counters and pressure before and after each workload. The ordinary 4×4 Gunicorn server permits up to sixteen persistent web database connections, with a 60-second Django connection lifetime. The comparison enables the existing executor attribution and occupancy evidence.

The runner retains per-arm JSON and logs, exit status, image IDs, resource snapshots and SHA-256 hashes. Scale evidence uses the existing fail-closed counts and latency checks. Each arm is evaluated individually. An interrupted or incomplete arm remains inconclusive. Normal exit and SIGINT/SIGTERM remove only this run's uniquely named containers and their anonymous volumes. A daemon outage or SIGKILL can require manual cleanup using the run token. The previous controlled runner and its release evidence format remain available.

## Hosted evidence and interpretation

GitHub recorded 13 successful workflows and one failed operational reliability workflow on the starting candidate. The two one-hour jobs agreed on correctness, including 3,600 writes, 1,436 verified downloads and 119 exact 64 MiB transfers in each hour.

| Measurement | Passing hour | Failed hour |
| --- | ---: | ---: |
| Listing p95 | 390.50 ms | 533.54 ms |
| Date filtering p95 | 389.86 ms | 519.68 ms |
| Reporting p95 | 451.13 ms | 587.18 ms |
| Reporting executor queue p95 | 345.82 ms | 464.88 ms |
| Download executor queue p95 | 380.50 ms | 505.01 ms |
| Reporting SQL p95 | 207.66 ms | 254.96 ms |
| Ordinary write p95 | 449.41 ms | 588.33 ms |
| Exact 64 MiB download p95 | 825.85 ms | 1,070.27 ms |
| CPU pressure stall-time increase | 146.04 s | 205.42 s |

The job JSON assigns 380.50 and 505.01 ms to publication downloads.
The two reports each include 10,443 reporting requests, with 246 and 263
database connections opened respectively across those requests. Both had a peak
of 14 sampled active lock waits and zero deadlocks. These samples provide no
advisory-lock hold durations. End-of-hour checkpoints showed 18 and 17 database
connections across the web and auxiliary clients. Render and registration took
2.483 s in the passing job and 2.302 s in the failed job. I/O pressure stall
time increased by 15.42 s and 0.39 s respectively. These observations do not
isolate a renderer or I/O effect.

The failed hour exceeded the 500 ms read and reporting thresholds. The larger executor wait and CPU pressure coincided with the failed hour. Their overlap does not establish how much latency arose from process scheduling, uneven worker admission, SQL service or database contention. The earlier topology comparisons measured idle peers while requests waited behind busy workers and showed repeatable regressions for some workloads after redistributing admission or streaming. The current transaction spans reads protected by advisory locks. No new controlled evidence supports changing the locks, transaction, connection allocation, rendering isolation, backup path or shared 4×4 server. [Passing job](https://github.com/jeresaf/mukyakazze/actions/runs/47622749505/job/145997284292) · [Failed job](https://github.com/jeresaf/mukyakazze/actions/runs/47622749505/job/145997284370) · [Earlier investigations](PHASE_07E_R2_PERFORMANCE_CLOSURE.md)

The same candidate passed all hosted scale repetitions and the shorter
endurance jobs. Times below are p95 milliseconds. The scale rows use standalone
read and write populations.

| Hosted cohort | Listing | Date filter | Report | Write | Result |
| --- | ---: | ---: | ---: | ---: | --- |
| Scale 1 | 365.39 | 318.42 | 234.45 | 254.52 | Pass |
| Scale 2 | 482.39 | 451.36 | 285.60 | 613.59 | Pass |
| Scale 3 | 429.73 | 391.95 | 318.26 | 382.24 | Pass |
| 120-second endurance | 331.48 | 347.24 | 374.79 | 389.12 | Pass, 120 writes and 44 downloads |
| 15-minute endurance | 371.84 | 364.53 | 403.90 | 402.56 | Pass, 900 writes, 356 downloads and 29 exact transfers |
| 120-second backup overlap | 360.09 | 348.87 | 372.53 | 374.32 | Pass, 120 writes and 44 downloads |

The second scale repetition reached 498.51 ms p95 for ordinary mixed reporting.
During backup overlap, reporting p95 was 352.26 ms during capture, 401.96 ms
during restore and 372.53 ms outside those windows. The job verified a restore
of three versions and rejected the injected failed restore. Small overlap
populations and differences between waves limit attribution.
[Scale and 120-second run](https://github.com/jeresaf/mukyakazze/actions/runs/47622749492) ·
[15-minute job](https://github.com/jeresaf/mukyakazze/actions/runs/47622749505/job/145997284358) ·
[Backup overlap job](https://github.com/jeresaf/mukyakazze/actions/runs/47622749505/job/145997284354)

## Outstanding acceptance evidence

| Assessment | Controlled Linux result |
| --- | --- |
| Baseline and candidate alternating series | No arms started after the allocation check failed |
| Three independent original scale repetitions | No repetitions started |
| Original 120-second endurance | No controlled result |
| 15-minute endurance | No controlled result |
| Both independent 60-minute cohorts | No controlled result |
| Backup overlap | No controlled result |
| Private HTTPS ingress and reused HTTP connections | No controlled result |

The original hosted workloads continue to define the required populations, cadence and thresholds. They include 50,000 occurrences, 50 authenticated sessions, applicable read and report p95 below 500 ms, and ordinary write p95 below 1,000 ms. The 400 ms reporting objective is aspirational. Both hours must independently reconcile the full write and download totals. The dedicated runner still needs integration with the isolated renderer and the original endurance and backup-overlap entry points. The hosted recipes already retain those entry points. [Scale and original 120-second workflow](../.github/workflows/performance-qualification.yml) · [Extended endurance and backup overlap workflow](../.github/workflows/operational-reliability.yml)

Provide a dedicated Linux allocation with four reserved logical CPUs, cgroup v2, a local Docker Engine, at least 8 GiB RAM for the scale runner, and at least 40 GiB free on the Docker and evidence filesystems. The 40 GiB check is a free-space floor. Use a fixed-size dedicated filesystem or volume quota for the full qualification, and record storage type, mount options, throughput and concurrent I/O. Use 12 GiB as the initial full-workload RAM allocation to accommodate the 4 GiB web, 2 GiB database and 2 GiB renderer caps with 4 GiB for the OS, proxy, job runner and backup processes. Keep component limits constant across arms and verify the headroom against observed peaks. The existing isolated renderer uses a two-CPU quota, 256 MiB of shared memory and a 768 MiB temporary filesystem. Pin it to the same reserved CPU set for the matched contention assessment. Record competing workloads, CPU throttling, swap, cgroup pressure and host pressure. Reuse the original digest-pinned renderer build and measure the final image ID. Run fresh fixtures for every arm, with separately recorded render, verification and streaming occupancy, backup windows, PostgreSQL connection use and waits, reporting SQL and advisory-lock duration.

Run private HTTPS independently of direct HTTP acceptance. Capture client latency, proxy admission, actual requests served on reused downstream and upstream connections, backend queue delay and SQL execution. Count socket redispatch separately, including wakes that never reached WSGI. Compare matched timing populations and preserve failed or inconclusive arms. Final acceptance still requires all fourteen hosted workflows on the exact delivered SHA, including the mandatory one-hour jobs.
