# FraudLens backend operations

Run commands from the repository root. The examples assume the existing
Windows environment. Keep credentials in the service's secret store.

## Production checks

Set `FRAUDLENS_ENV=production`, `DJANGO_DEBUG=0`, a random secret key,
the exact hostnames in `DJANGO_ALLOWED_HOSTS` and a PostgreSQL connection.
Render prompts for the host list. Configure only browser origins you use.
Keep HTTPS redirects and secure cookies enabled. The application trusts
X-Forwarded-Proto. Restrict direct access to the app and have the edge
overwrite this header. Check subdomain HTTPS coverage before enabling HSTS.
Mount durable storage for media and personal model files.

Run against the intended release with production settings.

```powershell
.venv/Scripts/python.exe -B backend/manage.py check --deploy --fail-level WARNING
.venv/Scripts/python.exe -B backend/manage.py migrate --plan
```

Back up before migrations. Review pending changes, apply migrations once,
create the database cache table and collect static files. The Docker
startup command runs these steps. Avoid concurrent migration jobs.
Check both health URLs after rollout. Verify a signed-in read with a test
account. On failure stop the rollout and retain the previous release.
Roll back code only if the database schema remains compatible.

## Backup and recovery

Before migrating a database already on transactions 0012, run
`python backend/manage.py check_payment_integrity`. Resolve any reported
violations without silently changing financial records. Migration 0013
checks existing rows and 0014 replaces the card history index. Plan a
maintenance window for table scans and locks. Migration 0015 creates the
file cleanup queue.

### File cleanup

Avatar and personal model removals run after account changes commit.
If storage is unavailable, committed tasks remain in the database.
Run `python backend/manage.py retry_file_cleanup` from a scheduled worker
with the same persistent storage and settings as the API. Alert on a
nonzero exit and inspect pending jobs before switching storage roots.
Check restored cleanup jobs against restored media before enabling the
worker after recovery.

### PostgreSQL archives

Use PostgreSQL client tools and a protected backup directory on a
filesystem supporting hard links. Configure PGHOST, PGPORT, PGDATABASE,
PGUSER, connection security and a password file for the backup service.
The backup command uses libpq environment variables independently of
Django's DATABASE_URL. Verify the source and destination before running.
Choose an encrypted destination outside the repository. Archives contain
account data and tokens.

```powershell
$stamp = [DateTime]::UtcNow.ToString('yyyyMMdd-HHmmss')
.venv/Scripts/python.exe -B backend/db_recovery.py --pg-bin 'C:/Program Files/PostgreSQL/17/bin' --backup (Join-Path $env:FRAUDLENS_BACKUP_DIR "fraudlens-$stamp.pgdump")
```

The command checks the archive catalog and refuses to overwrite files.
Schedule it with a service account, monitor nonzero exits and the age of
the last successful archive, and keep an independent protected copy.
Choose retention and frequency based on acceptable data loss. Back up
media and personalized models separately. Record release and model
versions with each backup. PostgreSQL roles require separate provisioning.

Rehearse the workflow with synthetic data on a private Windows cluster.

```powershell
.venv/Scripts/python.exe -B backend/db_recovery.py --pg-bin 'C:/Program Files/PostgreSQL/17/bin' --drill
```

For an actual restore, select a trusted archive and provision a fresh
isolated database. With PGHOST and PGUSER pointing to the recovery cluster,
restore into the empty target using the application owner.

```powershell
pg_restore --exit-on-error --single-transaction --no-owner --no-privileges --dbname=fraudlens_recovery $env:FRAUDLENS_ARCHIVE
```

Point a separate application instance at that target. Verify permissions,
migrations, counts, representative account totals, alerts and media.
Clear restored cache entries and revoke restored sessions and API tokens
before reopening traffic. Reconcile writes since the snapshot and obtain
cutover approval. Preserve the previous database for rollback.

## Health and alerts

Run a single monitor under a supervisor outside the API host. Configure
FRAUDLENS_HEALTH_URL as the full HTTPS URL ending in /api/v1/health/.
A single check exits nonzero on failure.

```powershell
.venv/Scripts/python.exe -B backend/health_monitor.py $env:FRAUDLENS_HEALTH_URL
.venv/Scripts/python.exe -B backend/health_monitor.py $env:FRAUDLENS_HEALTH_URL --watch
```

Watch mode waits 30 seconds between checks. Three consecutive failures
trigger an outage event. The next healthy check triggers recovery.
State resets on process restart. For live notifications set
FRAUDLENS_ALERT_WEBHOOK to an approved HTTPS receiver accepting a JSON
text field and add `--notify` to watch mode. Failed deliveries retry while
the condition persists. Test delivery to a designated test channel first.
Monitor the monitor's heartbeat separately. Health covers database and
model availability. Review request logs for latency, 429 and 5xx trends
and provider logs for degraded chat or FX fallback.

## Local deployment rehearsal

With the existing fraudlens:verify and postgres:17 images, the command
mounts backend source read-only, uses a disposable internal network,
restarts the service and tests two workers with elevated benchmark quotas.
The image supplies dependencies and model artifacts. Repeat without
--local-backend to verify a freshly built release image.

```powershell
.venv/Scripts/python.exe -B verify_docker.py --local-backend --test-contracts --seconds 60 --load-report "$env:TEMP/fraudlens-load.json"
```
