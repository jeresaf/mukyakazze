# Phase 07A deployment and rollback runbooks

These procedures apply after the approved target, change window, operators and recovery objectives have been recorded. The offline Q05 result is one input to owner review. The phase currently permits synthetic qualification. Production recipient delivery stays disabled under the production settings.

## Deployment rehearsal

1. Use a new private evidence bundle for the exact source SHA and target. Run the format-2 Q05 preflight. The release owner and infrastructure operator independently verify primary evidence, sign-off identity, open risks, and the change authority before any live commands. Preserve the decision, stop conditions and rollback trigger in the change record. [Q05 operator guide](PHASE_07A_OPERATIONAL_READINESS.md)
2. Identify the current and candidate immutable web, UI, dispatcher and renderer images. Rehearse schema and read/write compatibility in an isolated upgrade database. Preserve previous images, effective config, CA material references and a restorable coordinated PostgreSQL and custody snapshot. Protect the recovery decryption authority separately.
3. Put secret env files and read-only certificate mounts outside the checkout. Use the production Compose file with the immutable image overlay. Preload reviewed registry digests through the approved registry and confirm signature, origin, build commit, dependency audit and platform. Use Compose configuration checks without logging env values. Startup uses preloaded images. The build-from-source Compose mode is for fixtures.
4. Preview operations require the separate read-only custody overlay, the reviewed `MUK_CUSTODY_RETENTION_DAYS` and `MUK_CUSTODY_CAPACITY_MIB` values in the runtime environment, and an approved reader group. Web uses the forced `web` component. Keep the dedicated dispatcher and backup hosts separate. The dispatcher holds the private writable custody and scratch, an exact renderer image ID, a separate DB principal and a local Linux engine. Use the production runtime settings on configured host components when applicable. Keep migration credentials separate from web credentials. Review all effective mounts, roles and external DB TLS before starting. Simulation flags are rejected in production.
5. Freeze writes for cutover, pause new render requests, and drain the dispatcher. Confirm no unreconciled attempt or pending deletion. Create a verified joint backup at the cutover checkpoint. Apply reviewed migrations with the separate migration service. Reapply the versioned SQL ACLs with the owner principal for the dedicated database, then verify them. Confirm the application and renderer still match the reviewed profiles.
6. Start the private HTTPS services from the reviewed images. Run readiness and guarded authenticated workflow probes, confirm production receipts are disabled, check read-only custody and the bounded reconciliation, and confirm the monitor heartbeat and on-call handoff. Resume the dispatcher only after checking the approved image and operator identity. Observe the approved validation window before lifting maintenance and record actual outcomes. Stop on a security violation, unexpectedly unavailable component, failed inventory or missed release budget.

Example configuration check from the reviewed Compose checkout, with the shell variables referring to approved private files. Invoke `config --quiet` before operator-reviewed rollout.

```sh
docker compose --env-file "$PRIVATE_COMPOSE_ENV" \
  -f compose.production.yaml -f compose.production.images.yaml \
  -f compose.render-gateway.yaml --profile ops config --quiet
```

The preview overlay is appropriate only for the approved magazine scope. The private Compose environment supplies `MUK_BACKEND_IMAGE_REPOSITORY`, `MUK_BACKEND_IMAGE_DIGEST`, `MUK_ADMIN_IMAGE_REPOSITORY` and `MUK_ADMIN_IMAGE_DIGEST`. Supply 64 lowercase hex characters for each digest, without the `sha256:` prefix.

## Rollback

1. Pause admissions and writes, isolate the affected service, drain active streams and stop the dispatcher at a known boundary. Preserve relevant logs, immutable image IDs, database and custody metadata and the last known good coordinated snapshot. Record withdrawals, account changes and approval changes after that snapshot.
2. Use an application-only rollback when the prior images' current-schema and data compatibility was rehearsed. Configure the reviewed previous digests on the same target through change control. Recheck permissions and health before resuming. Do not reverse historical migrations automatically or restore only one store when publication state is involved.
3. For an incompatible schema, data corruption, or inconsistent custody, restore the verified joint archive to an isolated database and empty custody root using the matching code. Verify archive SHA-256, decrypted manifest, database inventory and bytes. Clear copied sessions and keep restored releases quarantined. Reapply access grants and compare trusted post-snapshot withdrawal, recipient, approval and account records. Reconcile explicitly before reconnecting to any service. Record observed recovery duration and data loss against approved RTO and RPO.
4. Rehearse a second failure during rollback, including interrupted restore activation. Resume verification only when both stores reached the validated checkpoint. Use a fresh isolated destination for a partial or invalid restore. Document the decision to continue, extend maintenance or abort the release. [Custody recovery and attempt fencing](PHASE_06E4_ARTIFACT_CUSTODY.md)
