# Phase 07B deployment infrastructure

Development baseline 86553c1950071a44b290001fc628a205cc2ddd77. Phase 07B builds and rehearses an infrastructure candidate. Q05 production acceptance still requires named owner and infrastructure decisions. Private-preview operation uses internal custody, and production receipts and external distribution remain disabled. [Phase 07A operations](PHASE_07A_OPERATIONAL_READINESS.md)

## Architecture and initial sizing

| Boundary | Authority | Initial sizing to qualify |
|---|---|---|
| HTTPS edge and web | Staff allowlist or private access gateway to Nginx. Web has its own PostgreSQL login, four Gunicorn workers with four threads each, an independent verification spool and a read-only view of approved custody in preview. | 4 vCPU, 4 GiB observed controlled app allocation. Start target rehearsal with 4–8 vCPU, 8 GiB RAM and at least 8 GiB spool. |
| PostgreSQL 17 | Private endpoint with verify-full TLS. Separate owner/migration, web, dispatcher and backup logins and host-based connection rules. | 2 vCPU and 2 GiB observed controlled DB allocation. Start target rehearsal with 4 vCPU, 8 GiB RAM and 50 GiB SSD, then measure WAL and independent recovery capacity. |
| Dispatcher and custody writer | Separate Linux host and engine. Dedicated DB principal and writable local custody and scratch. Isolated renderer execution is delegated from this host. | Start with 4 vCPU, 8 GiB RAM and 8 GiB scratch. Qualify custody against actual retained volume. The example caps physical custody at 32 GiB with 2 GiB free headroom. |
| Isolated renderer | Immutable image, nonroot UID, no network, read-only root, capped CPU, memory, PIDs, output and runtime. Only the current input and output mounts cross this boundary. | Preserve the existing per-job 2 GiB memory envelope and process and runtime bounds. Qualify job concurrency with the approved peak input and output sizes. |
| Backup authority | Separate read-only DB and custody access, protected staging, independent decryption custodian and immutable offsite remote. | Start with 2 vCPU, 4 GiB RAM and dedicated staging large enough for the coordinated archive plus ciphertext and verified restore headroom. |
| Operations monitor | Independent HTTPS client and restricted operator access for custody, backup and alert probes. | 1 vCPU and 1 GiB RAM as a planning estimate. Size from the approved cadence and retention. |

The checked workload is 50,000 occurrences and 50 sessions. The baseline sustained run reconciled 120 writes and 44 verified downloads in 120 seconds. File sizes, backup throughput, retention, IOPS, availability and 100 Mbps private links are provisional planning inputs. Qualify target headroom, WAL and IOPS, maximum-size artifacts, link throughput, alert delivery, restore concurrency and RPO/RTO before owner review. Leave the original p95 budgets and 4×4 topology in force until evidence supports a change.

The dispatcher can own an ext4 filesystem and export a private NFSv4 read-only view for the web and backup hosts. Restrict export clients, preserve the approved numeric reader GID, apply root squash and mount read-only on each reader. Validate rename, file locking, fencing, permissions and failure behavior on the target export. The Linux fixture exercises ext4 and read-only Docker mounts. Keep the dispatcher and renderer engine on a dedicated host because access to that engine is host authority. Keep the web host off the engine socket.

## Windows dashboard

Use the reconciled checkout as the source of truth. Run its PowerShell tooling from any working directory. On inspection, the retained Compose project was running at http://localhost:8080, its readiness endpoint returned HTTP 200, and the reconciled checkout had a private local .env. The parent directory and its original files remain separate.

    powershell -File scripts/local-dashboard.ps1 -Retained -Action Status
    powershell -File scripts/local-dashboard.ps1 -Retained -Action Health
    powershell -File scripts/local-dashboard.ps1 -Retained -Action Start
    powershell -File scripts/local-dashboard.ps1 -Retained -Action Stop

Retained Start and Stop address the existing service containers by their Compose labels. They preserve the saved environment, images and mounts. Keep the retained project's Compose name and port reserved. Use the nested checkout path if the parent directory has no Git HEAD. Recover missing retained configuration from a protected copy or the owner's secret store. Retain the original Django key and database credentials. Avoid printing Docker inspect environment, Compose config output or container secrets to a terminal transcript.

Use Initialize and Start without Retained for a new synthetic stack at port 8081. Initialization creates a new ignored .local/dashboard.env with random disposable credentials and refuses a pre-existing file. Keep .local and backup folders restricted to the current operator using Windows ACLs. The separate project uses its own volume.

Before a retained-data upgrade, capture an encrypted pg_dump with -Retained -Action Backup -AgeRecipient PUBLIC_RECIPIENT -Destination PRIVATE_ABSOLUTE_NEW_FILE. This requires age and Python and streams plaintext directly into the encryptor. Record the ciphertext digest and verify decryption and pg_restore --list on the trusted recovery station. Restore the backup only into a uniquely named blank database with its own credentials and volume. Compare account and record counts and hashes, run the candidate's migrations and MFA checks, and rehearse returning to the previous app against the compatible cloned schema. Protect or expire the clone under the same data policy as the retained database. Request explicit authorization for the real retained-data cutover after reviewing these results. Keep the original container IDs and volumes intact during cutover and rollback.

## Provisioning and network policy

Start with a supported 64-bit Linux installation, a supported Docker Engine and Compose version that supports !reset, current GitHub CLI, Python 3.13, OpenSSL, nftables and PostgreSQL 17 tools. The backup host also needs age and rclone. Install them through the host's approved signed package sources and preserve the installed version inventory.

Provision private hosts and accounts through the approved infrastructure process. On Linux, mount separate appropriately sized ext4 or XFS filesystems for custody, scratch, verification and backup staging. Each filesystem caps both total blocks and inodes. Set nodev,nosuid,noexec and use nonroot ownership. Use the storage policy template for the dispatcher, a one-mount policy named verification for web and one named backup for the backup host. Place app directories inside their dedicated mounts if filesystem housekeeping directories would otherwise appear inside the app's custody inventory. The supported custody mount pattern and examples use a dedicated filesystem with an empty app subdirectory. Start with generous free block and inode floors and review peak sizes before changing them.

    bash deploy/infrastructure/provision.sh dispatcher /etc/mukyakazze/storage.json --check
    sudo bash deploy/infrastructure/provision.sh dispatcher /etc/mukyakazze/storage.json --initialize-storage

The initializer changes ownership only on an empty, pre-provisioned app directory and validates the result on repeat. Use UID 10001 for the dispatcher and web verification spool. The dispatcher unit and storage example use GID 10101 for custody readers. Set mode 2750 on custody so child directories and artifact files inherit the reader group. Use mode 0700 for scratch, spool and backup staging. The backup mount uses the dedicated backup UID. Web gets its private writable spool and read-only custody when the preview overlay is selected.

Review the nftables template with the network owner and integrate the equivalent rules with the site's existing complete policy. The template restricts host ingress and Docker-forwarded published ports. Wire IPv6 and the real external interface to the same rules, or confine ingress to the approved IPv4 network. Keep database, NFS, operator and monitoring networks private. At the database firewall and pg_hba, permit only the exact web, migration, dispatcher and backup source addresses on TCP 5432 using TLS and SCRAM. Keep the proxy network internal and preserve the forced Host and overwritten forwarding headers. Keep the renderer's network disabled. The isolated Chromium sandbox probe uses the existing outer limits and evaluates whether the host additionally supports Chromium's user-namespace sandbox. Treat its result as host-specific.

Commission the PostgreSQL templates on a dedicated synthetic instance and review before applying to the target. An 80-connection cap leaves room for the 16 web threads, health checks, separate operational roles and reserved incident capacity. Retain query statement timeouts for the approved service and job scope, preserve the proxy's existing 180-second timeout and measure slow exports before choosing an upper DB statement limit. SQL scripts grant web privileges, dispatcher job and custody writes, and backup reads independently. Run them as the dedicated schema owner after migrations and verify that principals have no shared memberships, DDL or role creation authority.

## Immutable images and evidence

The infrastructure workflow exports linux/amd64 OCI archives for web/backend, admin edge, dispatcher and renderer from a validated Git-tracked archive. It refuses linked files, nested metadata and the listed credential and workbook formats. Production base images use pinned digests. Python and npm locks and the Playwright browser binding remain in use. Renderer OS packages come from signed Debian repositories and are accounted for in the resulting pinned image and SBOM. Preserve the OCI artifacts and evidence together in approved retention before the hosted download expires.

Each image has a CycloneDX SBOM, a vulnerability report and Buildx metadata. GitHub's signed workflow provenance binds release.json, which in turn binds the exact archive, manifest, OCI configuration, SBOM and report digests. The verifier enforces repository, source branch, exact commit, signer workflow and hosted-runner identity. The workflow tests altered evidence and wrong-source rejection. The signature attests the produced bytes and scan results. Release policy separately requires a security review covering every HIGH or CRITICAL finding by image, advisory, package, installed version, severity, rationale and expiry. Fix findings where possible. A security reviewer signs exact exceptions with the pinned host trust key.

After independent registry approval, copy the verified OCI archive into the approved registry with a digest-preserving OCI copier and preload the exact manifest digest. The deployment overlay and preflight require a digest reference, an identical local image configuration digest, and pull_policy never. The application operator verifies dispatcher and renderer digests on the separate host as well. Run Docker CLI on that host only and use the approved renderer config digest as the image ID expected by the existing renderer launcher.

## Certificates and secrets

Provision an approved certificate from the organization CA or a provider-neutral ACME client using an authorized DNS challenge. Keep DNS credentials and TLS private keys outside Git. Set the production TLS mount to a canonical protected directory. Use tls.py stage with the full chain, matching private key and approved trust bundle. It verifies hostname, chain, key match and remaining validity. Use tls.py activate with the returned generation and reload through the existing Compose service after nginx -t. Verify the externally served certificate and both health URLs from the monitor host. On a failed reload or probe, reactivate the prior valid generation, test config and reload. Schedule renewal in the CA client and alert ahead of expiry. The Linux fixture renews a synthetic certificate, rejects a too-short remaining lifetime and checks that the former certificate no longer serves.

Keep runtime and migration env files, PGPASSFILE, MFA keys, Django keys, TLS material, the age identity and rclone settings outside the source checkout on the approved hosts. Private env files should be mode 0600 or equivalent controlled group-read access. Use separate DB passwords with staged replacement and verified connection switching. Rotate the Django secret under an approved session-invalidation window. For Fernet rotation, distribute a new-first key ring to the relevant processes while retaining the preceding key, check a valid enrolled account and run python manage.py rotate_mfa_keys --apply using the controlled application principal. Run the command again without --apply to verify active-key coverage before removing the old live key. Preserve archived keys under separate custody for the retention window. Keep the backup decryption authority distinct. Never include actual credential material or private workbooks in reports or published artifacts.

## Installation, upgrade and rollback

Use rollout.py check, freeze, migrate and start from the exact reviewed clean Git checkout. Supply absolute private paths, an explicit target and admin or preview profile. The check stage verifies the signed bundle, signed security review, exact image identity, storage, effective Compose settings and production configuration. Keep the generated configuration digest in the protected change record. Confirm the configured DB role is correct and that POSIX mount state matches the approved topology. The verified spool overlay applies to both profiles. Use the custody overlay only for preview.

Install the independent public trust keys as root-owned /etc/mukyakazze/trust/security.pem, release-owner.pem and backup.pem. Attach detached OpenSSL SHA-256 signatures alongside JSON records as .json.sig. The owner record binds operation, source_commit, target, profile, configuration_sha256, release_sha256, q05_sha256, backup_key_sha256, expires_at, dispatcher_held, schema_compatibility_reviewed and apply_authorized. The security record binds source_commit and an exact exceptions array. Sign records only after independent primary-evidence review. Preserve signer and change records offline. Successful CI and Q05 processing provide evidence for the owner decision.

1. Use the check stage and verify the deployment or rollback against the cloned data. Confirm the operator window, dispatcher hold and expected pending work. Use the controlled dispatcher stop and wait until active attempts and deletion fencing reach the approved boundary.
2. Run freeze with the owner approval to stop edge admissions, gracefully drain the web worker and record a scoped maintenance checkpoint in the private state directory. Capture the coordinated backup after this checkpoint. For admin-only, use the verified encrypted database backup.
3. The backup authority signs target, profile, freeze_id, kind, captured_at, verified_at and sha256. In preview, independently verify the joint backup transport receipt against its source and ciphertext digest before signing the envelope.
4. Run migrate after the receipt is available. Reapply and independently verify the SQL grants. Keep the dispatcher held while running start, which verifies migration status and the private inventory and tests TLS readiness. Confirm privileged auth, receipt restrictions, an independent monitor signal and former service state before resuming the dispatcher.
5. If a startup check fails, the candidate is stopped and the maintenance checkpoint remains active. For a compatible application rollback, provide the previous reviewed SHA, signed images, approved configuration and a rollback approval; use start after a valid checkpoint and backup. Verify unchanged schema compatibility and MFA. For an incompatible failure, use the coordinated restore procedure in a fresh isolated DB and empty custody root. Verify sessions, authentication and publication quarantine, replay trusted post-snapshot journal entries, and qualify the restored target before opening access. [Phase 07A rollback runbook](PHASE_07A_DEPLOYMENT_AND_ROLLBACK.md)

## Qualification and performance

The qualification workflow builds, scans, signs and verifies candidate artifacts and rehearses mount provisioning, competing POSIX locks, block and inode exhaustion, backup, cloned upgrade and compatible application rollback. Case-specific evidence for TLS, production privilege enforcement, cold startup and custody comes from the production HTTPS workflow. Real renderer limits, browser publication, key rotation and coordinated restore use their dedicated workflows. Record exact SHA and run URLs in the release evidence. Hosted output is synthetic engineering evidence.

Retain failed historical measurements with later passes. The budgets and original 50,000-occurrence and 50-session workload remain unchanged. In addition to SQL timing, PostgreSQL waits, resource pressure and time to first byte, the fixture now records TCP connection time, accept-queue snapshots, TCP listen counters, WSGI thread CPU and context switches. The remaining pre-header gap includes request transmission and scheduling. It warrants correlation with server and runner measurements before any tuning. [Historical performance and diagnostics](PHASE_07A_OPERATIONAL_READINESS.md#historical-qualification-failures)

## Q05 eighteen-gate traceability

| Gate | Phase 07B evidence and remaining target review |
|---|---|
| functional_ci | All eleven existing workflows and the infrastructure workflow on the exact SHA. |
| https_and_runtime_acl | Linux TLS, renewal, restricted roles and wrong-secret rejection. Verify live target DNS, cert ownership and grants separately. |
| dependency_and_image_supply_chain | Signed four-image inventory, pinned bases, SBOMs, scans and expiring security decisions. Review registry and key custody on target. |
| controlled_performance | Three original-budget controlled repetitions on approved measured hardware. Retain failed attempts. |
| target_topology_performance | Target load, latency, capacity and admission evidence at the approved topology. |
| migration_and_rollback_rehearsal | Baseline clone upgrade and prior application against retained schema, with target-equivalent rehearsals still required. |
| offsite_backup_and_independent_restore | Joint backup and isolated restore on synthetic data. Owner approves provider, key separation and independent target restore. |
| tls_renewal_and_network_policy | Linux certificate rotation and reviewed host/network policy. Rehearse target CA, firewall and alert delivery. |
| privileged_mfa_and_account_recovery | Enforced startup, replay and recovery, key rotation, session fencing and restore quarantine. Staff enrolment and key custody approval remain open. |
| accessibility_and_staff_uat | Browser exercises automated access and role paths. Named staff complete acceptance on target. |
| privacy_retention_and_media_rights | Synthetic-only fixture and evidence. Retention, rights and privacy decisions remain open. |
| operations_monitoring_and_incident_response | HTTPS and custody probes, owner-selected thresholds, incident drills and alert delivery evidence on target. |
| magazine_qualification | CI browser, renderer, visual ceiling, custody, MFA and synthetic restore evidence with same-commit provenance. |
| magazine_runtime | Verified image identities and Linux isolation, then target TLS, filesystem, ACL, health and load evidence. |
| magazine_monitoring | Probes and operator procedures with reviewed target thresholds, heartbeat, alert delivery and incident ownership. |
| magazine_backup_retention | Capacity and isolated restore rehearsal, followed by target provider immutability, retention and RPO/RTO approval. |
| magazine_rollback | Reviewed pinned previous images and compatible rollback, or coordinated recovery with post-snapshot reconciliation. |
| magazine_governance | Separate owner, security, infrastructure and editorial decisions. Target scope is private preview and distribution stays simulation-only. |

Remaining production decisions include real provider selection, firewall allowlists and DNS, target capacities and scheduling, registry retention and exceptions, independent backup and key custody, paid infrastructure authorization, staff UAT and privacy and media rights. Phase 07C depends on successful exact-commit engineering qualification. Live rollout remains under explicit owner and infrastructure control.
