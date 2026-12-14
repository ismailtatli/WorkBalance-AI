# Phase 6.4 — secure service evidence attachments

Date: 2026-12-14. Base: `0b3d745`, repository `/Users/ismailtatli/WorkBalance-AI`.

## Workflow and access

- Assigned, active technicians may append files only during `ON_SITE` or
  `RETURNED`, with a confirmed booking and work order `IN_SERVICE`. Files remain
  readable in historical visits; there is no delete/replace endpoint.
- Manager reads reuse existing team membership plus `can_view_evidence`.
  Administrators need the existing explicit read/evidence grant. Customers,
  other technicians and ungranted staff cannot download files. Existing visit
  responses hide attachment metadata/event manifests outside this scope.
- Reviewing a submitted visit containing files requires that same evidence
  permission. Original text/checklists remain intact. Submission and verification
  events freeze attachment IDs, names, sizes, uploader/time and SHA-256 hashes.
  Existing events/reports are never rewritten; legacy null snapshots still work.
- New Turkish UI provides validation, upload/retry, list refresh, authenticated
  image preview and download. PDFs download rather than embed in the page.
  Closing/replacing a preview releases its temporary browser object URL.

## Validation, storage and HTTP contract

`POST /api/visits/{visit_id}/attachments?filename=...` takes one **binary body**,
the file's `Content-Type`, existing CSRF token and strong visit `If-Match`.
No multipart package or public upload directory is introduced. The response is
the updated visit, including its incremented version. A current-version duplicate
SHA-256 is a no-op; stale uploads return 409 without changing the visit.

Allowed originals: JPEG, PNG, static unencrypted PDF; maximum **8 MiB/file**,
**10 files/visit**, **16 million pixels/image**, **100 pages/PDF**. Raw streamed
bytes are bounded independently of Content-Length. Generated object names never
use the supplied filename; traversal/control-character names are rejected.

Pinned new dependencies `Pillow==13.0.0` and `pypdf==6.21.4` actually decode/parse
content, reject mismatched types, invalid/truncated images, excessive dimensions,
encrypted/interactive documents and unsupported formats. Validation runs in a
separate process with a five-second wall timeout and three-second CPU cap; Linux
also caps address space at 512 MiB. Original accepted bytes are preserved.
Only PNG/JPEG decoders are enabled for photos. Missing/outdated validators return
503 before storage writes. Pillow 13 requires Python 3.11+; the existing Docker
Python 3.12 runtime supports it. The local Python 3.9 environment initially selected
Pillow 11.3, so final attachment verification used patched Pillow 13 in the existing
WorkBalance image rather than shipping that old decoder. See the
[upstream advisories](https://github.com/python-pillow/Pillow/security/advisories)
and [Pillow 13 runtime metadata](https://pypi.org/project/pillow/13.0.0/).

Private storage requires explicit absolute `EVIDENCE_STORAGE_DIR`, owned by the
service account with 0700 directory permissions. Files are generated UUID keys,
0600, exclusively created, fsynced before database commit and never overwritten.
Public frontend/static roots, symlinks and invalid keys fail closed. Downloads
check regular-file type, exact size and hash before returning bytes.

`GET /api/visits/{visit_id}/attachments/{attachment_id}/download` rechecks current
session, role, visit ownership and evidence grants under the existing scheduling
lock. It returns attachment Content-Disposition with safe UTF-8 naming, nosniff,
no-store, sandbox CSP and same-origin resource policy. No filesystem path/key or
public file URL is returned. Upload/download audit records use the existing audit
architecture; attachment metadata itself is protected by an immutable-history
database trigger.

## Consistency and recovery

The existing lock order remains scheduling advisory lock → visit row lock.
Authorization/state/version/count are rechecked after bounded validation under
that lock, serializing uploads with submission/review/cancellation. Disk, flush
or audit failure before COMMIT rolls back metadata/events/version and removes
only the newly created object. Partial filesystem writes are also removed.

An exception after COMMIT is attempted **never causes automatic file deletion**:
even a second connection seeing no row cannot prove an in-flight commit failed.
The object is retained and logged for reconciliation. Clients receive a Turkish
503 and should refresh the visit before retrying. A lost successful acknowledgement
therefore retains the historical evidence and avoids duplicate metadata.

After a crash/uncertain commit, operators must suspend writes and verify the
intended database/storage identities before reconciliation. Compare the private
directory keys with read-only `visit_attachments` metadata; verify every referenced
object's size/hash. Restore missing/corrupt originals from a matching backup.
Unreferenced objects stay private and must be retained until all transactions
are resolved; no automatic garbage collector guesses which evidence to delete.

Future backups must preserve **both PostgreSQL metadata and private objects** at
a consistent write boundary. Existing database-only backups/historical evidence
were not changed. Do not restore a database without its matching evidence files.

Compose declares a new `service_evidence` named volume, mounted only by the
backend at `/var/lib/workbalance/evidence`; the configured `objects` child is
private. This configuration was validated only: no volume was created/mounted
or modified. Backend startup still auto-migrates, so application deployment,
migration and storage initialization require separate authorization.

## Verification

Existing disposable `test-db` identity was verified before writes:
`workbalance-ai-test-db-1`, container
`ebc40964d8a6852f5ca6fa01c64c4025d52c713cd35c0d3139e13263c7570d2b`,
tmpfs PGDATA, `127.0.0.1:5434 → 5432`, database `workbalance_test`, user
`workbalance`, PostgreSQL identifier `7718782765317279779`.
Both database URL variables explicitly selected that endpoint. Migration
`e64a1b7c903d` follows `d8e71c4a902f`, adding only the attachment table/index,
constraints and immutable-history trigger. Before/after counts and SHA-256
summaries of existing business/evidence rows matched. Downgrade refuses to remove
populated evidence; no downgrade was executed. Tests used temporary private
directories, not persistent storage.

| Targeted check | Result |
| --- | --- |
| Final attachment/security cases, Python 3.12 + patched validators | **49 passed**, 49.55 s |
| Existing visit/review + reporting | **26 passed**, 21.06 s |
| Expanded attachment + replanning/calendar + stale migration check | **102 passed, 9 failed** initially, 78.85 s |
| Nine failed integration cases + five affected cleanup cases | **14 passed**, 14.84 s |
| User/request migration preservation, separate processes | **1 + 1 passed** |
| Added legacy-null case + affected frozen-manifest case | **2 passed**, 1.63 s |
| Final distinct backend coverage | **141/141 cases have passing results** |
| Frontend attachments + stale decisions + replanning | **30 passed**, 3 files |
| TypeScript, Alembic check, Compose configuration, diff whitespace | **PASS**, no metadata drift |

The nine integration failures identified an incorrect actor parameter in the
updated replanning presenter calls; it was corrected and all nine rerun. One
initial launcher and one combined collection attempt failed before test execution
because of Python import path / existing conftest-name collisions; separate
processes avoided changing unrelated test infrastructure. The initial focused
attachment run also passed 40/40 before additional boundary cases were added.
No complete regression suite, build or browser E2E was run in this scoped phase.

The final 49-case run reused image
`sha256:59cd032ebbf3a7ae27e31ce6c489192052d181ab7d01797a554bdfca1f5dea12`
with Python 3.12.16 and the same pinned existing backend dependencies. Current
backend source was mounted read-only; only the two new validators were installed
into the temporary evidence directory. No image was rebuilt/pulled, application
server started or persistent volume mounted. Before pytest writes, the runner
asserted both explicit URL values, actual DB/user/system identifier and migration
revision. It used only test-db's verified Docker address `172.18.0.2:5432` and
temporary storage. Its three existing deprecation warnings are the AnyIO portal
alias in Starlette's TestClient and two Protobuf C-extension type warnings about
future Python 3.14 behavior; no unrelated dependency upgrades were made.

Evidence logs are under `/tmp/workbalance-phase64.UL9jeE/` (migration, targeted
backend, failed/cleanup, legacy, frontend, Alembic and `backend-patched-validator.log`). Application database,
persistent volumes, main, Midterm tag and historical reports were untouched.
No other repository was accessed. Full regression/browser acceptance remains a
later step; storage is local-volume based and uncertain-commit orphans require
explicit operator reconciliation.
