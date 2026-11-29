# Phase 06E.2 — Isolated operator render jobs (candidate)

Baseline `793c9d6d958b50c6aa39eafc01dfcf2cd670434b`. Keep Q05 release gates, approval checks and Phase 06D page-fit gates unchanged. This is a separate Linux operator queue, **not yet a web-accessible job service**. Staff download the current approved bundle and integrity receipt using the Magazine tab; an authorized operator transfers the bundle and trusted SHA-256 to the renderer. No DB access, publication authority, Docker socket mount or production credential is supplied to the renderer. Do not automatically accept a digest derived only from an untrusted file.

## Provisioning and operation

Use a dedicated Linux host, dedicated nonroot operator and private storage (at least 8 GiB free queue disk plus browser image/cache capacity, enforce filesystem quotas). Docker daemon access is privileged; never grant it to the web backend or ordinary staff. Use local Unix Docker context and default seccomp/AppArmor where supported. Build from a clean committed source archive (never use a private workbook or untracked .env in the context):

```sh
git archive HEAD | docker build --pull -f deploy/renderer/Dockerfile -t muk-render-candidate -
docker image inspect --format '{{.Id}}' muk-render-candidate
```

Record source commit, image ID, upstream digests and package inventory; upstream tags are not yet digest pinned. Image includes locked Python/Node dependencies, matching Chromium and Poppler. Use the exact local image ID, not a mutable tag. The trusted operator runs:

```sh
python3 scripts/render-jobs.py --queue /restricted/muk-render-queue submit /restricted/issue-internal.zip --bundle-sha256 TRUSTED_DIGEST
python3 scripts/render-jobs.py --queue /restricted/muk-render-queue run-next --image-id sha256:EXACT_LOCAL_IMAGE_ID
python3 scripts/render-jobs.py --queue /restricted/muk-render-queue status
```

Repeat `run-next` for queued jobs as an operator or from a separately approved system scheduler. Queue stores a private read-only copy of each input and checks its hash both at submission and execution. It uses an exclusive filesystem lock, atomic state replacement, at most 20 retained jobs, 74 MiB input bound and 256 MiB validated output bound. Single worker, no automatic retries; submissions/status wait while the worker holds the lock. Each job has a random ID and transitions QUEUED → RUNNING → SUCCEEDED/FAILED. Success requires matching export manifest, expected inventory and all file hashes. Output lives in `<queue>/<id>/output/artifacts`; never distribute based solely on this state. Keep failures for review; use a separately reviewed retention/archival process (no automatic deletion). Queue metadata is private local operator custody, not a tamper-proof audit log, and atomic replacement is not a power-loss durability guarantee. The local host and operator are trusted. Disk quota and real resource use remain deployment gates.

Worker uses Docker `--network none`, read-only root, dropped capabilities, no-new-privileges, operator UID/GID, 2 CPU, 2 GiB memory/no additional swap, 256 PID cap, 256 MiB shm and 768 MiB temporary filesystem. Only input file (read-only) and job output (writable) are mounted. 360-second host execution timeout. Inspect core isolation settings before start. Worker uses existing offline browser controls, and existing Playwright Chromium launch does not enable Chromium's own sandbox; OS isolation is not a proof against a kernel escape. Do not run on the web host without separate risk/capacity review. No automatic retry or resumption after interruption. A RUNNING job blocks further work: inspect exact recorded CID (or unique `muk-render-<id>` name if creation outcome unknown), verify ownership, stop/remove only that job container, preserve input/output/evidence, and archive the interrupted job outside the queue under a documented operator decision. Never treat incomplete artifacts as success. No host-wide prune. A failed job may retain partial files for investigation; no download interface accepts them.

## Qualification and next phase

Standalone queue tests cover ordered execution, immutable image selection, private custody, input/output tampering, bounds, failures and interrupted execution. Hosted Docker workflow builds the image from committed sources, runs a genuine five-page synthetic export under limits, and verifies oversized content fails. No live data. CI must pass before claiming container runtime qualification. This candidate does not provide authenticated staff job submission/status/retrieval, per-user quotas, audit, object storage, async scheduling or automatic publication. Those need a separate authorized gateway and immutable artifact custody; do not expose this operator queue or Docker directly to the web. Production environment, realistic content/page-fit, font/reference fidelity, sustained load and release approvals remain outstanding.

## Phase 06E.1 browser fixture remediation

Hosted run 46266797510 reported two Magazine test setup timeouts waiting for navigation; backend passed 217 with two dedicated-render tests skipped. Move the issue-route fixtures after verified real login, assert login HTTP 200 and Overview readiness before navigating. This improves diagnostic specificity and eliminates fixture interception during authentication. Exact cause of the earlier timeouts is not established; CI must confirm the repair. No production authentication policy is changed and no test is skipped.
