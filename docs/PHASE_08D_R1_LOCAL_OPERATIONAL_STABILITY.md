# Phase 08D-R1 local operational stability

Baseline `0fbbb04e875116b72c8f4cee121aa5d2a916f477` on `codex/phase-05-admin-production`. Scope remains synthetic loopback operation. Q05 and Phase 07F remain open.

## Diagnosis

The demo had already stopped after a readiness timeout. Its private status file recorded an acknowledged sequence of 1 and an unavailable dispatcher. The source outbox, projection and trusted anchor were all at sequence 1. Read-only SQLite quick checks passed on all three databases, with the rollback journal mode in use. The anchor had stopped advancing, so the reader correctly rejected expired content. There was no evidence of divergent sequences, a withdrawn event reappearing, or a corrupt database.

The supervisor log repeatedly alternated between transport status and clock errors. A local 500 ms clock sampler observed a 4,267.9 ms wall interval alongside 500.3 ms on both monotonic and boot clocks, a **3,767.6 ms forward wall correction**. The original absolute-difference check treated forward and backward corrections alike and required another full 30 seconds of stability in both workers. Freshness renewal therefore stopped while the supervisor waited for a usable reader. The recorded clock correction reproduces the direction and magnitude that activated that path.

Resource contention was also visible. WSL reported 1,813 MiB memory, 738 MiB of 1,024 MiB swap in use, and a 12.72% ten-second full memory-pressure average at preflight. The fixture Next.js development server was on 3080 with roughly 140 MiB RSS, and the existing dashboard was on 8081. The current boot recorded zero kernel OOM kills. These observations establish resource pressure and the clock-induced lease failure. They do not establish an OOM kill, a specific root cause for the fixture HTTP timeouts, or SQLite contention as the cause of the lease failure.

## Corrections

The synchronization clock rebases across a forward correction. Backward corrections still require a full stable lease interval before obtaining a new authenticated watermark. The reader enforces both the original 30-second signed wall deadline and a boot-bound monotonic deadline reflecting the remaining lease at ingestion. Both must be valid. Replayed issuance cannot reset the monotonic deadline. A different boot requires fresh proof, even if a time value appears recent. The trusted lease is stored atomically with its signed watermark in the existing recovery-anchor database. An anchor written before R1 has no monotonic lease and remains unavailable until an authenticated renewal arrives.

Routine heartbeats update the trusted proof without rewriting unchanged projection state or reparsing every active snapshot. Ordered ingestion still validates changed snapshots and retains the original replay, tombstone and recovery checks. The authenticated status request remains available during clock uncertainty. Synthetic diagnostics report sequence, lease age, and a sanitized failing stage such as clock, timeout, storage or apply. Source content, credentials and transport keys stay private.

The local operating sequence uses one Next.js process at a time and reuses existing build output when switching or restarting. The demo launcher starts ingestion, staff, dispatcher and the integrated reader in dependency order. It continues to supervise their ownership and shuts down only its own children. The retained dashboard and PostgreSQL are outside the launcher.

## Operating handover

Run these commands in `apps/public-web` with the repository's Node 22 toolchain. Build the selected profile only when its production output is missing or stale after a relevant source change.

| Operation | Command |
| --- | --- |
| Start the fixture website on 3080 | `PUBLIC_WEB_MODE=synthetic NEXT_TELEMETRY_DISABLED=1 npm start` |
| Build the fixture if missing | `NEXT_TELEMETRY_DISABLED=1 npm run build` |
| Build the integrated demo after a reader change | `PUBLIC_WEB_DEMO_BUILD=1 NEXT_TELEMETRY_DISABLED=1 npm run build` |
| Start or recover the integrated demo on 3081–3083 | `node --experimental-strip-types demo/cli.ts start` |
| Check the demo, fixture and administrator HTTP status | `node --experimental-strip-types demo/cli.ts status` |
| Check demo readiness only | `node --experimental-strip-types demo/cli.ts health` |
| Inspect synchronization and sequence state | `node --experimental-strip-types demo/cli.ts diagnose` |
| Stop only the integrated demo | `node --experimental-strip-types demo/cli.ts stop` |

Stop a foreground fixture server with Ctrl+C before starting the integrated demo on this laptop. After editor interruption, run `status` first. If the existing demo is healthy, keep it running. If it has stopped, reuse its directory with `start`. If the supervisor is alive but remains unavailable, use `diagnose`, then `stop` followed by `start` when appropriate. Keep the source, projection, anchor and checkpoint together across restarts. A restored or expired lease is unavailable until reconciliation. Never remove the anchor or manually advance acknowledgements to clear a failure.

The separately operated retained administrator dashboard uses `./scripts/local-dashboard.sh health` from the repository root. Staff credentials for the synthetic demo are available locally through `node --experimental-strip-types demo/cli.ts credentials`. See the [Phase 08D procedure](PHASE_08D_INTEGRATED_EVENT_DISCOVERY.md) for the synthetic role walkthrough.

## Local qualification

TypeScript checking and nine focused connector tests passed, including the new duplicate-deadline and boot-fencing regression. The HTTP suite was reserved for hosted CI. A single local production build completed with one worker. The fixture was stopped intentionally before integrated qualification. Restarting and switching synthetic data directories reused that build.

The first 109.200-second attempt returned 163 successful responses out of 164; a guarded-media request failed at transport with no HTTP status. No request returned HTTP 503, and acknowledgement remained current at sequence 2. The repeat consumed every response body and used a fresh connection for each probe. It returned 192 of 192 successful responses over 105.404 monotonic seconds, with a 116.152-second wall-clock span and a maximum four-request batch duration of 884 ms. The different wall and monotonic spans are consistent with forward clock corrections during operation.

The disposable lifecycle independently registered, verified, requested, approved and released one synthetic event. Its replacement made the earlier guarded asset unavailable in 1.116 seconds after the release response. Emergency suspension became unavailable in 0.533 seconds and resume returned the event in 1.564 seconds. Pausing only the dispatcher exposed a fail-closed response after 26.233 seconds, measured from the pause rather than the last issuance. Resuming it restored access in 0.544 seconds. Withdrawal produced a public 404 in 1.593 seconds after the command response. The detail, listing and guarded asset checks showed removal. A controlled stop and restart retained acknowledged sequence 5 and returned 404 for both the event and withdrawn asset.

Historical supervisor logs identify a readiness timeout followed by another successful startup. The R1 fixture shutdown, demo stops between profiles, dispatcher pause, and disposable restart were deliberate. The retained dashboard and its data were kept in place. An actual WSL shutdown was avoided because it would have interrupted the retained dashboard. Boot-ID fencing was tested with a simulated boot change.

### Five-minute owner-demo window

The existing synthetic demo passed **302.558 monotonic seconds** on 8 December 2026, starting at 09:04:41 Nairobi time. The fixture remained stopped and the retained administrator dashboard remained running. No further local build ran during the measurement.

| Measurement | Result |
| --- | --- |
| Regular probe batches | 59, approximately five seconds apart |
| HTTP probes | 236 of 236 HTTP 200 across staff health, event list, event detail, and guarded image |
| Lease-expiry responses and transport faults | 0 HTTP 503 and 0 transport errors |
| Acknowledgement and destination | Sequence 1 throughout, with 59 distinct advancing signed watermarks |
| Age of last acknowledgement | 11–1,482 ms |
| Age of signed watermark | 37–5,147 ms |
| Four-request batch time | 43–702 ms |
| WSL available memory | 714–780 MiB |
| WSL swap in use | 575–581 MiB |
| Wall-clock span | 338.428 seconds |

The retained dashboard, fixture files and synthetic demo data remain separate. The fixture is intentionally stopped for single-instance operation. The person using the laptop may switch profiles using the commands above. This qualification covers the measured local window and synthetic controls. Production isolation, clock infrastructure and capacity remain separate release work.

Hosted qualification uses the existing [connector](../.github/workflows/public-connector-qualification.yml), [integrated publication](../.github/workflows/integrated-publication-qualification.yml), and [fixture prototype](../.github/workflows/public-prototype-qualification.yml) workflows. All seventeen workflow definitions are preserved.

## Phase 08E planning handoff

With local event delivery qualified, the next planning slice is a synthetic magazine adapter. Start by reconciling [Phase 06F](PHASE_06F_MAGAZINE_PUBLICATION.md) with a separate public-edition audience decision. A named-recipient grant does not grant anonymous access. Design a reviewed edition snapshot and a separate rights-cleared derivative, with accessible reading, guarded delivery, and withdrawal and supersession of both the edition page and exact file URLs. Keep preview, render custody, private annotations and internal identifiers out of the public store.

Plan isolated qualification for denied unapproved editions, stale authority, rights revocation, same-issue replacement, byte integrity, and restore fencing. Reuse the measured publication lease and transport controls. Owner decisions on public audience, staff independence, accessible format, rights and retention, and acceptable withdrawal behavior remain open. Obtain separate approval before implementing the magazine adapter or enabling external delivery.
