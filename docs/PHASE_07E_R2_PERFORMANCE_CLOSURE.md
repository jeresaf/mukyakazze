# Phase 07E-R2 performance investigation

Engineering closure remains open. The current comparison starts at
`72fa4dbae00e25834eca8a657aee5f68e1420c0a`. Its last fully qualified
engineering baseline is `876c67c556342eed5f9be38735cb7f799e27d87a`.
Phase 07F remains blocked pending the full performance gate. Release and named
staff acceptance require their own evidence. [Baseline and earlier investigation](PHASE_07E_R_REMEDIATION.md)

## Exact candidate evidence

The two one-hour jobs used four available CPUs and 4×4 Gunicorn. Each reconciled
3,600 writes and 1,436 downloads, including 119 verified 64 MiB transfers, and
served 10 requests per second across the full profile. Each had zero detected
TCP listen drops, listen overflows and PostgreSQL deadlocks.

| Measurement | Failed job | Passing repeat |
| --- | ---: | ---: |
| Standalone listing p95 | 506.87 ms | 364.53 ms |
| Publication mix listing p95 | 565.70 ms | 340.00 ms |
| Publication mix date filter p95 | 580.61 ms | 330.85 ms |
| Publication mix report p95 | 613.66 ms | 372.07 ms |
| Hour listing p95 | 551.09 ms | 377.30 ms |
| Hour date filter p95 | 563.07 ms | 372.32 ms |
| Hour report p95 | 630.84 ms | 416.86 ms |
| Hour write p95 | 630.84 ms | 412.69 ms |
| Hour exact-size transfer p95 | 1,103.58 ms | 707.47 ms |
| Hour report executor queue p95 | 506.72 ms | 329.67 ms |
| Hour report WSGI headers p95 | 297.47 ms | 197.22 ms |
| Hour report SQL p95 | 276.14 ms | 183.63 ms |
| Hour report client release to connect p95 | 21.85 ms | 13.37 ms |
| Hour report TCP connect p95 | 28.74 ms | 18.20 ms |
| Download executor occupancy p95 across publication workloads | 761.94 ms | 496.74 ms |
| CPU pressure stall time increase | 215.21 s | 129.27 s |
| I/O pressure stall time increase | 0.410 s | 0.261 s |
| Peak sampled active PostgreSQL lock waits | 14 | 14 |
| Corrected edition render and registration | 2.390 s | 1.727 s |

Source reports and logs include standalone and mixed populations, query
plans, process observations, long-run correctness and latency gates.
[Failed hour](https://github.com/jeresaf/mukyakazze/actions/runs/46739435220/job/142972199372) ·
[Passing hour](https://github.com/jeresaf/mukyakazze/actions/runs/46739435220/job/142972199234)

Executor wait and WSGI service both increased. The p95 values describe separate
distributions and cannot be added. The failed standalone listing demonstrates
that transfer activity is unnecessary for a latency miss. Host pressure,
longer SQL service, and transfer occupancy also varied. Existing aggregate
metrics cannot show whether a queued request waited behind a busy worker while
another worker had an available thread. The client opens a TCP connection for
each synthetic request. Django reuses database connections for up to 60 seconds
per thread. Qualifying a reverse proxy that reuses upstream HTTP connections
requires a separate ingress measurement.

The earlier exact-candidate workflow passed three independent scale repeats and
the original 120-second endurance, where reporting p95 was 399.48 ms. The
15-minute job reported 374.04 ms listing, 382.82 ms date filtering and
415.55 ms reporting, with 900 writes, 356 downloads and 29 exact-size transfers.
The separate backup-overlap experiment captured and restored synthetic custody
and recorded 393.32 ms report p95 across all its waves. Those results remain
part of the evidence alongside the original failures.
[Three scale repeats and 120-second profile](https://github.com/jeresaf/mukyakazze/actions/runs/46739434726) ·
[15-minute and backup-overlap jobs](https://github.com/jeresaf/mukyakazze/actions/runs/46739435220)

The existing same-allocation AB/BA comparison used identical backend trees
(`052687501211662a0296a4fe1a4d10cd8890fdcf`). The candidate-minus-baseline
reporting deltas were −35.93 and +8.59 ms for standalone, +5.16 and +24.11 ms
for publication mixed, and +20.18 and +23.75 ms for 120-second publication
endurance. This measures variation with identical backend source. It cannot
attribute the differences to a specific runner or application component.
[Existing AB/BA results](https://github.com/jeresaf/mukyakazze/actions/runs/46739434724)

## Controlled layouts

The qualification-only worker observation records executor queue start,
admission and completion for each dispatch. It reduces the trace into
anonymous worker totals and per-class waiting time. It reports waiting while
the assigned worker had every thread busy and a peer in its pool had both an
unused thread and an empty queue. It also measures wait overlapping work on
verified downloads in the same worker. Concurrent observations can overlap
and show opportunity, not the result of hypothetically moving those requests.
The implementation tracks dispatches on reused connections and keeps raw
worker identifiers and monotonic times out of published results.

Each comparison uses the same four-CPU Linux allocation, pinned PostgreSQL
image, actual isolated renderer, Python dependencies and backend SHA in
control–alternative–alternative–control order. Each arm migrates a fresh
disposable database. Every layout has sixteen total WSGI threads and up to
sixteen persistent web database connections. The same runner memory allocation
applies across each pair. The reports record observed RSS, connection counts,
runner pressure and the image IDs. Retain the full reports, including latency
misses and any invalid arm.

| Alternative | Layout | Test |
| --- | --- | --- |
| Control | Four workers × four threads, shared listen socket | Measure the existing workload and executor distribution. |
| Admission | Four × four and 12 concurrent sockets per worker | Test whether limiting local admission improves distribution without moving the delay outside the executor. |
| Distribution | Eight × two, 500 concurrent sockets per worker | Test redistribution while keeping the total thread and socket ceilings at the control levels. Assess per-process RSS. |
| Bounded transfer pool | Two × seven admin plus one × two transfer | Test whether reserving two threads for receipt downloads reduces read tails and preserves transfer throughput. |
| Dedicated transfer pool | Three × four admin plus one × four transfer | Measure the trade-off with four receipt-download threads and 12 administrative threads. |

All comparison arms use the standalone and regular administrative mixed
workloads, 24-second publication mix and a separate 120-second experiment
with genuine 64 MiB verified downloads. This short large-transfer cohort is
independent of the original 120-second qualification. The original 15-minute,
both independent full hours and the backup-overlap lane also remain separate.
Fixture-only requests use the existing Django receipt view in both pools and
the same database, storage and limits. Production ingress and application
worker settings continue to use the existing architecture.
[Gunicorn worker and connection settings](https://docs.gunicorn.org/en/stable/settings.html)

## Architecture decision and qualification

Keep the shared deployment topology while equivalent-allocation experiments
are reviewed. Current measurements point to executor queueing plus SQL service
variance. They do not identify a specific query or transaction whose change has
been measured to help. The replay and correctness workloads exercise identical
application code in each pool. Leave a separate service out of deployment
until an alternative repeatedly improves administrative tails and sustains
transfer throughput under the original limits. Before promoting any pool
change, exercise per-account and global limits across processes, concurrent
revocation and withdrawal, current approval, deletion fencing, lease lifetime
through response close, interrupted streaming and restart. Keep MFA,
requester-only access, verified hashes, recovery and audit integrity on the
existing authorization path.

Promotion requires repeatable improvements in both paired orders, full
correctness and every original latency gate. Check client latency and accepted
transfer throughput as well as executor time. Reject a configuration that
shifts time to connection admission, increases errors, or trades acceptable
admin latency for unacceptable transfer delay under the same CPU, memory and
connection budget. If the hosted environment still produces mixed outcomes,
qualify on a dedicated Linux allocation with four measured vCPUs, fixed
recorded memory and storage budget, PostgreSQL 17 at the same digest and
connection budget, the pinned isolated renderer and the same gthread and
Python versions. Run the original three scales, 120-second, 15-minute and two
hour-long profiles separately from the alternating experiments. Include target
proxy connection reuse, real storage contention, separately measured backup
overlap and observed resource pressure before drawing a target conclusion.

Every applicable read retains its 500 ms p95 budget, and ordinary writes retain
1,000 ms. Reporting retains the 400 ms objective. The hour requires the exact
119 maximum-size transfers, 3,600 writes and 1,436 downloads. All fourteen
workflows and their mandatory individual gates must pass at the exact release
SHA. A passing repeat leaves the separate original failed job in the record.
[Q05 matrix](PHASE_07D_DISASTER_RECOVERY_AND_STORAGE.md#eighteen-q05-gates)

## Workspace recovery

Both previous directories lacked readable Git heads in the managed Windows
session. A separate clean clone matched the remote candidate. The benchmark
and Docker build contexts use Git-tracked inputs from that clone. The original
paths were left in place. This session could not verify the retained private
files or volumes in those paths.

Read-only filesystem calls in this session reported approximately 10.5 GiB free
on C: and 58.1 GiB on D:. Docker's executable was absent on the active path and
at its standard install path. WSL listed zero distributions under the accessible
identity. The previous reported Windows host had about 439 MiB free, a
Docker data VHDX of about 10.24 GiB and daemon HTTP 500 responses. The current
session's different view precludes attributing that earlier daemon failure.
Have the host owner verify storage, the Docker Desktop installation identity
and retained volume registrations before planning a supported relocation to D:.
Any relocation or retained-dashboard cutover requires its own authorization.
[Previous Windows diagnosis and read-only preflight](PHASE_07E_R_REMEDIATION.md#windows-qualification-boundary)
