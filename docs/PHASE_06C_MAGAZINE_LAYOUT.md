# Phase 06C — Offline internal magazine layout candidate

Baseline `17216d6cabc0443a8af6ed1925d9f59861cb477b`. Phase 06B browser, HTTPS, backup, security and hosted performance workflows passed; backend CI run 46262376393 had 199 passes and one failure in the repeat bundle streaming test. Django's test client closes a fully consumed stream itself; avoid emitting a second request_finished signal that closes the test transaction's database connection. The same integration test now also validates and renders the real approved bundle. This diagnosis must be confirmed in hosted CI; no production response behavior is changed.

## Source mapping and scope

Original `mukyakazze-mcp.7z` templates `document`, `cover`, `picks`, `grid`, `week`, `feature` (`.html.j2`) were inspected along with `docs/DESIGN_SYSTEM.md`. Preserve the original section order, 1080×1350 canvas target, dark cover/grid, cream picks/week, red feature, yellow brand, disclosures and full-week/teaser continuation. This implementation is a new flow-based HTML candidate, not an exact port of the original absolute-position Jinja layout. Uses Anton/Archivo/JetBrains Mono when locally available and system fallbacks; font files are not distributed or loaded externally. Section height may grow for long content instead of clipping it. The short synthetic five-section sample fit the target on local Chromium; no claim of fixed-page fit for realistic or maximum-length content. Fixed-page pagination, fit/overflow rejection, fonts, visual reference comparison, renderer reproducibility and export formats PNG/PDF/caption remain open. No browser UI or public release is enabled.

## Offline operator invocation

Use a trusted internal bundle from the authenticated compilation endpoint; retain its `X-Bundle-SHA256` separately in protected custody. Run in an environment with the existing locked backend dependencies (Pillow required):

```
python backend/render_magazine.py /restricted/issue-internal.zip /restricted/preview.html --bundle-sha256 EXPECTED_DIGEST
```

No database access or network requests by the command. Never provide a digest taken solely from an untrusted archive or assume a digest authenticates publication authority. Archive is bounded before reading; validates exact canonical snapshot/manifest, expected inventory, sizes, hashes, image types/dimensions and unique UUID-based member names. No archive extraction or editor-provided file paths. Rejects duplicate/unexpected/compressed members, corrupt bytes, wrong digest and grid collisions. Reads verified assets into memory (up to 64 MiB plus snapshot and HTML buffers); run on an isolated appropriately sized host, not as an unbounded synchronous web request. HTML is capped at 32 MiB and written exclusively; existing output is never overwritten. Keep files private. A local HTML copy is not revocable after editorial state changes. Revalidate current independent approval before any eventual publication. Text is escaped; validated hex colours and integer spans are the only dynamic CSS values. Only cover/headshot/sponsor logo are embedded; other assets remain in the frozen ZIP. Ticket URLs are not rendered as live links or fetched. Explicit editorial contact labels and free text remain internal content. CSP forbids scripts/external resource loading. Use an isolated renderer without network access for later browser export.

## Qualification

Twelve pure tests exercise deterministic layout, five sections, disclosures, overnight dates, price semantics, continuation, malicious markup/colour, wrong digest, unsafe ZIP inventory, image dimensions, grid collisions and exclusive CLI output. Local Chromium smoke used set_content because this environment blocks file:// navigation; five short synthetic pages at 1080×1350, decoded two embedded images, no external requests or page errors. This is not browser qualification on deployed infrastructure. A full approved PostgreSQL API bundle round trip with HTML assertion is in existing CI, pending execution. No migrations or dependency changes. Controlled production performance, admin release gates and real source-layout fidelity remain open.
