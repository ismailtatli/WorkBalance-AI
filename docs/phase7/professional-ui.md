# Phase 7.1B — Professional Turkish UI

Verified on 2026-12-14 in `/Users/ismailtatli/WorkBalance-AI`, starting at
`1fe7c65526021a0e35efd367598b2ab101949e10`.

## Changes

- One presentation layer defines type, spacing, surfaces, teal actions, semantic
  statuses, focus indicators, forms, navigation, tables and dialog chrome.
  Dashboards and analytics use restrained, consistently sized cards.
- Turkish labels and long references wrap safely. Equipment cards adapt to their
  available width; tablet identifiers no longer paint over neighbouring cards.
  Review reasons wrap on desktop. Long qualification/resource review lists have
  a bounded scroll area and sticky headers, preserving access to scheduling.
- Shared table regions expose keyboard scrolling and a Turkish hint only when
  content overflows horizontally or vertically. Mobile visit cards remain intact.
- Mobile navigation contains focus, makes the background inert, supports Escape,
  restores the toggle focus and releases scroll locking on logout/desktop resize.
  Closed mobile navigation is hidden from keyboard and accessibility navigation.
- The existing inline administrator editor has a distinct surface and initial
  field focus. Dialog headers remain visible while long forms scroll; mobile
  controls have larger targets and 16px entry text. Reduced motion is respected.

No API requests, permissions, validation rules, lifecycle transitions, timestamps,
exports, stored text, snapshots or evidence records were changed. TSX changes
outside shared navigation/editor code only replace table presentation wrappers.

## Verification

| Check | Result |
| --- | --- |
| Components, App, UserManagement, Scheduling, Analytics, RequestLifecycle, VisitAttachments, Replanning | **60/60**, 8 files, 2.26 s |
| App + localization/catalog checks after navigation/logout update | **17/17**, 2 files, 932 ms |
| Final component overflow + App focus/logout checks | **8/8**, 2 files, 1.05 s |
| Distinct targeted cases | **72 passed**, 9 files, no unresolved failures |
| Final `npm run build` (`tsc -b && vite build`) | **PASS**, 1,650 modules, Vite 1.11 s |
| Final assets | CSS 60.44 kB (gzip 13.27); JS 354.63 kB (gzip 104.98) |
| `git diff --check` | **PASS** |

An intermediate TypeScript check caught a Playwright-only `exact` option in the
new Testing Library assertion. It was replaced with an anchored name expression;
the final focused tests and build passed. No runtime/test failures remain.

## Rendered inspection and isolation

Used installed Chromium with current Vite source on `127.0.0.1:5174`, explicitly
proxied to host Uvicorn on `127.0.0.1:8001`. The backend was launched directly,
without Compose startup migrations. Before launch its explicit SQLAlchemy URL
and a read-only identity query established:

- Container `workbalance-ai-test-db-1`, ID
  `ebc40964d8a6852f5ca6fa01c64c4025d52c713cd35c0d3139e13263c7570d2b`;
  PGDATA is tmpfs, mapped `127.0.0.1:5434 → 5432`.
- Database `workbalance_test`, user `workbalance`, PostgreSQL system identifier
  `7718782765317279779`, Alembic `e64a1b7c903d`.
- Connection target `postgresql+psycopg://workbalance:<test-secret>@127.0.0.1:5434/workbalance_test`.

Inspected all four synthetic roles at 1440×1000 and 390×844, including populated
manager review, visit/evidence permissions, existing analytics snapshot, customer
intake and administrator editor. Additional catalog, skills, availability,
booking and report-access screens were inspected at 1440/768/360px widths.
Keyboard menu/Escape/logout and dialog scrolling were exercised without saving
forms, changing bookings, uploading evidence or generating reports.

The main visual pass recorded 26 views; supplemental layout inspection recorded
21, followed by 6 checks of corrected machine/availability layouts. Each group
reported **0 document horizontal overflows and 0 page JavaScript errors**. Wide
operational tables intentionally scroll within their own regions. Captures and
measurement JSON remain outside Git in `/tmp/workbalance-phase71b.AApRlI/`;
initial loading captures were superseded by populated/corrected views.

Only synthetic authentication sessions and normal report-access audit events
were written by viewing the disposable test environment. No application database
was connected, and no schema, fixtures, Docker services or volumes were changed.
The two temporary host preview processes were stopped after inspection. Main
and the Midterm tag still resolve to `bc34ab416e96f03b49edbd14c30f31671d9561a9`.

## Limits

This was guided Chromium inspection, not full E2E acceptance or a screen-reader
certification. Firefox/WebKit, native mobile devices and actual evidence uploads
were not exercised. The baseline technician account had no assigned visits;
its empty state was inspected, with populated visit/review behavior covered by
focused frontend tests and the manager preview. Native date/file pickers follow
the browser/OS locale. Original English proper names/free text in synthetic or
historical records remain unchanged. Full regression/E2E belongs to Phase 7.2.
