# Phase 07E-R3 controlled Linux qualification

Engineering qualification remains open and Phase 07F remains blocked. The starting candidate was `518d0cf3918ba1605fd625b9bd936179f0101747`. The last fully qualified baseline was `876c67c556342eed5f9be38735cb7f799e27d87a`. Both commit objects were available locally and the fetched branch matched the candidate.

## Infrastructure diagnosis

| Layer | Observed |
| --- | --- |
| Physical Windows host | HP ProBook x360 11 G5 EE with an Intel Celeron N4020, two physical cores, two logical processors and 3.82 GB usable RAM. No user `.wslconfig` was present. |
| WSL guest | Ubuntu 24.04.5 LTS, x86-64, kernel 6.18.58.1-microsoft-standard-WSL2. The kernel exposes only CPUs 0–1 as possible, present and online. About 1.8 GiB RAM and 1.0 GiB swap are visible. |
| Visible session cgroups | The process belongs to `/non-systemd`. Its effective CPU set is `0-1`, its CPU quota is unlimited, and its memory cap is unlimited. The preflight records the visible ancestor controls as well. |
| Codex process | Affinity matches the two online guest CPUs. The process is sandboxed. It cannot read the local Docker API socket or invoke Windows interop without escalation. |
| Docker Engine | The read-only Docker API reported Linux Docker 29.10.1, cgroup v2, overlayfs, two CPUs and 1,902,116,864 bytes of memory. |
| Retained dashboard | A read-only inspection found all three retained containers running and the retained local PostgreSQL volume present. This integration did not start the dashboard, attach to its volumes, inspect its rows, or change the administrator account. |

Windows exposes only two logical processors. WSL, process affinity and Docker all expose the same two CPUs. This hardware cannot meet the four-CPU gate. Use a separate dedicated Linux allocation. The retained dashboard can continue to run on the existing host. The preflight emits every observed blocker in the manifest and on standard error. It performs no workload, image build, database connection or volume operation.

## Integrated controlled runner

The default suite runs sequentially and uses the existing `backend/performance_qualification.py` workload. Each arm starts a fresh synthetic database and application. The original 120-second workload includes the same scale, mixed and sustained publication sections as the first hosted scale repetition. The three named scale arms independently verify the original scale and mixed workloads. The retained hosted recipes remain unchanged in workload, cadence and thresholds.

| Arm | Checks |
| --- | --- |
| `scale-1`, `scale-2`, `scale-3` | Original 50,000 occurrences and 50 sessions, standalone and mixed HTTP gates, row and audit reconciliation |
| `original-120s` | Original sustained publication workload and 24 endurance waves, using the genuine isolated renderer |
| `endurance-15m` | 180 five-second waves and verified maximum-size transfers |
| `endurance-60m-1`, `endurance-60m-2` | 720 five-second waves each, with exactly 3,600 writes, 1,436 verified downloads and 119 verified 64 MiB transfers in each arm |
| `backup-overlap` | Original 120-second profile with genuine PostgreSQL capture, isolated restore, interrupted capture and rejection of a malformed restore. Capture, restore and ordinary traffic populations are kept separately. |
| `private-https` | Separate 120-second cohort through a certificate-verified loopback TLS proxy. The proxy measures admission and upstream first-byte time for first and reused requests. Gunicorn counts HTTP reuse and socket redispatch separately. Client diagnostics split total latency, worker queue and SQL timings by first and reused upstream connection for each route. |

The shared 4×4 Gunicorn topology permits sixteen persistent web database connections with a 60-second connection lifetime. Each arm retains the applicable 500 ms read and reporting p95 thresholds and 1,000 ms ordinary-write p95 threshold. Reporting p95 of 400 ms remains an objective. The instrumented publication lanes record advisory lock acquisition time and a client-side hold estimate from acquisition response to transaction completion.

The runner builds the tracked backend tree at each revision and pulls the operational workflow's digest-pinned PostgreSQL 17 image. It builds the renderer from the exact candidate archive with the existing pinned renderer Dockerfile. All containers are confined to the same four reserved CPUs. The database and application share a loopback-only network namespace and have 2 GiB and 4 GiB memory caps. The renderer has a separate network namespace, a two-CPU quota, 2 GiB memory, 256 MiB shared memory and a 768 MiB temporary filesystem. All three disable container swap. The runner records cgroup CPU, memory, I/O and pressure readings and checks the effective resource limits. Images and containers use a unique run token.

Publication arms mount a private disposable scratch directory. A run-scoped Unix socket passes validated render operations to the existing nonroot renderer launcher. It also streams the original PostgreSQL tools through the disposable database container during backup overlap. The application receives no Docker socket. Renderer input and output are confined to the arm's scratch directory. Normal completion, arm failures and SIGINT/SIGTERM retain available reports, logs and exit status and clean up this run's containers. A daemon failure or SIGKILL can require recovery using the recorded IDs and run token.

The manifest binds the exact candidate SHA and Git tree to ordered workload definitions, image IDs, Python and npm package inventories, the Node and PostgreSQL runtime versions, source file hashes, preflight allocation, per-arm resource snapshots, exits, and SHA-256 hashes of retained evidence. A host-side cgroup lookup checks ancestor quotas for each container in addition to its in-container CPU, memory and swap controls. Offline verification reads the expected source fingerprints and dependency locks from the exact Git commit. An interrupted, incomplete, comparison or scale-only bundle cannot qualify the suite. The older controlled runner and release-evidence format remain available.

### Dedicated host commands

The portable source package carries the exact committed candidate and its comparison baseline to an independent Ubuntu host. The provisioning guide covers package export and transfer, Ubuntu and Docker setup, execution, and evidence collection. [Dedicated Ubuntu provisioning guide](PHASE_07E_R3_UBUNTU_PROVISIONING.md)

Use a local Linux Docker Engine with cgroup v2, four reserved logical CPUs, a dedicated nonroot Docker operator, OpenSSL, and at least 12 GiB of usable RAM for the full suite. Provision above 12 GiB if kernel reservations reduce the visible allocation. Scale-only and alternating runs require at least 8 GiB. Keep at least 40 GiB available on both the Docker and evidence filesystems. Use a fixed-size dedicated filesystem or quota, keep the evidence path short for the Unix socket, and record filesystem type, mount options, throughput, competing workloads and host pressure for the qualification review.

Run from a clean checkout of the candidate with access to the pinned images and build dependencies. Replace `0-3` with the four reserved CPU IDs and `/data/muk-evidence` with the operator's private evidence path.

```bash
candidate=$(git rev-parse HEAD)
python3 scripts/qualify-linux-performance.py --commit "$candidate" --cpuset 0-3 --evidence-root /data/muk-evidence --preflight
python3 scripts/qualify-linux-performance.py --commit "$candidate" --cpuset 0-3 --evidence-root /data/muk-evidence
python3 scripts/qualify-linux-performance.py --commit "$candidate" --cpuset 0-3 --evidence-root /data/muk-evidence --compare
python3 scripts/qualify-linux-performance.py --commit "$candidate" --verify /data/muk-evidence/EXACT-SUITE-DIRECTORY
```

The comparison runs baseline–candidate–candidate–baseline on the original scale and mixed workloads, with fresh fixtures and the same CPU and memory allocation for each arm. Preserve the reports even when a latency limit is missed. Use `--scale-only` to run just the three controlled scale arms. Neither optional mode substitutes for the full suite.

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

The integrated runner has local tests for resource rejection, orchestration, workload definitions, evidence validation and private TLS streaming. A capped disposable PostgreSQL 17 smoke test exported a live snapshot, restored it to a separate synthetic database through the tool bridge, and verified the restored row. Mocked workload reports exercise validation only. The current two-CPU host cannot provide empirical results for any controlled performance lane. The full suite and the alternating comparison remain pending on a qualifying host. Retain all historical failures and the raw evidence from every new arm. [Scale and original 120-second workflow](../.github/workflows/performance-qualification.yml) · [Extended endurance and backup overlap workflow](../.github/workflows/operational-reliability.yml)

Phase 07F remains blocked pending the controlled evidence, accepted target topology qualification and all fourteen hosted workflows on the exact delivered SHA, including both mandatory one-hour jobs. Other Q05 release and named staff acceptance gates still apply.

| Evidence provenance | What it can establish |
| --- | --- |
| Development laptop | Unit and integration behavior, package round-trip, negative preflight, and a capped PostgreSQL smoke test. |
| GitHub Actions | Functional and regression results for the exact delivered commit, including the existing hosted workload recipes. |
| Dedicated Ubuntu allocation | Controlled latency and correctness, backup overlap and private HTTPS reuse under the required allocation. |
