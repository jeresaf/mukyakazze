# Phase 09E-F functional completeness and release hardening

Baseline `1b05ae47aa6f21fc71b1e01af09614f56feed214`. Work applies to disposable development. Phase 09E remains open and Phase 07F and Phase 09F remain gated. The shared 4×4 server, two-CPU renderer and mandatory performance cohorts and budgets stay in force. [Baseline evidence](PHASE_09E_R2_TARGETED_CONTENTION_REMEDIATION.md) · [Requirements and gates](PHASE_09E_RELEASE_READINESS.md)

The implementation at `9c5ab7d7203bc0610943e0de9ca6170c46416410` supplied the initial hosted evidence below. The consolidated delivery retains that implementation and adds the coordinated recovery corrections. Raw local reports and fixture storage are excluded. [Initial candidate checks](https://github.com/jeresaf/mukyakazze/commit/9c5ab7d7203bc0610943e0de9ca6170c46416410/checks)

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

### Coordinated recovery review

Preparation syncs derivative bytes and their directory before committing source revisions. A database failure after writing a derivative can leave an orphan. On the next inventory, the source stream lock and committed revision and outbox history determine whether that identity is eligible for quarantine.

Quarantine syncs the derivative data, records intent, and syncs the quarantine link before unlinking the serving path. It syncs the serving directory before reporting completion. A retry also syncs that directory when the unlink already happened and inventory has no candidates. Restore syncs the derivative and the serving directory on every successful attempt, including when a previous attempt created the link. A conflicting destination is preserved. Event restores check the content-addressed filename, and restores of referenced magazine derivatives check the immutable source digest. A failed sync can leave durable intent without a completion record. Retried inventory reports current storage state.

Cleanup holds the source stream lock across inventory and changes. Quarantine requires nonce-bound signed receiver status, a compatible receiver sequence and verified source head and acknowledgement digests. The command makes no database mutations and leaves custody, source history, outbox and receiver trust anchors intact. A database rollback cannot undo filesystem changes. Restoring a file does not authorize publication or extend a signed lease. The rehearsal injects sync errors and database rollback. Power-loss durability still depends on the filesystem and storage implementation, and target recovery remains for the operators to exercise.

### Changed files against the Phase 09E-F baseline

| Area | Files |
| --- | --- |
| Editorial workbook | `apps/admin-web/src/EditorialWorkbook.tsx`, `apps/admin-web/src/Issues.tsx`, `backend/editorial/readiness.py`, `backend/editorial/workbooks.py`, `backend/events/workbook_archive.py`, `backend/tests/test_editorial_workbooks.py` |
| Public-purpose PDF | `apps/admin-web/src/PublicMagazineWorkspace.tsx`, `apps/public-web/magazine/contract.ts`, `apps/public-web/magazine/delivery.ts`, `apps/public-web/magazine/reader.ts`, `backend/config/settings.py`, `backend/config/urls.py`, `backend/publishing/magazine.py`, `backend/publishing/magazine_api.py`, `backend/publishing/magazine_source.py`, `backend/publishing/public_pdf.py`, `backend/tests/test_public_purpose_pdf.py` |
| Derivative lifecycle | `backend/publishing/filesystem.py`, `backend/publishing/source.py`, `backend/publishing/management/commands/reconcile_public_derivatives.py` |
| Hosted rehearsal | `apps/public-web/operational/publication-workspace-browser.mjs`, `backend/publishing/magazine_qualification.py`, `scripts/qualify-operational-magazine.sh` |
| Documentation | `docs/PHASE_09E_F_FUNCTIONAL_COMPLETENESS.md`, `docs/PHASE_09E_OWNER_ACCEPTANCE.md`, `docs/PHASE_09E_R2_TARGETED_CONTENTION_REMEDIATION.md`, `docs/PHASE_09E_RELEASE_READINESS.md` |

The diff includes no migrations, dependency manifests, workflow changes or topology changes. Workbook operations use the existing editorial permission and step-up policy. PDF generation and public delivery retain their separate disabled defaults. Cleanup writes require a verified disposable root and explicit environment confirmation.

The backend regression lane includes workbook validation, permission checks, stale-version fencing, round-trip export, exact-byte replay and restricted PDF generation. The genuine operational magazine lane includes generated PDF review, distinct private and public hashes, approval, signed projection delivery, withdrawal, and concurrent magazine derivative quarantine and recovery. It also checks quarantine and restore for event images while preserving the withdrawn poster in source history and keeping its public URL unavailable. Existing public HTML and private artifact checks remain in that lane. These checks require a hosted run against the delivered candidate. The owner programme records the added workbook, PDF and cleanup scenarios as unexecuted manual checks. [Owner programme](PHASE_09E_OWNER_ACCEPTANCE.md)

| Qualification | Candidate coverage | Evidence status |
| --- | --- | --- |
| Editorial workbook | Template, row checks, references, rank and export reconciliation, rollback, commit, replay, audit, formula and relationship guards, stale preview, competing commits and independent approval. Chromium exercises template download, preview, explicit commit and export. | Candidate PostgreSQL and Chromium passed |
| Public-purpose PDF | Genuine review bytes, missing and stale approval hashes, expired rights, separate private digest, metadata and action exclusion, signed delivery, range rejection, corrupted bytes, replacement and withdrawal | Candidate renderer and operational reader passed |
| Derivative operations | Read-only inventory, pending and historical references, missing and unresolved holds, missing, invalid and stale receiver evidence, interrupted filesystem sync and retry, repeated operations, exact restoration, preserved source history and withdrawal | Candidate operational rehearsal passed |
| Backend, browser and recovery | PostgreSQL checks, Chromium, migration rehearsal and signed projection recovery | Candidate backend, browser, migration and recovery passed |

The implementation adds no model migrations or dependency changes. Source PDF generation and public delivery default off. The qualification uses disposable fixtures and records hosted results by exact source commit.

The first implementation push `79c1a02fb8b04abba65b41b6411b2e8720906e06` passed the genuine operational workflow. The independently checked artifact ZIP SHA-256 is `acfc920386fd2926e4b49813909288c1b164e5807b306873aad73b0d8e8a25c0`. Its completed report verifies public PDF withdrawal, event and magazine derivative quarantine and restoration, and the disposable older-source compatibility and signed receiver recovery checks. Event and magazine withdrawal took 47 ms and 53 ms in the rehearsal. The reported public PDF SHA-256 is `f52596b9d1b614bf3285915b27811c646098fb0c57de2855d6447c95df281e0a`. The follow-up candidate has its own workflow results. [First implementation job](https://github.com/jeresaf/mukyakazze/actions/runs/48721842283/job/149769874444) · [Checksummed artifact](https://github.com/jeresaf/mukyakazze/actions/runs/48721842283/artifacts/16489819933)

The first implementation backend job passed Django checks and migrations and finished pytest with 301 passes, 11 skips, one failure and four setup errors. The competing-import test was denied its fixture Editor permission, and four later transactional tests encountered duplicate Django content types. The follow-up puts the new PostgreSQL concurrency test on the suite's existing serialized rollback convention. [First implementation backend job](https://github.com/jeresaf/mukyakazze/actions/runs/48721842026/job/149769874802)

The follow-up `799c392d5c0f658402b33174bba2d4697e6fe4fc` completed the browser workbook commit and export but failed the subsequent operational released-queue assertion. A fixture permission grant made after publication approval advanced the permission epoch. The harness now grants the workbook principal's permissions before publication decisions and uses a fresh sign-in for the workbook browser. The PDF expiry exercise advances the rights check's clock while preserving the immutable revision. [Follow-up operational job](https://github.com/jeresaf/mukyakazze/actions/runs/48722484071/job/149772018219)

On that follow-up SHA, scale repetitions 1 and 2 passed. Repetition 3 failed listing p95 at 537.84 ms against the 500 ms budget. All 100 listing requests returned HTTP 200 in that repetition. The artifact ZIP's GitHub-reported SHA-256 is `2ae96aeaf527b12978321ad8a42399faff9b73d74c5d965f4bcf24ce97d65a1c`. [Scale failure job](https://github.com/jeresaf/mukyakazze/actions/runs/48722484171/job/149772019435) · [Scale artifact](https://github.com/jeresaf/mukyakazze/actions/runs/48722484171/artifacts/16490967548)

Local static checks passed for Python compilation, shell and JavaScript syntax, and Git whitespace. The admin production build, public web type check and synthetic magazine Node suite also passed locally. PostgreSQL, live renderer, Chromium and recovery results below come from hosted runs.

### Candidate operational evidence

The operational job completed and produced a report naming the full implementation SHA. I verified the downloadable ZIP against SHA-256 `65453ade42c6e3cfe9b83cff34646b15ec8968d494ebe84d6fac4cf1faa98b2c`. The report records Chromium workbook verification, public PDF withdrawal, and event and magazine derivative quarantine and restoration. The verified public PDF hash was `f52596b9d1b614bf3285915b27811c646098fb0c57de2855d6447c95df281e0a`. Event and magazine withdrawal took 38 ms and 45 ms during the exercise. Real rendering overlapped all eleven workload lanes. [Operational job](https://github.com/jeresaf/mukyakazze/actions/runs/48723250576/job/149774529385) · [Checksummed artifact](https://github.com/jeresaf/mukyakazze/actions/runs/48723250576/artifacts/16491761145)

The disposable clone rehearsal exercised schema compatibility, application probes, custody and both signed streams. The two-stream recovery tests covered duplicate and conflicting replay, invalid or expired watermarks, withdrawal sequence gaps, an older PostgreSQL source, lease expiry and older projections paired with later trust anchors. [Operational job](https://github.com/jeresaf/mukyakazze/actions/runs/48723250576/job/149774529385)

### Candidate hosted verification

The PostgreSQL backend job passed Django system checks, the migration drift check and migrations, then reported 307 pytest passes and 11 skips. Its frontend job passed. The separate Chromium standard and recurrence admin jobs also passed. [PostgreSQL and frontend](https://github.com/jeresaf/mukyakazze/actions/runs/48723250455) · [Admin Chromium](https://github.com/jeresaf/mukyakazze/actions/runs/48723250488)

The admin performance workflow passed repetitions 1 and 3. Repetition 2 missed the unchanged 500 ms p95 budget for standalone listing at 530.53 ms, standalone date filtering at 534.38 ms and mixed listing at 524.38 ms. Each of those sampled requests completed with HTTP 200. The failed repetition's ZIP has GitHub-reported SHA-256 `85b981ba897b2e8bb6b0d1e4697cdc67cfc89d548fbe305143d4e1b16820a044`. [Performance run](https://github.com/jeresaf/mukyakazze/actions/runs/48723250457) · [Failed repetition](https://github.com/jeresaf/mukyakazze/actions/runs/48723250457/job/149774529820) · [Artifact](https://github.com/jeresaf/mukyakazze/actions/runs/48723250457/artifacts/16492195370)
