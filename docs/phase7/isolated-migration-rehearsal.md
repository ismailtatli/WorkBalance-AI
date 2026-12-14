# Phase 7.2D-3 — Isolated restore and migration rehearsal: PASS

2026-12-14 (Europe/Istanbul), starting clean at `6acb0dc` in
`/Users/ismailtatli/WorkBalance-AI`. No application DB SQL, application migration,
seed/reset, application deployment or existing-volume operation was performed.
Only fresh networkless tmpfs targets received restore/migration/smoke writes.

| Check | Exact result |
| --- | --- |
| Original cold backup integrity | **7/7** checksum-listed components verified; archive unchanged |
| Physical archive verification | **1,419 files + 27 directories**, exact bytes/owners/modes; no links/special entries |
| Physical restore compatibility | Exact retained **PostgreSQL 16.15 arm64 image**, clean-shutdown PG16 archive |
| Restored baseline | **32 tables**, **22 sequence states**, **31 original data-table payloads / 555 rows** match |
| Pre-migration integrity | **48 FKs**, **0 orphans**, **0 email collision groups**, **0 booking conflicts** |
| Frozen history | All **3 reports** reproduce and retain exact evidence hashes |
| Existing migrations | Exactly **5/5 PASS**, `4977dcf39129 → e64a1b7c903d` |
| Post-migration preservation | All **555 original rows / 31 tables** retain original-column payloads; all **22** old sequence states retained |
| Post-migration integrity | **50 FKs**, **0 orphans**, **0 collisions/overlaps**, Alembic metadata drift **0** |
| Legacy defaults | Eight existing operational table versions are 1; legacy intake nullable; holiday approvals/calendar empty |
| Attachment metadata | New `visit_attachments` empty; source private archive contains **0 entries** |
| Existing user access | All **4 roles** retain credential/hash/identity compatibility; no account/password reset |
| Current-code API smoke | **45/45 distinct checks have passing results**; RBAC/tenant isolation, stale 409, request round trip, idempotent one-work-order creation |
| Business records after API | **529 pre-smoke business rows unchanged** = 528 original business rows + one new calendar default |
| Separate rollback baseline | Original **4977dcf39129**, all **32 tables / 22 sequences**, **555 rows**, **48 FKs**, no orphans/collisions/conflicts |
| Retained ORIGINAL backend image against rollback DB | **8/8 API checks PASS** |
| Final clone/rollback integrity | **50/48 FKs**, **0** orphans/collisions/booking conflicts |
| Focused verifier guard tests | **8/8 passed**, 0.13 s; no DB connections |
| Python compilation / diff validation | **PASS** |

Machine-readable evidence:
[isolated-migration-rehearsal-evidence-20261214.json](isolated-migration-rehearsal-evidence-20261214.json).
No raw records, credential values, session tokens or backup payloads are committed.

## Source and independent target identity

Source is the protected cold backup:
`/Users/ismailtatli/WorkBalance-AI-Backups/cold-application-20261214-124229-fvpm45ou/`.
`postgres-data.tar.gz` SHA-256:
`c4afb862a22ef305ed1145701f9faa4b73fe909f7826d4c92323b1add017be02`.
All existing backup/report sidecars were rechecked before and after rehearsal;
no files in that folder were overwritten. Baseline counts came from this cold
backup's verification report, not the older Midterm archive or today's live DB.

A physical PostgreSQL restore preserves its system identifier. The procedure
therefore used a separately inspected physical reader, then re-homed its logical
dump into fresh independently initialized clusters:

| Environment | Container | DB | System ID |
| --- | --- | --- | --- |
| Physical backup reader | `workbalance-d3-reader-rmar4c` | `workbalance` | `7706900682057609250` (inherited from backup) |
| Migration clone | `workbalance-d3-clone-rmar4c` | `workbalance_rehearsal` | `7719095061508952098` |
| Rollback clone | `workbalance-d3-rollback-rmar4c` | `workbalance_rollback` | `7719095062037553188` |

All three had `--network none`, no ports and PGDATA **new tmpfs**, with no
application persistent volume attached. Before physical extraction, full
container identity, backup checksum and member inventory were checked. The
physical reader alone mounted the backup read-only and used a temporary read-only
HBA file. Its PostgreSQL startup explicitly set `default_transaction_read_only=on`,
loopback listening and `/recovery-hba.conf`. The verifier requires those reader
settings. Trust authentication was confined to these isolated namespaces.

Before each logical restore, the target container ID, tmpfs/no-mount state, exact
DB/user, **different system ID** and **empty public schema** were asserted.
Verification/migration/API runners shared only the intended target's namespace;
127.0.0.1:5432 inside that namespace cannot route to the application endpoint.
The application container `d962a859…` and volume `workbalance-ai_postgres_data`
were never restore targets or mounted by these runners. No source identity was
changed to manufacture a distinct physical-clone identity.

## Restore and migration procedure exercised

Use NEW target names/directories on any repeat and independently inspect their
new identities; never reuse a recorded target ID against another environment.
Use the exact PG image digest recorded in the evidence. Source PGDATA was cleanly
shut down and contained no external tablespaces. Any external WAL/tablespaces,
links, missing member or checksum discrepancy must stop restoration before writes.

1. Verify both sidecars, the expected archive SHA-256, all 1,446 tar members and
   their per-file hashes, owner/group and modes against `source-file-manifest.json`.
   Only the new reader's tmpfs receives extraction. Preserve PG UID/GID and 0700
   PGDATA; start only that reader with read-only SQL defaults. No normal backend
   command or automatic migration path is used.
2. In an existing backend-image runner with current source mounted read-only and
   **only the reader namespace**, run from `/app`:

```sh
DATABASE_URL=postgresql+psycopg://workbalance@127.0.0.1:5432/workbalance \
python scripts/verify_migration_rehearsal.py --mode reader \
  --system-id 7706900682057609250 \
  --expected-counts /backup/database-read-only-verification.json \
  --capture /task/original-baseline.json --output /task/reader-results.json
```

3. Create a new protected logical dump from the reader with
   `pg_dump --format=custom --no-owner --no-acl --serializable-deferrable`.
   Record its hash and cold-archive provenance. Recheck target identity/emptiness,
   then stream it separately into each fresh target using
   `pg_restore --no-owner --no-acl --single-transaction --exit-on-error`.
   Neither target is populated from the migrated/smoke-modified clone.
4. Before any migration, verify each target against the complete original
   manifest. The `baseline`/`rollback` modes require exact table/sequence/
   constraint/trigger inventories. PostgreSQL's equivalent literal cast
   deparser forms use the existing narrowly scoped normalization.
5. Only in the guarded `workbalance_rehearsal` namespace, assert current system
   ID/revision before **each** explicit existing Alembic upgrade:

```text
4977dcf39129 → 82d15a1e61a0 → 9a72f6d31b04 → c4a28f9d6e12
            → d8e71c4a902f → e64a1b7c903d
```

The runner checked that this is exactly the repository's pending path and sole
head; script hashes are recorded in the evidence. It used Alembic directly, then
`command.check()`; it did not start the Compose backend's auto-migration command.

6. Before normal API sessions/workflows, compare original columns of every
   original row, all old sequence states, unchanged constraints/triggers and
   immutable report history. Permit only the two intentionally broadened request
   CHECK constraints, new schema/defaults, and the Alembic revision row change.
   Example in only the migration clone's namespace:

```sh
DATABASE_URL=postgresql+psycopg://workbalance@127.0.0.1:5432/workbalance_rehearsal \
python scripts/verify_migration_rehearsal.py --mode migrated \
  --system-id 7719095061508952098 --baseline /task/original-baseline.json \
  --output /task/migrated-check.json
```

7. Authenticate existing restored roles and perform clone-only API checks. One
   new synthetic request went draft → submit → information request → correction/
   resubmit → acceptance, with stale 409s, idempotent retry and one work order.
   This added only one request/work order and legitimate clone audits; sessions
   and login-throttle state are expected to change. Original business rows and
   frozen history remained unchanged. No seeders or account/role resets ran.
8. Verify the separate rollback DB against the **original** manifest at the old
   revision; then use the retained original backend image (without current source
   mounted) for health, existing login, identity, request/order/visit reads and
   logout. No Alembic downgrade or live cutover occurred.

Current API smoke first passed 22 checks, then its temporary script used the
wrong calendar path `/api/calendar` and received 404. The existing route is
`/api/scheduling/calendar`; only that failed check and the 22 remaining checks
were resumed, all 23 passed. Application code was not changed. One old-image
launcher omitted its /app import path and ran zero API checks; correcting only
that launcher yielded 8/8. Prior logs remain separate. No full backend/frontend,
build or browser suite was rerun in this scoped phase.

## Rollback boundary and deployment prerequisites

Rollback is a controlled switch to a freshly verified original DB/file pair and
its compatible retained image, while writes are frozen. Preserve the failed
migration environment for investigation. After new live writes exist, capture
and reconcile them before any rollback decision; restoring this older checkpoint
would otherwise lose those changes. This rehearsal never overwrote an existing
application DB/volume and does not authorize doing so.

No unresolved P0/P1 **migration/data-preservation defect** was observed. Remaining
live-deployment gates require separate explicit approval:

- Reconfirm live DB identity/revision and writer freeze; refresh the protected
  checkpoint if anything has changed since the verified cold copy.
- Build final backend/frontend images with the pinned validators and corrected
  Nginx configuration. Rehearsal used the existing Python image with current code
  and previously installed pinned validators mounted read-only, not a production
  image deployment. Full rollback browser/cutover testing was outside this scope.
- Provision the private persistent evidence volume, runtime ownership and
  0700/0600 policy before enabling uploads; source binary metadata/files were
  empty. Preserve PostgreSQL and evidence together at future checkpoints.
- Review environment secrets, exact origins and publication mode. Existing demo
  credentials remain valid and were not reset; external publication with demo
  credentials/default secrets or without appropriate HTTPS/secure cookies is a
  P1 security gate. No secret values were printed or committed.
- Separately approve the five actual application migrations and controlled app
  startup. Logical handoff used `--no-owner --no-acl`; cluster roles/ACLs need
  explicit provisioning for a real replacement target.

All three rehearsal PostgreSQL containers were stopped after successful checks;
their tmpfs contents are disposable. The original application DB remains running
from its prior authorization, with backend/frontend stopped. Original backups,
persistent volumes, main and Midterm tag remain unchanged. Detailed private logs,
manifest and derived dump are under `/tmp/workbalance-rehearsal.Rmar4C/`; they are
local evidence, not an off-host retention system.
