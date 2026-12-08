# Phase 08D integrated event discovery plan

## Entry checkpoint

The verified local and remote baseline is `4d03d132fd160e1ff59d0fcc59a79018fdc134d3` on `codex/phase-05-admin-production`. Phase 08C qualified the synthetic authority and projection. Its development exception covers 08C. The owner explicitly approved the 08D extension for synthetic loopback implementation and hosted qualification on 8 December 2026. This plan is the entry deliverable. Q05 and Phase 07F remain open. Real staff accounts, operational data, public magazine delivery and external deployment are outside the synthetic scope.

## What the baseline implements

- [Phase 08A](PHASE_08A_PUBLIC_WEBSITE_SPECIFICATION.md) defines the approved-only public boundary, independently deployed frontend and acceptance gates. Its [architecture](PHASE_08A_PUBLIC_DATA_ARCHITECTURE.md) proposes ordered publication and fail-closed delivery. The [design](PHASE_08A_PUBLIC_WEBSITE_DESIGN.md) remains the visual baseline.
- [Phase 08B](PHASE_08B_PUBLIC_WEBSITE_PROTOTYPE.md) supplies the Next.js editorial website, server-rendered event discovery, calendar and mobile agenda, and the fixture adapter behind `PublicReader`.
- [Phase 08C](PHASE_08C_PUBLIC_PUBLICATION_CONNECTOR.md) adds strict synthetic commands through [authority.ts](../apps/public-web/connector/authority.ts), independent staff decisions, immutable snapshot and decision bindings, and a transactional outbox. [protocol.ts](../apps/public-web/connector/protocol.ts) seals ordered HMAC batches. [ingestion.ts](../apps/public-web/connector/ingestion.ts) applies entries transactionally and advances the separate trusted head before projection writes. [projection-store.ts](../apps/public-web/connector/projection-store.ts) enforces sequence, digest, lease, suspension and quarantine on read-only connections. Revision-bound assets are available only through the guarded public route.
- The baseline has no staff web interface, continuous dispatcher, authenticated transport endpoint, persistent dispatch cursor or repeatable multi-process demo launcher. Existing HTTP qualification calls the connector directly with synthetic data. Phase 08D will reuse those boundaries and qualify the process-to-process path.

## Proposed synthetic topology and operating commands

| Loopback port | Purpose |
| --- | --- |
| 8081 | Existing retained administrator dashboard |
| 3080 | Existing independent fixture website |
| 3081 | Integrated public website using synthetic projection only |
| 3082 | Private synthetic staff publication UI |
| 3083 | Synthetic authenticated ingestion endpoint with no browser or public UI routes |

Check port availability again at launch. Use a single small staff process, one bounded dispatcher and ingestion process, and one existing Next.js build started in projection mode. Keep state below an ignored owner-only demo directory with separate source, projection and recovery-anchor files. Use fresh synthetic staff credentials, an independent synthetic transport key and explicit process environments. Keep source files and credentials outside the public reader's filesystem permissions where supported. With only SQLite read-only flags, label the result application-level isolation. Local test results do not establish production isolation.

Provide a project-scoped launcher with `start`, `status`, `health` and `stop`. Before starting each component verify the configured path and port. After a partial start stop only processes owned by that invocation and preserve durable state. Refuse to overwrite an active instance. Stop in reverse dependency order and allow an in-flight synchronization operation to finish or time out. Keep qualification ports distinct in an isolated hosted network namespace. Use sequential build and test steps and a single browser worker.

## Implementation sequence and checkpoints

| Checkpoint | Deliverable and exit evidence |
| --- | --- |
| 1. Staff authority | Add a private loopback session boundary and server-side role checks for every command. Assign separate synthetic registrar, verifier, preparer, publisher and emergency identities. Add private ready, pending, approved, rejected, published, withdrawn and superseded views. Preview the pinned public DTO and review its dependency revisions and media rights. Show private decision history and sanitized sync state. Qualify stale/replayed commands, revoked staff, CSRF and role independence. |
| 2. Synchronization | Dispatch bounded ordered outbox pages to a separate authenticated ingestion endpoint. Persist acknowledged sequence and digest with verified response binding. Retry transient failures with capped exponential backoff and at most one in-flight batch. Recover from lost acknowledgements by replay and verify the remote head before advancing a local cursor. Use explicit authenticated catch-up and reconciliation after gaps or restore. |
| 3. Lease and failure behavior | Renew only after current source proof and verified destination head. Stop renewal during source failures, clock uncertainty, mismatched or stalled watermarks and shutdown. Keep the 30-second lease and 60-second controlled-surface withdrawal objective. Keep tombstones and recovery anchor intact across restart. Sanitize diagnostic output to transition, sequence, age and generic failure code. |
| 4. Public discovery | Preserve editorial components and feed all existing surfaces through `PublicReader`. Qualify homepage, browse, category/date/search, detail, calendar and agenda, metadata and guarded media. Distinguish empty projection, changed category/count and invalid filter/page from stale source or temporary failure. Projection mode fails closed and has no fixture fallback. |
| 5. Demonstration | Seed deterministic synthetic data and provide a scripted registration → independent verification → request → independent approval → release demo. Walk through discovery, corrected revision and superseded asset, withdrawal, emergency suspend, forced sync interruption and recovery. Preserve the fixture service. |
| 6. Hosted qualification | Add an independent workflow while preserving all sixteen existing workflows. Qualify staff browser, public browser, replay and lost ACK, process termination and restart, malformed transport, stale or skewed clock, negative authority, restored state and sanitized logs. Enforce read-only file or principal separation in hosted isolation where supported. Inspect responses and build output for private sentinels. Review and push the final SHA and check its workflow results. |

Production work still needs staff identity and recovery policy, a deployment isolation design, approved content and retention rules, separate distribution authorization and closure of applicable release gates. The loopback prototype and synthetic staff interface provide no authorization to publish real events or magazine editions.

## Synthetic implementation and demonstration

The Phase 08D supervisor starts authenticated ingestion, a bounded dispatcher, the staff UI and one separately built Next.js instance in dependency order. The browser never writes to the projection. Staff use the command service through a private session with per-action CSRF and current role and session-generation checks. The browser UI presents pinned field review, a required media-rights evidence reference, revision and decision history. Registration creates an invented courtyard event dated three days from initial demo setup. The date is persisted, so the same demo directory is reproducible across restarts.

Use the Node 22 toolchain and locked dependencies from `apps/public-web`. The build output is separate from the fixture site's build. Build once and start only one integrated demo at a time.

```sh
PUBLIC_WEB_DEMO_BUILD=1 npm run build
node --experimental-strip-types demo/cli.ts start
node --experimental-strip-types demo/cli.ts credentials
node --experimental-strip-types demo/cli.ts status
node --experimental-strip-types demo/cli.ts health
node --experimental-strip-types demo/cli.ts stop
```

The credentials command displays only the generated synthetic accounts from the owner-only demo directory. Keep their values local. For a new demo, pass a new absolute directory as the final argument to each command. A restart keeps the source, outbox, acknowledged cursor, projection and recovery evidence.

Open the staff URL on port 3082. Sign in as registrar and register the synthetic event. Sign out and verify as verifier. As preparer, enter a media-rights reference and request publication. As publisher, review the snapshot and approve, then release. Wait for synchronization to report current. Open the integrated reader on port 3081 and check the homepage, search, category/date filters, calendar and event detail. As preparer, request a replacement with changed public copy, then approve and release under the publisher account. Check that the old asset URL is unavailable. Suspend and resume with the emergency account. Withdraw the latest revision as publisher and confirm that it disappears from all public surfaces. Stop and restart the demo to verify the withdrawal persists.

The dispatcher authenticates each loopback request and checks nonce-bound authenticated acknowledgements. It persists its acknowledged sequence and digest, checks the destination and source watermarks on each pass, and reapplies missing ordered entries after a lost reply or a restored projection. One batch is in flight at a time. Transport errors use bounded exponential backoff. The reader remains fenced when synchronization stalls, the process clock is uncertain, or the anchor and projection differ. After a backward clock jump, synchronization requires one full lease interval of stable wall and monotonic readings before obtaining a new authenticated watermark. See the [R1 stability record](PHASE_08D_R1_LOCAL_OPERATIONAL_STABILITY.md) for forward clock corrections and local operating commands. Recovery never resets the trusted anchor. The provisional 30-second lease and 60-second withdrawal objective remain in effect.

The demo process opens the public projection with SQLite read-only authority and receives no staff credential, source path or transport key. Hosted qualification also checks filesystem access under a separate Unix principal and uses a loopback-only network namespace. The local launcher runs demo components under the invoking user. Real production identity, filesystem principals, independent network controls, key rotation and clock/recovery operations require separate qualification.

The dedicated hosted workflow exercises the staff UI and public lifecycle, guarded assets, authentication, interrupted synchronization and loss of freshness, replay, withdrawal and recovery. Existing Phase 08C tests retain lower-level authorization, stale-command, ordering and restore coverage.

The retained dashboard was restored using its existing startup script. The first attempt timed out waiting for Django; the retry succeeded after the existing container became healthy. The container and image identities and PostgreSQL volume were checked against R7 before startup. No retained migration or replacement was performed. Local typechecking and eight focused connector checks passed; the built HTTP and browser suites are verified through hosted qualification.
