# Phase 07E-R2 performance investigation

The R3 follow-up records the Ubuntu WSL allocation check, the newer candidate’s two hosted hour results and the outstanding controlled Linux evidence. [Phase 07E-R3 qualification](PHASE_07E_R3_CONTROLLED_LINUX_QUALIFICATION.md)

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
and recorded 393.32 ms report p95 across all its waves. Reporting p95 was
392.69 ms in the capture window, 456.82 ms in the restore window and 400.15 ms
in the other waves. Download p95 was 952.33, 580.77 and 576.59 ms respectively
from eight, four and 32 requests. Those small windows describe observed
activity. Their different waves and populations limit attribution.
Those results remain part of the evidence alongside the original failures.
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
The implementation distinguishes a socket redispatch, a redispatch that
reaches WSGI after a previous HTTP request on the same socket, and a
post-request wake that never reaches WSGI. The latter can occur when the
client closes the socket. Before each exploratory workload, a two-request
health probe verifies one actual keep-alive reuse per pool on the same socket.
The workload itself still opens one connection per request. Raw worker
identifiers and monotonic times stay out of published results. The first
comparison's `reused_dispatches` counted all redispatches. The second counted
all post-request dispatches in `http_reused_dispatches`, including wakes for
closed connections. Neither historical count gives the number of served
HTTP requests on reused sockets.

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

### Matched results

All sixteen arms on `cb4fc4b8da7437231be1b87eef746b161f9657d4` satisfied
workload correctness and sustained 10 requests per second in the
120-second large-transfer experiment. Each reachability probe denied the
unentitled recipient with HTTP 404. All arms used a four-CPU allocation and
sixteen WSGI threads. Sampled PostgreSQL connections peaked at 18 or 19,
including the fixture clients and sampler.

The values below are alternative-minus-control p95 differences in
milliseconds, in AB then BA order. A positive value is slower.

| Alternative | Ordinary mixed reporting | Publication mixed reporting | Large-transfer endurance reporting | Large-transfer endurance download |
| --- | ---: | ---: | ---: | ---: |
| Admission | +31.27 / +151.44 | −5.34 / −33.60 | −111.05 / −47.33 | −16.96 / +42.77 |
| Distribution | +8.03 / −12.06 | +62.03 / +33.90 | −53.53 / +0.34 | −31.52 / −76.79 |
| Bounded transfer pool | +57.07 / +21.62 | +71.16 / +33.82 | +29.70 / +44.78 | +25.57 / +28.84 |
| Dedicated transfer pool | +1.84 / −24.42 | +27.07 / +6.59 | +20.65 / +6.75 | +29.67 / −58.99 |

Admission reduced reporting dispatches that encountered a full local worker
and an idle peer from 351 to 178 in AB order and from 380 to 186 in BA order,
out of 682 per arm. That directly confirms some queued traffic was stranded
at an individual worker. The 120-second report executor queue p95 fell from
459.3 to 326.2 ms and from 472.5 to 381.1 ms. Time before headers outside
the measured queue, connect and WSGI intervals rose from 10.2 to 30.1 ms and
from 10.3 to 17.9 ms. The cap improved the publication workloads and made
ordinary mixed reporting slower in both orders. Neither admission arm met
every diagnostic latency gate.

Eight workers increased peak sampled web-worker RSS to 794–801 MiB versus
429–514 MiB in its paired controls, and increased publication mixed report
p95 in both trial orders. Both dedicated layouts eliminated transfer
overlap in administrative executors. Reporting p95 still rose in both
publication profiles, in both trial orders. The layouts used 12 or 14
administrative threads while receipt workers had their own admission
queues. Neither split is an accepted replacement. Queue asymmetry is a
measured contributor. It does not by itself explain the historical
standalone miss or all SQL and renderer variance.

The individual jobs retain machine-readable group gates, exact-size
transfer samples, executor observations and trial resource allocations.
[Admission](https://github.com/jeresaf/mukyakazze/actions/runs/47619020179/job/145985646090) ·
[Distribution](https://github.com/jeresaf/mukyakazze/actions/runs/47619020179/job/145985646091) ·
[Bounded transfer pool](https://github.com/jeresaf/mukyakazze/actions/runs/47619020179/job/145985645810) ·
[Dedicated transfer pool](https://github.com/jeresaf/mukyakazze/actions/runs/47619020179/job/145985646058)

The follow-up `705e058c4f148b3a380af6592b39a7c9bb20b281` completed another
sixteen exploratory arms. Admission again made ordinary mixed reporting slower
in both orders (+83.04 and +47.09 ms). Its 120-second reporting delta reversed
direction (−85.62 and +135.24 ms). One order increased overall download p95
by 2,101.91 ms. The bounded split also repeated its reporting regression in
both publication workloads. The dedicated four-thread split improved
24-second mixed reporting in this run and still worsened 120-second reporting
in both orders (+8.60 and +27.17 ms). Distribution had inconsistent
publication results and missed some applicable read budgets in both arms.
[Follow-up comparisons](https://github.com/jeresaf/mukyakazze/actions/runs/47620662390)

The same follow-up missed the mandatory scale gate on its second 4×4
repetition. Standalone listing reached 541.79 ms p95. Ordinary mixed
statistics reached 510.25 ms, listing 507.42 ms and search 529.86 ms.
Correctness passed in all three repetitions. The first and third repetitions
met their latency gates, as did the original 120-second publication profile.
The failing run recorded longer pre-WSGI and SQL times and zero TCP listen
drops. All scale repetitions use ordinary gthread and the original settings.
[Failed scale repetition](https://github.com/jeresaf/mukyakazze/actions/runs/47620662375/job/145990788621)

## Architecture decision and qualification

Retain the shared deployment topology. The same-allocation alternatives
made different workloads slower, including a repeatable reporting regression
for admission and both transfer layouts. The existing report advisory locks
fence writers across multiple reads. Keep the transaction and its locks
until measurements on a matching workload identify a safe improvement.
The replay and correctness workloads exercise identical application code in
each pool. Before promoting any pool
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
