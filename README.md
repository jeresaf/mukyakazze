# MUKYAKAZZE

**Development candidate. Production approval is pending.** This branch includes the Django administration API, staff dashboard, event intake and verification, editorial workbook exchange, magazine rendering and public discovery. Public integration has been exercised on disposable data. The development compose file starts PostgreSQL, the backend and the admin site.

Start with the [production backlog](docs/PRODUCTION_BACKLOG.md), [requirements and release register](docs/PHASE_09E_RELEASE_READINESS.md) and [staff acceptance programme](docs/PHASE_09E_OWNER_ACCEPTANCE.md). The original [SRS](docs/SRS.md) records the admin-first baseline. [Phase 09A](docs/PHASE_09A_OPERATIONAL_INTEGRATION_PLAN.md) describes the later integration scope. Original upload checksums are in `reference/SHA256SUMS`.

For current magazine development, see the [end-to-end qualification and traceability matrix](docs/PHASE_06G_END_TO_END_QUALIFICATION.md), [publication and distribution runbook](docs/PHASE_06F_MAGAZINE_PUBLICATION.md), [rendering gateway runbook](docs/PHASE_06E3_RENDER_GATEWAY.md) and [custody and recovery runbook](docs/PHASE_06E4_ARTIFACT_CUSTODY.md).

For release preparation, see the [Phase 07A operational readiness and governance guide](docs/PHASE_07A_OPERATIONAL_READINESS.md) and [deployment and rollback runbooks](docs/PHASE_07A_DEPLOYMENT_AND_ROLLBACK.md).

## Local admin startup with Docker
1. Copy `.env.example` to `.env`. Replace both placeholders with independently generated secrets (`python -c "import secrets; print(secrets.token_urlsafe(64))"`). Keep DEBUG=1 only for loopback development. Never commit .env.
2. `docker compose up --build -d` and `docker compose logs backend`. Confirm migrations succeeded.
3. `docker compose exec backend python manage.py createsuperuser` — enter your own email/password interactively; no default password. This recovery account is protected from API changes. Use it to create a regular Administrator in the admin UI.
4. Open http://localhost:8080. Health checks: `/health/live/` and `/health/ready/`.
5. `docker compose exec backend pytest -q` only against a disposable database environment, never production. PostgreSQL test database creation rights required. `docker compose exec backend python manage.py makemigrations --check --dry-run`.
6. To run real browser tests, on host `cd apps/admin-web && npm install && npx playwright install chromium`; provide `E2E_EMAIL`, `E2E_PASSWORD` for a disposable admin account, then `npm run test:e2e`. Never use real production credentials.

## Qualification and rollback
Read `docs/PHASE_01_QUALIFICATION.md`. Migration rollback on disposable DB only: `python manage.py migrate accounts 0001` removes audit trigger; reversing initial user migration can destroy accounts and related data. For deployed recovery, take verified backups, stop writers and restore matching app/DB version rather than destructive down-migration. Docker volume persists across normal `down`; `down -v` destroys local database.

## Security and scope

Keep local services on loopback. Use synthetic data for qualification. Review the [operational controls](docs/PHASE_07A_OPERATIONAL_READINESS.md) and [disaster recovery gates](docs/PHASE_07D_DISASTER_RECOVERY_AND_STORAGE.md) before selecting a target. Hosted checks do not authorize deployment, public delivery or access to operational data.
