# Phase 07A operational readiness and release governance

Qualified development baseline `0409265cb80e86b6e4e4b8256dfed689ea690beb`. Phase 07A establishes evidence and operational checks for a future private-preview release. The production configuration defaults to disabled magazine operations. Recipient delivery remains simulation-only in isolated development. Final release authorization requires a separate owner and infrastructure decision. [Phase 06G qualification](PHASE_06G_END_TO_END_QUALIFICATION.md)

## Q05 preflight

On the approved workstation, assemble the candidate's private evidence outside the source tree. Preserve original CI runs, failed measurements, target reports, signed decisions and transport logs under the owner's retention policy. Keep credentials and unpublished material out of review artifacts.

```sh
python scripts/release-readiness.py "$EVIDENCE_ROOT" --commit "$RELEASE_SHA" --target "$RELEASE_TARGET"
```

The default magazine profile requires a format-2 `release.json` with the same four top-level fields and record format as Q05. Include all twelve original gates and the six magazine gates below. The controlled performance gate still verifies the original three independently executed reports, dataset and session counts, integrity and budgets. An independently scoped admin-only review can select `--profile admin` and supply the original format-1 bundle. A passing result reports `READY_FOR_OWNER_REVIEW` and `deployment_authorized: false`. [Original Q05 gate and digest contract](PHASE_05C3_RELEASE_EVIDENCE.md)

Every magazine gate is a UTF-8 JSON document containing exactly `format` (integer 1), `source_commit`, `target`, `scope`, `reviewed_at`, `details` and `attachments`. Use whole-second UTC timestamps in `YYYY-MM-DDTHH:MM:SSZ` format. Reviews, rehearsals, alert delivery tests and approvals must be current within 30 days. Each attachment is a named record with `path` and `sha256`, using a distinct nonempty relative file up to 8 MiB. The checker rejects path escapes, symlinks, duplicate JSON fields, modified evidence and reused paths. Preparation policy does not verify signatures or fetch CI evidence. Authorized reviewers must confirm authenticity, approval identity, environment equivalence and the completeness of underlying reports and logs.

| Gate | Scope and evidence |
|---|---|
| `magazine_qualification` | `synthetic`. Set `details.hosted_run` to the end-to-end Actions run. Supply `hosted_workflows` from `gh run list --commit "$RELEASE_SHA" --json name,status,conclusion,headSha,url` with one record for each required workflow. Include `acceptance`, `visual` and `recovery` from the matching evidence archive. Confirm original and corrected revisions, custody and downloaded hashes, the 58-page content ceiling, and replay of post-snapshot changes. |
| `magazine_runtime` | `target-equivalent`. Record mode `preview`, approved custody capacity and preview retention, and SHA-256 image identities for admin, web, dispatcher and renderer. Attach `runtime_probe`, `image_provenance` and machine-readable `target_performance`. Demonstrate the controls listed by the validator, including read-only custody, no web Docker access, isolated renderer, distinct operator, restricted database, HTTPS, cold start and safe receipt access. |
| `magazine_monitoring` | `target-equivalent`. Record the dashboard, incident owner and all named alerts with threshold, unit, owner, severity and tested timestamp. Attach `alert_delivery_record` and `monitoring_and_incident_runbook`. Page on the first stale attempt, custody mismatch or confirmed HTTPS outage. Detect stale backups within the approved RPO and alert before custody capacity reaches 100 percent. |
| `magazine_backup_retention` | `target-equivalent`. Record owner-approved RPO/RTO, capture interval, offsite and preview retention, restore date and observed RPO/RTO. Attach `approved_retention_and_objectives`, `offsite_immutability_probe` and `independent_restore_report`. Accept only coordinated encrypted PostgreSQL and custody backups. Test key separation, immutable storage, restored session invalidation, publication quarantine and retained references. |
| `magazine_rollback` | `target-equivalent`. Name the rehearsed operator and date. Attach `rollback_runbook` and `rollback_rehearsal`. Demonstrate pinned previous images, a compatible application rollback, coordinated restore, cutover abort, and preservation of migration history. |
| `magazine_governance` | `governance`. Use `simulation_only` and `private_preview_operations`. Bind separate release owner, infrastructure operator, security reviewer and editorial owner principals to `approved_for_owner_review` decisions and UTC dates. Attach each role's approval record. The release owner reviews governance, the security reviewer reviews runtime, and the rollback reviewer differs from its operator. |

The validator and synthetic examples specify exact JSON keys. Target performance includes the original administration budgets, at least 50,000 occurrences and 50 concurrent sessions, and a sustained 120-second sample with reconciled writes and downloads. A successful hosted run remains synthetic evidence. The target report must bind the release commit and named target, with independently reviewed production-shaped traffic and artifact sizes. Never relabel a synthetic report to pass a target gate. [Validator](../scripts/magazine_release.py) · [Synthetic schema fixtures](../scripts/test-release-readiness.py)

## Monitoring and incident response

Probe HTTPS through the approved proxy and verify trusted hostname and TLS chain. `/health/live/` checks process reachability. `/health/ready/` checks PostgreSQL and returns a generic 503 when unavailable. Both are uncached and contain no operational identifiers. Probe them separately from TLS renewal and monitor-heartbeat delivery.

Run `python manage.py magazine_health` locally with the service's read permissions. It returns aggregate status, queue depth and ages, stale attempts, last-hour failures, free space and configured capacity. Its default queue-age threshold is 300 seconds. Use the approved value via `--queue-age-seconds`. A degraded result is nonzero. Status `disabled` is normal only for a service expected to omit magazine operations. Separately run `magazine_health --inventory` at the approved reconciliation cadence. This bounded read-only check uses the existing custody transaction lock. Avoid running inventory scans in an HTTP health probe or an unbounded loop.

| Alert key | Signal and unit |
|---|---|
| `https_unavailable`, `tls_expiry`, `monitor_silence` | Failed external check count, days to certificate expiry and minutes since expected probe heartbeat |
| `queue_age`, `stale_attempt`, `render_failures` | Oldest queued seconds, interrupted-attempt count and last-hour failed render count. Stale attempts use the existing 15-minute recovery boundary. |
| `custody_integrity`, `custody_capacity` | Count of inventory mismatches or restore quarantine alerts. Track the higher utilization against logical quota and physical capacity. Preserve sufficient free capacity for a bounded render and staging. |
| `backup_freshness`, `restore_drill_age` | Minutes from last verified coordinated backup capture and days since the last independent restore drill |

Use the custody backup drop-in only after the independent encrypted restore has been rehearsed. It records a private completion receipt after verifying uploaded bytes and the remote completion marker. The local command below detects missing, stale or wrong-kind receipts without reaching the network. Schedule an independent check of provider retention and immutability. A fresh receipt cannot establish that the remote object is still present or recoverable.

```sh
python scripts/backup-encrypted.py check-custody-receipt \
  /var/lib/mukyakazze-backup/magazine-receipt.json --max-age-minutes "$APPROVED_RPO_MINUTES"
```

Apply the approved capture schedule and expiration policy. The capture interval must fit the RPO. Use a separate key custodian and an independent restore host. Preview expiry stops delivery. Published references and retention holds continue to prevent physical deletion, so report their cumulative usage and preserve reserved capacity. Never use remote cleanup to bypass custody references. [Coordinated backup and custody operations](PHASE_06E4_ARTIFACT_CUSTODY.md)

On integrity or isolation alarms, isolate preview operations and hold the dispatcher. Record time, candidate SHA, aggregate symptoms and the incident owner in the private incident record. Inspect durable job and custody state, confirm the dispatcher stopped, and use documented recovery fencing before processing again. Retry decisions require a fresh controlled request and current approval. Recover from the last verified coordinated archive if the registered database and artifact bytes cannot be reconciled. [Deployment and rollback runbooks](PHASE_07A_DEPLOYMENT_AND_ROLLBACK.md)

## Qualification and remaining gates

Hosted checks exercise both preflight profiles, malformed and stale evidence, failed budgets and modified hashes, role separation, real PostgreSQL queue metrics, preview mount modes, disabled production receipts, and the coordinated backup receipt. Earlier performance misses remain visible in Phase 06G. Production release remains pending target topology and sustained load qualification, approved release scope, MFA, staff acceptance and media/privacy approvals, verified image supply chain, operational alert delivery, offsite retention and independent restore, and owner-approved RPO/RTO.
