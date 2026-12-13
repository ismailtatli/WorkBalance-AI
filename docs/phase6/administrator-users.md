# Phase 6.2A — administrator user management

Base: `a36ab2b`. Development branch: `phase6.2/administrator-users`.

## Behavior

- Administrator-only `/api/admin/users` GET/POST and `/{id}` PATCH; Turkish **Kullanıcı yönetimi** screen. Four existing roles, explicit customer organization, Argon2 initial password (12–128 characters), case-insensitive unique email. Password whitespace is preserved.
- PATCH requires the displayed strong `If-Match` version. The existing scheduling advisory transaction lock precedes the user row lock and last-active-administrator count. Concurrent removal of two administrators leaves one active; stale decisions return 409 without writes.
- Role/activation changes revoke all target sessions transactionally. Every authenticated request reads current account status/role; queued operations using the shared lock recheck authorization after waiting. Name-only updates leave sessions valid. Self role/status changes require sign-in again.
- `USER_CREATED` / `USER_UPDATED` audit entries contain safe before/after identity fields, actor, version and revocation count; never passwords, hashes or session tokens. Audit failure rolls back identity changes and session revocation.
- No deletion API. Existing ownership, technician profiles, bookings, evidence, audits and report grants remain intact. Customer organization/email are immutable on edit; crossing between customer and provider roles requires a separate account. Provider roles can change without creating qualifications or report grants. A promoted technician cannot review their own historical visit.

## Migration and safety evidence

Migration `9a72f6d31b04` follows `82d15a1e61a0`: adds `users.version` (default 1), the existing version-increment trigger, and a unique `lower(email)` index. No rows are deleted, merged or reseeded. Existing case-colliding emails cause transactional failure and require explicit operator resolution; the migration never chooses an identity to discard.

Only the disposable test PostgreSQL was connected/migrated. Verified container:
`workbalance-ai-test-db-1`, ID `ebc40964d8a6852f5ca6fa01c64c4025d52c713cd35c0d3139e13263c7570d2b`, Compose service `test-db`, PostgreSQL 16.15, tmpfs PGDATA, `127.0.0.1:5434 → 5432`. Both container and host connections returned system identifier `7718782765317279779`, user `workbalance`, database `workbalance_test` before setup. A new `workbalance_users_test` was created there. The existing `workbalance_phase61b_test` identity was verified separately before its targeted compatibility tests.

The users fixture applies the preceding revision in an empty database, inserts an inactive synthetic customer identity, then upgrades to head and verifies unchanged email/name/hash/ownership and version 1. Additive fixtures retain synthetic identities/history and deactivate their own accounts at teardown. When run after the normal suite in `workbalance_test`, any preexisting synthetic administrators are temporarily suspended/restored to keep last-admin tests independent; no truncate/reset/seed is introduced in this subtree.

Application database/container `workbalance-ai-db-1` was not connected, started or migrated. No persistent volume operations. `main` and peeled `midterm-2026-11-12` remain `bc34ab416e96f03b49edbd14c30f31671d9561a9`.

## Targeted verification (2026-12-13)

From `backend/`, set **both** `DATABASE_URL` and `TEST_DATABASE_URL` to
`postgresql+psycopg://workbalance:isolated-test-only@127.0.0.1:5434/workbalance_users_test` after independently checking the test container, host-port and server identity. Set `TEST_POSTGRES_SYSTEM_IDENTIFIER=7718782765317279779` for this verified local instance; other environments must supply their own verified identity.

```sh
../.venv/bin/python -m pytest tests/users -q
../.venv/bin/alembic check
```

Results: **28 passed**, including all roles, CSRF/anonymous denial, strict validation/secret redaction, session revocation/restoration, current cached-account enforcement, immutable ownership, no implicit private-report permission, stale/no-op edits, concurrent updates, last-admin races, queued revoked authorization and audit rollback. Alembic: **No new upgrade operations detected**.

Against the separately verified `workbalance_phase61b_test`, both URL variables used that database instead. Selected existing/new tests: **10 passed**:

```sh
../.venv/bin/python -m pytest \
  tests/stale/test_decisions.py::test_migration_preserves_existing_row_and_adds_defaults \
  tests/stale/test_decisions.py::test_promoted_technician_cannot_review_own_historical_visit \
  tests/stale/test_decisions.py::test_old_review_cannot_verify_a_resubmitted_report \
  tests/stale/test_decisions.py::test_concurrent_review_has_one_winner_and_one_audit \
  tests/stale/test_decisions.py::test_concurrent_operational_edits_are_serialized \
  tests/stale/test_resources.py::test_resource_update_and_departure_share_the_transaction_lock -q
```

From `frontend/`:

```sh
npm test -- src/features/UserManagement.test.tsx src/App.test.tsx
./node_modules/.bin/tsc --noEmit
```

Results: **13 passed**, TypeScript **passed**. Covers Turkish forms/errors, role/ownership controls, versioned requests, preserved stale edits, self session changes, retry and administrator-only navigation.

## Deployment boundary / limitations

No application migration was applied. Deploy the backend and migration together only after separate authorization and normal backup/identity checks. Do not point the test commands at application data. Password reset, email delivery/invitations and customer ownership transfer are outside this scope. Technician profiles/qualifications still use the existing configuration screens. Full regression, production build and browser E2E were not run in this targeted implementation step.
