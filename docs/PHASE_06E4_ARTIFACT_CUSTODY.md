# Phase 06E.4 — Artifact custody and lifecycle management

Phase 06E.3 baseline `1cd75e276f5c8f23f9dcc53eacc53d99889e6973`. This is an internal preview custody candidate. The separate [Q05 release gates](PHASE_05C3_RELEASE_EVIDENCE.md) and [Phase 06D fixed-page checks](PHASE_06D_MAGAZINE_EXPORT.md) apply.

## Storage and authority

`PosixCustody` is the storage interface backed by the existing private POSIX directory. The attempt UUID is the immutable custody version, and existing `RenderArtifact` UUIDs remain the file identities. The canonical PostgreSQL manifest records the approved issue revision, decision and fingerprint, snapshot and input bundle digests, renderer image ID, renderer manifest digest, runner, completion time, and sorted artifact inventory with file IDs, content types, sizes and SHA-256 digests. The version trigger protects this provenance. The runtime role cannot delete version or artifact history. The storage backend uses generated UUID directories, validated names, no-follow relative opens and regular single-link files.

The dispatcher verifies the renderer manifest and all outputs, stages downloadable files under an attempt-specific partial directory, fsyncs them and renames the complete version. It registers the version and artifacts transactionally under the original attempt fence. A crash between rename and database commit leaves an unregistered directory. An interrupted transaction never grants download access. The bounded reconciliation report identifies missing versions and orphan attempts. `reconcile` reports by default. `reconcile --remove-failed JOB ATTEMPT [--partial]` removes only a confirmed failed attempt's exact directory after acquiring the custody lock. Investigate missing, unsafe, unrelated, or still-running entries separately.

The web application mounts custody read-only and uses a shared directory lease for the duration of a verified download. It rechecks requester, account session version and exact current editorial approval before starting the response. The dispatcher mounts only its scratch input and output into the network-disabled renderer. The backup principal can read the database and custody with separate credentials. Restrict host ownership and permissions, verify cross-host `flock` behavior for the selected filesystem, and keep application, dispatcher, renderer, and backup privileges separate.

## Upgrade and retention

Apply additive migration `editorial.0005` with the migration principal, update runtime grants, and run `provision_roles`. Keep the gateway disabled while adopting retained versions during an upgrade. On the storage host, list retained successful jobs from the current database and run `python backend/manage.py artifact_custody adopt JOB_UUID` for each. Adoption checks the complete inventory and hashes in the original directory and records canonical provenance without rewriting files or changing job, attempt, or artifact IDs. It is safe to retry. Missing or unadopted files fail closed. Back up before rollout and rehearse the upgrade on a retained-data clone.

`MUK_CUSTODY_RETENTION_DAYS` is unset by default. Set it only after approval of a retention period. New registered versions and adopted versions receive a deadline measured from render completion when configured. The Magazine panel can apply the configured deadline to records without one. An elapsed deadline prevents new downloads and preserves files. Administrators with `editorial.manage_artifact_custody` can see storage usage and issue custody records, place or release holds, withdraw access, and request deletion. The UI previews the file count and byte impact and requires a reason and confirmation against a version revision. Administrative custody permission does not change requester-only content retrieval.

Retention holds preserve bytes after expiry and may invalidate a pending deletion token. Physical deletion requires a configured policy, elapsed deadline, prior withdrawal, no hold, and no references. The database refuses new references once deletion is fenced. Use the operator dry run and exact token:

```sh
python backend/manage.py artifact_custody delete VERSION_UUID
python backend/manage.py artifact_custody delete VERSION_UUID --token TOKEN_FROM_PREVIEW --apply
```

The operator command checks for active downloads, durably marks deletion started, then exclusively leases the version while removing files. A retry with the same token completes an interrupted deletion. Holds and references must be placed before deletion starts. The version and audit trail remain after deletion. The original 06E.3 `render_gateway expire` command is superseded by withdrawal and separately confirmed deletion. Unattended physical deletion is disabled.

`MUK_CUSTODY_CAPACITY_MIB` defaults to 10,240 MiB. Registration serializes capacity checks and includes partial and orphan bytes. The renderer retains its own scratch limits and output bounds. Enforce filesystem quotas for scratch, custody, web verification spools, and backup staging. Account for concurrent access, inode use, and the size of temporary encrypted and decrypted copies. Expect the coordination lock to delay new registrations and lifecycle operations during a joint backup.

## Coordinated encrypted backup and isolated recovery

`scripts/backup-encrypted.py backup-custody` uses the existing age recipient, verified immutable rclone transport and encrypted completion marker. Use a separate private remote prefix for joint archives. The optional `deploy/backup/custody.conf.example` extends the existing service with the read-only custody mount and installed locked application environment. Keep its existing transport and PostgreSQL credentials separate, use a protected libpq passfile and TLS verification, and keep the age identity offline on the recovery workstation. The job refuses unadopted successes, in-progress deletion, missing artifacts, and unexpected custody entries. It holds the custody fence while an exported PostgreSQL snapshot supplies `pg_dump` and while the exact artifact inventory is captured. The inner recovery manifest binds the custom database dump and every artifact file to its size and digest. Private temporary staging may contain plaintext and must have restricted permissions and sufficient quota.

Fetch with the existing `fetch BACKUP_ID DESTINATION` command and decrypt under the offline key in a private directory. Set `MUK_CUSTODY_RESTORE=isolated` and use an empty dedicated database named `muk_custody_restore_<label>`, an empty private custody root, and isolated credentials. Keep restore targets disconnected from serving infrastructure during recovery. Run:

```sh
python backend/manage.py artifact_custody restore /private/recovery.tar
```

The command accepts only the exact archive order, types, sizes and digests, restores PostgreSQL transactionally and compares its version inventory to restored storage. The root stays quarantined by a durable marker until checks pass. If interrupted after both stores are complete, run `verify-restore` against the authenticated archive to finish verification. If either store is incomplete, preserve diagnostics and retry in a fresh isolated database and root. Access after recovery still requires a current login and approval. Reapply the reviewed runtime ACL policy to an approved restored environment before any release.

## Qualification and open risks

The ordinary PostgreSQL suite covers immutable manifests, original IDs and bytes across an additive upgrade, unauthorized requests, holds, references, active leases, competing imports, missing/corrupted/replaced files, and interruption recovery. Dedicated encrypted backup qualification exercises real PostgreSQL snapshot capture, age and rclone transport, isolated restore and authenticated retrieval with synthetic data. The renderer workflow exercises real isolated rendering, verification, overflow rejection and bounded timing observations. These timings do not establish target throughput or download latency targets.

The earlier mixed-workload latency miss remains open. In one repetition, date filtering measured 501.22 ms and reporting measured 508.78 ms against 500 ms. The exact 06E.3 baseline subsequently passed all three repetitions. Preserve the failed measurements and original budgets. Target filesystem semantics, storage capacity and quotas, recovery objectives, supply-chain and Chromium isolation qualification, representative visual fidelity, and Q05 owner approval remain production gates. Phase 06F needs an explicit independent publication and distribution policy with version references. [Initial scale evidence](https://github.com/jeresaf/mukyakazze/actions/runs/46387078073) · [Qualified baseline scale evidence](https://github.com/jeresaf/mukyakazze/actions/runs/46391297804)
