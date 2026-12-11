# Phase 09E-F functional completeness and release hardening

Baseline `1b05ae47aa6f21fc71b1e01af09614f56feed214`. Work applies to disposable development. Phase 09E remains open and Phase 07F and Phase 09F remain gated. The shared 4×4 server, two-CPU renderer and mandatory performance cohorts and budgets stay in force. [Baseline evidence](PHASE_09E_R2_TARGETED_CONTENTION_REMEDIATION.md) · [Requirements and gates](PHASE_09E_RELEASE_READINESS.md)

The first implementation push was `79c1a02fb8b04abba65b41b6411b2e8720906e06`. The reviewed delivery contains application code, fixtures, tests and documentation. Raw local reports and fixture storage are excluded. [First implementation checks](https://github.com/jeresaf/mukyakazze/commit/79c1a02fb8b04abba65b41b6411b2e8720906e06/checks)

## Editorial workbook exchange

The Weekly issues workspace provides a version 1 XLSX template, preview and explicit commit. The issue summary provides an editable export for a specific version. Use the original Events importer when adding event inventory, then independently verify occurrences before including them in an editorial workbook.

| Worksheet | Mapping |
| --- | --- |
| Workbook | Exact `mukyakazze.editorial/1` version marker |
| Issue | Optional existing issue ID and expected version, issue number, Thursday start, grid day and mode, picks title/byline/intro |
| Cover and Cover Lines | Cover accent, name, subtitle, uploaded cover/headshot IDs and up to three ordered headline/body pairs |
| Feature and Feature Tips | Title, subtitle, kicker, up to five ordered tips, sponsor and uploaded logo IDs, display contact labels |
| Coming Up | Up to 30 ordered, unverified teasers after the issue week, with active category IDs and staff source notes |
| Roster and Grid | Existing verified occurrence IDs and versions, disclosures, ranked picks and explicit grid placements and spans |

The legacy source fields map through the [existing worksheet inventory](workbook_mapping.csv). Computed Dashboard cells, lists, guidance, mock markings, arbitrary media paths and historical verification decisions do not import as editorial authority. Upload rights-approved media separately and reference its ID. The issue’s eligible events table shows each occurrence ID and revision in its Workbook reference disclosure. Populate the typed versioned template from the original worksheet when migrating a legacy edition. The old unversioned editorial worksheet layout is not accepted directly.

Archive checks screen ZIP types, active content, external relationships and path hazards before parsing. Exact sheet names, headers and size bounds apply. Formulas and Excel error cells are refused. Export uses explicitly typed string cells. Preview returns worksheet and row errors, layout warnings and reconciliation totals. Commit requires edit permission, CSRF, MFA step-up according to the installation policy and a short-lived actor-bound token for the exact bytes. It revalidates references and issue version under the existing directory fence. The issue and draft collections change atomically. The immutable audit event records source hash, version, counts and actor and binds identical replays. The contributor is excluded from subsequent independent approval. Commit does not submit, approve, verify, render, release or distribute anything.

## Public-purpose PDF

The experimental format starts solely from the semantic public edition and reading contract. A deterministic, bounded text-only encoder writes a restricted PDF object graph. It copies neither private rendered bytes nor attachment, script, metadata, action or hyperlink objects. The current PDF supports WinAnsi text and paragraph blocks. Semantic HTML remains the primary reading format and handles richer content. Automated format checks do not establish document accessibility or visual acceptance.

Both source and reader require explicit opt-in within the existing operational disposable profile. Set `MUK_PUBLIC_MAGAZINE_PDF=1` for source generation and `PUBLIC_WEB_OPER_MAGAZINE_PDF=1` for guarded anonymous delivery. Each defaults off. Prepare a public revision with the PDF option. The generated artifact has its own immutable identity, length and SHA-256 inside the revision snapshot. An authorized staff preview provides the exact bytes. Independent approval must include the reviewed PDF hash, the exact snapshot digest and the existing rights/privacy/redistribution/accessibility references. A separate publisher releases the revision. Verification regenerates the PDF from the specified public reading and compares the exact bytes. Public delivery uses the existing bounded rate, concurrency, transfer and range policy and the signed projection lease. Replacement, withdrawal, rights expiry and invalid custody or proof remove access for subsequent requests through the existing reconciliation path. An already admitted transfer can finish within the existing timeout, and saved copies remain subject to the approved distribution policy.

Policy still requires approval of public PDF as a format, allowed text and metadata, redistribution and media rights, retention, recipients of evidence, accessibility review of actual released bytes and any future font or image embedding. The existing private recipient PDF remains independently guarded.

## Derivative lifetime

The source inventory command covers operational event images and magazine derivatives in their respective disposable roots. It conservatively protects all identities referenced by revisions and outbox history, including pending, active, superseded and recoverable versions. Missing references block quarantine, and the report identifies references recoverable from quarantine. Each quarantine invocation checks fresh signed receiver status against the source sequence and last acknowledgement. Receiver recovery quarantine and inconsistent history block cleanup. The command uses the same source serialization and stream locks as publication. Storage counts and byte sizes describe the active root before any operation.

```bash
python backend/manage.py reconcile_public_derivatives magazine
python backend/manage.py reconcile_public_derivatives magazine --quarantine --confirm-environment phase09c-example
python backend/manage.py reconcile_public_derivatives magazine --restore DERIVATIVE_NAME --confirm-environment phase09c-example
```

Replace the stream and environment with the exact initialized disposable values. Before a write, place the exact environment label in `.disposable-environment` in the verified disposable root. Keep the state and quarantine on the same filesystem. List held identities in the optional private `.derivative-holds` file, one per line. The entry `unresolved` blocks quarantine. Quarantine durably links a candidate before removing its serving path and appends operation intent and outcome to the local journal. Restore recreates the original identity without overwriting a different file. Run dry inventory after restoring source data and reconcile references before starting public delivery. The command provides no permanent deletion. Quarantine, including the journal, must be covered by the approved independent restore procedure before any production cleanup is considered. Production cleanup, expiry, legal holds and historical reclamation policy are outstanding.

## Qualification and acceptance

The backend regression lane includes workbook validation, permission checks, stale-version fencing, round-trip export, exact-byte replay and restricted PDF generation. The genuine operational magazine lane includes generated PDF review, distinct private and public hashes, approval, signed projection delivery, withdrawal, and concurrent magazine derivative quarantine and recovery. It also checks quarantine and restore for event images while preserving the withdrawn poster in source history and keeping its public URL unavailable. Existing public HTML and private artifact checks remain in that lane. These checks require a hosted run against the delivered candidate. The owner programme records the added workbook, PDF and cleanup scenarios as unexecuted manual checks. [Owner programme](PHASE_09E_OWNER_ACCEPTANCE.md)

| Qualification | Candidate coverage | Evidence status |
| --- | --- | --- |
| Editorial workbook | Template, row checks, references, rank and export reconciliation, rollback, commit, replay, audit, formula and relationship guards, stale preview, competing commits and independent approval. Chromium exercises template download, preview, explicit commit and export. | Hosted PostgreSQL and Chromium pending |
| Public-purpose PDF | Genuine review bytes, missing and stale approval hashes, expired rights, separate private digest, metadata and action exclusion, signed delivery, range rejection, corrupted bytes, replacement and withdrawal | Hosted renderer and reader pending |
| Derivative operations | Read-only inventory, retained references, missing, invalid and stale receiver evidence, interrupted filesystem sync and retry, repeated operations, exact restoration, preserved source history and withdrawal | Hosted operational qualification pending |
| Backend, browser and recovery | Existing PostgreSQL checks, Chromium, migration rehearsal and signed projection recovery | Hosted workflows pending |

The implementation adds no model migrations or dependency changes. Source PDF generation and public delivery default off. The qualification uses disposable fixtures and records hosted results by exact source commit.
