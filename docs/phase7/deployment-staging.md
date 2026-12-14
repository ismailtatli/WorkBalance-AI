# Phase 7.2D-4A — Deployment staging: PASS; startup NOT authorized

2026-12-14, Europe/Istanbul. Application images were built from clean source
`9c33bc817c6920c194571af0ef0ae90e226cd376` on `phase6.2/administrator-users`.
The subsequent staging configuration/documentation commit does not change either
application build context. No application server, migration, deployment or
persistent-volume operation was performed. Existing PostgreSQL remained running;
its identity/revision were inspected in a read-only transaction only.

| Check | Result |
| --- | --- |
| Backend/frontend Docker builds | 2/2 PASS; existing `latest` tags preserved |
| Backend runtime | Python 3.12.16, 13/13 exact pinned dependencies, `pip check` PASS |
| Offline application import | PASS, 79 routes; database connection forbidden |
| Actual JPEG/PNG/PDF validators | 3/3 PASS in final backend image |
| Private file put/read | 3/3 PASS, tmpfs only; runtime UID/GID 0:0, directory 0700, files 0600 |
| Frontend | TypeScript/Vite production build PASS; Nginx 1.31.11 syntax PASS |
| Session settings | HttpOnly auth cookie, SameSite=Lax, 8-hour max age; CSRF cookie readable by client |
| Protected secret mount | PASS, regular 0600 file readable by runtime UID; contents not printed |
| Focused staging gate tests | 16/16 PASS, 0.10 s; mock DB only |
| Actual image without release approval | Exit 78; network disabled, no DB secret mounted, no server started |
| Standalone Compose validation | PASS; pinned images, no database service, no Alembic command |
| Local publication | 127.0.0.1:8000 / 127.0.0.1:8080 available at inspection; not started |

Build identities (local Linux/arm64; other architectures not verified):

- `workbalance-ai-backend:stage-9c33bc8`:
  `sha256:0e16ea7514c7a3712efc4e6041673a5979aa30f325be0a4c7c4ba598e901e28e`
- `workbalance-ai-frontend:stage-9c33bc8`:
  `sha256:64625a4b278d2a4546122ba00cf202db12512e1b62b606a44396674a623a2779`

These are local image IDs, not registry manifest digests. Preserve/export the
images before any image cleanup. Runtime checks are not a vulnerability scan or
a full regression rerun. Final containers' connected health checks remain a
post-authorization check; offline Nginx/configuration checks do not prove that
live routing or every workflow is operational.

## Protected configuration and hard stops

Use only [the standalone Compose file](../../deployment/local/compose.yaml).
The root `compose.yaml` is unchanged and still auto-migrates: do not combine it
with this file or use its application startup commands.

Private staging directory:
`/Users/ismailtatli/WorkBalance-AI-Deployment-Staging/stage-9c33bc8-drno5hu5/`.
Directory mode is 0700; `stage.env` and `database-url.secret` are 0600. The DSN
was constructed from the existing database configuration without printing it.
No credential is stored in Git, build arguments, image layers or Compose service
environment. The launcher supplies the DSN to the application process only after
the gates pass. Docker administrators still have privileged access to secrets.

`release.json` is deliberately absent. Both services bind it read-only with
`create_host_path: false`. Frontend depends on a healthy backend. The backend
launcher performs only read-only SQL before executing Uvicorn; it never runs
Alembic. It requires a protected 0600 release record matching the immutable
images/source, approved DB/system identity, target migration head, checkpoint
checksum and explicit migration/startup/storage approval flags. This is an
operator-controlled release gate, not a cryptographic approval system; operators
must not bypass dependencies or replace the startup command.

Verified target configuration: database/user `workbalance`, unique Docker host
`workbalance-ai-db-1:5432`, PostgreSQL 16.15, system ID
`7706900682057609250`, current Alembic `4977dcf39129`. Host database port is
127.0.0.1:5433; application connections use the internal Docker port, not that
host mapping. The backend uses the existing `workbalance-ai_default` network;
frontend uses a separate internal network and cannot directly access PostgreSQL.
The launcher rejects redirected DSN query parameters, wrong identity/revision,
missing files, permissions, sizes, checksums or an unmatched storage inventory.

Private evidence is configured as external volume `workbalance-ai_service_evidence`
with objects at `/var/lib/workbalance/evidence/objects`, outside static files.
The volume does **not** currently exist; Compose cannot silently create it.
The old stopped backend has no evidence mount/setting, no canonical evidence
directory and no candidate evidence files among its changed paths. The current
old schema has no attachment table. These observations are not permission to
discard files or assume every possible location is empty: repeat inventory and
reconcile any existing files before provisioning. The gate requires an existing
0700 objects directory owned by runtime UID 0, every object regular/0600 with
exact DB checksum/size, and no missing or extra objects. It never deletes,
renames or recursively changes permissions. UID 0 reflects the existing image;
non-root runtime hardening was not introduced in this staging change.

Cookies use `Secure=false` intentionally for loopback HTTP, with exact local
allowed origins. Existing demo accounts/passwords remain unchanged. Do not expose
this configuration externally: HTTPS, Secure cookies, reviewed origins and
non-demo credentials require a separately approved configuration/credential plan.
Changing `POSTGRES_PASSWORD` alone does not rotate an initialized database role.

## Controlled procedure — separate approval required before writes/startup

1. Reconfirm DB/container/volume identity and stopped writers. Recheck the paired
   backup against the current state; create a new protected consistent checkpoint
   if it is no longer current. Preserve all old backups and evidence.
2. With explicit storage authorization, inventory existing evidence and provision
   only the approved private volume/directory with the modes above. Copy and
   checksum any discovered historical files; never substitute an empty store.
3. With explicit application migration authorization, use a controlled one-off
   Alembic runner against the verified target, not normal backend startup. Apply
   exactly the rehearsed path:
   `4977dcf39129 → 82d15a1e61a0 → 9a72f6d31b04 → c4a28f9d6e12 → d8e71c4a902f → e64a1b7c903d`.
   Recheck identity before writes and verify preserved records, FK integrity,
   email collisions, bookings and metadata afterward. This step was NOT executed.
4. With explicit startup approval, create a new private 0600 `release.json` using
   [the false-by-default template](../../deployment/local/release.example.json).
   Record the verified checkpoint and actual post-migration identity/inventory;
   set approval flags only after the corresponding actions are authorized and
   verified. Keep credentials out of shell arguments/output and Git.
5. Validate configuration without printing its resolved contents:

```sh
docker compose --env-file /Users/ismailtatli/WorkBalance-AI-Deployment-Staging/stage-9c33bc8-drno5hu5/stage.env -f deployment/local/compose.yaml config --quiet
```

Only after steps 1–4 are explicitly approved and complete, the controlled start is:

```sh
docker compose --env-file /Users/ismailtatli/WorkBalance-AI-Deployment-Staging/stage-9c33bc8-drno5hu5/stage.env -f deployment/local/compose.yaml up -d --no-build backend frontend
```

6. Verify both health checks and local UI/API routing. Smoke-test four-role
   authentication/ownership, request review, scheduling/departure, stale 409,
   private upload/authenticated download, manager review and analytics using an
   explicitly approved disposable business fixture. Do not seed/reset the
   application DB. Browser business workflows can create records; obtain approval
   for those writes separately if startup authorization does not cover them.

## Recovery boundary

Retain the old images and verified paired checkpoint. Before new application
writes, a failed gate must leave the backend unstarted; correct configuration
without guessing identity or bypassing checks. If deployment or migration fails,
freeze writers and preserve diagnostics. Use the
[rehearsed isolated restore/rollback procedure](isolated-migration-rehearsal.md)
to create a NEW target from the original matching database/evidence pair and its
compatible image; switching that target requires separate approval. Never
overwrite the current persistent volume or attempt an unreviewed downgrade.
After new writes, capture/reconcile them before deciding to restore an older
checkpoint. See [paired recovery acceptance](paired-recovery-acceptance.md).

The checkpoint used in the prior rehearsal remains unchanged:
`cold-application-20261214-124229-fvpm45ou/postgres-data.tar.gz`, SHA-256
`c4afb862a22ef305ed1145701f9faa4b73fe909f7826d4c92323b1add017be02`.
Staging does not independently renew its recovery-point freshness.

Remaining gates are operational: five live migrations, approved evidence-volume
provisioning/inventory, protected release authorization and controlled startup.
No application P0/P1 code defect was demonstrated by these scoped checks.
Main, Midterm tag, existing persistent volumes and historical backups are preserved.
