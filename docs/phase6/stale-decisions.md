# Phase 6.1A — stale decision protection

Base: `474aa16`; development branch: `phase6/stale-decision-protection`.

Mutable operational resources expose a server-managed integer `version`. HTTP
clients send the version of the record they actually displayed as a strong
precondition, for example `If-Match: "7"`. Missing, malformed and mismatching
preconditions return HTTP 409 with reason `STALE_VERSION` and a Turkish refresh
instruction. The client retains the failed form; it does not fetch a newer version
and silently resubmit an old decision.

## Protected writes

| Record supplying the version | HTTP writes |
|---|---|
| Service visit | transition, verify/return, cancellation |
| Work order | state patch, planning, cancellation |
| Technician profile | profile PUT |
| Technician skill assignment | assignment PUT; `If-Match: "0"` means absent |
| Site | location PUT and administrator site PATCH |
| Installed machine | administrator machine PATCH |

Authorization/object ownership precedes the precondition check. Existing
scheduling advisory locks are acquired before record locks and checks. Reads under
the lock refresh ORM identities so a cached instance cannot authorize a stale
decision. Rejected operations create no business changes or audit/service events.

Existing work-order same-status retries and already-cancelled order retries remain
no-ops, with no new audit or version change, even when repeating an earlier token.
Other stale decisions are rejected. Booking-validator candidate retry behavior and
immutable request acceptance are unchanged. Trusted internal lifecycle functions
retain their existing calling convention; only explicit HTTP routes interpret
client headers. SQLAlchemy's version predicate still protects ORM updates by
internal writers, with stale-row failures translated to Turkish HTTP 409.

The new PostgreSQL BEFORE UPDATE triggers increment versions for all updates,
including SQL writers outside ORM/HTTP. SQLAlchemy fetches the generated versions
and includes the old version in UPDATE predicates. Planning explicitly touches the
parent row so requirement-only changes invalidate the displayed work-order token.
Visits returned and resubmitted receive different versions even when their status
returns to SUBMITTED, preventing approval of unseen replacement evidence.

## Migration and deployment boundary

Migration `82d15a1e61a0`, following `4977dcf39129`, adds a non-null default-1 version
column and one update trigger to each of the six tables above. It changes no
application records other than adding version metadata. Audit, service events,
reports, feedback and prior migration files are not rewritten.

**The application database has not been migrated.** Deployment of this branch
requires separate approval to apply the migration there, followed by a coordinated
client/server rollout. Previous clients must send the new preconditions. The
existing E2E qualification fixture and happy-path backend test calls have been
adapted to do so; stale-token tests deliberately use raw requests.

Customer/model catalog metadata, immutable template publication, new interval
creation, report-access administration and other non-listed endpoints are outside
this change. Resource-change feasibility review remains Phase 6.1B work. This
change detects stale decisions; it does not automatically replan bookings or
resolve conflicts for the user.

## Focused verification

Only the existing isolated `test-db` server was used (container
`ebc40964d8a6852f5ca6fa01c64c4025d52c713cd35c0d3139e13263c7570d2b`, host
`127.0.0.1:5434`, system identifier `7718782765317279779`). A separate additive
database, `workbalance_phase61_test`, holds Phase 6 fixtures. Existing application,
browser-test and restore databases were not reset or reseeded.

`tests/stale/conftest.py` overrides the parent suite's reset fixture: no TRUNCATE,
DELETE, fixture reseeding or migration downgrade is performed. On the first run,
it initializes the prior schema in the new database, adds a synthetic sentinel row,
and upgrades to the new head. Later runs preserve those rows and add uniquely
named synthetic cases. Existing-row preservation/defaults, all six triggers,
concurrent review and edits, stale resubmissions, state cycles, missing/malformed
headers, RBAC, raw SQL versions, cached ORM identities, requirement-only planning,
cross-endpoint site edits, skill creation and cancellation retries are checked.

With `TEST_DATABASE_URL` and `DATABASE_URL` explicitly set to
`postgresql+psycopg://workbalance:isolated-test-only@127.0.0.1:5434/workbalance_phase61_test`:

- Backend: `cd backend && ../.venv/bin/python -m pytest -q --tb=short tests/stale`
  — **19 passed in 7.52 seconds**.
- Frontend: `cd frontend && npm test -- src/features/StaleDecisions.test.tsx src/features/Scheduling.test.tsx`
  — **9 passed across 2 files**.
- Isolated migration/model check: `cd backend && ../.venv/bin/python -m alembic check`
  — **No new upgrade operations detected**.

Frontend tests check rendered manager/technician conflict behavior and the actual
If-Match headers for visit, profile, skill and location requests. Full regression,
browser E2E and production builds were intentionally not run for this targeted
change. Previously existing test files were updated for the HTTP contract, but
their full suites were not rerun.
