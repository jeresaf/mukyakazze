# Phase 08B public website prototype and fixture contract

## Owner-approved development sequence

The owner authorized isolated Phase 08B development before full Q05 acceptance on the `codex/phase-05-admin-production` baseline `5d313f192038a8b4dad0d5c4c1be6db1bd5c0d24`. The amendment permits synthetic, loopback-only development and qualification. Production deployment, connection to real administrative records, and external publication require separate authorization. Q05 and Phase 07F remain open. This phase follows the [08A specification](PHASE_08A_PUBLIC_WEBSITE_SPECIFICATION.md), [architecture](PHASE_08A_PUBLIC_DATA_ARCHITECTURE.md), and [design](PHASE_08A_PUBLIC_WEBSITE_DESIGN.md).

## Application and data boundary

`apps/public-web` is an independent TypeScript Next.js application with its own npm lockfile. It uses server-side rendering with explicit HTTP status codes and a server-side `PublicReader` interface. The fixture reader requires `PUBLIC_WEB_MODE=synthetic`, reads one local JSON snapshot per data request, validates the entire snapshot, and then exposes the public records. Missing mode, unreadable or malformed data, unknown fields, duplicate IDs/slugs, or invalid category relationships fail closed with a generic 503 on data routes. Missing or inactive event slugs return the same generic 404. About and Contact are static placeholder copy.

The application has no database client, Django client, staff authentication, shared Docker services or custody mounts. The only runtime environment switch read by application code is the public fixture mode. Both server scripts bind to 127.0.0.1 on port 3080. Keep the application running from its own directory and do not copy the retained admin environment into it. The administrative stack at `http://localhost:8081`, its workflows, and the `mukyakazze-wsl` database volume are outside the prototype's operating scope.

## Pages and components

The homepage presents a featured fixture, upcoming cards, an event search and four category links. Browse supports native GET forms, date and category filters and numbered pages. The event route uses a stable public slug and shows Kampala dates and times, the venue, organizer, and free, priced or unavailable pricing. Overnight times display both civil dates. Calendar groups events by their Kampala start date and supplies a desktop month grid and a mobile-friendly agenda. About and Contact identify their text as placeholder copy. Header, footer, cards, date and search controls, pagination and feedback states are shared components. The paper palette uses local system fonts and three original local raster illustrations.

## Version 1 contract

`lib/contract.ts` uses strict Zod schemas for summaries, details, categories, venue and organizer labels, local asset descriptors, filters, pagination and generic errors. Unknown keys, including nested keys, are rejected. The store accepts only public shape records and contains no status field. Tests keep synthetic private, withdrawn, and unpublished records and a private venue field in a separate test fixture. They inject these examples only into disposable copies of the store, which must fail validation as a whole.

| Surface | Contract |
| --- | --- |
| `GET /api/public/v1/events` | Version, validated summaries and pagination |
| `GET /api/public/v1/events/{slug}` | Version and validated public detail |
| `GET /api/public/v1/categories` | Version and validated categories |
| `HEAD` | Same status as `GET` with an empty body |
| Errors | Version and a generic error code for 400, 404, 405 or 503 |

Search is case insensitive and uses the title and approved description. An explicit date range uses inclusive `from` and exclusive `to` on Kampala civil dates and is limited to 31 days. Without an explicit `from`, upcoming starts at the current instant and extends through the next 31 civil dates including today. The prototype defaults to six results, caps the limit at 50 and the page number at 1,000, and rejects pages outside the filtered result set. Results sort by start instant and public ID. Prices use integer UGX, with zero for free and null for unknown. The fictional event schedule is dated December 2026. After the last event, the December 2026 calendar and an explicit date range still show the fixture schedule.

The server sends no-store for content, noindex/nofollow/noarchive, framing and content-type protection, and a same-origin CSP with inline scripts and styles needed by this Next.js setup. Development permits eval for the bundler. React renders text without interpreting fixture markup. Robots disallows crawling and there is no sitemap. Local artwork serves as static interface media. Production media guarding, authorization, and invalidation belong to Phase 08C or later.

## Local startup and qualification

From the repository root:

```sh
cd apps/public-web
npm ci
PUBLIC_WEB_MODE=synthetic NEXT_TELEMETRY_DISABLED=1 npm run dev
```

Open **http://localhost:3080**. Stop the foreground process with Ctrl+C. The built loopback equivalent is `npm run build` followed by `PUBLIC_WEB_MODE=synthetic NEXT_TELEMETRY_DISABLED=1 npm start`. Use one server at a time. The smoke and browser suites reserve the same loopback port, so stop the interactive server first.

```sh
npm run typecheck
npm run build
node tests/mode.mjs
npx playwright install chromium --only-shell
npm test
```

The public qualification workflow runs separately from the fourteen existing administrative workflows. The browser suite uses a single worker and a temporary fixture copy, with keyboard and reflow checks at 320, 360, 390, 768, 1024 and 1440 CSS pixels. Automated axe checks run on the homepage, browse, calendar and long-title detail at 320 and 1440 pixels. Record local and hosted outcomes below. Automated checks do not replace owner review with assistive technology and manual zoom.

## Remaining decisions and Phase 08C entry

The owner still needs to approve the brand, actual copy and contact channel, media rights, public audience, authorized staff roles and separation of duties, cancellation and archive policy, and target withdrawal/freshness and recovery objectives. Phase 08C needs approved fields, explicit public authorization policy and isolated synthetic qualification of release, revocation, stale projection, replay and restore behavior. Real publisher integration requires applicable Q06/Q07 evidence and separate authorization. Phase 08B does not grant deployment approval or close any administrative gate.
