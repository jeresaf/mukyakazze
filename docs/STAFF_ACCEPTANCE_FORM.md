# Staff acceptance record

Complete this record in the private acceptance evidence store. Record the result of each attempted scenario in the [UAT matrix](UAT_ACCEPTANCE_MATRIX.md).

| Field | Entry |
|---|---|
| Candidate commit and build digest | |
| Named isolated environment and fixture revision | |
| Exercise window and timezone | |
| Evidence index and defect register location | |
| Manual accessibility report and assistive technology versions | |
| Open release blockers and retest references | |
| Accepted lower-severity defects, owner and due date | |
| Staff decision and scope | |

| Review role | Named reviewer | Decision | Date and signature |
|---|---|---|---|
| Collector | | | |
| Verifier | | | |
| Editor | | | |
| Editorial approver | | | |
| Publisher | | | |
| Administrator | | | |
| Infrastructure operator | | | |
| Accessibility reviewer and participating assistive technology users | | | |
| Security and privacy reviewers | | | |
| Release owner | | | |

Record candidate and target applicability for each reused artifact. Route outstanding security, privacy, operational and release decisions to their named owners. A signed staff exercise records acceptance for its exercise scope. The release owner and infrastructure operator approve deployment through Q05.

## Defect register

| Defect ID | Test ID | Candidate and environment | Severity | Steps and expected result | Observed result | Sanitized evidence | Owner | Disposition and retest | Reviewer |
|---|---|---|---|---|---|---|---|---|---|
| | | | | | | | | | |

### Engineering defects for retest

| Reference | Linked scenario | Engineering observation | Acceptance condition |
|---|---|---|---|
| 07ER-01 | UAT-06, UAT-17, UAT-18 | A selected-event history update could leave duplicate occurrence-bound recurrence forms. | Confirm the deterministic regression and repeated hosted staff workflows on the exact candidate. |
| 07ER-02 | UAT-08, UAT-14, UAT-19 | Multiple scale and sustained read p95 gates missed their original thresholds. | Retain original failed samples and obtain successful controlled mandatory runs and target review. |
| 07ER-03 | UAT-19 | Local Docker inventory and retained readiness were unavailable during storage pressure. | Obtain verified retained identities and health before operator-scoped resource cleanup. |

Staff observations, dispositions and signatures are recorded in the private defect register by the authorized participants. [Engineering evidence](PHASE_07E_R_REMEDIATION.md)

- **Critical** covers access control failure, credential or private-data disclosure, unauthorized release, data loss or wrong-revision artifacts. Stop the affected exercise and escalate.
- **High** covers a blocked essential workflow, keyboard trap, unusable assistive technology path, corrupted totals, invalid recovery or an uncompensated security or operational regression. Keep the release gate open until verified remediation.
- **Medium** covers material friction with a workable alternative. Record the limitation, owner and correction date for explicit review.
- **Low** covers cosmetic or editorial issues with no impact on task completion. Record the issue and its disposition.
