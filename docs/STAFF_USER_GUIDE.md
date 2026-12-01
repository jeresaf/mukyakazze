# MUKYAKAZZE staff user guide

This guide applies to the private admin workspace. Use the assigned account and approved environment. Record technical or editorial issues under the issue number and occurrence ID where available. Keep private contacts, evidence, drafts and credentials in their approved systems.

## Start a shift

1. Open the supplied HTTPS workspace and sign in with your staff email and password. Password managers and paste work in the sign-in fields.
2. For enrollment, request an authorization over the approved private channel. Enter it on the verification screen, add a time-based authenticator entry using the setup key, and verify with a fresh six-digit code. Save the displayed recovery codes in approved private storage.
3. Open **Account security** to verify a sensitive action. Use your password and a fresh authenticator code. Verification lasts five minutes. If you just signed in and used the current code, wait for the next code.
4. For a lost authenticator, use an unused recovery code at sign-in. A different administrator verifies your identity and approves the request. Return to the requesting browser, check for approval within 30 minutes, set up the new authenticator and store the replacement codes. Contact the designated security operator if you have no available recovery code.
5. To change your password, open **Account security** and follow the verification prompt for your account. Use **Sign out** on shared workstations.

On a narrow screen, open **Menu** to see the available modules. Keyboard users can select **Skip to main content** on the first Tab press. Wide tables have a named scroll region when needed. Tab to the region and use the arrow keys to reveal more columns.

## Weekly cycle

| Role | Work and handoff |
|---|---|
| Collector | Open **Events**, register an event draft, record an official source and explicit occurrence details, and submit it. Check **Overview** for assigned work and address returned drafts before resubmitting. |
| Verifier | Open **Verification**, filter for submitted or assigned occurrences, and check the official source, venue, date, time, price and any changes. Record evidence and the relevant decision. Return for correction or reject with a clear reason. Your own submissions require another authorized verifier. |
| Editor | Open **Weekly issues & picks**, create or open the planned issue week, save curator details and the verified occurrence selection, then complete cover, seven ranked picks, Night Grid, feature, sponsor and upcoming teaser inputs. Check disclosures and source rights, review readiness, and submit the current revision for independent approval. |
| Editorial approver | Open the submitted issue with an account authorized for independent review. Check blocking validations, sources, teaser evidence, selections, layout and disclosures. Approve the checked revision or return it with specific corrections. A contributor or submitter must hand it to an independent reviewer. |
| Publisher | In **Magazine publications**, review authorized editions with the designated release role. Check the qualified files and recipient scope, then use the permitted authorization, release or reconciliation operation. In the approved exercise, confirm delivery only through simulation. Deal with corrections through a new, separately approved revision and follow the withdrawal and custody procedure for a superseded edition. |
| Administrator | Maintain the category, location, venue, promoter and sponsor directories, staff accounts and role assignments. Review the audit log and scoped reports. Apply fresh verification for security-sensitive actions. Verify identity and independence before approving recovery, and confirm the revocation target by email before revoking sessions. |
| Infrastructure operator | Start and monitor the approved environment, verify migrations and health, preserve evidence by candidate SHA, and exercise recovery with a separately named fixture. Follow the custody, rollback and restore runbooks for data operations. |

### Event entry and reporting

- Use the editorial date for the night the event belongs to. Enter the actual Kampala start and end date and time. For a Friday-night event starting at 01:00 on Saturday, select Friday as the editorial date and Saturday as the actual start. Confirm the end date separately.
- Register the source, price type, actual UGX amount when paid, the terms of conditional free offers, and each additional ticket tier when applicable. Check promoter and venue labels before submission. Preserve the source and reason when correcting or reviewing an occurrence.
- From the source occurrence, enter the repeat dates and review the confirmation count. Open each generated draft to verify its actual overnight dates and correct any exceptions. Each repeat has its own record and review.
- Filter **Events** or **Verification** by editorial date, search and status. Use **Reports & analytics** to select a reporting period and reconcile counts against the matching occurrence scope. Read paid disclosures and recorded fees according to their labels. Confirm data currency before comparing a downloaded report with a screen.
- From **Media library**, upload approved files with meaningful alternative text and a rights statement. Check the saved asset and its access state, then select it in the draft. Use a newly approved asset for a replacement and update its reference. Coordinate archive actions against existing use and custody policy.

### Excel

1. Open **Excel import & export**, choose the approved original Events worksheet and select **Preview workbook**. The preview uses the legacy overnight-date convention.
2. Match the row number, venue, adjusted dates, price, warnings and blockers. Correct the workbook or directory and preview again. Treat a possible duplicate as a review task. Resolve it against the existing occurrence before confirming a commit.
3. Confirm the reviewed rows and import drafts. Check the status count and the created draft records. Keep the source workbook and its provenance in controlled storage. Use sample books with mock or fictional markers for preview exercises only.
4. Export a report by editorial date and compare the downloaded workbook with the requested scope. An exported report has its own schema. When it fails, check date order, account rights and report size, then retry from the same module.

### Approval, rendering and controlled receipts

**Draft** and **Verified** describe occurrence workflow states. An issue revision proceeds through draft, submission and independent **Approved** status. A render moves through **Queued**, **Rendering** and **Rendered** or reports a failure. Download the approved preview and the PDF, PNG and caption artifacts for the bound revision. Treat integrity errors as blockers and tell the operator which issue revision and file were affected.

**Authorized** records a publication decision. **Released** records the controlled release of that version. **Superseded** and **Withdrawn** identify historical versions with different availability. Review the exact authorized version, grant only the intended simulation recipient access, and verify the receipt in that account. For a correction, prepare a new revision, repeat review and rendering, and follow the approved supersession or withdrawal procedure. Custody holds, expiry and referenced versions govern artifact retention.

## Common problems

| Symptom | Staff response |
|---|---|
| Sign-in or verification fails | Recheck account details or the currently displayed authenticator code. If the challenge expired, return to sign-in and start again. Use the private recovery procedure for a lost factor. |
| Action is absent or refused | Verify role, record assignment, fresh verification and the current issue revision. Send the action label and record ID to the relevant administrator. |
| Another person saved first | Reload the record, review the saved changes, and reapply your edits with the current version. |
| Readiness is blocked | Read the failed check and correct the responsible editorial input. Record approval when independent review is complete. |
| Render is stalled or download fails | Refresh job history, check the issue revision and review the reported state or integrity error. Give the operator the issue number, revision and file name. |
| Report, workbook or upload fails | Check selected filters, source file type and size, row details, rights and permissions. Record the displayed validation message with private identifiers redacted. |

## Windows operations

From the approved Windows checkout, use the existing tool with the default local profile. Check the project in the **Status** output before starting or stopping it.

```powershell
.\scripts\local-dashboard.ps1 -Action Status
.\scripts\local-dashboard.ps1 -Action Start
.\scripts\local-dashboard.ps1 -Action Health
```

Use **Initialize** for a newly provisioned local profile when the runbook calls for it. Probe `/health/live/` for process health and `/health/ready/` for database readiness. For UAT use the separate disposable profile and confirm its loopback port, project and database names before test writes. Restore into a newly provisioned recovery target, check the migration and custody inventories, reconcile permissions and session fencing, and record the tested recovery point. Operators and owners approve any retained dashboard cutover separately. [Phase 07E](PHASE_07E_ACCESSIBILITY_AND_STAFF_ACCEPTANCE.md) · [Disaster recovery](PHASE_07D_DISASTER_RECOVERY_AND_STORAGE.md) · [Deployment and rollback](PHASE_07A_DEPLOYMENT_AND_ROLLBACK.md)
