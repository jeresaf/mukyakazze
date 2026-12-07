# Phase 07E-R5 retained dashboard update and administrator acceptance

This runbook is for the owner of the WSL dashboard at [http://localhost:8081](http://localhost:8081). The retained project is `mukyakazze-wsl`. Phase 07F remains blocked pending dedicated performance qualification. This runbook authorizes neither production deployment nor external publication.

## Verified retained inventory

On 7 December 2026, `scripts/local-dashboard.sh diagnose` reported PostgreSQL healthy and Django ready both inside its container and through Nginx. These are the observed IDs. Recheck them immediately before the maintenance window and use the freshly verified IDs for rollback.

| Service | Container ID | Local image ID (SHA-256) |
| --- | --- | --- |
| db | `bcb7615e28ae149947b64de25c1946a60977cdabf4aa4eed6cb2994935a55c8c` | `97fb53376be3e4fb1a8a61421daa69dcc3bf2fa39bda3259f5245f9a455af1a9` |
| backend | `799f0ac3c3af337a1c48c6ca9a08e6f6d734f35505041ddb9fe90266ae12165d` | `07b47a0034d4e6012ce387002b8a8f5d6c8b6b947125c8f61702a914abb5a720` |
| admin | `f89b30e9e0a8470b91db26e7736258816d75448535dc37ec5a3792b321e1ce28` | `7d0993cf16507876621294639a8d27a8dc14dfabb21c3a9d3b63f19bb4c325fe` |

The database's local named volume is `mukyakazze-wsl_postgres_data`, mounted read-write at `/var/lib/postgresql/data`. The retained backend and proxy reported no mounts. Compose recorded the repository directory and `compose.yaml`. The mode-0600 file at `/home/hp/Projects/mukyakazze/.env` resolves to the environment values found in the retained containers. Verification compared values in memory. The proxy binds only `127.0.0.1:8081`. Treat the environment file, private attachments and unpublished assets as separate preservation inputs. A PostgreSQL dump covers database contents. Before replacing a container, review any container-local files that must survive and preserve them privately.

All three original image IDs were available locally. The 23 tracked project migration files (including package markers) match the retained backend byte for byte. A read-only query found all 19 project migrations applied, along with Django's framework migrations. R4 and R5 add no candidate migrations. The normal development Compose command still invokes role provisioning, which can write records. The authorized backend stage below uses a read-only migration gate and skips role provisioning for this already-provisioned database. Stop for owner review if the migration check reports any pending migration.

## Encrypted backup and isolated restore

Use the owner's public age X25519 recipient and retain the corresponding private identity separately. Install Ubuntu's `age` package or use a privately staged copy from that package. Keep the archive in the owner's private backup directory on encrypted storage. Run the final backup after the owner pauses editing and before any approved container replacement.

```bash
cd /home/hp/Projects/mukyakazze
umask 077
private="$HOME/.local/share/mukyakazze-backups"
install -d -m 0700 "$private"
recipient='REPLACE_WITH_OWNER_PUBLIC_AGE_RECIPIENT'
identity='/path/to/owner-private-age-identity'
archive="$private/dashboard-$(date -u +%Y%m%dT%H%M%SZ).age"
db=$(docker inspect --format '{{.Id}}' mukyakazze-wsl-db-1)
postgres_image=$(docker inspect --format '{{.Image}}' "$db")
timeout -k 5s 120s python3 scripts/local-dashboard-backup.py "$db" "$recipient" "$archive"
sha256sum "$archive"
./scripts/local-dashboard-restore-check.sh "$archive" "$identity" "$postgres_image"
```

The restore check runs the exact local PostgreSQL image with one CPU, a 384 MiB memory limit, a 256 MiB temporary filesystem, no network and no retained mounts. It decrypts directly into a single-transaction restore, checks the application schema and removes the temporary container. It prints no records. The observed retained database was about 10 MiB. A read-only retained dump encrypted with a one-time RAM-backed identity restored successfully on 7 December 2026. The rehearsal archive and identity were removed after verification. Record the owner-key backup separately before authorizing an update. If a future restore exceeds these limits, use a suitably sized isolated allocation. Record the archive checksum, image ID, restore result, time and custodian. An ephemeral rehearsal key is suitable for a drill. Use the owner-controlled recipient for the durable maintenance backup.

## Windows launcher and pre-update acceptance

Use `scripts/start-local-dashboard.cmd` for this laptop. In Windows Explorer, browse to `\\wsl.localhost\Ubuntu-24.04\home\hp\Projects\mukyakazze\scripts`, then right-click the launcher and select **Show more options → Send to → Desktop (create shortcut)**. Keep the shortcut pointed to the repository copy. The command launcher uses the existing Windows script policy and opens the browser only after checks in WSL and on Windows localhost. If Docker is down, it tries the WSL systemd service using noninteractive sudo. If sudo requires the owner's authorization, run `sudo systemctl start docker` in Ubuntu and then retry.

On a Windows host where PowerShell scripts are already permitted, the optional parameterized launcher supports another distribution or path and can create its shortcut directly.

```powershell
.\scripts\start-local-dashboard.ps1 -Distribution Ubuntu-24.04 -StartDocker
.\scripts\start-local-dashboard.ps1 -Distribution Ubuntu-24.04 -StartDocker -InstallDesktopShortcut
```

Use `wsl.exe --list --quiet` to find the correct distribution name. The PowerShell shortcut uses the current Windows PowerShell executable and the repository script path.

The owner signs in on the retained dashboard with the existing administrator account and any configured MFA. Authentication and sign-out generate normal session and audit activity. Do not share credentials, recovery codes, session cookies or screenshots with private data. Confirm the Overview, navigation and role visibility, and that representative existing records and unpublished drafts remain visible. Keep retained acceptance read-only apart from normal authentication activity. Perform the write scenarios below in a separate synthetic installation.

| Scenario | Steps and pass criteria |
| --- | --- |
| User management | In **Users & roles**, create a synthetic staff user, change their role, and verify the change with a separate session. Confirm the lower-privileged user cannot manage accounts. Revoke a test session and inspect the audit trail. |
| Event registration | Use **New event** with a synthetic venue, future date, start/end times, category and price. Confirm validation for a missing required field. Save, reload, and check that the listing shows the intended date, venue and draft state. |
| Verification | Submit the event for review as a collector. As a separate verifier, inspect the submitted details, verify the occurrence and check the transition and audit history. Test rejection or return for correction using a second synthetic event. |
| Excel import and export | Download the workbook template. Preview a valid synthetic workbook and one with a deliberately invalid row. Check row-level blockers before committing the valid workbook. Export the filtered result and check headers, dates, row totals and representative values in Excel. |
| Reporting | Filter a fixed date interval and status. Compare totals to the visible event list and exported workbook. Change the filter and confirm that the report and export update together. |
| Editorial workflows | Open a synthetic issue, set its roster and sections, save, reload, and check that settings persist. Attempt a stale save in a second tab and confirm the application rejects it. Inspect an existing unpublished issue on retained using read-only views. |
| Magazine preparation | Prepare an issue preview, check missing-input warnings, and generate private preview artifacts using the disposable renderer. Confirm the stored artifact, filename and download. Check that a preparer cannot bypass independent authorization. Leave release and distribution unused. |

For each scenario, record role, build SHA, date, expected result, actual result and pass/fail. Record only sanitized issue references or screen captures. Existing hosted browser coverage provides regression evidence from synthetic users and data. The owner records retained authentication and acceptance separately.

## Owner-authorized update and rollback

Keep Docker and the retained database running. Use a maintenance window with editing paused and keep the original images tagged. Build in sequence on the two-CPU laptop. Keep the repository at the approved clean candidate checkout. Do not use Compose `down`, volume pruning, an unscoped `up`, or a database recreation.

### Stage local images before the window

```bash
cd /home/hp/Projects/mukyakazze
candidate=$(git rev-parse HEAD)
git status --short
docker image inspect sha256:7d0993cf16507876621294639a8d27a8dc14dfabb21c3a9d3b63f19bb4c325fe >/dev/null
docker image inspect sha256:07b47a0034d4e6012ce387002b8a8f5d6c8b6b947125c8f61702a914abb5a720 >/dev/null
docker tag sha256:7d0993cf16507876621294639a8d27a8dc14dfabb21c3a9d3b63f19bb4c325fe muk-r5-admin:rollback
docker tag sha256:07b47a0034d4e6012ce387002b8a8f5d6c8b6b947125c8f61702a914abb5a720 muk-r5-backend:rollback
docker build --tag "muk-r5-admin:$candidate" apps/admin-web
# Build only if the owner also approves the backend stage.
docker build --tag "muk-r5-backend:$candidate" backend
```

Wait for each build to finish before starting another. On this laptop, close unrelated workloads and avoid parallel builds. Qualify the staged images on a separate project and unused loopback port, with a fresh volume and synthetic environment. Record exact image IDs before proceeding.

### Apply only the approved stage

Create a private Compose override directory and prepare the frontend override. The command array pins the base file, private override, environment path, port and project.

```bash
set -euo pipefail
repo=/home/hp/Projects/mukyakazze
cd "$repo"
candidate=$(git rev-parse HEAD)
private="$HOME/.local/share/mukyakazze-update"
install -d -m 0700 "$private"
export MUK_LOCAL_ENV_FILE="$repo/.env" MUK_LOCAL_PORT=8081
cat > "$private/frontend.yaml" <<YAML
services:
  admin:
    image: muk-r5-admin:$candidate
YAML
retained=(docker compose --project-directory "$repo" --env-file "$MUK_LOCAL_ENV_FILE" \
  -p mukyakazze-wsl -f "$repo/compose.yaml" -f "$private/frontend.yaml")
db_before=$(docker inspect -f '{{.Id}}' mukyakazze-wsl-db-1)
volume_before=$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Name}}{{end}}{{end}}' "$db_before")
test "$volume_before" = mukyakazze-wsl_postgres_data
./scripts/local-dashboard.sh health
```

After explicit owner authorization and a successful owner-key restore check, apply the proxy-only stage. This adopts dynamic DNS while keeping Django and PostgreSQL in place.

```bash
"${retained[@]}" up -d --no-deps --no-build --pull never admin
./scripts/local-dashboard.sh start
test "$(docker inspect -f '{{.Id}}' mukyakazze-wsl-db-1)" = "$db_before"
```

For the separately authorized backend stage, add a backend override that gates startup on read-only migration status. Confirm the approved candidate against the retained schema in a read-only container before replacing anything.

```bash
cat > "$private/backend.yaml" <<YAML
services:
  backend:
    image: muk-r5-backend:$candidate
    command: [sh, -ec, 'PGOPTIONS="-c default_transaction_read_only=on" python manage.py migrate --check --noinput; exec python manage.py runserver --noreload 0.0.0.0:8000']
YAML
backend_stage=("${retained[@]}" -f "$private/backend.yaml")
"${backend_stage[@]}" run --rm --no-deps --pull never -e 'PGOPTIONS=-c default_transaction_read_only=on' backend \
  python manage.py migrate --check --noinput
"${retained[@]}" stop admin
"${backend_stage[@]}" up -d --wait --wait-timeout 120 --no-deps --no-build --pull never backend
./scripts/local-dashboard.sh start
test "$(docker inspect -f '{{.Id}}' mukyakazze-wsl-db-1)" = "$db_before"
test "$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Name}}{{end}}{{end}}' "$db_before")" = "$volume_before"
```

Use `diagnose` and the owner pre-update acceptance checks again. Keep the resulting overrides with the maintenance record so future authorized recreations use the same configuration. Routine `local-dashboard.sh start` starts the containers as configured.

### Roll back application containers

If readiness, login or navigation fails, preserve logs and pause editing. Keep the same PostgreSQL container and volume. Replace only the service that changed using the local rollback tag. If both changed, stop the frontend, roll back Django first, then the frontend. Use the same environment, project and read-only migration gate.

```bash
sed "s/muk-r5-admin:$candidate/muk-r5-admin:rollback/" "$private/frontend.yaml" > "$private/rollback-frontend.yaml"
rollback=(docker compose --project-directory "$repo" --env-file "$MUK_LOCAL_ENV_FILE" \
  -p mukyakazze-wsl -f "$repo/compose.yaml" -f "$private/rollback-frontend.yaml")
# Run this block only if Django was replaced.
# "${retained[@]}" stop admin
# sed "s/muk-r5-backend:$candidate/muk-r5-backend:rollback/" "$private/backend.yaml" > "$private/rollback-backend.yaml"
# "${rollback[@]}" -f "$private/rollback-backend.yaml" up -d --wait --wait-timeout 120 --no-deps --no-build --pull never backend
"${rollback[@]}" up -d --no-deps --no-build --pull never admin
./scripts/local-dashboard.sh start
test "$(docker inspect -f '{{.Id}}' mukyakazze-wsl-db-1)" = "$db_before"
```

Save the previous proxy cutover timestamps and verify the previous image IDs, volume mapping, readiness, and administrator navigation. Escalate a suspected database or filesystem problem for a separate owner decision. Restoring to the retained volume would overwrite live state and is outside this plan.
