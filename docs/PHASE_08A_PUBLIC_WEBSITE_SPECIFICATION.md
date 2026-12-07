# Phase 08A public website specification

Planning baseline `e8f0066da9ae6c96bf8f8335bd04dcc2d6f9ddfe` on `codex/phase-05-admin-production`. R7 completed retained local administrator acceptance. Q05 remains a prerequisite for public frontend coding under the original roadmap. The owner subsequently approved the narrowly scoped [Phase 08B development-sequence amendment](PHASE_08B_PUBLIC_WEBSITE_PROTOTYPE.md) for synthetic loopback prototyping while Q05 remains open. Q06/Q07 evidence must support the relevant publication workflows before connecting a real publisher. Phase 07F remains blocked pending dedicated Linux performance qualification and outstanding release acceptance. Phase 08A authorizes planning only.

Read with the [architecture, data contract and threat model](PHASE_08A_PUBLIC_DATA_ARCHITECTURE.md) and [visual and component specification](PHASE_08A_PUBLIC_WEBSITE_DESIGN.md).

## Requirements reconciliation and traceability

The repository's original v1.0 SRS defers public browsing and the roadmap assigns a responsive Next.js frontend to Phase 08. The architecture specifies approved snapshots or allowlisted DTOs and the original test strategy calls out accessibility, responsive layout, SEO, caching and invalidation at Q08. The original archive itself is unavailable in this checkout. The review uses the checked-in baseline and preserved workbook mappings. External promoter accounts, ticket payments, native apps and AI remain deferred outside this website scope. FR-01–11 and FR-13 were scoped to administrative operations. FR-12 was an enabling publication contract, with subsequent Phase 06F delivery limited to named recipients. No individual public screen is an original SRS requirement.

| ID | Origin | Public outcome and proposed priority | Administrative dependency and acceptance |
| --- | --- | --- | --- |
| PUB-01 | Original SRS scope, roadmap Q08 | Responsive public browsing in independently deployable Next.js site | Read only approved outputs. Mobile and desktop navigation work with no staff login. |
| PUB-02 | Original SRS release boundary, architecture, Q08 | Publication-safe read interface | FR-01/04/09/10/11/12 and Phase 06F inform approval, versioning and denial. Tests show no draft, private or revoked data across any public surface. |
| PUB-03 | Original Q08 and baseline NFR direction | Accessibility, SEO, caching and invalidation | WCAG 2.2 AA design target, keyboard and assistive technology review, canonical URLs and sitemap based on active public records. Document and measure withdrawal and cache behavior. Administrative performance and RPO/RTO targets stay with their existing gates. |
| PUB-04 | Proposed MVP | Homepage and upcoming events | FR-03/05, Event and Occurrence. Show authorized occurrences in chronological order, with optional authorized issue promotion. |
| PUB-05 | Proposed MVP | Event detail by occurrence | FR-02/03/04/05/09, Occurrence, Event, Price, Venue, Promoter, MediaAsset. Confirm Kampala time, overnight end, price display and approved media; private notes and contacts absent. |
| PUB-06 | Proposed MVP | Categories and bounded search/date/category filters | FR-02/03/05, Category and occurrence start. Counts and matches use active public records. URL filters survive back navigation and pagination. |
| PUB-07 | Proposed follow-on | Calendar sharing event filters | FR-05 and Occurrence. Actual Kampala civil dates drive date buckets. Mobile agenda is the accessible equivalent of the month grid. |
| PUB-08 | Proposed embedded MVP; standalone directory follow-on | Venues and organizers | FR-02 and Venue/Promoter. Display reviewed public labels. Dedicated pages and populated directories require separate approval and enough content. |
| PUB-09 | Proposed conditional release | Authorized magazine editions | FR-06/09/11/12, Issue, IssueEvent, PublicationVersion and verified render. Public audience approval and artifact review are independent of named grants. Withdrawal tests include direct file URLs. |
| PUB-10 | Proposed MVP | About and Contact pages | FR-13 informs labels. Use owner-supplied organizational copy and public address only. No forms or submissions in first release. |
| PUB-11 | Proposed MVP | Social sharing metadata | FR-03/06/09 and approved DTO fields only. Verify title, description, canonical link and optional rights-cleared image on active detail pages. |

Sources: [SRS](SRS.md), [roadmap](IMPLEMENTATION_PLAN.md), [architecture](ARCHITECTURE.md), [Q08 test strategy](TEST_STRATEGY.md), [workbook mapping](workbook_mapping.csv), [Phase 06F](PHASE_06F_MAGAZINE_PUBLICATION.md), [R7 record](PHASE_07E_R7_BACKEND_CUTOVER_AND_LOCAL_ACCEPTANCE.md).

## Development isolation

Proposed `apps/public-web/` with its own lockfile, config, test scripts and `fixtures/v1/` authored from scratch. Start with one process on `127.0.0.1:3080`, using an in-process fixture adapter behind the future reader interface. A later standalone contract test may use `127.0.0.1:3081` only while needed. Use a public-specific configuration namespace and explicit fixture mode that fails startup if the mode or store is missing. CI uses clean checkout and synthetic inputs. Later integration tests may use a disposable project named `mukyakazze-public-test` with new synthetic storage, isolated network and explicit cleanup.

Development receives no retained environment file, database DSN, staff cookie, internal preview, editorial content or custody mounts. No shared Docker project or volumes. No public tunnels, external test sharing or host binding beyond loopback in local development. Use sequential lint, typecheck, contract checks and one browser worker. Run build and browser checks separately and stop disposable services after validation. Performance and full browser matrices run on dedicated CI or qualified Linux infrastructure.

## Verification and acceptance

| Gate | Evidence and exit criterion |
| --- | --- |
| Contract | Strict schemas validate fixtures, ingress and egress. Unknown fields fail import. Screen/API snapshots inspect HTML, embedded data, media, headers, sitemap and metadata using synthetic private canaries. |
| Authority | Integration tests cover same-actor denial, stale revision, replay, withdrawal racing release, deactivated approver, quarantined restore and missing evidence. A copied old media URL returns 404 after withdrawal, and stale projections return 503 with no body residue. |
| Behavior | Browser tests cover browse, filters, page cursors, detail links, calendar dates/month changes, empty/error states, supersession and magazine delivery if approved. Fixtures cover Free, unknown and priced events, overnight start differing from editorial date, recurrence with one withdrawn occurrence, and cancelled events under approved policy. |
| Accessibility | Automated checks plus manual keyboard, zoom/reflow, screen reader, focus and reduced motion review. Magazine availability requires a reviewed accessible PDF or equivalent HTML. |
| SEO and operations | Validate canonical URLs, approved-only structured data and sitemaps, noindex on preview, failure handling, signed-feed monitoring, measured invalidation, recovery/tombstone drill and tested rollback. Assess public performance separately using owner-agreed traffic, device/network and asset budgets. |
| Q08 owner review | Approve actual content, design, legal/rights decisions, audience policy, public operations and evidence. Obtain separate deployment and external distribution authorization. |

## Phase 08 sequence

| Phase | Deliverable | Entry and exit |
| --- | --- | --- |
| 08A | Requirements, data boundary, design and isolated prototype plan | Document decisions and obtain owner review. No implementation. |
| 08B | Loopback-only Next.js prototype and fixture contract | Proceed under the owner-approved synthetic loopback amendment. Review mobile/desktop navigation and UI states against synthetic content. |
| 08C | Read model, export schema and connector qualification | Approve public audience, roles, content fields and withdrawal SLA. Exercise release, revocation, outages, replay and restore with synthetic data in isolation. |
| 08D | Event browsing and discovery | Wire prototype to isolated reader. Qualify filters, browse, SEO and accessibility. Add calendar/directories when prioritized. |
| 08E | Magazine publication adapter if approved | Confirm Q06/Q07 publication evidence and public rights, accessible edition format and dedicated egress. Qualify artifact verification and withdrawal. |
| 08F | Q08 qualification and release review | Confirm Phase 07F and applicable release gates, validate privacy, operations, performance and recovery. Separate written authorization required for deployment or external distribution. |

## Owner decisions

1. Confirm Q05 evidence and priority for calendar, directories and magazine.
2. Approve public-event and public-edition authorizers, separation of duties, emergency withdrawal authority and staffing cover.
3. Decide cancellation visibility, archive retention, withdrawal latency, recovery objectives and whether revoked approver authority withdraws already released content. Default design below fails closed on revoked authority.
4. Confirm location scope, language, brand assets and font rights, organizational contact, privacy notice, media/edition rights, and whether outbound ticket and venue links are permitted.
5. Confirm domain, hosting, support responsibilities, traffic targets and launch authorization. Analytics, personalization and accounts are outside the proposed first release.
