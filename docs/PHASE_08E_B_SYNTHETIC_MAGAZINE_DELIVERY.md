# Phase 08E-B synthetic public magazine delivery

The owner extended the synthetic development exception on 8 December 2026 from `486093f19e42415271accb883833d2082d26e54a`. This slice follows the [08E-A plan](PHASE_08E_PUBLIC_MAGAZINE_DELIVERY_PLAN.md). Q05, applicable Q06/Q07 production requirements and Phase 07F remain open.

## Reuse and evidence boundaries

| Baseline capability | 08E-B use |
| --- | --- |
| Phase 06A–06D compiler, bundle, layout and fixed-page export | The private engine and contracts remain in place. This slice accepts invented editorial, custody and manifest evidence through a synthetic source adapter. It uses a fixed invented PNG and one-page PDF test derivative. It implements no replacement engine. |
| Phase 06E rendering gateway and immutable custody | Source decisions pin synthetic editorial revision, decision, manifest and derivative inventory. The public reader receives no private custody path or SQLite authority path. No Phase 06 render or custody fetch runs through this adapter. |
| Phase 06F independent publication and named delivery | The separate synthetic public authority reuses the policy pattern, including publication-specific independence, binding, live permission checks, explicit release and withdrawal. Private publication code and grants have no grant path into the synthetic public domain. |
| Phase 06G qualification | The earlier [private magazine end-to-end qualification](https://github.com/jeresaf/mukyakazze/actions/runs/48002696841) exercises the real engine on the planning baseline. It is evidence for the private engine, while the dedicated 08E workflow exercises the new synthetic public path. |
| Phase 08C–08D-R1 | Shared HMAC codec, ingestion, signed dispatch and acknowledgement, ordered entries and outbox, recovery anchor, replay and boot-bound freshness. The magazine tier uses a distinct stream ID, key, source, SQLite projection, recovery anchor and synchronization status. It shares the loopback receiver and dispatcher process with event delivery. |

## Authority and public delivery

The isolated staff server enforces its existing origin, CSRF, current session and role checks. The preparer pins privacy, rights, redistribution and accessible-reading evidence and selects whether to offer the fixed reviewed synthetic PDF. The publisher separately approves and releases, or rejects or withdraws. A verifier can invalidate the synthetic editorial or rights floor. Emergency staff can suspend and resume. Active authorizer generations are checked during synchronization. A changed authorization withdraws the active revision and emits a tombstone. The immutable decision log holds private evidence. Supersession changes the active pointer in one publication operation. Public fixture inventory does not include named grants or recipients.

The public contract separates the summary, detail and ordered semantic reading blocks. It carries delivery-only IDs, calendar date, reviewed copy, guarded cover and optional download descriptors and candidate links. Linked events are resolved through the current event reader. Magazine failure returns its own unavailable state while intact event delivery remains usable. Only the current authorized revision is readable; stale file URLs receive 404 once the withdrawal or replacement is projected. The magazine projection uses the existing 30-second signed and boot-bound monotonic lease. The synthetic withdrawal acceptance objective is 60 seconds.

The private preparation process copies approved synthetic derivatives to a dedicated reader store with generated revision-bound filenames. Objects are absent from Next.js public files and have no direct storage URLs. The guarded route validates UUIDs, opens a regular file without following final symlinks, checks type signature, length and SHA-256, and rechecks active entitlement before admitting a response. The exact verified buffer is bounded to 16 MiB for PDF and 2 MiB for cover. Open handles close after verification. Streams use at most 64 KiB per chunk and a 60-second timeout. Admission limits are two per trusted peer, four per process and 60 starts per peer per minute. The synthetic deployment uses a single trusted loopback peer, so all requests share its two-slot limit. It rejects range requests before opening the file and uses verified length, attachment naming for PDF, nosniff and no-store. An admitted stream can finish after withdrawal. Holders can keep previously downloaded bytes.

## Operating and qualification

Use the locked Node 22 dependencies from `apps/public-web`. The magazine build has its own directory and leaves the existing fixture and integrated build outputs available. Run one Next.js profile at a time. To enable magazine on an existing synthetic demo directory, stop that demo with its launcher before starting the combined profile.

```sh
PUBLIC_WEB_DEMO_BUILD=magazine npm run build
node --experimental-strip-types demo/cli.ts stop
PUBLIC_WEB_MAGAZINE_DEMO=1 node --experimental-strip-types demo/cli.ts start
node --experimental-strip-types demo/cli.ts credentials
node --experimental-strip-types demo/cli.ts status
node --experimental-strip-types demo/cli.ts stop
```

Open [magazine](http://127.0.0.1:3081/magazine), [edition detail](http://127.0.0.1:3081/magazine/synthetic-weekly), [online reading](http://127.0.0.1:3081/magazine/synthetic-weekly/reading), and the [synthetic staff queue](http://127.0.0.1:3082/phase08d-staff).

1. Read the local synthetic credentials with the launcher. Sign in as the preparer and record privacy, rights, redistribution and accessible-reading review references. Select the reviewed synthetic PDF to make the download available.
2. Sign in as the publisher, review the candidate and choose **Approve magazine edition**, then **Release magazine edition**. The approved candidate becomes readable once synchronization applies the release.
3. Open the edition and follow **Read online** and **Download PDF**. The download link is assigned per revision. Verify the current edition and download descriptor through the [edition API](http://127.0.0.1:3081/api/public/v1/editions/synthetic-weekly).
4. For a replacement, prepare, approve and release another revision and verify that the former PDF URL returns 404. Use the dedicated magazine withdrawal or suspension controls to remove access. Stop and restart with the same demo directory to retain revocation evidence.

In the combined profile, `status` reports magazine and event reader availability independently. `health` fails if either reader is unavailable. If the magazine recovery anchor is missing while its projection or dispatch checkpoint exists, the magazine reader returns 503 and event delivery continues. Recover the trusted anchor before resuming magazine delivery.

The independent [hosted qualification](../.github/workflows/public-magazine-qualification.yml) covers integrity, access, resource bounds, browser navigation, automated accessibility checks, authorization, synchronization interruption, replacement and withdrawal. The existing seventeen workflows are preserved. Manual accessibility acceptance, accessible PDF qualification for real editions, external hosting and production-scale performance remain pending. The fixture PDF is supplementary test material and has no production accessibility claim.

For local qualification, stop any demo using ports 3081–3083. The browser suite creates and cleans up its own synthetic demo directory.

```sh
npm run typecheck
node --experimental-strip-types magazine/qualification.test.mjs
PUBLIC_WEB_DEMO_BUILD=magazine npm run build
npx playwright install chromium --only-shell
npx playwright test --config demo/magazine.playwright.config.ts
```

Local qualification passed the magazine production build, TypeScript checks, focused magazine and connector checks, and the Chromium end-to-end flow. The browser measured 2.201 seconds from submitting the withdrawal to verifying removal across the controlled surfaces. It also confirmed that a missing magazine recovery anchor blocks magazine delivery after restart while the event API remains available.

On delivery commit `78cbe4bfcf9590d94ab5171d5b362e5252b4cf41`, the dedicated magazine workflow passed, including the browser lifecycle in an isolated network namespace. The integrated event workflow failed at test discovery because the clock test imported the dispatcher, which loaded the magazine authority's ESM fixture reference. The follow-up separates the shared clock logic from dispatcher dependencies and retains the original lease behavior and workflow criteria. [Magazine qualification](https://github.com/jeresaf/mukyakazze/actions/runs/48038956866) · [Integrated qualification failure](https://github.com/jeresaf/mukyakazze/actions/runs/48038956444)

The delivery preview reuses the qualified build and a separate `.local/phase08e-preview` directory. Starting the launcher with that directory as its final argument keeps its synthetic records and anchors separate from the retained demo. After publishing one invented event and one invented edition through their respective staff flows, 55 loopback probes passed over 49 seconds, including a PDF checksum check. The final health check reported both readers and the staff service healthy. The preview contains its own generated credentials and derivative files, all under the ignored local directory.

## Manual accessibility acceptance

- Verify keyboard navigation from the skip link through the responsive menu, edition actions and reading table of contents. Check visible focus, logical order and access after window resize.
- Check reading order, language, headings, landmarks, link names and cover alternatives with representative screen readers and devices. Verify zoom, text spacing, reflow and reduced motion. Include empty, withdrawn and temporarily unavailable states.
- Evaluate any real PDF separately for tags, reading order, text alternatives, title and document language with the exact released bytes. Record results against the owner-approved accessible format policy. The invented PDF is a supplementary fixture.

## Phase 08F entry checklist

- [ ] Record the delivered SHA and matching hosted evidence for magazine, event and shared connector behavior. Carry forward the historical administrative performance failures and original budgets. [Administrative performance evidence](PHASE_07E_R_REMEDIATION.md#preserved-performance-failures)
- [ ] Review combined local stability, cross-surface navigation, related-event removal, revocation timing, and restore or rollback evidence.
- [ ] Obtain owner approval for audience, schedule, media and contributor rights, privacy, redistribution, accessible formats, and separate public and private retention.
- [ ] Complete representative device and assistive-technology acceptance and confirm independent staff role coverage for release, emergency response and recovery.
- [ ] Qualify hosting and serving isolation, representative throughput, monitoring, retention and recovery targets before enabling real records, external publication or deployment.
- [ ] Keep Q05, applicable Q06/Q07 production requirements and Phase 07F open until their own evidence and approvals are complete.
