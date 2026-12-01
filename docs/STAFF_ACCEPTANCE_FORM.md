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

- **Critical** covers access control failure, credential or private-data disclosure, unauthorized release, data loss or wrong-revision artifacts. Stop the affected exercise and escalate.
- **High** covers a blocked essential workflow, keyboard trap, unusable assistive technology path, corrupted totals, invalid recovery or an uncompensated security or operational regression. Keep the release gate open until verified remediation.
- **Medium** covers material friction with a workable alternative. Record the limitation, owner and correction date for explicit review.
- **Low** covers cosmetic or editorial issues with no impact on task completion. Record the issue and its disposition.
