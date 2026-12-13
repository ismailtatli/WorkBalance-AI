# Phase 6.3 final acceptance — PASS

Date: 2026-12-13. Source: `5b829ce`, branch `phase6.2/administrator-users`.
Repository verified as `/Users/ismailtatli/WorkBalance-AI` with an initially clean worktree.

| Check | Result |
| --- | --- |
| Complete backend suite, once | **301 passed**, 221.51 s |
| Complete frontend suite, once | **64 passed**, 10 files |
| Production build, once | **PASS**, TypeScript + Vite, 1,647 modules |
| Complete desktop/mobile E2E suite, once | **31 passed, 5 failed**, 587.63 s |
| Failed desktop cases only, first correction | **0 passed, 2 failed**, 128.53 s |
| Still-failed desktop cases only, second correction | **1 passed, 1 failed**, 20.23 s |
| Remaining desktop overnight case only | **1 passed**, 15.18 s |
| Failed mobile cases only | **3 passed**, 27.97 s |
| Final browser coverage | **36/36 distinct project/test cases have passing results** |
| Changed E2E files, explicit TypeScript check | **PASS** |
| Alembic metadata consistency | **No new upgrade operations detected** |

No tests were skipped and Playwright automatic retries were disabled. Complete
suites/build were not repeated; only failing project/test combinations were
rerun after corrections, retaining their synthetic data. There are no unresolved
failures. No application code, migration or dependencies changed for acceptance.

## Isolation and migration

Before services or writes, Docker inspection proved `test-db` was container
`ebc40964d8a6852f5ca6fa01c64c4025d52c713cd35c0d3139e13263c7570d2b`
(`workbalance-ai-test-db-1`), PostgreSQL 16 with tmpfs PGDATA and
`127.0.0.1:5434 → 5432`. Independent container/host SQL identified user
`workbalance`, database `workbalance_test` and PostgreSQL system identifier
`7718782765317279779`.

- Regression used explicit, matching `DATABASE_URL` and `TEST_DATABASE_URL`
  pointing to that endpoint and database. Existing migrations advanced its
  `c4a28f9d6e12` revision to `d8e71c4a902f`; normal suite fixtures operated only there.
- Browser tests used a **new** `workbalance_phase63_e2e_test` in that same
  disposable container. A temporary setup script asserted the exact two URLs,
  actual database/user/system identifier and empty schema before applying
  existing migrations. It verified identity again before the existing
  deterministic Turkish synthetic demo initialization and checked revision after.
- Identity/revision and free ports were checked before Playwright startup.
  Existing Playwright configuration used explicit E2E `TEST_DATABASE_URL` for
  host Uvicorn on `127.0.0.1:8001`, with Vite on `127.0.0.1:5174` proxying there.
  Installed Chromium was reused; no runner images or browsers were downloaded.
  The Compose backend and its application-database dependency/startup migrations
  were never started.
- Final read-only checks returned the same identities and `d8e71c4a902f` for
  both isolated databases. The E2E holiday calendar was restored to its original
  empty list. Playwright stopped its own servers; ports 8001/5174 were free.

The application container `workbalance-ai-db-1` remained stopped. No application,
preview or benchmark database connections, persistent-volume operations, main
changes or historical-evidence edits occurred. No other repository was accessed.
`main` and peeled `midterm-2026-11-12` remain
`bc34ab416e96f03b49edbd14c30f31671d9561a9`.

## Critical coverage and test corrections

`frontend/e2e/phase63.spec.ts` adds two essential scenarios, each on desktop/mobile:

1. Manager plans ordinary daytime service, calculates alternatives and selects
   another technician. Revoking the proposed technician's qualification causes
   actual UI confirmation HTTP 409 and leaves the original booking unchanged.
   Restoration/recalculation permits atomic replacement. Read-only checks prove
   cancelled history, one replacement event, one confirmed booking and an
   idempotent exact replay. The former technician cannot access the replacement
   or use Manager replanning (authenticated checks with valid CSRF).
2. Manager configures a holiday and attempts a 23:30–00:30 booking. Dispatch
   excludes unapproved holiday duty with its Turkish reason. Explicit approval
   enables booking across midnight. Revocation causes actual technician UI
   departure HTTP 409 without cancelling the booking; restoration permits
   `TRAVELING`. The departure evidence retains holiday approvals after calendar
   restoration. Technician calendar access is forbidden and started-visit
   replanning conflicts. The original calendar is restored in a `finally` block.

Fixtures are additive authenticated API calls creating unique synthetic business
records/technicians and cloning the existing directed matrix with extra routes.
They neither delete history nor reset data. Earlier successful fixtures remain.

Confirmed failures were test assumptions: switching identities without logout,
using the submitted-visit button label for a scheduled visit, opening a retained
row before its refreshed version arrived, and assuming the new technician was
on the first candidate page. The helpers now log out, use `Open visit`, explicitly
refresh/wait for the completed view and dispatch dialog, and follow pagination.
The existing mobile demo test assumed exactly ten technicians; it now verifies
all ten original names while permitting added fixtures, and checks the seed
request in the full list rather than the latest-six overview.

Existing backend coverage passed for RBAC, stale versions/snapshots, concurrent
replacements/departure and bookings, audit-failure rollback, history/idempotency,
availability/leave/travel/qualification constraints, legacy daytime records,
midnight/holiday duty and frozen evidence. DST tests cover actual seven/nine-hour
shifts, rejected ambiguous/nonexistent boundaries and cross-timezone DST tails.
Existing browser daytime service, evidence/review/follow-up and role workflows
also passed.

## Evidence and limits

Fresh logs, JSON reports, screenshots and traces are under
`/tmp/workbalance-phase63-acceptance.7BegOc/`, with distinct original and failed-only
result directories: `backend.log`, `frontend.log`, `build.log`, `e2e.json`,
`e2e-desktop-failed-only.json`, `e2e-desktop-failed-only-2.json`,
`e2e-desktop-night-only.json`, `e2e-mobile-failed-only.json`. Temporary artifacts
are local evidence, not durable backups; this document records their results.

Acceptance is complete for isolated synthetic data. Browser calendar scenarios
use Europe/Istanbul; DST boundaries are covered by backend/frontend tests.
Application-database migration/deployment remains unapplied and requires separate
authorization. Existing calendar limits (explicit organization holidays and one
working interval per weekday) remain unchanged.
