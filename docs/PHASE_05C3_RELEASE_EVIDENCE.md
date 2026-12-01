# Phase 05C.3 — Admin release evidence preflight

## Baseline and boundaries

Commit `0719324cd04d22e758e2154e9c73df78b6900fb8`, run 46257429437, passed the disposable HTTPS and runtime privilege qualification: 27-table ACL inventory, sequence permissions, 12 SQL denials, seven-event editorial acceptance, account/session, attachment and ticket writes. This is not approval of the actual target infrastructure. Recovery and encrypted transport have passed synthetic qualification. The performance gate, actual offsite storage and full staff acceptance remain open. The laptop is not adequate for the controlled scale test. The implementation plan additionally requires privileged MFA design/qualification; password-only login is not final privileged access acceptance.

The checker is an offline operator preflight, not a deployment program, signature verifier, release authority or CI evidence downloader. It makes no connections and changes no infrastructure. A PASS from the new synthetic CI workflow validates the checker, not an actual release. Retain the original acceptance thresholds. Every release candidate must have evidence for its exact source commit and named target. Re-review affected evidence after changes; do not relabel previous results as a new commit. Keep all real evidence in protected custody outside the source tree, not public CI artifacts.

## Evidence bundle

Create a private directory on an approved release workstation with `release.json`, a `performance/` subdirectory containing the controlled runner's `summary.json` and `run-1.json`, `run-2.json`, `run-3.json`, and a `performance/index.json` mapping each of those four filenames to the SHA-256 of its actual bytes. Include distinct nonempty evidence documents for each other gate. Preserve original run logs separately. The checker reuses the exact controlled runner measurement validator and checks the hardware settings, selected index mode, three successful repetitions and mixed write reconciliation. Actual target-topology performance is a separate gate. It cannot prove that locally supplied reports are genuine or independently executed; an authorized reviewer must verify the run provenance.

`release.json` format: object with exactly `format: 1`, `source_commit` (40-character lowercase Git SHA), `target` (explicit environment identifier), and `gates` (object keyed by all twelve gate names listed below). Each gate record contains exactly `status`, `reviewer`, `evidence` (relative POSIX filename) and `sha256` (lowercase SHA-256 of evidence file). Use `PENDING` for unqualified gates; only `PASS` with a named reviewer and actual evidence is accepted. The `controlled_performance` evidence path must be `performance/index.json`. There is deliberately no pre-filled PASS manifest. Generate digests locally with approved tooling, e.g. PowerShell `Get-FileHash -Algorithm SHA256` or Linux `sha256sum`. Do not edit raw reports to make them pass.

| Gate key | Minimum review evidence |
|---|---|
| functional_ci | Actual backend/browser/weekly acceptance, frontend compilation and CI provenance for candidate commit |
| https_and_runtime_acl | Synthetic qualification plus actual target effective database permissions, negative probes on an isolated clone, authenticated HTTPS smoke and role separation |
| dependency_and_image_supply_chain | Exact package locks, vulnerability reviews, immutable deployed image digests, build provenance and approved supply-chain exceptions |
| controlled_performance | Three independent qualifying reports from the documented controlled runner; original latency and correctness gates |
| target_topology_performance | Target-equivalent HTTPS, runtime grants and selected index settings, sustained mixed traffic, realistic data; documented resources and original latency targets |
| migration_and_rollback_rehearsal | Clean install, retained-data upgrade, schema compatibility and tested recovery procedure |
| offsite_backup_and_independent_restore | Actual storage provider retention/immutability, monitored schedule, key custody, independent-host restore and measured owner-approved RPO/RTO |
| tls_renewal_and_network_policy | Actual certificate chain and renewal rehearsal, DNS, firewall/VPN, trusted proxy and network isolation |
| privileged_mfa_and_account_recovery | Approved and qualified MFA for privileged access, enrollment, recovery, revocation and break-glass procedures |
| accessibility_and_staff_uat | Exact-commit browser, keyboard, reflow and axe results, with separate named staff sign-off, manual screen-reader testing, contrast and a responsive WCAG 2.2 AA review. [Phase 07E acceptance evidence](PHASE_07E_ACCESSIBILITY_AND_STAFF_ACCEPTANCE.md) |
| privacy_retention_and_media_rights | Approved lawful data processing, retention and media usage rules |
| operations_monitoring_and_incident_response | Named owners, alert delivery, health monitoring, redacted logs, incident and rollback runbooks |

For this original admin-only scope, run `python scripts/release-readiness.py /path/to/private/bundle --profile admin --commit FULL_RELEASE_SHA --target APPROVED_ENVIRONMENT_ID`. The current default magazine profile adds the Phase 07A gates to this contract. Exit 1 means blocked and exit 0 reports `READY_FOR_OWNER_REVIEW` with `deployment_authorized: false`. Review evidence contents, reviewer authority, authenticity, freshness, target applicability, independent repetitions and any unresolved risks manually. Final approval belongs to the release owner and infrastructure operator. [Phase 07A governance](PHASE_07A_OPERATIONAL_READINESS.md)

Next engineering work: qualify MFA design and actual deployment controls; prepare the Phase 06 revision-bound magazine snapshot contract in parallel without enabling public release. Q05 remains open and Q07/Q08 remain unauthorized.
