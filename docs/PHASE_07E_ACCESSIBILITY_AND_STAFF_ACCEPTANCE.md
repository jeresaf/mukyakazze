# Phase 07E accessibility, user experience and staff acceptance

The accepted engineering baseline is `876c67c556342eed5f9be38735cb7f799e27d87a` on `codex/phase-05-admin-production`. Apply this phase to the existing private admin workspace. The retained Windows dashboard and its storage remain outside the fixture scope. Production authorization, infrastructure acceptance, real distribution and default-branch integration require separate decisions.

Use the Phase 07E-R notes for duplicate recurrence diagnostics, Windows disk preflight, hosted repetition and controlled baseline comparisons. The original workflow and staff acceptance evidence remains linked below. [Phase 07E-R remediation](PHASE_07E_R_REMEDIATION.md)

## Audit and changes

The review references the [SRS](SRS.md), [permission matrix](PERMISSIONS.md), [design conventions](DESIGN_SYSTEM.md), [operating workflows](WORKFLOWS.md) and [magazine qualification](PHASE_06G_END_TO_END_QUALIFICATION.md).

| Surface | Audit finding and engineering treatment | Trace |
|---|---|---|
| Sign-in, enrollment, MFA and recovery | Format instructions and progress feedback were limited. Add descriptive code instructions, error summary association and request status. Review timed transitions, password manager and recovery with staff | FR-01, 3.3.1, 3.3.2, 3.3.8, 4.1.3 |
| Overview, navigation, calendar | First-tab bypass, page title and destination focus needed explicit support. Add skip link, screen labels and focus, and collapse sidebar through tablet width | FR-08, FR-13, 1.4.10, 2.4.1–2.4.3, 2.4.7 |
| Events, verification and recurrence | Tables needed keyboard overflow handling and recurrence needed associated feedback and a confirmation with a count. Keep the date convention and review versioned source and decisions | FR-03–05, FR-10, 1.3.1, 2.1.1, 3.3.1–3.3.3 |
| Categories, locations, venues, promoters and sponsors | Archive and restore needed clear consequences. Add named confirmation and destructive styling to archive. Retain references and data permissions | FR-02, FR-10, 2.4.6, 3.3.4 |
| Excel and reports | Expose row validation, keyboard-accessible tables, date-order error association and download feedback. Retain backend validation, provenance and count scope | FR-07, FR-08, 1.3.1, 3.3.1, 4.1.3 |
| Media library | Add progress and archived-state confirmation. Staff still review rights, alternative text quality, replacement and missing or unauthorized image behavior | FR-09, 1.1.1, 3.3.4, 4.1.3 |
| Weekly issues, curator, selection, picks, cover, grid, feature, teasers and readiness | Caption tabular data and choose legible foreground text for category-colored grid cells. Retain unsaved-edit protections and the established independence and revision rules. Review populated type, color and keyboard order with representative fixtures | FR-06, FR-11, 1.3.1, 1.4.1, 1.4.3, 2.4.3 |
| Preview, render, custody, publication, recipients and corrections | Separate loading, failure and render states. Announce verified downloads, identify withdrawal and revocation as consequential, retain reason, confirmation and custody requirements | FR-10–12, 2.4.6, 3.3.4, 4.1.3 |
| Users, account security and audit | Give session revocation a keyboard-operable named dialog and restore focus. Improve scoping of staff and audit tables. Existing step-up and independent approval govern protected actions | FR-01, FR-10, 2.1.1–2.1.2, 3.3.4 |

## Isolated qualification

Reuse `compose.yaml` and the browser qualification's account provision process. For local Windows work assign a new project name, new database and isolated loopback port. Set `MUK_LOCAL_ENV_FILE` and pass the same private fixture environment to `--env-file`. Put disposable credentials under an ignored local directory and verify the new project volume before enabling writes. Provision with `scripts/provision-staff-qualification.py` in the designated fixture and copy its synthetic workbook and poster files into the checkout's ignored `.local/phase07e-fixtures` directory. Run `npx playwright test --config staff.config.ts` from `apps/admin-web` with the disposable login credentials and loopback URL.

Phase 07E extends **Admin browser qualification** with a dedicated staff suite so the original workflow names and release-evidence contract stay consistent. It uses the existing isolated application, synthetic collector, verifier, editor and publisher accounts, and Playwright Chromium, Firefox and WebKit. The genuine Linux magazine qualification runs with enforced MFA, real rendering, custody, receipt retrieval and coordinated restore. Its accessibility scans run before secret entry in the exercised security states. [Staff guide](STAFF_USER_GUIDE.md) · [Disaster recovery plan](PHASE_07D_DISASTER_RECOVERY_AND_STORAGE.md)

Retain JSON, JUnit and hosted evidence under the applicable access policy. Record exact commit, browser platform, case counts and unresolved failures. Save synthetic screenshot evidence from the genuine magazine qualification where useful. Keep staff checks in the [UAT matrix](UAT_ACCEPTANCE_MATRIX.md) and [acceptance form](STAFF_ACCEPTANCE_FORM.md). The [conformance matrix](ACCESSIBILITY_CONFORMANCE_MATRIX.md) lists residual manual work and assistive technology checks.

## Draft owner review records

| Record | Review prompts | Owner, decision and date |
|---|---|---|
| Privacy and staff notice | Confirm purposes, permitted roles, private contact handling, approved fields for exports and receipts, staff notice, access requests and incident channel. Review privacy copies displayed in each intended environment | |
| Retention | Approve periods for accounts, security events, editor drafts, workbooks, media, released artifacts and backups. Confirm hold authority, expiry, deletion review, backup retention and verification cadence | |
| Media rights | Record asset identifier, source, owner or license, permitted format and audience, restrictions, expiry, consent, remediation contact and evidence location. Confirm rights independently before an authorization request | |
| Distribution and corrections | Confirm intended recipients, simulation boundary, named approval authorities, correction and withdrawal response, evidence access and review cadence | |

Route privacy and retention to the designated legal, privacy and organizational reviewers. Route content, provenance and media rights to the editorial owner. Route access, traceability and security decisions to the security reviewer. Real staff and owner decisions stay pending until recorded by authorized people.

## Evidence and release position

The production frontend build and 21 release-evidence checker tests passed in the Windows checkout. An interrupted disposable Docker execution held its temporary test database and blocked the next local test setup. Hosted PostgreSQL results and the three-engine browser evidence must be checked separately against the candidate SHA.

The first Phase 07E hosted browser run passed the standard browser suite, workbook workflow and the three-engine audit, and reported two staff scenario timeouts. The batch adds explicit accessible names for the affected selects, bounds individual actions and preserves the original test error during browser cleanup. The corrected collector-to-verifier and sponsor archive, restore and private image scenarios both completed against the Windows disposable PostgreSQL application. [First-run evidence](https://github.com/jeresaf/mukyakazze/actions/runs/46636469488)

The second hosted browser run passed five of six staff checks. The collection check reported a duplicate match on the page-level recurrence selector. The recurrence form now has an explicit accessible name and the check verifies one form and one matching control, then checks all three generated dates. The private media check targets the newly uploaded card. [Second-run evidence](https://github.com/jeresaf/mukyakazze/actions/runs/46645857961)

A later run reported three named forms inside the selected draft, while the scoped collection scenario passed twice on the Windows fixture. The test now binds its uniqueness check to the occurrence ID in the genuine create response and retains counts and label information if the mismatch recurs. [Hosted mismatch](https://github.com/jeresaf/mukyakazze/actions/runs/46648331176)

The next hosted run found one occurrence-bound form before date generation and reported multiple matched date inputs afterward. The recurrence editor now owns its field state separately from ticket-tier loading and explicitly associates the date label with its field. Browser qualification verifies uniqueness both before and after date generation and retains diagnostic counts for either failure. [Generation mismatch](https://github.com/jeresaf/mukyakazze/actions/runs/46650214733)

The fourteen baseline workflows were independently checked against `876c67c556342eed5f9be38735cb7f799e27d87a`; all succeeded on attempt one. Keep the three scale repetitions, 120-second and 15-minute workloads and both 60-minute endurance runs on the candidate. Keep the original thresholds, workload shape and correctness requirements. Phase 07C-R target-tail variability and Phase 07D backup-overlap risk remain open on the target topology.

The first Phase 07E operational reliability run retained a failed 60-minute lane. Its initial scale listing p95 was 547.35 ms and its 60-minute report p95 was 576.93 ms against the unchanged 500 ms read budget. The exploratory overlap sampled 636.44 ms reporting p95. The second candidate recorded a 588.40 ms report p95 in its 24-second publication mix. Retain these measurements and check the exact candidate independently. [First candidate reliability](https://github.com/jeresaf/mukyakazze/actions/runs/46636469371) · [Second candidate scale qualification](https://github.com/jeresaf/mukyakazze/actions/runs/46645857887)

Candidate `9000bed` also missed the read budget in two scale repetitions. Listing reached 517.95 ms and 530.20 ms p95. The 120-second publication workload recorded 528.77 ms listing and 534.78 ms reporting p95. [Retained scale qualification](https://github.com/jeresaf/mukyakazze/actions/runs/46650215005)

Release evidence must bind the final candidate SHA. Use the [18-gate Q05 matrix](PHASE_07D_DISASTER_RECOVERY_AND_STORAGE.md). Keep full conformance, actual staff acceptance and remaining target and owner gates open until the required reviews are recorded.
