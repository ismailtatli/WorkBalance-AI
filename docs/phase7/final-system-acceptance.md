# Phase 7.2 — Final system acceptance

2026-12-14 (Europe/Istanbul). Repository verified as
`/Users/ismailtatli/WorkBalance-AI`, clean at `d1fac71` before work.

**Functional acceptance: PASS. Final production handover: BLOCKED by the P1
recovery-assurance gap below.** No unresolved P0/P1 application behavior defects
were found after the verified corrections. No deployment was performed.

## Exact results

| Check | Result |
| --- | --- |
| Full backend suite, once | **364 passed, 1 failed**, 365 cases, 282.95 s |
| Failed backend case only after correction | **1 passed**, 0.88 s |
| Final distinct backend cases | **365/365 passing**, 0 skipped |
| Full frontend suite, once | **90/90 passed**, 12 files, 2.32 s |
| TypeScript + production build, once | **PASS**, 1,650 modules, Vite 1.22 s |
| Final explicit E2E/config TypeScript check | **PASS** |
| Full desktop/mobile Chromium suite, once | **32 passed, 4 failed**, 145.31 s, 0 skipped/flaky |
| Added production-CSP reproduction before fix | **2 failed**, both correctly exposed blocked blob previews |
| Four failed layout cases + two CSP cases after fixes | **6/6 passed**, 8.09 s |
| Final distinct browser project/case combinations | **38/38 passing**, 0 unresolved failures |
| Existing benchmark regression vs preserved baseline | **36/36 rows match**, 0 hard-constraint violations |
| Nginx syntax | **PASS**, installed image, final configuration |
| Actual Nginx 1,472,787-byte PNG transport probe | Before: premature **413**; after: application **409** for closed visit, unchanged record |
| Over-8-MiB transport boundary | **413** before and after; rejected without changing the visit |
| Final whitespace check | **PASS** |

The initial backend launcher collection attempt ran **zero tests**: legacy tests
import sibling helpers by top-level names. A temporary launcher preloaded root
fixtures, used importlib collection and explicit existing helper paths. No
tracked test framework configuration or dependencies were changed. The full
backend suite then ran exactly once. Successful full suites were not repeated.
One later focused CSP launcher attempt ran zero cases because the acceptance
backend container remained on port 8001; static policy reproduction subsequently
ran with web servers disabled. Only our own backend was stopped/restarted for
the failed-only application checks. Original results were retained separately.

## Verified corrections and coverage

- The stale-review regression compared a technician response with a manager
  response after scoped attachment visibility was introduced. It now freezes
  the same manager's view, explicitly matches corrected notes/version, and
  retains unchanged-record/audit and stale-409 assertions.
- The browser layout checks now use the exact `Makine` label and Turkish
  feedback text. The demo disclosure expectation is also Turkish.
- The existing CP-SAT → technician → manager → follow-up/closure browser scenario
  now exercises actual PNG/PDF upload, HTTP 415 content rejection without a
  version/record change, image preview, authenticated manager download with
  private response headers and exact bytes, and matching immutable submission/
  verification manifests. Both desktop and mobile passed this expanded scenario.
- Production Nginx previously blocked `blob:` image previews. Its CSP now permits
  blob images while continuing to block external image origins and inline script;
  the new two-profile browser policy regression verifies all three behaviors.
- Actual Nginx also rejected valid >1-MiB evidence before the advertised 8-MiB
  application limit. `client_max_body_size 8m` now matches the raw-body contract.
  The isolated real-proxy probe verified passage to the application's closed-
  visit guard and continued rejection of oversized bodies. No evidence was added
  to completed visits. No business logic, migration or dependencies were changed.

All four role navigation/error checks, request draft/information/resubmission/
acceptance and one-work-order behavior, administrator role/deactivation/session
revocation, CP-SAT, safe reassignment/rollback/history, overnight holiday duty,
qualification review/blocked departure/restoration, service verification/closure,
private analytics and scoped export have passing browser results. Backend
coverage also passed RBAC/ownership/tenant isolation, concurrent booking/review/
resource updates, stale preconditions, DST boundaries, attachment authorization,
malformed/active files, bounded validation, uncertain-commit retention, immutable
history and audit-failure rollback.

Turkish labels, responsive containment, form keyboard scrolling/focus restoration,
loading/API-error/retry/empty states and frozen evidence readability passed the
existing browser checks. Desktop Chromium and Chromium iPhone emulation were
used; Firefox/WebKit executables are absent and no browser was downloaded. This
is not real Safari/device or comprehensive screen-reader certification.

## Isolation, migrations and integrity

Before writes, Docker inspection and SQL proved:

- `workbalance-ai-test-db-1` ID
  `ebc40964d8a6852f5ca6fa01c64c4025d52c713cd35c0d3139e13263c7570d2b`,
  tmpfs PGDATA, no persistent mount, `127.0.0.1:5434 → 5432`, internal
  `172.18.0.2:5432`, user `workbalance`, system ID `7718782765317279779`.
- Regression used explicit matching `DATABASE_URL`/`TEST_DATABASE_URL` selecting
  `workbalance_test`. Existing test fixtures operated only there.
- Browser fixtures were initialized once, only in new empty database
  `workbalance_phase72_e2e_test` on that same proven cluster. Identity was asserted
  before database creation, existing migration execution and synthetic seeding.
- `workbalance-ai-benchmark-db-1` ID
  `dc193e51447973a326d8c88f9ec99f19af92c900321ec1878ff0220aff6a2c39`,
  tmpfs PGDATA, `127.0.0.1:5435 → 5432`, internal `172.18.0.3:5432`,
  database/user `workbalance_benchmark`/`workbalance`, system ID
  `7718797882014269475`. The benchmark left **0** temporary benchmark schemas.

The existing Python 3.12 backend image was reused, current backend mounted
read-only, and previously installed Pillow 13.0.0/pypdf 6.21.4 mounted read-only.
The old host venv was not used for security-sensitive validation. No image pull,
rebuild or dependency upgrade was performed. Browser backend startup asserted
identity/revision before Uvicorn, with no startup migrations. Vite proxied
5174 → 8001. The temporary production-static Nginx probe used 8082 and proxied
only to this acceptance backend. Private objects lived solely under
`/tmp/workbalance-phase72.XbI05p/e2e-private/objects`.

Both regression/E2E databases ended at **e64a1b7c903d**, the sole head of an
**8-revision chain**. Alembic metadata check reported no new upgrade operations.
A final repeatable-read/read-only integrity pass verified:

- **50 foreign keys**, **0** orphan rows/unvalidated constraints;
- **0** duplicate confirmed orders or overlapping confirmed/completed bookings;
- enabled immutable-history triggers on audit_events, customer_feedback,
  report_snapshots, service_events and visit_attachments;
- all **6** private objects retained exact metadata size/SHA-256 and 0600 files
  under a 0700 directory after the test backend container restart;
- all **3** frozen report evidence hashes recomputed successfully.

The application DB container `workbalance-ai-db-1` stayed **exited** and was never
connected to. Existing preview/restore containers and persistent volumes were
untouched. All acceptance-owned containers/servers were stopped; ports 8001,
5174 and 8082 were freed. Main and peeled Midterm tag remain
`bc34ab416e96f03b49edbd14c30f31671d9561a9`. No other repository was accessed.

## Benchmark and retained evidence

The baseline JSON was mounted read-only. Its SHA-256 remains
`783fc12531f894b9e1a19249546a41c423cc39be6e2cef404409f8107829de79`.
Three repeats of all four methods across all three existing scenarios matched
hard violations, assignment counts, weighted coverage and window feasibility
exactly. All **12** scenario/method repeatability checks passed. Scarce-specialist
weighted coverage remains **7 / 10 / 7 / 10** (B1/B2/B3/CP-SAT); travel/window
coverage remains **22** for every method; expired-cert coverage remains **0**.
Wall-clock timing is observational, not an equality oracle.

New logs/JUnit/Playwright JSON, traces, screenshots, benchmark comparison and
read-only integrity JSON are under `/tmp/workbalance-phase72.XbI05p/`.
Historical benchmark, restore, migration and report evidence was not overwritten.
Temporary artifacts are local evidence, not durable backups.

## Remaining release gates

- **P0: none identified. P1 recovery assurance: unresolved.** The last verified
  archive is the database-only November 12 Midterm backup at `4977dcf39129`,
  predating attachment metadata/private objects. A matching PostgreSQL + private
  evidence backup and restore has not been verified. Phase 6.4 already requires
  this pair at a consistent write boundary. Existing Compose correctly places
  `EVIDENCE_STORAGE_DIR=/var/lib/workbalance/evidence/objects` beneath the named
  `service_evidence` volume, but persistence is not a recoverable paired backup.
  Do not claim recoverability of post-backup evidence or restore DB metadata
  without its matching object set. This run used isolated data only and does not close that operational
  assurance gap.
- Production deployment remains **unperformed/blocked**: build current images
  with pinned validators and corrected Nginx configuration; separately authorize
  application migration after an appropriate recovery checkpoint; configure
  HTTPS, secure cookies, exact origins and non-demo secrets/accounts. The default
  Compose/host runtime is a local development environment, not a validated
  production deployment. No application migration was applied or inferred.
- Commit contains verified configuration/test corrections and this new report;
  it does not authorize a live cutover or change historical evidence.
