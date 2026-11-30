# Phase 06E.3 — Authenticated rendering job gateway

Qualified Phase 06E.2 baseline `0e1e53e80d88bbb757bff09317bf979e3d7216c2`. The job gateway produces internal editorial previews. Independent approval, Phase 06D fixed-page checks, and Q05 release requirements continue to apply.

## Staff API and approval

The Magazine tab checks approval, requests a rendering job, polls active jobs, and displays requester-scoped history. It verifies download MIME, length, snapshot binding and SHA-256 before exposing a PDF, numbered PNG or caption. Existing HTML and ZIP preview actions remain available.

| Method | Route under `/api/v1/admin/issues/{issue_id}/render-jobs/` | Result |
| --- | --- | --- |
| `POST` | collection | `202` with the queued or existing job |
| `GET` | collection, optional `?page=N` | Paginated history for the requesting account |
| `GET` | `{job_id}/` | Job state and verified artifact metadata if successful |
| `GET` | `{job_id}/artifacts/{name}/` | Verified private attachment for a current approval |

All routes require an active same-origin session and the existing editorial view/change and media view permissions. POST is CSRF-protected and accepts only `expected_version`, `fingerprint`, `decision_id`, and a client-generated UUID `request_id`. Resend the same ID for an ambiguous submission response. Concurrent requests with the same requester, issue and ID resolve to one job. Reusing a key with a different binding or session version yields `409`. Requester scope includes administrators. Missing or foreign job IDs return `404`, invalid approval bindings return `409`, capacity limits return `429`, and the gateway is disabled with `503` when custody is unconfigured.

Submission records the exact independent approval and canonical snapshot SHA-256. The dispatcher recompiles that approval and builds the ZIP under the existing editorial and media locks. It freezes the bundle outside the editorial transaction, verifies its bytes, records the ZIP digest and size once, and rechecks the approval just before starting Chromium. Completion and retrieval recompile against the recorded decision and digest. A session-version change invalidates that account's existing job execution and download authorization, including after a fresh login. Status and history require current staff permissions. A file already saved by staff remains in their custody.

## Dispatcher and custody

PostgreSQL serializes admission and claims across processes. A worker claims one job in a short transaction, assigning an attempt UUID, runner identity and exact Docker image ID. The attempt ID fences bundle binding, authorization, completion and failure updates. State transitions are `QUEUED` → `RUNNING` → `SUCCEEDED` or `FAILED`, and `SUCCEEDED` → `EXPIRED` for operator retention. The migration protects the approval and digest fields against replacement. Worker lifecycle, recovery, expiry, integrity refusal and authorized download requests create append-only audit events. Worker events identify the requesting account and attempt. Download events record authorization to serve verified bytes.

Operate dispatchers only on a dedicated, nonroot Linux host with a local Docker daemon and private scratch. Use separate application runtime credentials for the dispatcher and web service, each provisioned by the DBA with the required runtime ACL policy. The dispatcher needs PostgreSQL to claim work and recheck editorial authorization. Its renderer gets only one read-only bundle and one writable scratch output bind. It has network disabled, no Docker socket, no application credentials, read-only root, dropped capabilities, no new privileges, renderer UID/GID, 2 CPUs, 2 GiB memory with no extra swap, a 256 PID cap, 256 MiB shared memory, bounded `/tmp` and a 360-second execution wait. Use the exact local image ID built from committed sources as in the [Phase 06E.2 runbook](PHASE_06E2_RENDER_JOBS.md). Keep the web service outside the Docker trust boundary.

Rendered output is capped at 256 MiB across 5–60 pages plus standard output files. Import checks exact inventory, expected bundle and snapshot hashes, artifact types, sizes and digests. Files are copied under generated job/attempt directories with exclusive creation and read-only file permissions. Retrieval uses descriptor-relative no-follow opens, accepts regular single-link files only, and hashes a bounded private copy before streaming. No renderer-created path is served directly. Serve only `magazine.pdf`, `caption.txt` and numbered PNG files as private attachments.

## Candidate configuration

- Migrate using the existing migration principal and apply the revised [runtime grants](../deploy/production/runtime-grants.sql). Provision matching queue limit settings on web and dispatcher. Existing installations can leave the gateway disabled while applying the migration.
- Provision an absolute, canonical POSIX custody directory shared with the web service as a **read-only** mount. Use dispatcher ownership and a dedicated artifact-reader group, with setgid and mode `2750` on the root so descendants inherit its group. The dispatcher writes private directories and read-only files. Restrict mount and export permissions to these principals. The `compose.render-gateway.yaml` overlay configures the candidate web bind and reader group with `MUK_RENDER_ARTIFACT_DIR` and `MUK_RENDER_ARTIFACT_GID`.
- On the dispatcher, set `MUK_RENDER_ARTIFACT_ROOT` to its writable custody path, `MUK_RENDER_SCRATCH` to a separate local `0700` directory, and `MUK_RENDER_RUNNER` to a stable, unique identity for that Linux host and scratch volume. Run the same source revision and approved settings as the web service. Use the existing database TLS configuration and independently provision credentials.
- Enforce filesystem quotas on scratch, custody and web temporary storage. Size them against configured concurrency, up to 74 MiB input and 256 MiB validated output per attempt, plus failed renderer output, exporter staging, browser image space and verification spools. The final-size checks run after writing. Filesystem quotas bound space during rendering and across failures.

| Setting | Default | Meaning |
| --- | --- | --- |
| `MUK_RENDER_QUEUE_LIMIT` | 20 | Total queued and running jobs |
| `MUK_RENDER_WORKER_LIMIT` | 1 | Global concurrent running attempts |
| `MUK_RENDER_USER_ACTIVE_LIMIT` | 2 | Queued and running jobs per requester |
| `MUK_RENDER_USER_HOURLY_LIMIT` | 8 | New requests per requester in a rolling hour |
| `MUK_RENDER_RETAINED_LIMIT` | 40 | Queued, running and successful jobs combined |

```sh
python backend/manage.py render_gateway run --image-id sha256:EXACT_LOCAL_IMAGE_ID --watch
python backend/manage.py render_gateway recover JOB_UUID
python backend/manage.py render_gateway expire JOB_UUID
```

Run under a supervised service as the dedicated dispatcher account. `run` without `--watch` claims at most one job. Monitor running job age, queue saturation, storage exhaustion, integrity failures and audit event delivery. Limit copies of sensitive data to approved custody, and keep actual job content out of logs and CI artifacts.

## Interruption and retention

An interrupted attempt continues to occupy a worker slot. The worker and recovery command take a nonblocking local lock on the attempt directory. After 15 minutes, use `recover` on the original dispatcher host and scratch volume. Identify the exact job, inspect the attempt and confirm daemon health. Recovery checks the attempt-specific Docker name, label and image before removing a matching container. If ownership is uncertain or the original host is inaccessible, keep the attempt fenced and escalate to the operator. Preserve any required evidence in private custody before recovery. The command marks the attempt failed and removes its private copies. A new request gets a new job and attempt after current approval is confirmed. An old attempt cannot register artifacts after reconciliation.

Use `expire` after the authorized retention interval. It first withdraws download authorization in PostgreSQL, then removes the exact attempt's custody files. Retry the same expiry if file cleanup fails. Job and artifact metadata remain for history and audit. If a process dies during terminal cleanup, inspect the database state and reconcile only the confirmed orphaned attempt. Keep evidence according to the approved media and retention policy.

## Qualification limits

The isolated-render CI workflow uses synthetic PostgreSQL issues and the committed-source Docker image to exercise actual PDF, PNG and caption retrieval and oversized content rejection. The browser suite exercises the staff flow with real login and synthetic API responses. The gateway needs target storage and quota qualification, representative content and visual review, image provenance and supply-chain qualification, sustained mixed workloads including render/download traffic, a backup and restore rehearsal for database and custody together, and Q05 owner and infrastructure acceptance. Chromium continues to rely on the existing OS isolation controls with its own sandbox disabled. The candidate uses operator-driven recovery and retention. Production provisioning and release authorization are separate gates.

The initial gateway candidate `0cef6fdc13d8acad443aad02caf7b348fd1cdb27` passed the [isolated renderer and gateway run](https://github.com/jeresaf/mukyakazze/actions/runs/46387078067), [browser qualification](https://github.com/jeresaf/mukyakazze/actions/runs/46387078050), and [HTTPS/runtime ACL qualification](https://github.com/jeresaf/mukyakazze/actions/runs/46387078377). The [general backend run](https://github.com/jeresaf/mukyakazze/actions/runs/46387078176) exposed a route-inventory fixture that substituted only the historical `pk` parameter. The fixture now supplies valid samples for every UUID and string route parameter and retains the `403` and `no-store` assertions. The [initial scale run](https://github.com/jeresaf/mukyakazze/actions/runs/46387078073) recorded a latency budget miss. Keep those measurements with the candidate's evidence and require exact-commit results from all workflows for any subsequent qualification decision.
