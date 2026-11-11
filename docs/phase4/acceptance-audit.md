# Phase 4 — Full System Acceptance & Reliability Audit

Evidence date: 11 November 2026. Scope: existing Phase 1–3 implementation and evidence corrections. Local acceptance is supported by the executed checks below; production acceptance remains blocked by the listed P1 gaps. No architecture, formula, state-machine, schema, dependency, or product feature changes were made.

## Executed evidence

| Check | Observed result |
| --- | --- |
| Focused backend acceptance | 16 passed |
| Focused acceptance + dispatch + visits, before the last three acceptance additions | 50 passed |
| Focused browser role/navigation and outage recovery | 10 passed: 5 desktop, 5 mobile |
| One complete backend regression | 96 passed in 53.08 seconds |
| Frontend Vitest / TypeScript + Vite production build | 12 passed / build passed |
| Final complete browser regression | 24 passed: 12 desktop, 12 mobile (1.1 minutes) |
| Deployed Docker React/API smoke after restart | 4 roles passed; login, visible workspace, PostgreSQL health, logout invalidation, no observed JavaScript errors |
| Application Alembic current / model drift | `4977dcf39129` head / no new upgrade operations |
| Full Compose database/backend/frontend restart | Services recovered; all 29 business-table counts and SHA-256 fingerprints identical |
| Complete Phase 3 seed rerun twice, isolated PostgreSQL | Every business row fingerprint unchanged, including passwords, reviews, events and snapshots |

Sources: [runtime before](runtime-before.json), [runtime after](runtime-after.json), [deployed smoke](runtime-smoke.json), `backend/tests/test_acceptance.py`, existing workflow/dispatch/visit/reporting/benchmark suites, and `frontend/e2e/acceptance.spec.ts`. Restart fingerprints intentionally exclude ephemeral sessions and sign-in throttle records. The existing application retained 14 requests, 13 orders, 13 bookings, 13 visits, 55 service events and one report snapshot across the controlled restart. No application reset or destructive seed was executed. Existing test-only reset guards restrict truncation to the separate PostgreSQL `_test` database; benchmarks use `_benchmark`.

## Verified behavior

- All four roles: actual API access boundaries and authorized React menus. Customer direct-object isolation, technician visit ownership, manager report team scope, and explicit administrator reporting grants/revocation are checked. Administrator catalog access does not confer private report access.
- A new acceptance test traverses the real API/database from customer request through manager acceptance, hold/resume, CP-SAT booking, technician execution, returned correction, verified unresolved outcome, follow-up booking under the original order, resolved closure, customer feedback, analytics snapshot and frozen evidence. It checks both visit/booking ids, the original order id, submission-event linkage and a 1/2 resolution contribution. Two visits remain insufficient evidence for a published rate; one feedback response remains insufficient for a rating.
- Existing suites verify terminal rejection/cancellation, atomic order/booking/visit cancellation, invalid transitions, mandatory checklists, correction/resubmission and append-only history. `ON_HOLD` is intentionally limited to the original manual open/hold/cancel contract; scheduled work cannot bypass lifecycle endpoints or be held through the legacy patch route. No business-rule changes were inferred.
- Skills, level, certificate presence/expiry, manager verification, activity, service region, machine activity, leave, working hours, availability, half-open conflicts, directed previous/next travel, missing travel and timezone requirements are exercised. New DST tests reject nonexistent and ambiguous shift boundaries. Holiday/night-shift support is absent, not claimed as passed.
- Real CP-SAT optimum and zero-budget `UNKNOWN` fallback, independent validator rejection, changed-input snapshot freshness, safe overrides and four-way booking retries are tested. Concurrent competing proposals and concurrent direct SQL overlaps cannot commit two assignments. `FEASIBLE`/`INFEASIBLE` handling is tested by explicit solver-result injection, not claimed as naturally observed outcomes. The benchmark regression checks 24 isolated measured rows, repeatability and zero independently detected hard-constraint violations.
- Reports: exact descriptive formulas/denominators, exclusion of unverified records, missing/insufficient evidence, matching authenticated events, immutable evidence revisions, feedback ownership/idempotency, formula-version isolation and current read/evidence/export permissions. Existing October fixtures remain 6 visits, 4/6 resolution, 4/5 arrival adherence, 6/6 documentation, 10/12 checklist items and 13/3 feedback points per response.
- Browser workflows exercise catalog creation, request/review/hold, dispatch/booking, technician submission, verification/follow-up, reports/evidence/export and grant revocation. New smoke visits every authorized menu on desktop and mobile, checks page overflow and observed API/JavaScript errors, and exercises loading → injected HTTP 503 → visible error → refresh recovery → empty search. The 503 is a UI fault-injection check, not a PostgreSQL outage simulation. Existing layout/focus tests cover keyboard containment, Escape, focus restoration and scrollable dialogs; no full WCAG certification or browser-matrix claim is made.
- Security checks cover Argon2id, hashed opaque sessions, expiry/logout, CSRF/origin rejection and database-backed login throttling. The deployed frontend exposes CSP; API replies use `no-store`; session cookies are HttpOnly/SameSite Lax. Secure cookies are false on the intentional local HTTP deployment.

## Fixed P1

**Leave could invalidate already-confirmed travel.** Both inbound-only and outbound-only leave probes returned 201 despite a committed travel duty. The existing leave admission guard now checks the committed service interval plus directed travel from/to adjacent assignments or base, under the existing scheduling lock. It rejects overlap with 409 and leaves the booking intact. Exact adjacent leave remains permitted. Missing travel/working-hours data fails closed with a review message. No automatic reassignment or cancellation was added.

## Remaining gaps, in priority order

| Priority | Finding and boundary |
| --- | --- |
| P0 | None observed within this audit's tested local scope. This is not a production-security certification. |
| P1 — operational policy decision | Changing a technician's skill to unverified level 1 after booking still permits that assigned visit to enter `TRAVELING`. The new test explicitly records this existing manual-review policy; it is not counted as automatic eligibility protection. Profile/skill/location/matrix changes do not continuously revalidate or flag affected confirmed assignments. Decide the review/stop/reassignment policy before production; no background rescheduling feature was developed. |
| P1 — deployment security | Current Compose is explicitly local: HTTP, hard-coded `COOKIE_SECURE=false`, development/demo credentials, one database account for migrations and runtime, default root container execution, and no restart policy. Runtime inspection confirmed `workbalance` is a PostgreSQL superuser and all three application containers use `restart=no` with no configured container user. Production TLS, secure-cookie configuration, managed secrets/non-demo provisioning and least-privilege deployment remain unverified/unconfigured in this repository. |
| P1 — recovery | A persistent volume survived restart; that is not a backup. No scheduled off-host backups, retention/encryption configuration or restore-drill evidence is provided by this repository. No restore acceptance is claimed. |
| P1 — operations | Health endpoints and container health checks exist; central metrics, error/latency alerting, resource-change alerts and an incident process are not configured here. Fleet-scale load/availability is unverified. |
| P2 — field evidence | Text evidence is supported; binary file upload, storage, attachment access control and file validation are absent. Not implemented during this audit. |
| P2 — calendar/planning scope | No holidays, overnight shifts or continuous rescheduling. The existing two-weekday, 15-minute, ten-order policy and conservative global lock remain. Operational lists have MVP limits, including 500 visits and 100 run summaries; large-data completeness is not accepted by these small-fixture tests. |
| P2 — UI error semantics | Static inspection: ReportAccess also shows “Permission required” for transport/server errors; CustomerFeedback can show an empty-history message alongside a fetch error. Session-expiry errors do not centrally redirect the workspace to sign-in. Existing error messages prevent silent success, but these recovery/empty-state distinctions need a separate scoped correction. They were not changed under the P0/P1-only rule. |

Phase 4 ends with this audit. No subsequent phase or production-readiness feature work was started.
