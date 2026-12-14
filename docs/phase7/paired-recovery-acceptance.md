# Phase 7.2R — Paired DB/evidence recovery: PASS

2026-12-14 (Europe/Istanbul), starting clean at `e50c3c6`. This closes the
**Phase 7.2 P1 paired-recovery assurance gap** for the demonstrated procedure.
No application DB, existing backup, persistent volume, main, tag or historical
report was changed. The previous Phase 7.2 report remains historical evidence.

| Targeted check | Exact result |
| --- | --- |
| Source migration | Existing migrations only, sole head `e64a1b7c903d` |
| Quiescent source before/after backup | **0 other DB clients**; fixture API exited; no storage writer |
| Restored/source comparison before restored logins | **34/34 table payloads**, **24/24 sequence states**, **141/141 constraints**, **14/14 triggers** match |
| Exact private object recovery | **3/3**: JPEG, PNG, PDF; bytes/SHA-256, metadata, owner and modes match |
| Frozen evidence/report replay | **3/3** hashes and calculations match |
| Foreign-key integrity | **50 checked**, **0 orphans**, **0 unvalidated constraints** |
| Booking integrity | **0** active/completed overlaps; **0** duplicate confirmed orders |
| Targeted verifier unit tests | **14 passed**, 0 failed, 0.13 s |
| Negative verifier acceptance | **8/8 expected failures**, exit 1 + explicit FAIL diagnostics |
| Authorized authenticated downloads | **6/6 HTTP 200**, exact bytes/hashes/private headers |
| Unauthorized downloads | **15/15 denied**: anonymous 401; customer 403; unassigned technician, unscoped manager and ungranted admin 404 |
| Missing/corrupt/swapped/symlink files via API | **8/8 HTTP 503**, no silent successful download |
| Restored frozen report HTTP read | **1/1 HTTP 200**, original text and three-file manifest intact |
| Immutable writes | **4/4 blocked**, attempted no-op updates rolled back |
| Historical preservation after API checks | **380 original rows across 31 business tables unchanged**; 7 legitimate download/report audit events appended |
| Python compilation and diff whitespace | **PASS** |

Negative verifier cases were missing, same-size byte corruption, JPEG swapped
into a PNG object, unreferenced object, symlink, mismatched pair manifest, wrong
PostgreSQL system ID and forbidden application endpoint. Faults affected only
new scratch copies; the good restored objects and original bundle were mounted
read-only. The last five endpoint unit cases also prove rejection occurs before
engine creation, including URL query parameters that could redirect a connection.

The first strict schema comparison rejected PostgreSQL's equivalent deparser
forms for literal `varchar[] → text[]` casts after pg_restore. Only those casts
are normalized. Constraint names, literal values, columns, operators, validation
and other rules remain compared; focused tests include semantic changes and
quoted/comma-containing literals. No schema, app behavior or migration changed.
An initial unit invocation from the repository root failed collection before
running tests; the documented backend working directory resolves the import.
No full regression/build/browser suite was rerun.

## Backup identity and consistency

The existing Midterm DB-only dump was inspected read-only. Its checksum remains
`492118ec42df74e744bca830e64dcd32d23a29cef744502abd520e864aa3c048`, with original
0700 backup-directory / 0600 file modes. It was not reused as a baseline for this
new migration or altered. Compose places private evidence under
`/var/lib/workbalance/evidence/objects`, inside named volume `service_evidence`;
DB and this volume must be recovered as one pair.

New verified bundle, retained outside Git with 0700 directory / 0600 files:
`/Users/ismailtatli/WorkBalance-AI-Backups/paired-recovery-20261214-d2cd15ec/`.
Backup ID **d2cd15ec-59ee-4cf9-92ef-f28301800f3e** contains `database.dump`,
`objects.tar`, `manifest.json`, `pair.json` and `SHA256SUMS`. Component hashes,
identities, baseline counts and exact results are recorded in
[paired-recovery-evidence-20261214.json](paired-recovery-evidence-20261214.json).
Raw database/session/password-hash and file payloads are not committed.

Source and destination were newly created PostgreSQL 16.15 containers, both
`--network none`, no published ports/mounts/volumes, PGDATA tmpfs. Source DB
`workbalance_pair_source_test` has system ID **7719084683317727268**; destination
`workbalance_pair_restore_test` has **7719084683558486052**. Username is
`paired_recovery`. Full container IDs are in the evidence JSON. Each runner
shared only its intended container's network namespace and asserted the actual
DB/user/system ID before migrations, restore or fixture/API writes. Initialization used
`POSTGRES_USER=paired_recovery`, the respective `POSTGRES_DB`, and
`POSTGRES_HOST_AUTH_METHOD=trust` strictly inside these networkless namespaces.
Do not publish ports or carry that trust configuration into production.

Current backend source was mounted read-only in the existing Python 3.12 image;
previously installed pinned Pillow 13.0.0/pypdf 6.21.4 were reused read-only. Source
fixtures used existing synthetic initialization and upload/visit/review/report
APIs. After that writer exited, a read-only manifest captured every table,
sequence, schema definition and file. A serializable read-only pg_dump and full
object archive were taken with no other clients, then every source fingerprint
was compared again. **A DB snapshot alone does not synchronize files.** Stop all
web, background, manual and external writers and keep the object store frozen
through both captures. If quiescence or equality cannot be established, abort;
do not publish the pair as accepted.

## Exact procedure and commands

Use NEW container/directory names on every repeat; never reuse or reset an
existing destination. Run from `backend/`. Variables below designate only this
drill. Reinspect newly created container IDs, isolation, database names and
system identifiers before writes; never copy an old identifier into a new run.
The checked CLI intentionally refuses ordinary application endpoints.

```sh
umask 077
# SOURCE/DEST are independently inspected, networkless PostgreSQL containers.
# RECOVERY_ROOT is a NEW private artifact directory; BUNDLE is its new bundle/.
# Run the verifier inside the existing backend image sharing ONLY SOURCE's netns.
DATABASE_URL=postgresql+psycopg://paired_recovery@127.0.0.1:5432/workbalance_pair_source_test \
python scripts/verify_evidence_pair.py --database workbalance_pair_source_test \
  --system-id "$SOURCE_SYSTEM_ID" --objects /pair/source/objects \
  --capture /pair/manifest.json --output /pair/source-capture.json

# All writers remain stopped. Create outputs exclusively in NEW BUNDLE.
set -C
 docker exec "$SOURCE" pg_dump -U paired_recovery -d workbalance_pair_source_test \
  --format=custom --no-owner --no-acl --serializable-deferrable > "$BUNDLE/database.dump"
 tar -C "$RECOVERY_ROOT/source" -cpf - objects > "$BUNDLE/objects.tar"
# Copy manifest exclusively; record source identity/head/backup UUID in pair.json.
# Hash database.dump, objects.tar and manifest.json into pair.json; checksum all
# four files into SHA256SUMS. Verify source again against the captured manifest.
(cd "$BUNDLE" && shasum -a 256 -c SHA256SUMS)

# Prove DEST identity AND empty public schema immediately before this write.
 docker exec "$DEST" psql -X -v ON_ERROR_STOP=1 -U paired_recovery \
  -d workbalance_pair_restore_test -Atc \
  'SELECT current_database(),current_user,system_identifier FROM pg_control_system(); SELECT count(*) FROM information_schema.tables WHERE table_schema=$$public$$;'
 docker exec -i "$DEST" pg_restore --username=paired_recovery \
  --dbname=workbalance_pair_restore_test --no-owner --no-acl \
  --single-transaction --exit-on-error < "$BUNDLE/database.dump"
```

Before file extraction, verify all four sidecar hashes and each tar member
against `manifest.json`: only directory `objects` and exactly the generated
`[a-f0-9]{32}.(jpg|png|pdf)` regular files may occur. Reject links, traversal,
devices, duplicates, missing/extra members, size/hash mismatches. The drill used
explicit member reads and exclusive `xb` writes, not unrestricted `extractall`.
Create a NEW private destination root, files 0600 under directory 0700, owned by
the actual application service UID (UID 0 in this existing test image). Do not
blindly restore source UIDs/ACLs. Restore files before allowing application access.

With only DEST's network namespace and restored objects mounted read-only:

```sh
DATABASE_URL=postgresql+psycopg://paired_recovery@127.0.0.1:5432/workbalance_pair_restore_test \
python scripts/verify_evidence_pair.py --database workbalance_pair_restore_test \
  --system-id "$DEST_SYSTEM_ID" --objects /pair/restored/objects \
  --baseline /pair/bundle/manifest.json --output /pair/restore-check.json
# Require exit 0 AND status PASS. Verification outputs use exclusive creation.
# Then perform restored authenticated read/download checks before any cutover.
../.venv/bin/python -m pytest -q scripts/test_verify_evidence_pair.py
```

Manifest equality is checked **before** restored logins/downloads append normal
sessions/audits. After those checks, compare the original business rows rather
than mistaking legitimate new audit rows for damaged recovery. A failure leaves
the destination quarantined: no application startup/cutover, no automatic cleanup
or deletion of uncertain-commit/orphan objects. Missing/corrupt files produce
explicit verifier errors and authenticated download 503s. Recover only from a
verified matching pair, never a guessed file or unrelated DB dump.

## Boundaries and remaining deployment requirements

This demonstrates a consistent **offline logical** paired backup/restore with
synthetic data at the current head. It does not claim production-data recovery,
PITR/WAL coverage, RPO/RTO, scheduled/off-host retention, encryption or malicious
replacement protection; unsigned checksums alone are not authenticity evidence.
Original PostgreSQL owner/ACL roles are not restored (`--no-owner --no-acl`);
production roles and runtime file ownership require separate provisioning.

Before deployment, create/verify the appropriate fresh pair under an approved
live write freeze, protect it off-host, build current images, configure HTTPS,
secure cookies/origins/non-demo credentials and separately authorize application
migration/cutover. This drill applies no application migration and authorizes no
deployment. Current application data and all existing persistent volumes remain
untouched. Only the two new disposable DB containers were stopped after checks;
the retained pair permits a fresh future restore. Local detailed logs/scripts
remain under `/tmp/workbalance-phase72r.MU5SRv/`, not a backup retention system.
