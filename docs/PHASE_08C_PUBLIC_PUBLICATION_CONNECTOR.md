# Phase 08C public publication connector

## Entry checkpoint

Baseline `2e9732555daa41442f370abdf46e7b755640f72c` on `codex/phase-05-admin-production`. The owner reported that the Phase 08B prototype started successfully at localhost:3080. This records owner-observed startup. Full manual accessibility and functional acceptance remain open.

The [Phase 08B exception](PHASE_08B_PUBLIC_WEBSITE_PROTOTYPE.md) covers synthetic loopback prototyping. The proposed extension covers a synthetic-only publication domain, offline or loopback export and ingest, a disposable projection, and dedicated hosted qualification using invented records. On 8 December 2026 the owner explicitly approved that extension, including disposable schema initialization and hosted CI before full Q05 acceptance. Q05 and Phase 07F remain blocked. Real publisher integration, real records, production workflows and external deployment require separate authorization.

## Provisional synthetic policy

| Decision | Proposed rule |
| --- | --- |
| Independent approval | Registration, verification, request preparation and publication approval are separate capabilities. The approver must have current authority and be independent of the registration, verification and preparation actors. Release rechecks both authority and dependency revisions. |
| Public fields | Use an explicit mapping to the existing strict public event contract. Approve labels and public copy per snapshot. Exclude internal contacts, source/evidence, notes, users and staff history. No automatic release from verified status or magazine grants. |
| Media | Review rights and alt text with the snapshot. Use distinct verified derivatives, strip metadata and require a live authorized reference on delivery. |
| Cancellation | Default to withdrawal. A visible cancellation would require an explicitly authorized replacement and separate owner policy. |
| Withdrawal and supersession | Withdraw immediately in private authority and emit an ordered tombstone. Publish corrected snapshots with a new revision. Activate replacement and deactivate its predecessor atomically in the reader. |
| Emergency suspension | An independently scoped emergency capability may stop serving. Resume only after reconciliation and a fresh authorization check. |
| Retention | Serve active content only, with no historical public URLs. Preserve internal evidence and tombstones for replay and restore safety; confirm retention and deletion policy before activation. |
| Freshness and recovery | Synthetic 30-second lease and 60-second controlled-surface withdrawal objective. Stop serving on lease expiry, gap, or untrusted restore. Reconcile against a trusted later sequence watermark before serving. |

## Architecture and transition proposal

Reuse the Phase 08A trust boundaries. The publication authority commits the decision and ordered outbox record together. A separate ingestion identity validates a strict signed versioned envelope, source, sequence, message digest, clock bounds and nested payloads before an atomic update. Identical duplicates are acknowledged, conflicting replays and gaps quarantine the reader. A withdrawal tombstone fences older revisions. Freshness is renewed only when the projection reaches the trusted source watermark. Recovery must carry forward later tombstones or rebuild from a trusted head.

A request pins the occurrence and dependency revisions, mapped snapshot digest and rights attestation. The transitions are pending approval to approved or rejected, approved to released, and released to withdrawn or superseded. Emergency suspension governs serving independently. Evidence is immutable; idempotency binds request keys to command payloads and actor. Compare current revisions and serialize transitions per publication to resolve release and withdrawal races. Catalog, source, rights or approver changes invalidate affected snapshots. Existing Phase 06F delivery remains authenticated and recipient-scoped.

Keep fixture mode and the editorial design. Add a server-only reader behind the existing `PublicReader` interface. The reader may access only the isolated public projection and guarded derivatives. Use strict DTOs for categories, summary/detail, approved venue and organizer labels and asset descriptors. Use no-store for data-bearing responses. Unknown and inactive resources return generic 404; stale, suspended or quarantined readers return generic 503 across listings, search, calendars, metadata and assets.

## Future staff interface

Use a private publication queue with Ready for publication, Pending approval, Published, Rejected, Withdrawn and Superseded states. Show immutable release input and reviewer checklist, pending synchronization and last acknowledged sequence, with explicit stale/degraded states. Include private history with actor, reason, revision, timestamp and replacement chain. Show actions according to server permissions and recheck eligibility on submit. Preview via an isolated private route. Use synthetic data for interface qualification.

## Qualification plan

Run sequentially against disposable records. Test stale and revoked authority, forged or malformed batches, unknown nested fields, duplicate and conflicting replays, gaps, racing withdrawal, stale read surfaces, direct media access, restore quarantine and tombstone fencing. Inspect HTML, JSON, metadata, search, logs and build output for synthetic private sentinels. Verify network isolation and separate read/ingest privileges. Preserve the existing fifteen hosted workflows and add dedicated connector qualification only after approval. See implemented scope and qualification commands below.

Owner decisions include public role assignments and segregation, field and media rights, cancellation and retention rules, emergency and recovery ownership, and freshness objectives. Real activation and deployment remain separate decisions.

Sources: [08A architecture](PHASE_08A_PUBLIC_DATA_ARCHITECTURE.md), [08A specification](PHASE_08A_PUBLIC_WEBSITE_SPECIFICATION.md), [08A design](PHASE_08A_PUBLIC_WEBSITE_DESIGN.md), [06F controls](PHASE_06F_MAGAZINE_PUBLICATION.md).

## Implemented synthetic slice

The isolated modules live in `apps/public-web/connector/`. They use separate SQLite files for source authority/outbox, public projection, and the trusted recovery anchor. Each schema is initialized through its synthetic constructor. The source transaction serializes staff changes and publication commands, and commits immutable evidence with any outbox operation. Registration stores the explicitly mapped draft separately from the synthetic private record. Approval pins a digest, dependency generations, rights attestation, and authorizer generation. Source changes invalidate the current publication and require reverification. A copy-only correction can replace an active revision in a single release without changing verified logistics. A withdrawal, cancellation or invalidation requires refreshed source evidence and a new approval before a later version can appear. Rights review is simulated with an internal evidence reference and the only deliverable derivative is an embedded synthetic PNG.

The sealed v1 envelope uses a separate synthetic HMAC key, an ordered SHA-256 entry chain and a source watermark including sequence, head digest, issuance time and suspension. The ingestion capability verifies the sealed body before processing. Apply commits atomically and exact replays are harmless. The separate anchor advances first, so an interrupted apply or an old projection restore is unavailable until reconciliation. A caught-up authenticated watermark is required to leave quarantine. Preserve the anchor outside projection backup and restore. For source restore or key loss, halt serving and reconcile against independently preserved later evidence before issuing a new watermark. This slice has no network ingestion service, operational database connector, long-running scheduler, or runner-independent recovery authority.

The app uses a read-only SQLite connection and receives only the projection and anchor paths in `PUBLIC_WEB_MODE=synthetic-projection`. It has no source path, writer handle, signing key or write HTTP route. Local development defaults to the original fixture adapter. Built servers require an explicit mode. Isolated HTTP qualification starts the built app on loopback port 3081. Asset paths bind the active event ID, revision and digest. An old asset path returns 404 after replacement or removal. Publishing data remains no-store and the site remains noindex. In a future service deployment, enforce read-only mounts or separate filesystem principals in addition to the reader role. Local SQLite qualification does not establish a production filesystem or network policy.

Run from `apps/public-web` with the locked Node 22 toolchain:

```sh
npm run typecheck
node --experimental-strip-types tests/connector.test.mjs
```

The independent hosted workflow builds sequentially and executes the connector suite in a loopback-only Linux network namespace. It covers synthetic release, stale approval, races, replay, restoration, HTML and JSON, calendar and search, metadata, guarded media, logs and build artifacts. The existing prototype workflow covers the fixture UI and browser accessibility automation. The hosted run is the evidence source for the exact delivered Git SHA.

Local qualification passed TypeScript checking and eight focused connector tests using disposable SQLite files. The HTTP test was reserved for the hosted Linux workflow. The owner-observed startup is the only manual prototype acceptance recorded here. Production review still needs approved retention periods, content and media policy, staff assignments, public operations, and an independently qualified recovery and isolation topology.
