# Phase 07E-R7 retained backend cutover and local administrator acceptance

The maintenance candidate is `1edd4477cb118b9b242a1fb354dd7c31a5e92380`
on `codex/phase-05-admin-production`. The retained project is `mukyakazze-wsl`
and the dashboard is on [localhost:8081](http://localhost:8081).
The [R5 runbook](PHASE_07E_R5_RETAINED_DASHBOARD_ACCEPTANCE.md) governs the
backup, maintenance and rollback. The accepted [R6 frontend](PHASE_07E_R6_FRONTEND_CUTOVER.md)
is the frontend for R7.

## Preservation and staging

| Service | Preflight container ID | Image ID | Start time UTC on 7 December 2026 |
| --- | --- | --- | --- |
| PostgreSQL | `bcb7615e28ae149947b64de25c1946a60977cdabf4aa4eed6cb2994935a55c8c` | `sha256:97fb53376be3e4fb1a8a61421daa69dcc3bf2fa39bda3259f5245f9a455af1a9` | 06:46:12 |
| Django | `799f0ac3c3af337a1c48c6ca9a08e6f6d734f35505041ddb9fe90266ae12165d` | `sha256:07b47a0034d4e6012ce387002b8a8f5d6c8b6b947125c8f61702a914abb5a720` | 06:46:23 |
| Frontend | `1ecd7aa6eaa90205f3829d872e7f1d0bf0d822f137a3534f4f65848c627f1500` | `sha256:60406294fb6ccdd78124362f24af40875a4b5dbe48e9e56f8ddc888c223eb4d8` | 07:11:45 |

WSL and Windows localhost readiness passed. PostgreSQL was healthy and
mounted `mukyakazze-wsl_postgres_data` read-write at
`/var/lib/postgresql/data`. Django had no mounts or writable-layer changes
reported by Docker. The frontend published to loopback only, and its
private R6 override remained available. The staged PostgreSQL and Django
environment values matched the retained containers in a private comparison.
The original Django image was
available locally and is pinned by the R7 rollback override.

The existing owner-controlled age archive matched the supplied SHA-256 and
had a recorded successful isolated restore. A read-only query confirmed
audit activity after that backup. A fresh encrypted maintenance backup
after editing is paused is required, using the existing public age
recipient, with an isolated restore under the owner's existing custody.
The owner paused editing and normal dashboard use. The new mode-0600
archive was created at 11:52 Nairobi time on 7 December 2026 by streaming
a read-only dump into age encryption. The owner confirmed the isolated
restore and application schema check with the existing offline identity.
The checksum was rechecked after the restore, and a read-only query found
no audit activity after the fresh archive began. The private identity and
archive stay outside Git.

One sequential build used a Git archive of the exact source candidate.
The candidate image ID is
`sha256:a2649f8d7255abd0be6aea8f3d4be19ce5cf90a564fad6ea2be06cf3764bdf38`.
All 23 project migration files, including package markers, matched the
retained backend byte for byte. Both candidate and rollback images passed
`migrate --check --noinput` against retained PostgreSQL in temporary containers
with `default_transaction_read_only=on`. No migration was pending.

## Backend replacement and rollback

The owner explicitly authorized backend replacement and rollback once
synthetic qualification and the fresh-backup restore check have passed.
Confirm editing is paused, record the fresh archive checksum and successful
isolated restore, then recheck readiness, the preflight identities and
the read-only migration gate. The maintenance overrides pin the candidate
and original backend image IDs. Both run a read-only startup check before
starting Django with `--noreload`.

```bash
cd /home/hp/Projects/mukyakazze
export MUK_LOCAL_ENV_FILE="$PWD/.env" MUK_LOCAL_PORT=8081
retained=(docker compose --project-directory "$PWD" --env-file "$MUK_LOCAL_ENV_FILE" \
  -p mukyakazze-wsl -f "$PWD/compose.yaml" -f "$PWD/.local/phase07e-r6/frontend.yaml")
stage=("${retained[@]}" -f "$PWD/.local/phase07e-r7/backend.yaml")
"${stage[@]}" run --rm --no-deps --pull never -e 'PGOPTIONS=-c default_transaction_read_only=on' \
  backend python manage.py migrate --check --noinput
"${retained[@]}" stop admin
"${stage[@]}" up -d --wait --wait-timeout 120 --no-deps --no-build --pull never backend
./scripts/local-dashboard.sh start
```

Compare the PostgreSQL container ID, image, start time and volume mapping
and the frontend container and image IDs with the preflight snapshot.
Verify Django directly and through the frontend from WSL and Windows.
The owner verifies signed-in navigation, role visibility and existing
records. If readiness or owner acceptance fails, repeat the same scoped
procedure with `rollback-backend.yaml` in place of `backend.yaml` and
recheck the resulting dashboard. Keep the database and its volume in place.

## Retained cutover result

On 7 December 2026 at 12:03:57 Nairobi time, the authorized backend-only
replacement started Django in container
`9dc244c518a5d63cc187caf41bf4db48c7df49b8e25317f462a574e4451af7ef`
using the staged image. The startup command ran the read-only migration
gate and started Django with `--noreload`, skipping role provisioning.
The dashboard script restarted the existing frontend at 12:04:06.
Its container ID, image, mount configuration and loopback binding
matched the preflight record. PostgreSQL's ID, image, start time and
volume mapping also matched. Direct Django readiness, frontend readiness
from WSL and Windows, the JavaScript asset and the signed-out session
route passed. The owner confirmed administrator sign-in, Overview,
navigation, role visibility and representative records and unpublished
drafts. The original backend remains available for rollback.

## Excel acceptance

The candidate generated a representative valid import, a formula-blocked
import and a filtered export using synthetic data on the disposable
installation. The candidate previewed both imports, rejected the formula,
and committed the valid row as a draft. Automated workbook inspection
checked opening, headers, date and time types on import, filters, one data
row per export sheet, a Boolean cancellation flag and a numeric UGX amount.
The export recorded the 11 December 2026 editorial date and the next-day
00:30 Kampala start as text, consistent with the workbook schema. The
owner confirmed the manual Microsoft Excel verification passed.

## Administrator and operational evidence

The source candidate's hosted backend, browser, isolated renderer and
full-stack magazine suites passed. They cover account creation, role
changes and revoke behavior, editor workbook workflows, issue settings
and conflicts, and private render artifact preparation. R7 reconciles
that evidence with the local candidate checks.

On the disposable installation the candidate exercised Collector event
submission, independent Verifier review and verification, return for
correction and resubmission, and Editor issue settings with stale-edit
rejection. Administrator login, authenticated users access, logout and
signed-out session state passed through the R6 frontend. The date-filtered
report reconciled three synthetic occurrences and exported successfully.
Replacing the synthetic backend with the original Django image preserved
the synthetic database and frontend identities. Nginx returned HTTP 503
while the upstream was disconnected and recovered after the same backend
was reattached at a different IP.

Controlled shutdown and one-command startup passed on the disposable
installation with its database and frontend IDs preserved. Recovery
after loss of the Docker daemon is covered by the hosted browser
qualification. For WSL restart recovery, use the `Mukyakazze.lnk`
shortcut, which targets the repository's `start-local-dashboard.cmd`
and checks Windows localhost before opening the dashboard. The R4
procedure documents the same dependency order for direct WSL startup.
The retained database was kept running during R7.

The original Windows launch attempt timed out on the Docker probe
while the laptop was under load. Both startup scripts now use the
Docker server-version endpoint with a bounded 25-second probe. The
repository launcher then completed its WSL and Windows readiness checks
and launched the browser successfully.

The broader local pytest attempt was stopped after temporary
PostgreSQL connection loss on the disposable installation. That attempt
provides no full-suite pass.

[Hosted browser evidence](https://github.com/jeresaf/mukyakazze/actions/runs/47770452171)
[Hosted backend evidence](https://github.com/jeresaf/mukyakazze/actions/runs/47770452283)
[Private rendering evidence](https://github.com/jeresaf/mukyakazze/actions/runs/47770451994)
[Full-stack magazine evidence](https://github.com/jeresaf/mukyakazze/actions/runs/47770452135)

## Performance qualification

The source candidate had 13 successful hosted workflows out of 14. The
repeated one-hour operational reliability run exceeded the 500 ms read
budget. Its endurance measurements were listing 635.95 ms, date filtering
631.64 ms, reporting 712.00 ms and write 709.54 ms. The write budget remains
1,000 ms. The historical results stay in the record. Phase 07F remains
blocked pending dedicated performance qualification.

[Source-candidate endurance evidence](https://github.com/jeresaf/mukyakazze/actions/runs/47770452361/job/146465401833)
