# Phase 08B public website prototype and fixture contract

## Owner-approved development sequence

The owner authorized isolated Phase 08B development before full Q05 acceptance on the `codex/phase-05-admin-production` baseline `5d313f192038a8b4dad0d5c4c1be6db1bd5c0d24`. The amendment permits synthetic, loopback-only development and qualification. Production deployment, connection to real administrative records, and external publication require separate authorization. Q05 and Phase 07F remain open. This phase follows the [08A specification](PHASE_08A_PUBLIC_WEBSITE_SPECIFICATION.md), [architecture](PHASE_08A_PUBLIC_DATA_ARCHITECTURE.md), and [design](PHASE_08A_PUBLIC_WEBSITE_DESIGN.md).

## Application and data boundary

`apps/public-web` is an independent TypeScript Next.js application with its own npm lockfile. It uses server-side rendering with explicit HTTP status codes and a server-side `PublicReader` interface. The fixture reader requires `PUBLIC_WEB_MODE=synthetic`, reads one local JSON snapshot per data request, validates the entire snapshot, and then exposes the public records. Missing mode, unreadable or malformed data, unknown fields, duplicate IDs/slugs, or invalid category relationships fail closed with a generic 503 on data routes. Missing or inactive event slugs return the same generic 404. About and Contact are static placeholder copy.

The application has no database client, Django client, staff authentication, shared Docker services or custody mounts. The only runtime environment switch read by application code is the public fixture mode. Both server scripts bind to 127.0.0.1 on port 3080. Keep the application running from its own directory and do not copy the retained admin environment into it. The administrative stack at `http://localhost:8081`, its workflows, and the `mukyakazze-wsl` database volume are outside the prototype's operating scope.

## Pages and components

The homepage presents a featured fixture, upcoming cards, an event search and four category links. Browse supports native GET forms, date and category filters and numbered pages. The event route uses a stable public slug and shows Kampala dates and times, the venue, organizer, and free, priced or unavailable pricing. Overnight times display both civil dates. Calendar groups events by Kampala start date in a desktop month grid and a mobile agenda. Calendar search and category filters stay in the URL when changing months. About and Contact identify their text as placeholder copy. Header, footer, cards, date and search controls, pagination and feedback states are shared components. The yellow, ink and warm paper palette uses local system fonts and three original local raster illustrations.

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

Use Node.js 22.22.0 or later. On a fresh checkout, install the locked dependencies with `npm --prefix apps/public-web ci`. The recovered checkout already had the locked packages installed.

Start the prototype from the repository root.

```sh
PUBLIC_WEB_MODE=synthetic NEXT_TELEMETRY_DISABLED=1 npm --prefix apps/public-web run dev
```

Open **http://localhost:3080**. Stop the foreground process with Ctrl+C. The built loopback equivalent is `npm --prefix apps/public-web run build` followed by `PUBLIC_WEB_MODE=synthetic NEXT_TELEMETRY_DISABLED=1 npm --prefix apps/public-web start`. Use one server at a time. The smoke and browser suites reserve the same loopback port, so stop the interactive server first. For the December 2026 schedule after the fixtures have passed, open [the December calendar](http://localhost:3080/calendar?month=2026-12).

Run the qualification commands from `apps/public-web`, one at a time. Prefer hosted CI for the production build and full browser suite on a memory-constrained laptop.

```sh
npm run typecheck
npm run build
node tests/mode.mjs
npx playwright install chromium --only-shell
npm test
```

The public qualification workflow runs separately from the fourteen existing administrative workflows. The browser suite uses a single worker and a temporary fixture copy, with keyboard and reflow checks at 320, 360, 390, 768, 1024 and 1440 CSS pixels. Automated axe checks run on the homepage, browse, calendar and long-title detail at 320 and 1440 pixels. Manual zoom and assistive technology review remain part of owner qualification.

## Recovery and verification

The recovered Git index contained the prototype and CI workflow on top of `5d313f192038a8b4dad0d5c4c1be6db1bd5c0d24`. The installed direct dependency versions matched the lockfile. The recovered browser run stopped during page setup, with a timeout and a subsequent broken pipe. The first recovery pass passed typechecking, the production build, the disabled-mode smoke test and the disposable-fixture 503 test. The same pass exposed a query key collision in the Pages Router API and missing local Chromium libraries.

The GET/HEAD API now uses a Route Handler that reads URL search parameters separately from route parameters. After recovering the browser libraries, 12 of 13 tests passed locally on the updated build, including strict API queries, desktop and mobile reflow, keyboard navigation and axe checks. The remaining test found that Next.js selected its default unavailable page on missing event routes. The event route now renders the branded unavailable page with HTTP 404 and no-store. Use the [public qualification workflow](https://github.com/jeresaf/mukyakazze/actions/workflows/public-prototype-qualification.yml) to verify the build, smoke test and complete Chromium suite for the delivered commit.

## Remaining decisions and Phase 08C entry

The owner still needs to approve the brand, actual copy and contact channel, media rights, public audience, authorized staff roles and separation of duties, cancellation and archive policy, and target withdrawal/freshness and recovery objectives. Phase 08C needs approved fields, explicit public authorization policy and isolated synthetic qualification of release, revocation, stale projection, replay and restore behavior. Real publisher integration requires applicable Q06/Q07 evidence and separate authorization. Phase 08B does not grant deployment approval or close any administrative gate.
