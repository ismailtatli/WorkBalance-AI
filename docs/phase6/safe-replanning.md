# Phase 6.3A — safe reassignment and replanning

Base: `7b84b24`, branch `phase6.2/administrator-users`.

## Workflow

Manager/administrator opens a confirmed, scheduled visit and calculates alternatives. `POST /api/visits/{id}/replanning-options` takes the displayed visit `If-Match`, explicit work-order version and an optional new paired appointment window. It does not cancel or change the original booking, visit or work order.

The existing candidate enumerator and CP-SAT solver operate on a detached planning view, excluding exactly the booking being replaced. The original requirements, duration and checklist remain mandatory. Availability, working hours, verified qualifications/certificate expiry, region, directed travel, leave, overlaps, planning horizon and appointment bounds are checked using the existing predicate. Replanning also requires enough remaining inbound travel time and uses current effective locations of neighboring bookings. The identical technician/time assignment is not offered as a replacement.

Proposals reuse `DispatchRun` / `DispatchCandidate`; their immutable snapshot/hash includes the source booking/visit, both versions and proposed window. All eligible alternatives are available for manager selection, with a CP-SAT recommendation. An unproven solver result uses the existing single-order earliest-feasible fallback ordering and is labeled accordingly. Preview writes only proposal/audit records.

`POST /api/visits/{id}/replace` takes candidate id, original work-order version, original visit `If-Match` and a meaningful reason. Under the shared scheduling transaction lock, then visit/booking/order row locks, it checks source state, versions, candidate binding, policy, snapshot freshness and expiry, then independently validates the chosen assignment. Generic dispatch override cannot apply replacement candidates.

Inside one savepoint/transaction, the old booking and visit become `CANCELLED`, a new confirmed booking/scheduled visit is inserted, the proposed appointment window is applied and the work-order version advances. Database overlap/one-confirmed-booking constraints remain active. The former technician's newly adjacent operational duties are also checked after releasing the stop; a broken travel connection rolls the replacement back. New qualifications are not inferred and neighboring historical evidence is not rewritten.

Validation, database-constraint or audit failure leaves the original confirmation intact. `BOOKING_REPLACED`, new-visit scheduling and `BOOKING_REPLANNED` events retain the source/replacement links, original booking/window, resulting booking, versions, reason and proposal evidence. Original booking times, technician/location and existing events remain historical records.

An exact retry (same original versions, candidate and normalized reason) returns the already-created replacement without new rows/events. This also works after that replacement has started, without reactivating the canceled visit. Different replacement choices or stale decisions conflict. Started/completed/submitted/returned visits cannot be changed through this workflow.

## UI

The manager's existing visit detail offers Turkish planning-window controls, a recommendation/alternative selector, reason validation, explicit confirmation and clear conflict/empty-result states. Preview does not change the displayed booking. Failed confirmation retains the selection/reason. Changing a window invalidates displayed options. Success opens the returned replacement visit and refreshes operational lists. Technicians and started visits do not receive the controls.

## Verification and safety

No migration or dependency was added. Existing head remains `c4a28f9d6e12`; Alembic reports **No new upgrade operations detected**.

Docker and host SQL independently verified the disposable test container
`ebc40964d8a6852f5ca6fa01c64c4025d52c713cd35c0d3139e13263c7570d2b`
(`workbalance-ai-test-db-1`, tmpfs PGDATA, `127.0.0.1:5434 → 5432`), system identifier `7718782765317279779`. A new `workbalance_replanning_test` database was created there and its host identity verified before writes. Both database environment variables explicitly targeted that database for every test run. Existing migrations were validated there only. Fixtures are additive, with no truncate/reset/reseed. The application database, persistent volumes, main and Midterm tag were not changed.

Targeted final results:

- **36 backend tests passed**: 32 reassignment tests plus four existing review/cancellation/resource-lock compatibility cases.
- **2 additional backend tests passed**: ordinary dispatch/override compatibility and fallback replacement with exact retry after departure. Total: **38 distinct backend cases passed**. A new test initially expected 200 instead of the existing dispatch-creation 201; only that test expectation was corrected.
- **23 frontend tests passed** across `Replanning.test.tsx`, `StaleDecisions.test.tsx`, `Scheduling.test.tsx`.
- TypeScript `tsc --noEmit` and `git diff --check`: **passed**.

Backend selection (from `backend/`, after setting both URLs to the verified isolated destination):

```sh
../.venv/bin/python -m pytest tests/stale/test_replanning.py \
  tests/stale/test_decisions.py::test_concurrent_review_has_one_winner_and_one_audit \
  tests/stale/test_decisions.py::test_absent_skill_precondition_and_stale_cancellations \
  tests/stale/test_resources.py::test_resource_update_and_departure_share_the_transaction_lock -q
```

The two final compatibility cases were added and executed separately after the 36-case run. Coverage includes successful reassignment/time changes, unchanged preview, no alternatives, all mandatory constraints, authoritative qualification/hour/account changes, source versions, TTL/snapshot changes, forbidden override, started states, history, audit rollback, lost-travel-bridge rollback, concurrent choices/retries, and departure races.

Frontend (from `frontend/`):

```sh
npm test -- src/features/Replanning.test.tsx src/features/StaleDecisions.test.tsx src/features/Scheduling.test.tsx
./node_modules/.bin/tsc --noEmit
```

## Boundaries

This changes one unstarted booking at a time, using the existing two-business-day / 15-minute policy and five-minute proposal TTL. Requirements, checklist and service duration are preserved. A database-wide operational snapshot change may conservatively require recomputing proposals. Already-infeasible adjacent duties can block removal until reviewed; they are not silently replanned. No batch optimization or changes to started work are introduced. Full regression, build and browser acceptance are deferred to combined acceptance after Phase 6.3B.
