# Phase 09E-R2 targeted contention remediation

Qualification remains open. The baseline is `0b6e34409ddb675d68a4e1a8aec05e6cea406330`. The previous implementation was `1941bd8e48f7c1a41d59980f4e4d217bd1a3f477`. Retain the shared four-worker, four-thread control. The renderer quota is an exploratory fixture setting. The genuine integration, migration rehearsal, custody and recovery fixtures retain their existing scope. [Baseline checks](https://github.com/jeresaf/mukyakazze/commit/0b6e34409ddb675d68a4e1a8aec05e6cea406330/checks) · [Previous implementation checks](https://github.com/jeresaf/mukyakazze/commit/1941bd8e48f7c1a41d59980f4e4d217bd1a3f477/checks)

## Preserved evidence

The documentation tip's scale repetition 2 failed baseline listing at 508.21 ms, baseline date filtering at 549.97 ms and mixed listing at 528.65 ms p95 against the original 500 ms budget. Job `149311037937`, artifact `16427052385`, ZIP SHA-256 `492d8d2b415fc6211555876fbaa35d4e232af05fa7f09df5928398cecf62d601`. Its raw report remains local. The first and third repetitions passed. The previous implementation completed its three scale repetitions and 15-minute job, and both 120-second arms missed read budgets. Each SHA has its own reliability run. [Failed scale job](https://github.com/jeresaf/mukyakazze/actions/runs/48591132791/job/149311037937) · [Original archive](https://github.com/jeresaf/mukyakazze/actions/runs/48591132791/artifacts/16427052385) · [Baseline reliability](https://github.com/jeresaf/mukyakazze/actions/runs/48591132767) · [Previous implementation reliability](https://github.com/jeresaf/mukyakazze/actions/runs/48585595385)

The slowest individual baseline date-filter request took 607.54 ms wall, including 15.39 ms to establish a connection, 0.07 ms to send the request, 58.82 ms inside WSGI and 0.19 ms reading the response body. After the measured connection and WSGI intervals, the pre-header residual was 533.14 ms. The ordinary scale runner has no executor handoff sample for this request. The locally reconstructed JSON SHA-256 is `d54774ca5d5f044546bf552ba497cbfb63b594a0615a54d2dd87bb41c3d478c3`. [Original scale archive](https://github.com/jeresaf/mukyakazze/actions/runs/48591132791/artifacts/16427052385)

## Bounded hypotheses

| Suspected bottleneck | Candidate and expected observation | Correctness constraints and disposition |
| --- | --- | --- |
| Renderer CPU competes with web and PostgreSQL work during the same waves | Compare one CPU with the current two-CPU cap in alternating active arms on the same four-CPU allocation. Measure last-running container CPU, throttling and available block I/O, host pressure, report SQL, locks, queueing and transfer latency. | Confirm real overlap, the same 50 sessions, release cadence, keep-alive, image and correctness. Reject increases in queueing, SQL or transfer tails that outweigh improvements, or unacceptably slower renders. Production quota remains two CPUs. |
| Pure report reduction holds the directory fence after database inputs are read | Materialize grouped rows, decisions, staff labels and issue summaries in the existing transaction, then reduce counters and format the report outside it. Expect shorter directory lock holds for reports with materialized rows and review histories. | Keep permissions, indexed predicate, limits, grouped counts, issue locks, database reads and workbook totals. Test the transaction boundary and compare baseline and candidate in both orders. |
| A receipt rereads an artifact row already checked against its manifest | Use metadata from the current database inventory validated against the custody manifest. Expect one fewer artifact query. | Keep pre-transfer and final authorization, quota, revocation, manifest and inventory checks, custody lease, exact byte verification and receipt recording. Check both isolated browser delivery and exact-SHA paired WSGI samples. |

## Experiment design

The hosted quota comparison uses both arms while Docker is active and preserves request waves, the synthetic database, image, memory, loopback HTTPS reuse and storage permissions. The only container configuration difference is the CPU limit. The launcher verifies that limit with the existing isolation checks. Monotonic worker milestones cover entry, launcher setup, observed container start and exit, cleanup, and worker return. Docker timestamps determine which HTTP request intervals intersect execution. Last-running cgroup samples can miss the tail after the final polling interval. CPU pressure is host-wide, and cgroup block I/O does not include every cached or tmpfs access. PostgreSQL sampling and request-local lock, SQL and transfer timings support attribution within those limits.

The existing 120-second paired application job uses the pinned `0b6e344` backend and the exact candidate in alternating order, with the shared topology and advisory timing enabled. It preserves database and transfer correctness checks. The paired summary now retains individual latency gate outcomes independently of job completion. Request timing covers WSGI and worker queue intervals. The loopback HTTPS proxy and detailed executor samples come from the separate renderer quota comparison. Kernel socket acceptance and OS runnable-to-scheduled time remain unmeasured. Additional lock-scope changes require evidence from consistent snapshots and matching workloads.

Earlier bounded admission, eight-by-two distribution, two- and four-thread transfer pools and four-by-eight threading provide historical evidence. The alternatives produced workload-dependent regressions, missed gates or changed the resource envelope. They are no longer repeated in the automatic exploratory matrix. The original control, capacity, three scale repetitions, 120-second comparison, 15-minute and independent 60-minute runs, backup overlap, 50,000 occurrences, 50 sessions and existing budgets and correctness checks remain. All twenty workflow definitions are retained. [Prior matched comparisons and rejections](PHASE_09E_R_PERFORMANCE_CLOSURE.md#matched-experiments-and-selection) · [Earlier architecture findings](PHASE_07E_R2_PERFORMANCE_CLOSURE.md#architecture-decision-and-qualification)

## Candidate evidence

Implementation candidate `c982a4a0bab10394df95dfc91f11ae144aaee4ba` completed all twenty workflows. Nineteen passed and operational reliability failed. Each of its three independent scale repetitions passed. The Phase 01 backend job ran 301 passing tests with 11 skipped, including coverage of reporting totals, permission filtering, export, the unlocked formatting boundary, and the prior receipt tests. [Exact checks](https://github.com/jeresaf/mukyakazze/commit/c982a4a0bab10394df95dfc91f11ae144aaee4ba/checks) · [Scale workflow](https://github.com/jeresaf/mukyakazze/actions/runs/48597369051) · [Backend tests](https://github.com/jeresaf/mukyakazze/actions/runs/48597369094/job/149333643015)

The genuine regression job passed its workload, custody and recovery checks. Four private PDF transfers verified exact bytes. The maximum query count was 102, down from 103 on the baseline. Four transfers on a separate hosted allocation do not establish a latency improvement. The ZIP SHA-256 is `e0efc80a99d047bb52c1a4dcd73c4c8420fcec26ca7ee8d10d795453a25338f5`. [Genuine regression job](https://github.com/jeresaf/mukyakazze/actions/runs/48597368820/job/149333638267) · [Verified archive](https://github.com/jeresaf/mukyakazze/actions/runs/48597368820/artifacts/16430510636)

Both independent candidate 60-minute trials passed, along with control, attribution, capacity and backup overlap. The candidate 15-minute trial passed all workload correctness checks and missed six 500 ms p95 budgets. Standalone listing and date filtering took 524.46 and 546.14 ms. Publication mixed reporting took 592.61 ms. Publication endurance listing, date filtering and reporting took 532.83, 524.90 and 590.09 ms. The slowest endurance report took 965.65 ms, with 872.95 ms in the measured worker queue and 84.16 ms in WSGI, including 76.58 ms in SQL. The baseline passed its first one-hour trial and missed read budgets in its repeat. The previous implementation passed both one-hour trials. [Candidate reliability](https://github.com/jeresaf/mukyakazze/actions/runs/48597369224) · [Candidate 15-minute job](https://github.com/jeresaf/mukyakazze/actions/runs/48597369224/job/149333642875) · [Baseline repeat](https://github.com/jeresaf/mukyakazze/actions/runs/48591132767/job/149311036272) · [Previous implementation reliability](https://github.com/jeresaf/mukyakazze/actions/runs/48585595385)

| Candidate endurance | Waves completed | Listing p95 | Date filter p95 | Report p95 | Write p95 | Verified 64 MiB transfers |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [First hour](https://github.com/jeresaf/mukyakazze/actions/runs/48597369224/job/149333642998) | 720 | 370.24 ms | 369.32 ms | 415.90 ms | 414.47 ms | 119 |
| [Independent repeat](https://github.com/jeresaf/mukyakazze/actions/runs/48597369224/job/149333642813) | 720 | 382.95 ms | 385.14 ms | 425.01 ms | 419.33 ms | 119 |

The first-hour ZIP has GitHub-reported SHA-256 `e165693593362d01c2a4ad1997d668ff8001e5063080bbdad6a2a2427e82f814`. The repeat has GitHub-reported SHA-256 `b593ce0a2193de93113c3e99c061d6e99f7a0cf01df6ddb7f16f47e1be4f6619`. The failed 15-minute ZIP has GitHub-reported SHA-256 `c359131ca511486f835162dc8815f0a0cbf2ed49465c2b9477a9439438af1157`. [First-hour archive](https://github.com/jeresaf/mukyakazze/actions/runs/48597369224/artifacts/16435203846) · [Repeat archive](https://github.com/jeresaf/mukyakazze/actions/runs/48597369224/artifacts/16434979181) · [15-minute archive](https://github.com/jeresaf/mukyakazze/actions/runs/48597369224/artifacts/16431368199)

All four 120-second application arms completed their correctness checks. Replaying the SHA-256-verified archive with the new summary reproduced the original p95 values and deltas and identified three failed gates. In the candidate-first mixed arm, statistics, listing and report took 508.14, 512.17 and 597.00 ms p95 against their 500 ms budgets. Candidate publication endurance report p95 increased by 33.97 and 48.03 ms in the two orders. Download p95 increased by 110.76 and 5.94 ms in those same endurance comparisons. The application comparison does not establish a repeatable report or transfer latency improvement. [Paired job and logged summary](https://github.com/jeresaf/mukyakazze/actions/runs/48597368913/job/149333639377) · [Paired archive](https://github.com/jeresaf/mukyakazze/actions/runs/48597368913/artifacts/16431380528)

## Renderer quota decision

Independently verified archive `16432560020` from workflow `48597369224` has ZIP SHA-256 `461e0bd8e7da64f00616949a59a7f51b65044427c74404facf1ec2ea67de2b5a`. All four arms passed correctness and applicable short-arm latency gates. Each recorded exactly 100 overlapping requests. [Quota job](https://github.com/jeresaf/mukyakazze/actions/runs/48597369224/job/149333642757) · [Verified archive](https://github.com/jeresaf/mukyakazze/actions/runs/48597369224/artifacts/16432560020)

| Metric | One CPU minus two CPUs, first pair | Second pair |
| --- | ---: | ---: |
| Publication-mixed reporting p95 | +24.84 ms | +31.88 ms |
| Sustained reporting p95 | +28.12 ms | +42.70 ms |
| Publication-mixed write p95 | +51.35 ms | +68.73 ms |
| Sustained private download p95 | −54.85 ms | −32.50 ms |

Mean container lifetime increased from about 1.370 s to 1.501 s. The last-running cgroup samples recorded 20 throttling periods across four one-CPU containers and zero across four two-CPU containers. The download gains came with reporting and write regressions in both orders and longer renders. Retain the two-CPU renderer and the shared four-worker, four-thread server. The one-CPU quota is rejected for selection.

## Remediation stopping point

| Investigated alternative | Evidence and disposition |
| --- | --- |
| Bounded admission | On the aligned follow-up, mixed report p95 moved +155.02 and −14.24 ms as 120-second transfer p95 improved by 30.69 and 47.99 ms. Earlier matched trials also exposed mixed reporting regressions. Rejected. |
| Eight workers with two threads each | Publication-mixed report p95 moved +139.88 and −30.30 ms as 120-second transfer p95 improved by 50.97 and 57.59 ms. Earlier trials also recorded higher peak worker memory. Rejected. |
| Dedicated two-thread transfer pool | Sustained report p95 increased 98.92 and 63.64 ms in the aligned trial. Earlier transfer gains of 209.59 and 50.80 ms coincided with publication-mixed reporting regressions. Rejected. |
| Dedicated four-thread transfer pool | Publication-mixed report p95 increased 55.36 and 61.11 ms despite short-arm gate passes and 120-second download gains of 17.21 and 113.05 ms. Rejected. |
| Four workers with eight threads each | Doubled web thread and potential connection capacity from 16 to 32. Mixed listing, date filtering and report p95 were 229.68, 281.73 and 343.24 ms versus 291.66, 229.79 and 344.82 ms in the separate 4×4 control job. The jobs ran on separate hosted allocations. Rejected for the shared allocation. [4×8 job](https://github.com/jeresaf/mukyakazze/actions/runs/48585595385/job/149290999246) · [4×4 control](https://github.com/jeresaf/mukyakazze/actions/runs/48585595385/job/149290999540) |
| Aligned active and idle renderer arms | The first comparison had negligible genuine overlap. After alignment, active report and transfer tails and report SQL p95 increased in both paired orders. These observations motivated the quota experiment, whose findings are recorded above. |

Keep the historical failures and the original workload requirements and thresholds. Further worker, transfer-pool or renderer quota experiments require new evidence for a specific hypothesis. The 15-minute failure and the mixed paired read failures preclude performance sign-off. [Historical matched results and archives](PHASE_09E_R_PERFORMANCE_CLOSURE.md#matched-experiments-and-selection) · [Earlier controlled comparisons](PHASE_07E_R2_PERFORMANCE_CLOSURE.md#matched-results)

## Tooling qualification

The paired comparison emits individual budgets and pass/fail outcomes alongside route p95 deltas. The quota summarizer emits overlap, cgroup samples, worker milestones, block resource counters and latency outcomes. The follow-up push replays the SHA-256-verified historical quota archive in Actions. Live quota comparisons require explicit dispatch when justified by new evidence. Local replays use historical fixtures and synthetic quota fields. Hosted archive replay executes the new summarizer against captured reports from the genuine renderer trial. The exact-SHA paired job exercises the application workload and emits the new per-arm fields.

Tooling commit `1b05ae47aa6f21fc71b1e01af09614f56feed214` passed all 16 local portable Linux tooling tests. The SHA-256-checked quota archive also replayed locally with the real reports. The hosted archive replay passed and its log independently confirmed the four 100-request overlaps, all short-arm latency gates and the 20-to-zero throttling count. The live quota job was skipped on this push. [Tooling commit](https://github.com/jeresaf/mukyakazze/commit/1b05ae47aa6f21fc71b1e01af09614f56feed214) · [Hosted replay job](https://github.com/jeresaf/mukyakazze/actions/runs/48640466606/job/149488326631)

The portable package for the tooling SHA passed local checksum, Git bundle and detached checkout verification. The verified package is preserved under the ignored `.local/phase09er2-controlled-source/` directory. Its source tree is `7918c70e1df75e320110af4eb82c56a1e04dbe4d` and the SHA-256 of its `SHA256SUMS` file is `18a48357449fa1b51385bfdba2d0ab44906a44610385f8ba8d15965309f6dc85`. The hosted follow-up passed all three scale repetitions and backup overlap. [Scale workflow](https://github.com/jeresaf/mukyakazze/actions/runs/48640466548) · [Backup overlap job](https://github.com/jeresaf/mukyakazze/actions/runs/48640466606/job/149488327157)

The live paired job on the tooling SHA completed with all four arms passing correctness. The new summary reported 24 misses at the 500 ms p95 gates, with at least one miss in every arm. Candidate standalone listing improved by 32.93 and 54.99 ms against the respective baselines and still missed in both orders. Candidate sustained report p95 moved +40.77 and −23.98 ms, and sustained private download p95 increased by 8.64 and 71.74 ms. These results leave the performance disposition open. The follow-up endurance jobs were still running at the targeted tooling verification checkpoint. [Live paired job](https://github.com/jeresaf/mukyakazze/actions/runs/48640466668/job/149488326294) · [Paired archive](https://github.com/jeresaf/mukyakazze/actions/runs/48640466668/artifacts/16453064454) · [Follow-up endurance jobs](https://github.com/jeresaf/mukyakazze/actions/runs/48640466606)

| Live paired arm | Missed latency gates | Largest missed p95 |
| --- | ---: | --- |
| Baseline first | 7 | Publication-mixed report, 584.60 ms |
| Candidate second | 4 | Publication-mixed report, 607.67 ms |
| Candidate first | 7 | Publication-mixed listing, 582.39 ms |
| Baseline second | 6 | Standalone listing, 577.90 ms |

## Follow-up endurance reconciliation

Source `1b05ae47aa6f21fc71b1e01af09614f56feed214`. All twenty workflows reached terminal conclusions. Nineteen passed and operational reliability failed on the independent hour repeat. The three endurance ZIPs were downloaded and independently checked against the listed SHA-256 digests. Each report names the exact source and confirms the 4×4 configuration, 50,000 occurrences and 50 concurrent sessions. Raw archives are preserved in the ignored local evidence directory. [Exact-source checks](https://github.com/jeresaf/mukyakazze/commit/1b05ae47aa6f21fc71b1e01af09614f56feed214/checks) · [Operational reliability](https://github.com/jeresaf/mukyakazze/actions/runs/48640466606)

| Cohort | Job and archive | ZIP SHA-256 | Correctness and latency | Sustained listing / date / report / write p95 |
| --- | --- | --- | --- | --- |
| 15 minutes | [149488327322](https://github.com/jeresaf/mukyakazze/actions/runs/48640466606/job/149488327322) · [16454249308](https://github.com/jeresaf/mukyakazze/actions/runs/48640466606/artifacts/16454249308) | `b066303fbaa78088a37994bf2ab2efcac36a2fc5154ed9eda54448a4e3b15666` | Correctness and all latency gates passed. 180 waves, 900 writes, 356 downloads, including 29 verified 64 MiB transfers. | 440.23 / 434.95 / 499.58 / 501.19 ms |
| First hour | [149488327024](https://github.com/jeresaf/mukyakazze/actions/runs/48640466606/job/149488327024) · [16457714616](https://github.com/jeresaf/mukyakazze/actions/runs/48640466606/artifacts/16457714616) | `7c44589304a2d0ba30f05334ee76c90c3b4ed71a4ac05e9d68fff01d20d45cce` | Correctness and all latency gates passed. 720 waves, 3,600 writes, 1,436 downloads, including 119 verified 64 MiB transfers. | 379.25 / 370.86 / 414.79 / 414.04 ms |
| Independent hour repeat | [149488327208](https://github.com/jeresaf/mukyakazze/actions/runs/48640466606/job/149488327208) · [16458044383](https://github.com/jeresaf/mukyakazze/actions/runs/48640466606/artifacts/16458044383) | `91fe5f2aadee9aefbd2ba772e71edc2dc07b50eba35ffd480afec3194b1cfcc9` | Correctness passed and seven latency gates failed. 720 waves, 3,600 writes, 1,436 downloads, including 119 verified 64 MiB transfers. | 519.07 / 518.32 / 577.47 / 582.97 ms |

The repeat missed the original 500 ms gates for standalone listing at 548.73 ms, ordinary mixed reporting at 506.76 ms, publication-mixed listing and reporting at 509.13 and 586.33 ms, and sustained listing, date filtering and reporting at 519.07, 518.32 and 577.47 ms. The 15-minute pass leaves the six misses on `c982a4a` and the 24 live paired misses in the record. Retain the two-CPU renderer and shared 4×4 server. Further speculative contention experiments and unchanged workload reruns are out of scope. The verified controlled Linux package remains ready for a separately approved allocation.

## Controlled Linux handoff

1. Record the exact candidate commit and tree. Export the portable committed-source package with `python3 scripts/package-linux-qualification.py --commit "$candidate" --output /tmp/muk-r3-source`. Verify the package's `SHA256SUMS` against a separately recorded digest, verify its Git bundle, and detach a clean checkout at the recorded SHA. Capture the digest-pinned PostgreSQL 17 reference and resolved image ID, the candidate-built application and renderer image IDs, source fingerprints, dependency locks and runtime inventories from the suite manifest.
2. Use an approved dedicated Ubuntu allocation with native local Docker, cgroup v2, a nonroot Docker operator, OpenSSL, four reserved logical CPUs, at least 12 GiB usable RAM and at least 40 GiB free on each Docker and evidence filesystem. Record CPU exclusivity, filesystem and mount details, I/O and pressure, and keep the private evidence path short.
3. Record the reserved CPU set in `cpus` and the restricted evidence directory in `evidence`. Run the preflight below and preserve its manifest. Resolve every failed environmental check before workload execution.
4. Run the default suite. It uses fresh disposable data and the shared 4×4 Gunicorn configuration with a 16-connection ceiling and 60-second web connection lifetime. PostgreSQL and the application share a loopback namespace with 2 GiB and 4 GiB caps respectively. The isolated renderer shares the reserved CPU set with a two-CPU quota, 2 GiB memory, 256 MiB shared memory and 768 MiB tmpfs. Container swap is disabled. The private HTTPS cohort uses certificate-verified loopback TLS and checks connection reuse.
5. Confirm three independent 50,000-occurrence, 50-session scale repetitions, the original 120-second control with 24 waves, 15-minute endurance with 180 waves, two independent 60-minute runs with 720 waves each, backup overlap with capture and restore plus failure cases, and the private HTTPS cohort. Check the original 500 ms read/report and 1,000 ms ordinary-write p95 budgets, workload reconciliation, exact transfer bytes and recovery checks for every applicable arm.
6. Preserve every bundle, including interrupted and failed runs, in restricted evidence storage. Record the exact hosted workflow and job links separately. Verify the full suite using the commands below from the matching candidate checkout. Review identities, effective limits, per-arm exits and hashes, correctness and latency gates before using the bundle for acceptance.

```bash
python3 scripts/qualify-linux-performance.py --commit "$candidate" --cpuset "$cpus" --evidence-root "$evidence" --preflight
python3 scripts/qualify-linux-performance.py --commit "$candidate" --cpuset "$cpus" --evidence-root "$evidence"
(cd "$bundle" && sha256sum --strict --check SHA256SUMS)
python3 scripts/qualify-linux-performance.py --commit "$candidate" --verify "$bundle"
```

Set `bundle` to the full suite directory printed by the runner. This checklist prepares a future operator run. Controlled Linux qualification remains an outstanding external prerequisite. [Portable packaging and host operating instructions](PHASE_07E_R3_UBUNTU_PROVISIONING.md) · [Suite definitions and allocations](PHASE_07E_R3_CONTROLLED_LINUX_QUALIFICATION.md)


No successor is selected. The targeted comparison results must be read alongside every mandatory cohort. Controlled Linux and target-equivalent operator, staff and accessibility acceptance remain external prerequisites. Q05, applicable Q06/Q07, Q08, Phase 07F and Phase 09F remain open.

[Consolidated requirements and closure plan](PHASE_09E_RELEASE_READINESS.md) · [Staff UAT and accessibility programme](PHASE_09E_OWNER_ACCEPTANCE.md)
