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
| `magazine_qualification` | `synthetic`. Set `details.hosted_run` to the end-to-end Actions run. Supply `hosted_workflows` from `gh run list --commit "$RELEASE_SHA" --json name,status,conclusion,headSha,url` with one record for each required workflow. Include `acceptance`, `visual` and `recovery` from the matching evidence archive. Verify browser MFA and step-up for sensitive operations, original and corrected revisions, custody and downloaded hashes, the 58-page content ceiling, restored authentication quarantine, and replay of post-snapshot changes. |
| `magazine_runtime` | `target-equivalent`. Record mode `preview`, approved custody capacity and preview retention, and SHA-256 image identities for admin, web, dispatcher and renderer. Attach `runtime_probe`, `image_provenance` and machine-readable `target_performance`. Demonstrate the controls listed by the validator, including enforced privileged MFA and step-up, read-only custody, no web Docker access, isolated renderer, distinct operator, restricted database, HTTPS, cold start and safe receipt access. |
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

## Privileged access and recovery

Production requires `MUK_MFA_MODE=enforced` and a dedicated Fernet key in `MUK_MFA_KEYS`. Apply the account security migration and runtime grants before starting the updated backend. Coordinate the backend and admin UI cutover. Set the key in the private production environment files, keep it in the approved key store, and preserve separate control of archived keys and backups. Generate a key on an approved host with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` in a private terminal. A comma-separated key list puts the current writing key first and accepts earlier listed keys for reads. Retain earlier keys until affected authenticators have been replaced and recovery requirements have been met.

Staff, superusers, and users with assigned permissions must enroll before signing in. An administrator with fresh verification can issue a 30-minute enrollment authorization in **Users & roles** for an active staff account. Verify the recipient's identity and deliver the authorization over the approved private channel. An authorized infrastructure operator can bootstrap the first administrator with `python manage.py authorize_mfa_enrollment EMAIL` in a private interactive terminal. The staff member signs in with their password, uses the authorization to set up their authenticator, verifies a code and saves the displayed recovery codes. Each authenticator code can be accepted once. Wait for a new code before verifying a sensitive action immediately after signing in.

Use **Account security** to verify sensitive actions for five minutes, change a password, replace an authenticator, regenerate recovery codes and see recent security activity. Account administration, publication authorization, release, withdrawal and reconciliation, recipient grant changes and custody changes require step-up. Each action also checks the applicable role and other domain restrictions. For a lost authenticator, the staff member signs in with their password and uses an unused recovery code to request recovery. A different administrator verifies the requester through the approved staff procedure, performs step-up verification, and approves the request from **Account security**. The staff member completes new authenticator setup in the requesting browser within 30 minutes. Completion invalidates previous sessions and replaces the recovery codes.

Use the owner's emergency recovery procedure when the claimant has no usable recovery code or the restored database contains a quarantined factor. Record identity verification and independent authorization in the private incident record. An authorized infrastructure operator runs `python manage.py authorize_mfa_enrollment EMAIL --recover` from the private maintenance terminal. Add `--reset-password` if the authorized incident also calls for a replacement password. Transfer temporary credentials through the approved private channel and have the staff member change the password after enrollment. Record completion and verify that previous sessions, factors and recovery codes have lost access. A coordinated custody restore deletes sessions, closes outstanding recovery requests and quarantines restored factors before the target is opened. Review target staff onboarding, emergency recovery, key custody and restore evidence for the Q05 MFA gate.

For the `privileged_mfa_and_account_recovery` gate, retain a reviewed, commit- and target-bound record of enrollment, default password hashing, replay and concurrent consumption, role changes, independently approved recovery, emergency recovery, step-up and restore quarantine. Include the relevant hosted Linux and browser reports and retain the target's separate staff and key-custody approvals. Keep passwords, enrollment authorizations, authenticator keys, recovery codes, session cookies and backup keys out of those records. The setup response displays the authenticator key and the enrollment or rotation response displays recovery codes once. Subsequent API reads omit them. Store the Fernet key outside the encrypted database and artifact archive.

## Historical qualification failures

At baseline `2b8d3f0`, the hosted backend fixture attempted to rewrite `RenderJob.started_at`. PostgreSQL rejected the change with `Immutable render job fields changed`. The fixture advances the clock after a genuine claim and keeps the immutability check in force. [Baseline backend run](https://github.com/jeresaf/mukyakazze/actions/runs/46437060117)

The first hosted performance repetition at that baseline exceeded the unchanged 500 ms p95 budget for scale listing (525.50 ms), mixed reporting (502.20 ms) and sustained reporting (524.88 ms). The other listing repetitions measured 297.11 ms and 297.51 ms. In the failed repetition, listing p95 before headers outside WSGI was 461.34 ms, the slowest listing spent 544.37 ms in that interval and 21.34 ms in SQL, and listing opened zero database connections. PostgreSQL recorded 209 blocks read, 1,146,502 buffer hits and no deadlocks. Runner CPU pressure increased, while the cgroup reported no CPU throttling. Previous candidates also show large first-byte tails with short WSGI execution. These measurements identify the interval driving the miss. They leave worker scheduling, request admission and runner variability for further attribution. Keep previous reports and budgets. The benchmark also records Linux TCP listen overflow and drop counters to help narrow subsequent misses. [Baseline performance reports](https://github.com/jeresaf/mukyakazze/actions/runs/46437061231) · [Earlier observations](PHASE_06G_END_TO_END_QUALIFICATION.md)

An NTFS bind mount exposed through Docker Desktop could not enforce the custody directory mode required by the POSIX storage checks. The hosted production fixture uses a private Linux directory and separately probes read-only and writable mounts. Treat this as Linux qualification evidence only after the exact commit's workflow succeeds.

### Backend suite skips

The nine skips in the general backend suite require tools and isolation provided by dedicated Linux workflows.

| Cases | Dedicated qualification |
|---|---|
| Three offline Chromium export cases covering PDF and PNG manifests, overflow, and Unicode continuations | **Offline magazine export qualification** installs Chromium and Poppler and sets `MUK_RENDER_TEST=1`. |
| Two gateway renderer cases for accepted and overflowing input, two recipient transfer boundary cases at 64 MiB and one byte over, and the real-render recipient case | **Isolated magazine rendering job qualification** builds and identifies the pinned Linux renderer and sets `MUK_GATEWAY_REAL_RENDER_IMAGE`. |
| One coordinated PostgreSQL and artifact backup and independent restore case | **Encrypted backup transport qualification** supplies the PostgreSQL clients, age and rclone and sets `MUK_CUSTODY_REAL_BACKUP=1`. |
