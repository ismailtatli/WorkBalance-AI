# Phase 6.3B — overnight shifts and holiday scheduling

Base: `4433244`, branch `phase6.2/administrator-users`. Interrupted work was resumed in `/Users/ismailtatli/WorkBalance-AI`; existing changes were retained.

## Behavior

- A weekly shift belongs to its starting local date. A closing time earlier than opening ends on the following date; equal times are invalid. Weekly overlaps, including Sunday/Monday wrap, are rejected. Runtime lookup checks the current and preceding local date and fails closed for overlapping legacy shifts.
- Nonexistent or ambiguous shift-boundary wall times remain invalid. Shifts spanning DST transitions use their actual UTC elapsed duration. Slot enumeration projects actual shift intervals into site-local dates, including the final DST fix for different technician/site timezones. Travel compatibility uses the shared shift rather than comparing calendar dates.
- The horizon still counts two weekdays, now excluding configured holidays. Holiday dates inside those temporal bounds can be considered only with explicit work authorization. A qualifying shift's remaining overnight portion stays in the same shift; no additional independent business day is opened. Slots retain 15-minute granularity.
- The organization holiday calendar starts empty and is explicitly configured; no public-holiday data is imported. Holiday work requires the technician's explicit date approval, weekly working interval, and availability covering service and travel. Every holiday civil date touched by actual duty in either the site or technician timezone needs approval. Approval alone creates neither a shift nor availability. Half-open interval boundaries are preserved.
- Dispatch enumeration, CP-SAT compatibility, independent booking validation, leave protection, departure guards and safe replanning use the same calendar/shift rules. Certification still covers the full service end, including delayed overnight starts. An unapproved holiday receives an explicit exclusion reason.
- Calendar/profile updates retain authoritative changes and audit them, flag affected confirmations for existing Manager review, and preserve bookings/history. Stale versions conflict under the shared scheduling lock. Calendar and permission changes also invalidate unused dispatch/replanning snapshots.
- Departure evidence records calendar version, configured dates, explicit approvals and actual shift boundaries. Later calendar edits do not rewrite that evidence.

## Manager UI

The availability screen includes a Turkish holiday-calendar editor. Technician profiles expose overnight weekly hours and explicit holiday-work dates. Availability/leave forms explain next-day end dates. Current holiday lists and approvals are versioned; stale edits are preserved until explicit refresh. Replanning options and visit times show UTC offsets so repeated DST local times remain distinguishable.

## Migration and compatibility

Migration `d8e71c4a902f` follows `c4a28f9d6e12`. It adds `technician_profiles.holiday_work_dates` with an empty-list default, a singleton versioned `scheduling_calendar`, its initially empty holiday list and the existing version-increment trigger. No existing booking/event is rewritten or deleted. Downgrade refuses to remove configured holiday data; no downgrade was run.

Older profile clients that omit the new approval field preserve existing approvals. With no configured holidays, ordinary daytime eligibility retains the existing behavior. Policy version becomes `dispatch-v2.2-overnight-holidays-15min-2businessdays`; older unapplied proposals become stale, while confirmed and historical bookings remain intact.

## Targeted verification

Container and host connections verified the same disposable WorkBalance `test-db`:
`ebc40964d8a6852f5ca6fa01c64c4025d52c713cd35c0d3139e13263c7570d2b`, tmpfs PGDATA, `127.0.0.1:5434`, PostgreSQL system identifier `7718782765317279779`. Only `workbalance_calendar_test` was used for this verification. Both database URL variables explicitly selected it; the optional identifier assertion was also supplied. Current migration: `d8e71c4a902f`.

The migration fixture can create a legacy profile, confirmed booking and service event under the preceding schema, then verify preservation after upgrading. Fixtures remain additive, with no database reset, truncation or demo reseeding. Application databases, persistent volumes, main and Midterm tag were not modified. No other repository was accessed during completion.

Final completion results:

| Check | Result |
| --- | --- |
| Affected calendar/DST boundaries first (`-k 'dst or midnight or overlapping or touching'`) | **12 passed, 17 deselected** |
| `tests/stale/test_calendar.py` + `tests/stale/test_replanning.py` | **63 passed** (29 calendar + 34 replanning), 80.98 s |
| Targeted frontend, five files | **34 passed** |
| TypeScript `tsc --noEmit` | **PASS** |
| Alembic consistency | **No new upgrade operations detected** |
| `git diff --check` | **PASS** |

Frontend files: `HolidayCalendar.test.tsx`, `Replanning.test.tsx`, `StaleDecisions.test.tsx`, `Scheduling.test.tsx`, `fieldTime.test.tsx`. Backend coverage includes migration preservation, midnight/DST/date-line projection, weekly overlaps, holiday authorization and restoration, frozen evidence, leave/travel, unavailable staff, certificate boundaries, concurrent calendar edits/bookings, ordinary dispatch and safe-replanning rollback/idempotency.

No further implementation changes were needed during completion; the preserved final DST fix passed. Full regression, production build and E2E remain deferred to Phase 6.3 acceptance. Application migration/deployment remains unapplied and requires separate authorization. The calendar is organization-wide, explicitly maintained, and retains the existing one start/end pair per weekday.
