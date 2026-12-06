# Phase 07E-R functional, accessibility and performance remediation

The investigation starts at `6a5b59a0e62e0bc961462525d512a28a19774a32` and uses `876c67c556342eed5f9be38735cb7f799e27d87a` as the last fully qualified engineering baseline. Release acceptance requires the fourteen exact-commit workflows, every original latency and correctness gate, and both hour-long cohorts. Manual review, named staff acceptance, governance and target authorization retain their own evidence requirements.

## Windows qualification boundary

Read-only inspection found approximately 439 MiB free on C: and 50.9 GiB free on D:. The Docker Desktop WSL data VHDX on C: was 10,994,319,360 bytes. WSL reported its Docker Desktop distribution running. Docker returned HTTP 500 for version, containers and volumes requests, and the retained dashboard readiness probe timed out. The data-directory probe did not expose Docker's container or volume metadata. Host storage pressure and the unavailable data mounts constrain the diagnosis. The exact cause of the daemon failure requires host investigation.

The retained profile uses Compose project `mukyakazze` on port 8080. The prior disposable project is `mukyakazze-phase07e`, including its isolated database, backend, admin and temporary static proxy. The Playwright inventory contained the existing Chromium, Chromium headless shell and supporting caches. The current retained IDs and volume registrations could not be enumerated. Record them from the restored Docker API and obtain a successful readiness probe before any scoped Docker cleanup. This batch performed read-only inventory. Use the hosted Linux profile for the full browser matrix and benchmarks. [Existing Windows tool](../scripts/local-dashboard.ps1)

On Windows, run the following process-scoped check before using the existing browser or starting a Docker qualification. Supply `-DockerStoragePath` if Docker Desktop uses a relocated disk. The cached-browser diagnostic reserves 256 MiB, and the Docker profile defaults to 8 GiB for image downloads, unpacking and test data. An operator can set the documented `-MinimumFreeGiB` for a measured local workload. The check does not allocate storage or start services.

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File scripts/check-local-qualification.ps1 -Mode ExistingBrowser
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File scripts/check-local-qualification.ps1 -Mode Docker
```

## Recurrence root cause

`Events.tsx` gave the sibling `AdvancedEvents` and `EventAssignments` fibers the same occurrence-and-version key. A selected-event render has optional children before these siblings. When a delayed history response committed, React reconciled the remaining children by key. The second sibling replaced the first in that lookup, so a prior recurrence form persisted in the DOM while React mounted a new one with fresh generated accessibility IDs.

On the original production bundle, the controlled Chromium test mounted one occurrence form before the held history response and counted two physical form elements after release. The development React bundle reproduced the same DOM duplication and emitted the duplicate-key warning. Changing only the assignment key made the identical test pass in both builds. The raw before and key-only reports are retained under `.local/phase07er/`. Earlier hosted observations include duplicates before and after date generation. [Hosted failure](https://github.com/jeresaf/mukyakazze/actions/runs/46652321672/job/142659481968)

The schedule now has an occurrence-specific key in its own namespace. Assignments have a different key namespace and retain their version reset. Schedule text survives a same-occurrence version change and resets when the selected occurrence changes. History and ticket reads cancel when superseded. Selection epochs guard pending writes, and recurrence and ticket writes share an immediate submission guard. Existing optimistic version checks continue at the server. The trace records selected occurrence and version, keys, component mount/unmount and commits, request phases, DOM mutations and accessible label relationships in disposable tests.

## Browser and accessibility qualification

The deterministic test first releases the history response and verifies unique recurrence markup. It then advances the ticket version, checks preservation of recurrence text, switches occurrences during a pending write, and checks that an older history request cannot replace the active record. It records the commit and DOM trace for inspection. Its controlled API data isolates ordering. Both corrected React builds passed this regression in cached Windows Chromium. The production build also passed the existing skip-link, keyboard and staff-revocation accessibility test. The hosted collector-to-verifier suite uses the real production frontend, authenticated browser sessions and PostgreSQL.

The hosted recurrence job runs ten fresh collector and verifier pairs with separate occurrences and browser contexts. It checks invalid and duplicate dates, preview and cancellation, focus return, one in-flight repeat request, the genuine committed response, distinct child IDs, overnight dates, copied ticket tiers, and stale replay. Backend tests also enforce occurrence permissions and append-only audit records. The original fourteen browser tests, six staff cases, workspace and enforced-MFA scans, three responsive engines, and the 320 px form check remain part of qualification. Review exact-commit conclusions before recording engineering acceptance. [Conformance matrix](ACCESSIBILITY_CONFORMANCE_MATRIX.md)

## Preserved performance failures

The backend tree is `052687501211662a0296a4fe1a4d10cd8890fdcf` at both the Phase 07E candidate and the fully qualified baseline. Their backend files, lockfile, core benchmark and operational-reliability definition match. A frontend diff provides no evidence of a change in backend latency.

| Exact Phase 07E workload | Read p95 misses in milliseconds |
|---|---|
| Standalone | Listing 531.15, date filtering 563.36 |
| 24-second publication mix | Listing 558.60, date filtering 586.46, reporting 550.81 |
| 120-second sustained | Reporting 506.69 |
| Hour-long job's 24-second publication mix | Reporting 659.17 |
| First 60-minute sustained | Listing 529.18, date filtering 528.02, reporting 590.12 |

The other two standalone repetitions and the independent 60-minute run passed their original gates. The 15-minute and independent 60-minute reporting p95 values were 403.75 and 413.61 ms. Both hour runs reconciled 3,600 writes and 1,436 downloads. Preserve the earlier Phase 07E misses and the earlier Phase 07C-R investigation as separate historical results. [Original performance failure](https://github.com/jeresaf/mukyakazze/actions/runs/46652321380/job/142659480531) · [Operational reliability failure](https://github.com/jeresaf/mukyakazze/actions/runs/46652321722/job/142659482886) · [Phase 07E history](PHASE_07E_ACCESSIBILITY_AND_STAFF_ACCEPTANCE.md) · [Phase 07C-R history](PHASE_07C_R_PERFORMANCE_REMEDIATION.md)

### Attribution and controlled comparisons

Both measured hour runs used four CPUs and 4×4 Gunicorn. Reporting executor-queue p95 was 471.90 ms in the failed run and 331.79 ms in the passing run. The failed run's slowest reporting request spent 1,086.31 of 1,158.71 ms in the executor queue. Its WSGI time was 33.40 ms, including 23.63 ms in SQL. Client release-to-connect p95 was 21.43 and 13.20 ms. Download worker occupancy p95 was 714.87 and 485.71 ms. PostgreSQL peak active lock waits were 15 and 14. The runs recorded one and zero blocks read, zero deadlocks, and zero listen drops. Linux CPU pressure increased by approximately 201.83 and 127.28 seconds during the two cohorts. These comparisons describe the sampled runs. They leave worker distribution, competing demand and causal contribution of transfers open.

The historical paired lane compared an older Phase 07C source with the Phase 07E source on four CPUs. Standalone report p95 was 202.30 ms for the older source and 247.40 ms for candidate control. Mixed report p95 was 339.09 and 347.57 ms. Its order and old baseline limit the comparison. The added diagnostic job uses the fully qualified baseline, alternates AB and BA on one allocation, and recreates the disposable database for every arm. It records runtime dependencies, source trees, PostgreSQL and renderer image IDs, per-class measurements and the two paired deltas. Ordinary mixed traffic, publication transfers and 120-second endurance are recorded separately. The existing exploratory backup-overlap lane retains capture and restore observations. Four sequential arms can still share runner noise and carry cache and order effects. The paired contrasts quantify observed variation and leave inference to repeated controlled experiments.

Runtime stays at 4×4 with original 500 ms read and 1,000 ms ordinary write budgets. The 400 ms reporting objective remains aspirational. Request-class isolation would need a measured throughput and latency advantage plus explicit proof of authorization, session and approval checks, digest verification, custody lease lifetime, fencing, audits and rate limits. The present evidence supports evaluating transfer occupancy and allocation pressure. The original acceptance topology and workloads remain the release gate. Keep target capacity, backup overlap and monitoring pressure in the open assessment.

## Acceptance record

Phase 07E-R2 retains the latest failed and passing hour, adds same-allocation
worker-layout comparisons and records the engineering gate as open pending
the exact-commit results. [Performance closure record](PHASE_07E_R2_PERFORMANCE_CLOSURE.md)

Accept engineering only after the mandatory exact-commit workflows and individual latency and correctness gates are verified. Keep source-bound browser, timing, artifact-integrity and recovery evidence alongside the release record. Staff observations and signatures stay blank until the authorized exercise. Owner approvals for privacy, retention, media rights, infrastructure, and deployment remain separate. [UAT matrix](UAT_ACCEPTANCE_MATRIX.md) · [Defect register](STAFF_ACCEPTANCE_FORM.md) · [Eighteen Q05 gates](PHASE_07D_DISASTER_RECOVERY_AND_STORAGE.md#eighteen-q05-gates)
