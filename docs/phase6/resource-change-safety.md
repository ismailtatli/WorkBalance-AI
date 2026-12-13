# Phase 6.1B — resource change safety

Base: `cbc13f5`, branch `phase6/stale-decision-protection`.

Technician profile edits (including working hours/base/timezone), site location
edits and directed matrix publication remain authoritative. They are saved even
when existing confirmed bookings become infeasible. No booking is silently moved,
cancelled, reassigned or deleted.

## Transaction and review behavior

The existing scheduling advisory lock covers before/after feasibility reads, the
resource write, its audit record and per-visit change/clearance events in one
transaction. Profile/site edits retain Phase 6.1A If-Match checks. Travel matrices
remain immutable publications: concurrent publications are serialized, both are
retained, and each audit records the preceding and new matrix. An event-write
failure rolls back the resource change, its version and its audit records.

The existing `/api/scheduling/qualification-attention` manager/administrator API
now includes resource feasibility as well as qualifications. The same panel shows
Turkish explanations for current failures and clears restored bookings on refresh.
Only confirmed SCHEDULED/TRAVELING/ON_SITE visits are reviewed; submitted, returned,
cancelled and verified evidence is not retrospectively reclassified. Resource
responses/audits expose newly changed failure sets and cleared booking IDs. Cases
already failing for unchanged reasons remain in the computed list without duplicate
resource-change events. Skill changes use the same combined review predicate.

## Committed-booking predicate

`booking_feasibility()` is shared by manager review and SCHEDULED → TRAVELING.
It does **not** call `slot_reasons()` or full new-booking validation. In particular,
it excludes the booking itself from conflicts and does not require an already
scheduled order to be dispatchable or inside today's new-planning horizon.

Checks cover the technician's current local working interval, current directed
inbound/outbound estimates, preceding/following commitments, service overlap,
explicit availability and leave across service plus travel, and current mandatory
qualifications. Missing travel data fails closed. Site edits are checked across
active bookings, including neighbors at other sites: a changed destination may
invalidate the preceding booking's outbound travel.

Booking times and planned location codes are preserved. For unstarted visits,
safety projection uses:

```
service_start = max(booked_start, checked_at + current_inbound_travel)
service_end = service_start + booked_service_duration
```

Working hours, availability, leave, conflicts and certificate validity use this
projected interval; certificate equality at service end remains valid. Projection
is a safety calculation, not an appointment reschedule. This does not add a new
appointment-window or planning-horizon admission rule to existing bookings.

Active neighbors use their current service-site location. Completed/returned/
submitted neighbors use location frozen in their departure event, falling back to
the original booking location for legacy events. Successful departures freeze
location, matrix/version, directed minutes, shift bounds, projected service times
and resource versions alongside existing qualification evidence. Later edits do
not rewrite that evidence. Leave admission also uses effective locations so it
continues protecting the service-and-travel interval after a site move.

Ineligible departures return HTTP 409 with machine-readable reasons and a Turkish
message. The UI preserves the visit state/form and displays the explanation.
Started visits remain available for arrival, evidence submission and independent
review; resource changes do not trap or erase their evidence.

## Verification and migration boundary

No new migration or model column is required. The existing Phase 6.1A head remains
`82d15a1e61a0`; it was initialized only in a new disposable
`workbalance_phase61b_test` database on the verified existing test-db server
(`ebc40964d8a6852f5ca6fa01c64c4025d52c713cd35c0d3139e13263c7570d2b`,
`127.0.0.1:5434`, PostgreSQL system ID `7718782765317279779`). Fixtures add unique
synthetic cases and do not truncate, reset or reseed existing databases.

With `TEST_DATABASE_URL` and `DATABASE_URL` explicitly selecting
`postgresql+psycopg://workbalance:isolated-test-only@127.0.0.1:5434/workbalance_phase61b_test`:

- `cd backend && ../.venv/bin/python -m pytest -q --tb=short tests/stale`
  — **41 passed in 94.06 seconds**: 19 stale-decision and 22 resource-safety cases.
- `cd frontend && npm test -- src/features/Scheduling.test.tsx src/features/StaleDecisions.test.tsx`
  — **11 passed across 2 files**.

Coverage includes affected/unaffected bookings, safe and unsafe site moves,
cross-site neighbors and directed asymmetry, availability/leave after increased
travel, delayed departure, six certificate-boundary cases, restoration, frozen
completed history, RBAC, stale headers, rollback, both update/departure lock
orderings and concurrent immutable matrix publications with an audit chain.
Frontend checks cover Turkish review/history/conflict text, unchanged visit state
on HTTP 409, review controls and clearance on refresh.

## Remaining limits

The list refreshes on demand; no background notification or automatic replanning
is introduced. The global lock and full active-booking scan retain MVP scale limits.
Travel and neighbor intervals are planned estimates, not live position/actual
overrun tracking. Managers coordinate changes to already-started visits manually.
Existing holiday/night-shift exclusions remain. Full regression, browser E2E and
builds were not run; only targeted backend/frontend checks were authorized here.
The existing E2E assertion was aligned with the Turkish conflict message but not
executed. Application deployment still requires separate approval for the prior
Phase 6.1A migration; it was not applied to the application database.
