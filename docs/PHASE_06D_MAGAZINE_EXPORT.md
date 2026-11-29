# Phase 06D — Offline fixed-page magazine exports

Baseline `58d7a07e91a4c855e60af3b91c43e35bea3cf1a0`. Phase 06C backend CI passed 212 tests, including the streaming correction and real approved bundle to HTML. Browser suite passed eight tests; hosted scale correctness passed three of three and latency two of three. Controlled performance and all Q05 owner/infrastructure gates remain open.

## Operator command (isolated Linux renderer)

Use a dedicated unprivileged, resource-limited environment with no external network at render time, no production credentials and only private input/output custody. Install existing locked backend Python dependencies, Node 22, `npm ci` in `apps/admin-web`, the matching Chromium via `npx playwright install --with-deps chromium`, and `pdfinfo` (Poppler). No new app package or lockfile entries. The browser and system package versions still require final supply-chain qualification. The optional `MUK_RENDER_CHROMIUM` environment variable is an operator-only override for local diagnostics; do not use it for locked-browser qualification.

```
python backend/export_magazine.py /restricted/issue-internal.zip /restricted/new-export --bundle-sha256 TRUSTED_DIGEST
```

The destination parent must exist and the destination must not exist. The command verifies the existing frozen bundle and constructs HTML internally, then calls the isolated browser worker (not an API). Outputs: `magazine.html`, `magazine.pdf`, `page-01.png` through the last page, `caption.txt`, `geometry.json`, and `manifest.json`. The latter is written last and binds file hashes/sizes, source bundle and snapshot digests, browser version and page count. Temporary staging is private, ordinary failures remove incomplete output and staging, and existing destinations are never overwritten. An abrupt kill may leave staging or incomplete destination; do not accept it without a complete, independently checked manifest. The files are internal previews, not publication authority. The digest must be obtained through trusted custody. The caption is a plain-text ranked-picks summary, not a social-media post or all-event listing; it retains explicit price/disclosure/overnight semantics and flags upcoming teasers. Staff-authored free text still requires privacy and editorial review.

## Fixed-page gate

Chromium uses print media, exact 1080×1350 CSS pixels at device scale 1, disabled page JavaScript, offline context, blocked service workers and a deny-all network route. These browser-level controls complement (not replace) OS isolation. Before any output, wait for fonts and decoded embedded images, check 5–60 page sections, exact dimensions, scroll bounds and every descendant/text range for spill beyond its page. Long content fails rather than clipping or shrinking it. PNG dimensions are independently checked by Pillow. `pdfinfo` must report matching PDF page count and every page at nominal 810×1012.5 points within one point for Chromium print rounding. This is not A4; the source magazine has a 4:5 aspect ratio. Check overall output size (256 MiB) before moving to the exclusive destination. The 300-second worker timeout is not a hard OS resource quota; use host/container limits. Output hashes identify the generated files, not a guarantee of byte-identical PDF output (Chromium embeds timestamps). Exact typography, complex content pagination, reference visual fidelity, sustained rendering capacity, browser sandbox/OS isolation and reproducibility remain open. No frontend integration, database writes, publishing or live deployment is performed.

## Qualification

Existing backend CI runs four pure export checks; dedicated workflow enables the two real-browser tests using a synthetic five-page bundle and deliberately oversized picks content. It requires valid output inventory, digests, real PNG/PDF checks and rejection without partial output. Local diagnostic execution may use a different Chromium/Playwright version; the hosted locked dependency run is the acceptance evidence. No production or customer media should be uploaded to CI.
