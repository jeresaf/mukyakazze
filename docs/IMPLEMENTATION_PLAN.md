# Delivery roadmap and phase gates
Admin release is the first milestone. The owner approved a narrow development-sequence amendment for Phase 08B: synthetic, loopback-only public prototype coding may proceed before Q05 acceptance. This approval covers neither production deployment, connection to real administrative records, nor external publication. Q05 and Phase 07F remain open.
| Phase | Work packages | Exit gate |
|---|---|---|
| 00 | source inventory, requirements, mapping, ADR, logical model, workflows, permission/API design, baseline | Q00 design review; current package |
| 01 | repository bootstrap, Docker, PostgreSQL, Django custom user, migrations, session/CSRF, roles, audit core, React shell, CI | Q01 |
| 02 | categories/areas/venues/promoters/sponsors, media storage, upload rights, admin screens | Q02 |
| 03 | event/occurrence/price models, verification services, search, recurrence, overnight handling, browser workflows | Q03 |
| 04 | issue and editorial modules, cover/picks/grid/features/teasers, readiness | Q04 |
| 05 | workbook import/export, reporting, operational security, backup and restore, staging/UAT | Q05 admin go-live |
| 06 | renderer adapter and snapshot contract, HTML/PNG/PDF/caption | Q06 |
| 07 | final approval, versioned release, corrections and distribution | Q07 |
| 08 | responsive public Next.js frontend, starting with the isolated [Phase 08B prototype](PHASE_08B_PUBLIC_WEBSITE_PROTOTYPE.md) | Q08 |
| 09 | MCP/AI draft assistance | scoped permission and human review |
| 10 | external promoter/commercial expansion | separate owner acceptance |
| 11 | mobile and other integrations | separate owner acceptance |

## Approved operational integration workstream

The owner approved the [Phase 09A design](PHASE_09A_OPERATIONAL_INTEGRATION_PLAN.md) as a workstream for the outstanding Q05–Q08 integration requirements. Phase 09B qualifies the actual Django event engine with invented records in an isolated disposable environment. Phase 09C integrates genuine Phase 06 magazine delivery using disposable records. Phase 09D is the proposed combined staff publication milestone. The original Phase 09 MCP/AI draft-assistance scope remains deferred. Administrative production acceptance, controlled Linux qualification, applicable magazine gates and public production acceptance retain their original requirements. [Phase 09B record](PHASE_09B_OPERATIONAL_EVENT_PUBLICATION.md) · [Phase 09C record](PHASE_09C_OPERATIONAL_MAGAZINE_PUBLICATION.md)

## Phase 01 work order (ready to hand to implementation agent)
1. Create new repository or branch from owner-designated baseline. Keep original archive immutable. No remote push without target.
2. Scaffold backend/ (Django, DRF), apps/admin-web/ (React TS Tailwind), infrastructure/, docs/, tests/, packages/ adapter directories; no public web app yet.
3. Qualify compatible supported versions, lock dependencies and container digests. Docker Compose PostgreSQL/backend/admin; secret placeholders; dev/staging settings.
4. Custom user model before first migration; groups/permissions; login/logout/session endpoint, CSRF, activation/revocation, object access default-deny; append-only audit skeleton; privileged MFA design/qualification.
5. Build login and authenticated navigation shell with original branding, no fabricated counts; unauthorized and expired-session states. Add health checks.
6. Run migration from clean PostgreSQL, lint/typecheck, integration and real browser tests; include authorization and concurrent session checks. CI with real database. Record versions, commands/results and gaps; do not advance on failed critical gate.

## Pending owner inputs
Repository/branch location, hosting and DNS, actual staff role assignments, MFA provider, storage and backup custody, privacy/retention and media rights policy, production event source/verification rules. Proposed defaults allow development but production release blocked until validated. Public UI samples beyond magazine templates may be supplied before Phase 08. No external repository or production credentials supplied with archive.
