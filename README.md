# WorkBalance AI

Intelligent Field Service Management and AI-Powered Workforce Analytics. Phase 3 adds private, evidence-based technician reports and reproducible experimental validation to verified technician eligibility, CP-SAT dispatch, safe automatic bookings, and manager-verified service visits to the existing PostgreSQL service workflow. All demo organizations, equipment, accounts, and fault reports are synthetic.

## Proje Raporu

[WorkBalance AI proje raporu (PDF)](docs/220303044-ismailtatli-workbalanceai.pdf)

## Run with Docker Compose

Requirements: Docker Engine with Compose. From the repository root:

```sh
cp .env.example .env
docker compose up --build -d
docker compose exec -e DEMO_PASSWORD='Synthetic-Demo-2026!' backend python -m app.seed_demo_tr
```

Open **http://localhost:8080**. The API is at **http://localhost:8000/api/health**, with interactive API documentation at **http://localhost:8000/docs**. PostgreSQL is bound only to loopback on port 5433. Migrations run before the backend starts. The seed is explicit and repeatable; reruns preserve existing records, passwords, and reviews. The unchanged `app.seed` remains the Phase 1 baseline. The opt-in `app.seed_phase2` adds real, independently validated synthetic bookings and visits; it preserves existing reviews and execution records.

Synthetic development accounts share the password supplied on the **first** seed run (`Synthetic-Demo-2026!` in the command above):

| Role | Email |
| --- | --- |
| Administrator | admin@workbalance.test |
| Service manager | manager@workbalance.test |
| TÜPRAŞ synthetic customer | customer@marmara.test |
| Ford Otomotiv synthetic customer | customer@aegean.test |
| Technician A (qualified) | technician@workbalance.test |
| Technician B (insufficient CNC level) | technician.b@workbalance.test |
| Technician C (conflicting assignment) | technician.c@workbalance.test |
| Historical report subject, Marmara team | report.technician@workbalance.test |
| Limited-evidence subject, separate team | coastal.technician@workbalance.test |

The current synthetic portfolio contains the ten requested Turkish company names and ten fictional technicians. New operational sites are in the Marmara region; company names do not identify real facilities or employees. See [demo data and provenance](docs/demo-data.md) for stable accounts, locations and seed safeguards. The original CNC-014 / SR-2026-0118 workflow remains available with its existing ids and service history.

## Local development

Requirements: Python 3.11+ (Python 3.12 recommended; Docker uses Python 3.12), Node.js 22+, Docker Compose. The secure attachment decoder requires this runtime; older decoder installations fail closed. Install dependencies once:

```sh
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
npm --prefix frontend ci
docker compose --profile test --profile benchmark up -d --wait db test-db benchmark-db
```

In one terminal:

```sh
cd backend
../.venv/bin/alembic upgrade head
DEMO_PASSWORD='Synthetic-Demo-2026!' ../.venv/bin/python -m app.seed_demo_tr
../.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

If Docker's backend is already using port 8000, use that backend for the frontend or stop it before starting a local backend. In a second terminal:

```sh
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

Open http://localhost:5173. Vite proxies `/api` to the backend. Use the same hostname throughout a session. Local Python commands use the defaults in `app/db.py`; export `DATABASE_URL` if using a custom database password. Docker Compose reads `.env` automatically; Python does not.

## Verification

Tests use a **separate PostgreSQL database**, `workbalance_test`, on port 5434 with ephemeral storage. Test code refuses non-PostgreSQL URLs and database names that do not end in `_test`. It truncates only that isolated database. Never point `TEST_DATABASE_URL` at data you want to keep. Run backend and browser suites sequentially because they share the isolated test database.

```sh
docker compose --profile test --profile benchmark up -d --wait test-db benchmark-db
cd backend
../.venv/bin/python -m pytest -q
../.venv/bin/alembic check
cd ../frontend
npm run build
npm test
npx playwright install chromium
cd ../backend
PYTHONPATH=. ../.venv/bin/python tests/prepare_e2e.py
cd ../frontend
npm run test:e2e
```

Playwright launches its own backend on port 8001 and Vite on port 5174, connects to the isolated PostgreSQL instance, and tests desktop (1440×900) and mobile browser workflows. Browser data does not touch the application database. `make test` runs these suites in sequence after local dependencies and the browser are installed.

To test against PostgreSQL entirely inside Docker:

```sh
docker compose --profile test --profile benchmark up -d --wait test-db benchmark-db
docker compose run --rm -e TEST_DATABASE_URL=postgresql+psycopg://workbalance:isolated-test-only@test-db:5432/workbalance_test -e BENCHMARK_DATABASE_URL=postgresql+psycopg://workbalance:benchmark-only@benchmark-db:5432/workbalance_benchmark backend python -m pytest -q
```

To create a future migration after changing models:

```sh
cd backend
../.venv/bin/alembic revision --autogenerate -m 'Describe the change'
# Review the generated migration before applying it.
../.venv/bin/alembic upgrade head
```

`docker compose --profile test --profile benchmark down` stops the application without deleting the persistent application database volume.

## Implemented scope

- React/TypeScript/Vite frontend, FastAPI/Pydantic/SQLAlchemy backend, PostgreSQL, reviewed Alembic initial migration, Docker Compose.
- Argon2id password verification, opaque database-backed sessions, HttpOnly session cookies, eight-hour expiration, logout invalidation, CSRF token validation, origin checking, and database-backed email/IP sign-in throttling.
- Backend role restrictions and customer ownership checks for both list and direct-object access. Technician role does not imply verified skills or dispatch eligibility.
- Administrator creation and editing of customers, facilities, models, and installed-machine metadata; activation/deactivation of machines; publication and retirement of model-specific template versions. Customer/site/model ownership links are immutable through update endpoints. No destructive catalog deletion is exposed.
- Dynamic request validation against the current active model-specific template. Requests preserve an immutable submitted template snapshot and typed answers.
- Manager acceptance/rejection with separate operational priority and review reason. A row lock and `work_orders.request_id UNIQUE` make acceptance safe under retries and concurrent calls.
- Work orders progress through `OPEN → SCHEDULED → IN_SERVICE → AWAITING_REVIEW → CLOSED`, with guarded `ON_HOLD`, `FOLLOW_UP_REQUIRED`, and `CANCELLED` alternatives. The original Phase 1 patch contract remains restricted; scheduled orders use lifecycle-specific endpoints.
- Customer portal, manager dashboard, work order register, administrator catalog, searchable request queue, and per-request audit timeline. Dashboard totals come from database queries.

## Phase 2 dispatch and service execution

- Configure technician profiles, model-specific skill levels, manager verification, certificate expiry, service regions, weekly work hours, explicit availability, and leave. Technician role alone never grants machine competence.
- Each accepted work order receives mandatory model-specific skill requirements. A conservative default requires level 3, manager verification, and a valid certificate. Planning can strengthen these requirements, but cannot weaken them.
- In **Intelligent dispatch**, confirm the customer appointment window and duration with **Plan & auto-dispatch**. Saving automatically runs CP-SAT and commits a safe booking without another approval click. Orders with missing/infeasible input retain a reason-coded scheduling exception. The exception screen is the manager-review queue; it does not fabricate a reservation.
- The two-business-day policy uses today (if a weekday) and the next weekday, 15-minute start slots, IANA timezones, UTC persistence, and half-open intervals. Bookable availability and leave apply to both service and its estimated travel. Overnight shifts and a public-holiday calendar are not implemented.
- Travel comes exclusively from an immutable, versioned, directed synthetic matrix. Inbound travel from the previous assignment/base and outbound travel to the next assignment/base must fit. Missing or invalid directions reject the candidate. No GPS or measured-driving-time claim is made.
- B1 First Feasible, B2 Nearest Eligible, B3 Earliest Feasible, and B4 CP-SAT share feasibility rules. CP-SAT lexicographically maximizes priority-weighted coverage, minimizes estimated inbound/outbound travel plus existing daily service workload, then fixes choices in canonical order for deterministic ties. A global optimum is claimed only when all stages are proven optimal over the enumerated candidate set. The solver time budget is shared across stages. Unproven/unknown outcomes use a deterministic, independently validated B3 fallback and retain the actual CP-SAT statuses.
- Dispatch runs store canonical input snapshots/SHA-256, policy version, stage statuses, comparisons, selected option ids, and candidate exclusion reasons. A proposal is not a reservation. The booking transaction checks five-minute snapshot freshness and every current constraint again. Retries return the original booking. A transaction-scoped advisory lock serializes scheduling mutations; PostgreSQL GiST exclusion and a partial unique order index provide additional conflict protection. Manager selections require a reason and the same validator.
- Technician **My schedule** exposes only assigned visits. States are `SCHEDULED → TRAVELING → ON_SITE → SUBMITTED → VERIFIED`, with guarded correction and cancellation paths. Submissions require notes and checklist results; unresolved outcomes also require a supported reason and textual diagnostic evidence.
- **Visit verification** lets managers return corrections or verify outcomes. Resolved, verified work closes only with all required checks passed. Unresolved work schedules a new booking/visit under the original work order. Service history and audit events are append-only, including at the database level.

The opt-in synthetic CNC-014 scenario books Technician A, excludes the nearer B for insufficient competency, and excludes C for a separate validated CNC-015 booking conflict. These explanations come from backend eligibility calculations. Dates use the current two-day planning horizon when the scenario is first prepared; repeat seed runs preserve existing booking and service history.

New API groups: `/api/technicians`, `/api/skills`, `/api/sites/{id}/location`, `/api/travel-matrices`, `/api/scheduling/orders`, `/api/work-orders/{id}/planning`, `/api/dispatch/runs`, `/api/dispatch/candidates/{id}/override`, and `/api/visits`. Interactive request schemas remain available at `/docs`. Migration `6c847f716263` adds Phase 2 without deleting Phase 1 rows. Downgrade refuses to discard populated dispatch/booking/event history.

## Private evidence reports and academic evidence

Open **Technician analytics** as the manager and select **Elif Demir**, reporting period **2026-10-01 → 2026-11-01 (exclusive, UTC)**. `elif.demir@workbalance.test` sees only this subject's own Turkish-business-data report. The older `report.technician@workbalance.test` account retains its original immutable historical evidence under the current fictional name Zeynep Şahin. `coastal.technician@workbalance.test` demonstrates insufficient evidence and a separate team. The default administrator can manage report access but has no implicit permission to read private reports. **Report access** assigns manager teams and explicit administrator read/evidence/export grants; each access is audited.

The additive Phase 3 seed preserves existing operations and imports explicitly synthetic October business history. It does not treat software test results or benchmark results as service records. Six verified visits support descriptive formulas; one submitted visit is excluded, one verified visit intentionally lacks arrival evidence, and three authenticated feedback records are optional. Historic fixtures are not claims about real-world service performance.

Formula `service-evidence-v1` exposes each numerator, denominator, unit, reporting period, sources, exclusions, context, and missing-data status. Rates require at least three supporting visits; feedback requires three responses. Missing/insufficient evidence is N/A. The checklist indicator summarizes recorded checklist results, not an independent safety inspection. Unresolved outcomes retain parts/access/complexity context. There is no overall technician score, automatic pay/disciplinary decision, or external LLM integration.

ReportSnapshot is linked to subject, period, formula version, evidence hash, and revision. Repeated identical evidence reuses the snapshot; new evidence, including later optional feedback for visits in the period, produces a new immutable revision. Frozen evidence and JSON/CSV exports enforce current reporting permissions. Migration `4977dcf39129` adds reporting/access/feedback structures without deleting prior rows; database triggers protect report and feedback history.

Run reproducible B1–B4 comparisons in a separate database:

```sh
make benchmark
```

Outputs: `docs/benchmarks/benchmark-results.json` and `.csv`. Each run uses transaction-local schemas in `workbalance_benchmark`; fixture state is rolled back. Semantic selections/hashes can repeat, while measured wall-clock times naturally vary. Nominal budgets, actual time, fallback status, weighted coverage, estimated travel proxy, window feasibility, and independent validation violations are recorded. The scarce-specialist 7→10 example is scenario-specific, not a general superiority or statistical-significance claim.

After the application and seed are running, capture actual frontend screens:

```sh
make evidence
```

The Playwright command captures desktop 1440×900 and mobile 390×844 images in `docs/pre-report/screenshots/`, writes a provenance manifest, and generates English figure captions. It creates one controlled synthetic demonstration request through the real UI/API, books it, and completes its verified service lifecycle. It does not reset existing data. See `docs/pre-report/implementation-progress.md` for implemented/verified, partially verified, and planned categories.

## Deployment limits and remaining scope

This is a local development foundation. Production deployment needs a separate environment configuration: HTTPS and `COOKIE_SECURE=true`, exact allowed origins, managed secrets, backups, monitoring, and non-demo user provisioning. Compose credentials and synthetic accounts are only for local development. The API uses same-origin access through Nginx/Vite and does not enable cross-origin browser credentials. Application audit records are append-only through the API; a separate database operator still has database-level access.

Dispatch operates in explicit batches of at most ten orders. The global scheduling lock and conservative pairwise travel model favor safety over fleet-scale throughput. Lists retain MVP limits (100 run summaries, 500 visits; Phase 1 lists are not paginated). Existing confirmed bookings are not continuously re-optimized when resource configuration changes; managers must review affected assignments. No background scheduler, GPS integration, holiday calendar, route optimization, binary evidence uploads, predictive analytics, or general calibrated performance scoring is included. Textual service evidence is supported. Production scaling, fine-grained locking, and production-scale evaluation remain future work. Only the deterministic reporting and named synthetic benchmark are claimed.

See [architecture](docs/architecture.md) and [verification evidence](docs/verification.md) for the domain boundary and observed check results.
