# Phase 1 verification evidence

Date: 11 November 2026. Results describe executed checks against the implemented application, not planned capabilities.

| Check | Observed result |
| --- | --- |
| Frontend TypeScript and Vite production build | Passed |
| Frontend Vitest suite | 2 passed |
| PostgreSQL backend integration suite, local Python | 24 passed |
| PostgreSQL backend integration suite, Docker / Python 3.12 | 24 passed |
| Playwright, desktop 1440×900 | 2 passed |
| Playwright, mobile 390×844 | 2 passed |
| Docker Compose frontend/backend image builds | Passed |
| Initial Alembic upgrade on application PostgreSQL | Passed |
| Alembic downgrade to base and upgrade to head, isolated PostgreSQL | Passed |
| Alembic model/schema drift check | No new upgrade operations detected |
| Running Docker frontend HTTP response | HTTP 200 |
| Running Docker API database health | `status: ok` |
| Frontend dependency audit after updates | 0 reported vulnerabilities |

The browser suite uses a real FastAPI server and the isolated PostgreSQL database. It creates a machine-specific request as a customer, signs in as a manager, accepts the request with a distinct priority, changes its linked work order to on hold, and checks the audit timeline. It also creates a customer, facility, machine model, installed machine, and published template through the administrator UI. Both scenarios execute on desktop and mobile.

Backend integration coverage includes:

- Customer list and direct-object isolation for machines, requests, templates, sites, customer records, and dashboard totals.
- Rejection of request creation against another customer's machine, a missing/wrong-model/retired/old template, and invalid dynamic assessment answers.
- Role restrictions for administrator, manager, customer, and technician actions.
- Repeated and four-way concurrent acceptance producing exactly one order and one acceptance event.
- Customer urgency remaining separate from manager priority.
- Terminal rejection, permitted order transitions, terminal cancellation, and consistent transactional audit entries.
- Template version snapshots remaining unchanged after publication of a new version.
- Database constraints rejecting cross-customer site relationships and duplicate work orders.
- Argon2id password hashes, hashed session storage, CSRF/origin checks, logout, expiration, and login throttling.
- Repeatable synthetic seed with no duplicate users/requests/audit events and no bookings or visits.
- Dashboard counts changing after a request is actually persisted.

Initial setup checks caught a missing TypeScript Node type definition, an old Playwright runner that stalled on Node 24, and ambiguous implicit labels in administrator select fields. These were corrected; the results above are from successful subsequent runs. The browser suite runs sequentially with the backend suite because both use the same disposable test database. Dependency audit results are point-in-time checks, not a claim that the application has undergone a full security assessment.

Phase 1 evidence supports the authenticated request/review/work-order foundation only. It does not demonstrate automatic dispatch, safe scheduling, completed service visits, optimization, or AI-generated analytics.

The Docker/Python 3.12 test run reported one upstream Starlette/AnyIO deprecation warning about `BlockingPortal`; all 24 assertions passed. No application test failures remained in the final runs.

## Phase 2 — implemented vertical flow

Date: 11 November 2026. The final sequential regression preserved the original Phase 1 tests and added real dispatch, booking, and service execution coverage.

| Executed check | Result |
| --- | --- |
| PostgreSQL backend regression | **61 passed** (24 original Phase 1 + 37 Phase 2) |
| Frontend Vitest | **4 passed** |
| TypeScript + Vite production build | **Passed** |
| Playwright desktop 1440×900 | **3 passed** |
| Playwright mobile 390×844 | **3 passed** |
| Alembic model/schema check | No new upgrade operations detected |
| Docker frontend/backend builds and startup | Passed |

Phase 2 migration `6c847f716263` extends the existing schema without deleting Phase 1 data. It adds skill requirements, schedules/leave, versioned matrices, dispatch evidence, booking/visit state, GiST interval exclusion, one-confirmed-booking-per-order protection, and database-enforced append-only history.

The new browser scenario executes real APIs against isolated PostgreSQL: customer request → manager acceptance → planning saved through the UI → CP-SAT and automatic booking with no second booking approval → assigned technician travel/on-site/report → manager verification. Desktop additionally verifies an unresolved report, a second booking under the original order, a resolved follow-up, and final closure. Mobile executes the resolved closure path. The existing customer/manager and administrator browser scenarios still pass.

Real backend tests cover missing/expired/unverified certificates and skills, insufficient competency, leave, availability, booking conflicts, directed previous/next travel feasibility, missing travel data, half-open intervals, aware timestamps, stale snapshots, safe and rejected manager selections, technician ownership, invalid visit transitions, unresolved evidence requirements, correction/resubmission, manager-only verification, premature closure rejection, follow-up, cancellation, and append-only event protection. Repeated Phase 2 seeding preserves booking/visit/run counts and generates A/B/C explanations through actual eligibility logic.

Concurrency evidence uses separate connections/transactions against real isolated PostgreSQL: four retries return one candidate booking; competing proposals for different orders commit only one overlapping assignment; concurrent direct SQL inserts are independently rejected by the database exclusion constraint. No mocked database is used as concurrency evidence.

The real solver produces `OPTIMAL` in the normal case and `UNKNOWN` with a zero time budget; the latter takes a deterministic safe fallback. `FEASIBLE` and `INFEASIBLE` response handling are covered by explicit solver-result injection, not claimed as naturally observed scheduling outcomes. A real two-order optimization test improves priority-weighted coverage from **7 (First Feasible)** to **10 (CP-SAT)** by reserving the scarce specialist for the order that requires that competency. All lexicographic stages must be proven before the UI reports an optimum over enumerated options.

Remaining MVP limits: two weekday planning dates, 15-minute slots, at most ten orders per run, conservative global scheduling lock and pairwise travel, synthetic matrix estimates, textual evidence, and explicit manager planning triggers. There is no continuous background scheduler/re-optimization after resource configuration changes, no public-holiday calendar, overnight shifts, GPS/maps integration, binary evidence uploads, or Phase 3 analytics. No such capability is presented as implemented.

## Phase 3 — analytics, product quality, and academic evidence

Evidence date: 11 November 2026. The backend regression was run against isolated PostgreSQL after the targeted report and benchmark tests. Browser QA subsequently found and resolved two UI consistency issues (scope readiness before report generation, and refreshing external visit changes on operational page transitions); frontend tests and the complete browser suite were rerun after those fixes.

| Executed check | Final observed result |
| --- | --- |
| Backend regression, including all Phase 1/2 tests | **77 passed** (61 previous + 14 reporting + 2 benchmark) |
| Frontend Vitest | **9 passed** |
| TypeScript + Vite production build | **Passed** |
| Playwright desktop 1440×900 | **5 passed** |
| Playwright mobile 390×844 | **5 passed** |
| Alembic application revision | `4977dcf39129` (head) |
| Alembic model/schema drift | No new upgrade operations detected |
| Docker builds / application startup | Passed; backend healthy |
| Named benchmark fixtures | 36 measured rows; all fixture/selection repeatability checks true; 0 independent hard-constraint violations |
| Real frontend Pre-Report artifacts | 10 PNGs, dimensions checked: 9 desktop and 1 mobile; English captions and source manifest written |

Reporting tests exercise exact numerators/denominators, authenticated source ids, unverified exclusion, missing/insufficient evidence, unchanged snapshot reuse, new evidence revisions, formula-version rejection/isolation, immutable history, technician ownership, manager team scope, explicit administrator grants, evidence/export flags, revocation, customer isolation, and optional feedback ownership/idempotency. Formula-version isolation uses an explicitly registered test-only definition; only `service-evidence-v1` is published in the application.

The additive synthetic October fixture has six verified visits and one excluded submitted visit for Avery Stone. It produces 4/6 supported resolutions (66.67%), 4/5 arrivals within the appointment window (80%, one missing arrival excluded), 6/6 documented reports (100%), 10/12 recorded checklist items passed (83.33%), and optional authenticated feedback 13/3 (4.33/5). These are deterministic descriptions of synthetic business records, not measurements of real workers or claims of causal ability. The separate limited-evidence subject displays N/A for unsupported rates.

Migration `4977dcf39129` adds reporting teams/access, feedback, immutable report snapshots, and service complexity without deleting prior application records. New manager verifications freeze their source package in append-only ServiceEvents. Historical snapshots retain their original evidence while later authenticated feedback can create a new revision. There is no composite performance score, external LLM, or automatic pay/disciplinary action.

Benchmark artifacts are [benchmark-results.json](benchmarks/benchmark-results.json) and [benchmark-results.csv](benchmarks/benchmark-results.csv). Three fixtures use the same qualifications, directed matrix, availability, reservations, priorities, candidate set, validator, and nominal 2-second budgets across B1–B4, with three repetitions each. Schemas and fixture rows are rolled back in the separate `_benchmark` database. Runtime is measured rather than made deterministic. On `scarce_specialist`, coverage is B1=7, B2=10, B3=7, B4=10; on `travel_and_window` all methods obtain 22; with no valid certificates all obtain 0. These results neither establish general CP-SAT superiority nor statistical significance. Travel is an estimate/proxy and must be interpreted alongside assigned coverage; zero assignments are not 100% window adherence.

The [screenshot manifest](pre-report/screenshots/manifest.json) identifies ten renewed actual running frontend captures and a controlled synthetic walkthrough (request 14, order 13, booking 13, visit 13), completed to manager-verified `CLOSED`. All ten images were recaptured together after the evidence corrections. No static HTML stand-ins, generated illustrations, or image compositing were used. [Figure captions](pre-report/figure-captions.md) explain the implemented feature shown in each image. [Implementation progress](pre-report/implementation-progress.md) separates verified, incompletely verified, and planned capabilities.

Evidence corrections: count/rating labels now describe their metric types without changing report calculations. Dialog headers remain outside keyboard-accessible scrolling content; desktop request/evidence layouts and the mobile report retain their important fields and actions. The manager's create-request action is allowed by the existing `portal` policy and derives the customer from the selected machine. `ON_HOLD` is the documented manual hold: only open/hold/cancel transitions are available here, and held orders are excluded from dispatch. Its previous default selection was replaced with an explicit choice; state rules are unchanged.

Focused checks passed (3 backend policy, 3 presentation/accessibility unit, and 4 desktop/mobile layout checks). One complete regression passed: 80 backend tests, 12 frontend tests, 14 browser tests, and the production build. Visual QA then exposed a missing `/api` prefix on the existing work-order timeline route; the address was corrected and all 3 targeted backend policy/timeline tests passed again. The final real capture completed without visible application errors. PNG dimensions are 1440×900 for nine desktop figures and 390×844 for the technician figure; modal horizontal overflow checks passed and the final figures were visually reviewed. No schema or dependency changes were made.

Limits remain explicit: small synthetic benchmarks, uncalibrated descriptive indicators, target-viewport/browser coverage, legacy provenance caveats, local deployment, and the existing scheduling scope. Production-scale validation, independent security/safety evaluation, GPS/routing extensions, and future features are not claimed.

## Phase 4 — system acceptance and reliability audit

The [acceptance audit](phase4/acceptance-audit.md) records the scoped checks, one fixed P1 travel/leave admission bug, and remaining production P1/P2 gaps. Final executed results: **96 backend**, **12 frontend**, **24 browser** tests passed; production build passed. Four additional deployed Docker role smokes passed. A controlled full application restart preserved counts and SHA-256 fingerprints for all 29 business tables; Alembic remained at `4977dcf39129` with no model/schema drift. Existing application data was not reset. Local acceptance is supported; production acceptance remains conditional on the explicitly listed gaps. Phase 4 stops here.

## Turkish business demo and frontend refresh

Completed 12 November 2026 (Europe/Istanbul). The [demo provenance](demo-data.md) documents ten fictional customer accounts using the requested company names, ten mixed-gender Turkish technician identities, distinct calendars/bases/verified specialties/certificate expiries, ten new Marmara sites and equipment, and the versioned directed matrix. Interface text and technical contracts remain English. No migration or dependency was added; existing lifecycle, CP-SAT, validator and formula rules are unchanged.

Executed: 7 focused backend seed/policy checks; one complete **100-test backend regression** (68.09 seconds); **12 frontend tests**; production build; one complete **26-test browser regression** (13 desktop, 13 mobile). Visual QA subsequently found a clipped dispatch action column and a report screenshot taken while export controls were still loading. The column now wraps within the desktop table, the scrolling region is keyboard accessible, and captures wait for ready exports. Four focused desktop/mobile demo/dispatch checks passed afterward against freshly prepared isolated test data; the final Docker frontend build passed.

On the application database, the original users' password/role/customer links and every original AuditEvent, ServiceEvent, CustomerFeedback and ReportSnapshot matched the pre-seed protected fingerprints. Running the new seed twice produced identical counts/hashes across 29 business tables. No application reset was used. Proof files are in [demo-refresh](demo-refresh/). The original screenshots were renewed and four additional core screens captured: **14 actual frontend PNGs**, with provenance in the [manifest](pre-report/screenshots/manifest.json). The controlled Turkish walkthrough (request 31, work order/booking/visit 20) reached manager-verified `CLOSED`; final static figures use current existing records without another service mutation.

Known limits: immutable legacy evidence retains its source language, and user-authored existing text is preserved rather than automatically translated. Some specialist availability is future-dated; published weekly hours do not bypass explicit availability or eligibility checks. Previously documented Phase 4 production gaps remain outside this data/design update.
