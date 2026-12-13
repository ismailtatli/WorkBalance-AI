# PostgreSQL backup restore verification — 2026-12-13

Result: **PASS for recovery of this archive**, using PostgreSQL 16.15 and existing
images. This is a logical recovery drill, not a production disaster-recovery SLA.

## Source and integrity

- Backup: `/Users/ismailtatli/WorkBalance-AI-Backups/workbalance-midterm-20261112-004949.dump`.
- Size: 141,175 bytes; custom format 1.15-0, gzip; 269 TOC entries.
- Archive creation: **2026-11-11 21:49:49 UTC** (November 12, 00:49:49 Istanbul).
- Age at 2026-12-13 13:52:09 UTC: **31 days, 16:02:20**.
- Archive and existing `.dump.sha256` sidecar agree:
  `492118ec42df74e744bca830e64dcd32d23a29cef744502abd520e864aa3c048`.
- Archive header: database `workbalance`; source server and pg_dump both 16.15.
- The recorded shell backup procedure invokes Compose service `db`, using its
  POSTGRES_USER/POSTGRES_DB, with `pg_dump --format=custom --no-owner --no-acl`.
  Repository Compose identifies that service as database/user `workbalance` and
  persistent volume `workbalance-ai_postgres_data`. Its inspected container ID is
  `d962a859bc16578e98f851111a9a673ad1b2b86ff4f27d7b4a5c2e767e0970b4`.
  It was never started or connected to during this drill.
- Existing directory/file modes are 0700/0600. The backup procedure uses umask 077,
  temporary-file staging and a SHA-256 sidecar. No repository-backed scheduled
  backup, retention, encryption, off-host storage or WAL archive configuration was
  found. The shell history is local provenance, not a signed source attestation;
  pg_dump does not record a source cluster system identifier.

## Destination and write guards

A new container was created with **no network, no published ports, no persistent
volume**, tmpfs PGDATA, a read-only backup mount and label
`workbalance.restore-drill=phase5-20261213`. Configuration was inspected **before
starting PostgreSQL**, and database identity/empty schema were checked again
immediately before the single restore write operation.

- Name: `workbalance-phase5-restore-20261213`.
- Full ID: `7c1f11a018aaae7cf802f6653129af27c42a591c9d4e3c1d160a97d9802b157e`.
- Database/user: `workbalance_restore_verify` / `restore_operator`.
- PostgreSQL system identifier: `7718785218247528484`; initial public table count 0.
- PostgreSQL image ID: `sha256:0cefaabd882e42bcb2a2f3dc56d3ce4770560ba62fd7f197f1a2e008fd5731ab`.
- Temporary backend verification runners shared only this container's network
  namespace. Their explicit URL was
  `postgresql+psycopg://restore_operator@127.0.0.1:5432/workbalance_restore_verify`.
  The verifier rejects other database names/users/endpoints and checks the system
  ID before queries. Every validation transaction is repeatable-read/read-only.
- A negative guard check using database name `workbalance_test` was rejected
  before imports or a connection. Final archive checksum was unchanged.

Local trust authentication was confined to this networkless disposable drill.
Do not expose this configuration to an application network. The drill container
is retained running for inspection; stopping it discards tmpfs data. The archive
and all existing persistent volumes remain untouched.

## Exact procedure and recovery instructions

The commands below record the successful run. For a later drill, create a fresh
container name, inspect its new ID/configuration, and independently read its new
system identifier. Never redirect these commands to an existing service or
application database, reuse stale IDs, or use `--clean`/`--create`.

1. Verify `shasum -a 256` against the existing sidecar. Inspect the archive without
   connecting to a database:

```sh
docker run --rm --network none \
  --mount type=bind,source=/Users/ismailtatli/WorkBalance-AI-Backups,target=/backup,readonly \
  postgres:16-alpine pg_restore --list /backup/workbalance-midterm-20261112-004949.dump
```

2. Create, inspect, then start only the new destination:

```sh
docker create --name workbalance-phase5-restore-20261213 \
  --label workbalance.restore-drill=phase5-20261213 --network none \
  --tmpfs /var/lib/postgresql/data \
  -e POSTGRES_USER=restore_operator -e POSTGRES_DB=workbalance_restore_verify \
  -e POSTGRES_HOST_AUTH_METHOD=trust \
  --mount type=bind,source=/Users/ismailtatli/WorkBalance-AI-Backups,target=/backup,readonly \
  postgres:16-alpine
docker inspect workbalance-phase5-restore-20261213
# STOP unless ID, label, database/user, tmpfs, read-only source mount, network=none
# and empty port bindings are the intended new destination.
docker start 7c1f11a018aaae7cf802f6653129af27c42a591c9d4e3c1d160a97d9802b157e
```

3. After readiness, prove identity and emptiness, then guard the restore inline:

```sh
docker exec 7c1f11a018aaae7cf802f6653129af27c42a591c9d4e3c1d160a97d9802b157e sh -ec '
test "$(psql -X -U restore_operator -d workbalance_restore_verify -Atc "SELECT current_database(), current_user, system_identifier, (SELECT count(*) FROM pg_tables WHERE schemaname=current_schema()) FROM pg_control_system();")" = "workbalance_restore_verify|restore_operator|7718785218247528484|0"
exec pg_restore --exit-on-error --single-transaction --no-owner --no-acl \
  -U restore_operator -d workbalance_restore_verify \
  /backup/workbalance-midterm-20261112-004949.dump
'
```

The successful restore returned exit 0. An initial SQL quoting error in the
read-only precondition prevented execution; it was corrected before pg_restore
ran. No partial restore was attempted. The successful command restores tables,
data, constraints, sequences and triggers atomically without applying migrations.

4. Generate the exact **archive-recorded** baseline without executing its SQL:

```sh
docker run --rm --network none \
  --mount type=bind,source=/Users/ismailtatli/WorkBalance-AI-Backups,target=/backup,readonly \
  postgres:16-alpine pg_restore --data-only --file=- /backup/workbalance-midterm-20261112-004949.dump |
  .venv/bin/python backend/scripts/archive_restore_baseline.py \
    --archive /Users/ismailtatli/WorkBalance-AI-Backups/workbalance-midterm-20261112-004949.dump \
    --sha256 492118ec42df74e744bca830e64dcd32d23a29cef744502abd520e864aa3c048 \
    --output docs/phase5/backup-payload-baseline-20261111.json
```

This saves hashes/counts and sequence state, not raw customer records or secrets.
It derives the baseline solely from the original checksum-verified backup, not
from the restored database or today's application database.

5. Run the read-only verifier with current source mounted read-only:

```sh
docker run --rm \
  --network container:7c1f11a018aaae7cf802f6653129af27c42a591c9d4e3c1d160a97d9802b157e \
  --mount type=bind,source=/Users/ismailtatli/WorkBalance-AI/backend,target=/app,readonly \
  --mount type=bind,source=/Users/ismailtatli/WorkBalance-AI/docs,target=/evidence \
  -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH=/app \
  -e DATABASE_URL=postgresql+psycopg://restore_operator@127.0.0.1:5432/workbalance_restore_verify \
  workbalance-ai-backend python scripts/verify_restore.py \
    --system-id 7718785218247528484 \
    --baseline /evidence/demo-refresh/after-second-seed.json \
    --archive-baseline /evidence/phase5/backup-payload-baseline-20261111.json \
    --output /evidence/phase5/restore-validation-20261213.json
```

Use new evidence output paths for future drills; preserve this run's evidence.
After all checks pass, any application cutover, credential/session invalidation,
role/ACL provisioning and reconciliation of post-backup changes require a separate
reviewed recovery plan. This drill does not authorize a live cutover.

## Validation evidence

Evidence files: `backup-payload-baseline-20261111.json` and
`restore-validation-20261213.json`; scripts are in `backend/scripts/`.

- All **32 table payloads** match archive COPY hashes and counts, including
  authentication/session tables; all **22 sequence states** match recorded setval
  statements. Payload comparison retains archive row order and is intended for a
  fresh, otherwise unmodified restore.
- Alembic **4977dcf39129**; model table and column inventories match. No migrations
  were executed against any existing database.
- **48 foreign keys**, including composite ownership keys: **zero orphan rows**;
  zero unvalidated constraints.
- Four immutable-history tables retain enabled triggers. Booking overlap
  exclusion and one-confirmed-booking-per-order unique index are present.
- Read-only workflow checks: zero bookings without visits, verified visits without
  completed bookings/verification events, duplicate confirmed orders or overlapping
  active/completed service allocations.
- All **3 frozen reports** reproduce from stored evidence and their evidence hashes
  match. No new reports, bookings or sessions were created during validation.

| Key table | Restored / archive count |
|---|---:|
| users | 22 |
| customers | 10 |
| installed_machines | 14 |
| service_requests | 31 |
| work_orders / bookings / service_visits | 20 each |
| technician_profiles / technician_skills | 10 / 16 |
| dispatch_runs / dispatch_candidates | 6 / 75 |
| audit_events / service_events | 106 / 89 |
| report_snapshots / customer_feedback | 3 / 6 |

The older `docs/demo-refresh/after-second-seed.json` matches 20 of 29 business
table fingerprints. Nine differ: audit_events, bookings, dispatch_candidates,
dispatch_runs, service_events, service_requests, service_visits, skill_requirements,
work_orders. This earlier baseline predates the backup's recorded rows and is
reported as historical context, **not** used as an exact backup acceptance oracle.
An initial comparison flagged that mismatch; exact acceptance uses the independently
extracted archive payload baseline, where all 32 tables match. No live comparison
or rewriting of old evidence was performed.

## Limits

This proves recoverability of this single logical database at the backup instant.
It does not recover subsequent changes, test PITR/WAL replay, restore cluster-wide
roles/tablespaces, exercise login/mutating browser workflows, establish recovery
time objectives, or demonstrate ongoing off-host backup operations. Original owner
and ACL restoration was intentionally suppressed. The dump contains password
hashes/session records; protect the original archive and invalidate credentials
and sessions under an approved real recovery procedure. No raw data is committed.
