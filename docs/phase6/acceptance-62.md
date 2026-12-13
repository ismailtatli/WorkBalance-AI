# Phase 6.2 final acceptance — PASS

Date: 2026-12-13. Application source: `7e11a19`, branch `phase6.2/administrator-users`.

| Check | Result |
| --- | --- |
| Complete backend suite (one run) | **238 passed**, 141.74 s |
| Complete frontend suite (one run) | **44 passed**, 8 files |
| Production frontend build (one run) | **PASS**, TypeScript + Vite, 1,645 modules |
| Complete desktop/mobile E2E suite (one run) | **28 passed, 4 failed**, 0 skipped, 0 flaky |
| Failed desktop cases only | **2 passed**, 9.2 s |
| Failed mobile cases only | **2 passed**, 11.3 s |
| Final E2E coverage | **32/32 cases have passing results**, no unresolved failures |
| Alembic metadata check | **No new upgrade operations detected** |

The backend/frontend suites and production build were not repeated. Playwright automatic retries were disabled. Only the four failed project/test combinations were rerun, without reseeding or resetting their E2E database.

## Isolation and migration evidence

Before writes, Docker inspection identified Compose service `test-db` as container
`ebc40964d8a6852f5ca6fa01c64c4025d52c713cd35c0d3139e13263c7570d2b`
(`workbalance-ai-test-db-1`), PostgreSQL 16.15, tmpfs PGDATA, host
`127.0.0.1:5434 → 5432`. Container and host SQL returned system identifier
`7718782765317279779`, database `workbalance_test`, user `workbalance`.

- Backend regression: both `DATABASE_URL` and `TEST_DATABASE_URL` explicitly targeted `workbalance_test` on that verified endpoint. Existing migrations were applied through `c4a28f9d6e12`; the normal test reset/seed fixtures operated only there.
- Browser tests: a new `workbalance_phase62_e2e_test` was created in that same disposable container. A temporary setup script asserted exact URL, database, user and server identifier before applying the existing migrations and existing Turkish synthetic demo. It checked the identity again before fixtures and confirmed the migration afterward.
- Before starting browser services, the E2E identity/revision was checked again and ports 8001/5174 were free. The existing Playwright configuration used the explicit E2E `TEST_DATABASE_URL` for Uvicorn on `127.0.0.1:8001`; Vite on `127.0.0.1:5174` proxied only to that backend. The Compose backend's auto-migration command and application-db dependency were never started.
- Final read-only checks returned `c4a28f9d6e12` for both isolated acceptance databases and the same PostgreSQL identifier. No new migration was needed for acceptance.

Application container `workbalance-ai-db-1` remained stopped. No application/preview/benchmark database connections, persistent-volume operations, main-branch changes, or historical evidence edits occurred. `main` and peeled `midterm-2026-11-12` remain `bc34ab416e96f03b49edbd14c30f31671d9561a9`. Playwright managed and stopped its own test servers.

## Browser coverage and confirmed test corrections

Added two missing critical scenarios in `frontend/e2e/phase62.spec.ts`, each exercised on desktop and mobile:

1. Administrator creates a synthetic identity, changes its role, proves old-session revocation and current-role RBAC, handles an actual stale-edit HTTP 409, deactivates the account, proves login denial, reactivates it and proves a fresh login is required.
2. Customer saves an incomplete draft, completes and submits it, manager requests information, another manager's stale decision receives HTTP 409, customer corrects/resubmits, and manager accepts. Current-version acceptance retry is a no-op; stale retry returns 409. Authenticated reads verify exactly one linked work order and one acceptance/creation audit event. Another customer receives 404. Manager access to a private draft also receives 404.

Initial failures were test assumptions, confirmed by traces/screenshots:

- Desktop request-layout check assumed the first control was still in view after editing controls near the bottom. It now scrolls that control into view before checking containment, retaining overflow, keyboard, focus and submit checks.
- Both new request scenarios used an exact navigation label that excluded the live request-count badge. Their locator now allows the numeric suffix.
- Existing mobile workflow assumed the original seeded request would remain among the overview's latest six records after the added scenarios created more data. It now opens the complete request list before checking that record and customer isolation.

No application logic, migration, dependency or feature changes were needed. Existing backend tests also passed for last-active-administrator protection, concurrent edits, authorization, immutable ownership, session handling, legacy requests, qualification/resource review and accepted service workflows.

## Evidence and boundary

Fresh run logs, JSON results, screenshots and traces were retained separately under
`/tmp/workbalance-phase62-acceptance.VzZ3PM/`:
`backend.log`, `frontend.log`, `build.log`, `e2e.json`,
`e2e-desktop-failed-only.json`, `e2e-mobile-failed-only.json`, and distinct result directories.
These local temporary artifacts are not historical evidence or backups; this document records the durable result summary.

Acceptance is complete for the isolated synthetic environment. Application-database migration/deployment remains unapplied and requires separate authorization.
