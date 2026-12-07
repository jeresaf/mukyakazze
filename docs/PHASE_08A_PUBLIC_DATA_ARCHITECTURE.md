# Phase 08A public data architecture and threat model

Proposed design for [Phase 08A](PHASE_08A_PUBLIC_WEBSITE_SPECIFICATION.md).

## Existing sources and authority

| Internal source | Relevant data | Publication boundary |
| --- | --- | --- |
| Event, Occurrence, Price, Verification | Event title/description, category/promoter, instance start/end, editorial date, cancellation, price tiers, source/notes and workflow decisions | Verification is an eligibility prerequisite. A new explicit public authorization is required per pinned occurrence projection. Changes to the underlying Event, Price, catalog or media must be considered even if the occurrence version stays the same. |
| Category, Venue, Area, City, Promoter, Sponsor, MediaAsset | Taxonomy, names, location, addresses, websites, contact fields and asset bytes | Active directory status is an internal selection rule. Approve individual public fields. Review and re-encode media, strip metadata and use separate public-purpose storage. |
| Issue, IssueEvent, ComingUp | Weekly cover and issue settings, selected occurrence revisions, editorial picks, paid-feature flags and teaser inputs | Issue membership or teaser entry grants no event publishing rights. Approve public issue copy separately. Review every rendered page and embedded link for privacy and rights. |
| RenderJob, ArtifactVersion, ArtifactReference | Requester-scoped render, manifest and immutable custody links | Private previews, paths, render payloads, captions, manifests and backup material stay inside custody. An approved delivery derivative has its own revision and checksum. |
| MagazinePublication, PublicationVersion, PublicationDecision, PublicationRecipient, DistributionEvent | Version and issue binding, approval, release, quarantine, recipient access and history | Phase 06F uses independent Publisher control and authenticated, expiring named grants. The current delivery service checks current independent authorization, revision binding, quarantine, custody availability and recipient validity. Public approval is a separate audience and uses dedicated delivery routes. |

Implementation evidence: [event models](../backend/events/models.py), [catalog models](../backend/catalog/models.py), [editorial models](../backend/editorial/models.py), [publication services](../backend/editorial/publication.py), [publication API](../backend/editorial/publication_api.py), [06F workflow](PHASE_06F_MAGAZINE_PUBLICATION.md).

## Deployment and trust boundaries

```mermaid
flowchart LR
  A[Private admin and publication authority] --> O[Transactional outbox]
  O --> E[Private validating exporter]
  E -->|Authenticated versioned batches| I[Private projection ingestion]
  I --> R[(Public-only read model)]
  I --> M[(Private delivery derivative storage)]
  B[Anonymous browser] --> N[Public Next.js routes]
  N --> P[Scoped public reader]
  P --> R
  P --> M
```

Build one independently deployed Next.js app with server-rendered routes and same-origin read handlers. The reader identity can query the public projection and stream derivatives through a guarded route. The ingestion job owns writes and accepts authenticated push from the private exporter through a separate private endpoint. Separate credentials, networks and bucket permissions. No route from the reader into Django, staff networks or operational PostgreSQL. Anonymous clients have no datastore credentials or ability to submit publication actions.

A direct read-only admin DB role or API wrapper still shares the operational trust boundary and creates coupling to operational schema and workload. A static export would be cheap and fits the fixture prototype, but revocation of cached pages and files would depend on redeploy and cache propagation. Recommend a separate projection with guarded delivery for production so authority decisions control browsable content without querying the administrative database during requests.

## Public DTO and interfaces

Use closed versioned JSON schemas with all keys enumerated and no generic model serialization. Opaque public IDs and stable URL slugs are assigned at first release. Contract dates use ISO 8601 and timestamps carry offsets. Display actual occurrence start and end in Africa/Kampala, sorting by instant then public ID. Editorial dates remain private. An upcoming list uses start at or after now. Past-event visibility is an explicit policy. Optional display values are null or empty arrays under a documented schema.

| Object | Allowed payload |
| --- | --- |
| Event summary | Public ID, slug, title, start timestamp, nullable end timestamp, category label/slug, approved venue label/locality, cancellation badge if approved, thumbnail with alt text, approved price summary. |
| Event detail | Summary plus approved plain-text description, approved display organizer name, approved venue address, bounded price list with label, kind and integer UGX amount where applicable. Free and unknown are distinct. Outbound HTTPS links require independent review and policy approval. |
| Category and optional directory item | Public ID, slug, approved label and description, locality and reviewed website when applicable. Listed items require explicit permission and current relationship checks; no contact fields. |
| Magazine edition | Public ID, stable issue slug, approved issue number, issue date, title, summary, cover derivative and accessible reading or download link. Asset descriptors expose approved alt text, media type and dimensions or size when needed. |
| Information pages | Independently reviewed public copy and organization-owned contact channel, via versioned site content. |

Public interface prefix `/api/public/v1`. GET or HEAD only. Proposed endpoints `/events`, `/events/{slug}`, `/categories`, `/editions`, `/editions/{slug}`, and `/assets/{public-id}`. Directory routes are conditional. Browse and calendar share events, with strict optional `from` inclusive, `to` exclusive, `category`, `q`, `cursor` and `limit` values. Proposed limits are 100 search characters, 31 days per explicit request, default 20 items and max 50. Requests use validated parameters and stable ordering. Default browse uses an upcoming window and allows explicit navigation to later dates. Bind opaque cursors to filters and projection generation. Return 400 for invalid filters or cursors, 404 uniformly for unknown or inactive resources, 405 for unsupported methods, 429 for rate limits and 503 for unavailable freshness or storage. Return generic public error codes and no internal identifiers or traces.

## Release lifecycle and invalidation

1. Prepare a complete DTO with reviewed field values and approved derivative inventory. Pin the exact snapshot digest and dependency revisions. Event verification and current eligibility, or issue editorial approval and verified release binding, must pass. Any new audience needs explicit owner-approved policy.
2. Independently authorize the public audience. Enforce staff separation in the private service, including conflicts from editorial contributors and approvers for magazines. Recheck live authorizer, permissions, content revisions and media rights at release. Preserve decisions and idempotency records privately.
3. Commit release and its monotonic sequence to the private outbox atomically. The exporter sends authenticated, integrity-checked batches with schema version, sequence, operation, public ID, revision and bounded freshness evidence. Ingestion validates the complete batch, rejects gaps and conflicting replay, stages assets and atomically advances the active pointer. No partial graph becomes visible. Record audits privately.
4. Invalidation emits tombstones for explicit withdrawal, eligibility or rights loss, stale dependencies, revocation under policy and emergency suspension. A replacement activates the new revision and deactivates the predecessor together. An issue landing slug may resolve to the current approved edition; a withdrawn file or historical revision URL returns 404. If an edition refers to removed event content, suspend it pending review where the change makes the distributed edition unsafe.
5. Initially use dynamic rendering and `Cache-Control: no-store` on publication-bearing HTML, JSON, sitemap, metadata and assets. Disable CDN stale/error serving, Next.js static generation and persistent browser/service-worker caches for these routes. Keep derivatives in a bucket without public URLs; authorize new requests on the active projection before streaming. Avoid signed download URLs initially. Cache fingerprinted interface assets independently. Purging search engine and social copies is best-effort; delivered copies or already admitted streams may persist.
6. Provisional target for owner approval: withdraw across all controlled surfaces within 60 seconds of private commit, with a 30-second freshness lease and bounded clock skew. Only renew freshness for projections caught up through a trusted source watermark, including withdrawals; an outage, lag, sequence gap or clock uncertainty expires the lease and returns 503. Monitor end-to-end propagation, test the bound under failure, and provide an emergency public-serving kill switch.
7. On restore, keep public serving disabled until the restored state is reconciled against a trusted later high-water mark, tombstones, live authority and artifact checksums. Rebuild if needed. Roll back application code only with a compatible current projection and monotonic sequence; preserve revocations across rollback. Keep source and delivery stores separately recoverable.

## Threat and control matrix

| Threat | Control | Evidence to require |
| --- | --- | --- |
| Draft or private data slips through a nested field, build bundle or search index | Closed schema and explicit mapping at both boundaries. Public-only indexes. Distinct file derivatives, metadata stripping and human review. | Canary fields and artifact inspection across API, HTML, metadata, logs and build output. |
| Insider publishes their own draft or promotes a named grant to anonymous | Permission and independence checks in publication service, pinned digest, separate explicit audience transition and private audit. | Negative cases for creator, contributor, stale approver and named grant. |
| Old URL or cached HTML exposes withdrawn content | Active-pointer checks on every request, no-store and tombstones. No direct bucket URL. | Probe old slugs, file routes, range requests, sitemap, filters and metadata during withdrawal and outage. |
| Replay, concurrent releases or restore resurrects a superseded version | Ordered idempotent ingestion, atomic pointer and tombstone updates, quarantined restores, trusted watermark. | Out-of-order, duplicate, conflicting and restored update tests. |
| Stored markup, malicious links or media execution | Plain text escaping, URL/scheme allowlist, media decode/re-encode, reviewed PDF derivatives, restrictive CSP and content-type enforcement. | Synthetic hostile inputs and inspection of rendered output and browser headers. |
| Enumeration, costly queries or scraping affects service | Bounded inputs and output, indexing, rate limits and no unbounded exports. Monitor without retaining raw searches by default. | Isolated saturation test and generic missing/inactive responses. |
| Public compromise reaches administrator or private custody | Isolated accounts, network, origin, credentials and storage; scoped read role, no staff auth forwarding. | Network/permission assertions and CI artifact review. |
