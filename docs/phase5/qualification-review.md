# Phase 5.1 qualification changes

Skill and certificate changes are authoritative. Administrators and service
managers can record a downgrade, remove verification or certification, or shorten
validity even when confirmed bookings exist. The existing scheduling advisory lock
serializes the change, affected-booking detection, audit evidence and service
events in one transaction. Failure rolls back the entire transaction.

`GET /api/scheduling/qualification-attention` is restricted to those same roles.
It computes qualification failures for confirmed scheduled, traveling and on-site
visits, including overdue scheduled visits. The scheduling UI displays these
bookings independently of open-order scheduling exceptions and links to existing
visit review/cancellation controls. Renewal removes resolved warnings on refresh.
No booking, assignment or lifecycle state changes automatically.

Before scheduled visits transition to traveling, the assigned technician must pass
the shared qualification predicate against current records. Failure returns HTTP
409 with `QUALIFICATIONS_CHANGED`, individual reasons, booking ID and the required
qualification end. This check does not apply new-booking slot or conflict rules.

Both review and departure use:

```
required_until = max(booked_end, checked_at + booked_service_duration)
```

A certificate expiring exactly at `required_until` is valid. A delayed departure
therefore requires enough remaining validity for the full booked service duration,
even after the original appointment has ended. Appointment timestamps are retained.
The duration does not include additional travel time or predict actual completion.

Qualification updates retain before/after values and affected booking reasons in
append-only audit history. Visits gain append-only change/resolution events;
successful departures retain qualification and requirement evidence. Existing
dispatch snapshots, submitted reports and verified evidence are not rewritten.

Already-started visits remain visible for review while traveling or on site;
revocation does not interrupt arrival, submission or independent verification.
Submitted, returned, cancelled and verified visits are excluded from current
qualification attention. Managers handle any operational intervention explicitly.

The list updates when fetched/refreshed, including expiry caused solely by passage
of time. There is no background notification or automatic rescheduling. The MVP
list is unpaginated and shares the existing global scheduling lock.

Verification uses only the isolated PostgreSQL test database. No application data,
schema migrations, seeds, Docker volumes or Midterm tag need to change.

## Verification results

- Targeted backend: `pytest -q --tb=short tests/test_qualification_changes.py tests/test_acceptance.py::test_authoritative_revocation_requires_review_and_blocks_departure`
  — 29 passed in 16.71 seconds.
- Targeted frontend: `npm test -- src/features/Scheduling.test.tsx`
  — 3 passed.
- Final backend: `pytest -q --tb=short -x --ignore=tests/test_benchmark.py -p no:cacheprovider`
  — 126 passed, 3 dependency deprecation warnings, in 82.29 seconds. Ran using
  the existing backend Docker image with current source mounted read-only and
  `--network container:workbalance-ai-test-db-1`; the database URL explicitly
  selected `workbalance_test`. Host runs were interrupted/blocked by TCP connection
  failures while PostgreSQL remained healthy. Benchmark tests were excluded
  because they require a different database.
- Final frontend: `npm run build && npm test`
  — production build succeeded; 14 tests passed across 5 files.

Browser E2E and benchmark suites were not run. Only the test database service was
started; the temporary test runner was removed on completion.
