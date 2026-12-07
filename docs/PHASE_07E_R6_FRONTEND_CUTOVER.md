# Phase 07E-R6 retained frontend cutover

This record follows the [R5 preservation and acceptance runbook](PHASE_07E_R5_RETAINED_DASHBOARD_ACCEPTANCE.md). The staged source candidate is `8b661c8ea7264f4d552265cc1bd5c7b46e81ea8b`. The retained project is `mukyakazze-wsl` with the dashboard on [http://localhost:8081](http://localhost:8081).

## Retained inventory before cutover

| Service | Existing container | Existing image |
| --- | --- | --- |
| PostgreSQL | `bcb7615e28ae149947b64de25c1946a60977cdabf4aa4eed6cb2994935a55c8c` | `sha256:97fb53376be3e4fb1a8a61421daa69dcc3bf2fa39bda3259f5245f9a455af1a9` |
| Django | `799f0ac3c3af337a1c48c6ca9a08e6f6d734f35505041ddb9fe90266ae12165d` | `sha256:07b47a0034d4e6012ce387002b8a8f5d6c8b6b947125c8f61702a914abb5a720` |
| Nginx and frontend | `f89b30e9e0a8470b91db26e7736258816d75448535dc37ec5a3792b321e1ce28` | `sha256:7d0993cf16507876621294639a8d27a8dc14dfabb21c3a9d3b63f19bb4c325fe` |

PostgreSQL uses `mukyakazze-wsl_postgres_data` at `/var/lib/postgresql/data`. The service configuration uses the original repository `.env` and the frontend publishes only to `127.0.0.1:8081`. All original images were available locally. The owner's restore and application schema check passed according to the owner. Backup custody and live administrator acceptance are recorded separately from disposable tests. Keep the identity, archive, private filenames and application records out of the repository.

## Frontend-only cutover

Run only after explicit owner authorization. Verify the encrypted archive against the owner's recorded SHA-256, confirm custody and pre-cutover login, check readiness, and pause editing for the maintenance window.

```bash
cd /home/hp/Projects/mukyakazze
export MUK_LOCAL_ENV_FILE="$PWD/.env" MUK_LOCAL_PORT=8081
docker compose --project-directory "$PWD" --env-file "$MUK_LOCAL_ENV_FILE" \
  -p mukyakazze-wsl -f "$PWD/compose.yaml" -f "$PWD/.local/phase07e-r6/frontend.yaml" \
  up -d --no-deps --no-build --pull never admin
```

The private override pins the tested image by ID. Verify the new admin container uses that exact image and keeps the loopback binding. Compare the PostgreSQL and Django IDs and start times to the pre-cutover inventory. Verify the database volume and mount target. Check dashboard readiness, its compiled frontend asset, and the signed-out authentication session route. The owner confirms retained login and representative navigation. Only the owner performs authenticated checks against the retained dashboard.

If readiness, asset delivery, authentication, or owner acceptance fails, use the same command with `rollback.yaml` in place of `frontend.yaml`. The rollback override pins the previous admin image. Repeat the checks and record the incident without including logs that contain private data.

## Administrator acceptance

Use a separate disposable installation with synthetic data for every write scenario. Record the role, candidate, date, expected and observed result, and pass or fail.

| Scenario | Expected outcome |
| --- | --- |
| User management | Create a synthetic staff account, change its role, confirm permission isolation and verify revocation in another session. |
| Event registration | Save a synthetic occurrence, check required-field validation, then confirm its date, venue and draft state after reload. |
| Verification | Submit as a collector, verify as a different user and confirm the status and audit history. Use a second occurrence to verify the return-for-correction path. |
| Excel import and export | Preview valid and invalid workbooks, confirm row-level blockers, commit the valid workbook, and reconcile the filtered export with the preview. |
| Reporting | Compare date and status filtered totals against a known synthetic fixture and the exported results. |
| Editorial workflows | Save roster and issue settings, reload, then confirm a stale competing edit is rejected. |
| Magazine preparation | Prepare and download private preview artifacts in the disposable renderer, check missing-input warnings and confirm separation of authorizer privileges. Keep release and distribution unused. |

## Backend gate and release status

The separate backend update requires separate owner authorization. The R5 procedure checks the candidate with `PGOPTIONS='-c default_transaction_read_only=on' python manage.py migrate --check --noinput`. An error or any pending migration stops that procedure for review. The frontend procedure scopes Compose to `admin` with `--no-deps` and contains no schema or role provisioning command.

Phase 07F remains blocked pending genuine dedicated Linux performance qualification. Production deployment and external magazine distribution remain unauthorized.

## Crash recovery checkpoint on 7 December 2026

The working tree was on the verified source candidate with this draft as the
only change. Read-only Docker inspection showed the original three container
and image IDs listed above. Their current start times in Nairobi were
09:46:12 for PostgreSQL, 09:46:23 for Django and 09:46:37 for the frontend.
PostgreSQL was healthy and its named volume was mounted read-write at the
expected target. The frontend still bound to loopback only. All original image
IDs were available, including the frontend rollback image. The frontend
writable layer showed Nginx configuration and runtime changes only.

No inherited build was visible and the inspected Docker events contained no
frontend replacement. The candidate image and private override were absent.
The recovered checkpoint was before retained cutover.

Direct Django readiness and readiness through the proxy passed. The dashboard
shell and its compiled JavaScript returned HTTP 200. The signed-out session
endpoint returned a null user and a CSRF token. An unauthenticated GET to the
login endpoint returned HTTP 405, as expected for the POST route.

The mode-0600 owner archive matched the SHA-256 supplied by the owner.
The owner confirmed offline key custody, the successful isolated restore and
application schema check, pre-cutover administrator sign-in and navigation,
and the editing pause. The owner authorized replacing and, if needed,
rolling back the retained frontend only.

For the exact source candidate, the hosted browser, recovery, encrypted
backup, magazine and other nonperformance workflows succeeded. The hosted
Admin performance baseline failed. Record final-commit workflow results
separately once the acceptance record is pushed.

The exact source candidate was built from a Git archive in one sequential
build. TypeScript and Vite passed. The local image ID is
`sha256:60406294fb6ccdd78124362f24af40875a4b5dbe48e9e56f8ddc888c223eb4d8`.
The private frontend and rollback overrides pin the respective image IDs.

## Synthetic acceptance evidence

On 7 December 2026, the built image and the retained Django image ran together
on a separate loopback port with a disposable PostgreSQL instance in memory.
The frontend served its compiled asset and proxied readiness. A synthetic
administrator signed in, reached the users endpoint and signed out. A fresh
session then returned a null user. The disposable services were stopped.

Hosted regression coverage also passed on source candidate `8b661c8`.
The results below reflect the automated scenarios and their fixtures.

| Scenario | Role | Expected and observed result |
| --- | --- | --- |
| User management | Administrator and Collector | Account creation and audit, step-up for role changes, Collector access restrictions, and session revocation passed in the backend suite. |
| Event registration | Collector | Draft creation and validation passed in the backend suite. The browser suite confirmed an overnight event could be registered and submitted. |
| Verification | Collector and Verifier | Independent verification passed in the browser suite. Return for correction and resubmission passed in the backend suite. |
| Excel import and export | Editor and Administrator | Formula and duplicate blockers, one valid draft import and a filtered workbook download passed in the browser suite. The backend suite opened the exported workbook and inspected values, cell types and private-field exclusion. |
| Reporting | Staff report roles | Cohort counts, date validation, export scope and grouped totals passed in the backend suite. |
| Editorial workflows | Editor | Issue settings persisted after reload and an outdated edit was rejected in the browser suite. Roster and independent approval checks passed in the backend suite. |
| Magazine preparation | Authorized staff and separate approver | Browser coverage verified approval gating and private artifact download checks. The isolated render job and full-stack magazine workflows passed with synthetic fixtures. |

Evidence: [backend suite](https://github.com/jeresaf/mukyakazze/actions/runs/47754728489),
[browser suite](https://github.com/jeresaf/mukyakazze/actions/runs/47754728457),
[isolated render job](https://github.com/jeresaf/mukyakazze/actions/runs/47754728494),
and [magazine workflow](https://github.com/jeresaf/mukyakazze/actions/runs/47754728616).
Manual Excel review of the candidate export is unverified.

## Retained cutover result

The frontend-only cutover completed on 7 December 2026 at 10:11:45 Nairobi
time. The new admin container is
`1ecd7aa6eaa90205f3829d872e7f1d0bf0d822f137a3534f4f65848c627f1500`.
It runs the qualified image ID above and binds to `127.0.0.1:8081`.

Post-cutover automated checks passed for proxied readiness from WSL and
Windows localhost, the compiled JavaScript and signed-out authentication
routes. The PostgreSQL and Django
container IDs, image IDs, start times and mounts matched the pre-cutover
snapshot. The PostgreSQL data volume remains mounted at
`/var/lib/postgresql/data`. The original frontend image is available via
the private rollback override. On 7 December 2026, the owner confirmed
post-cutover administrator sign-in, Overview and navigation, role visibility,
and access to representative existing records and unpublished drafts.
