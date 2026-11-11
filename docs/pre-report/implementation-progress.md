# WorkBalance AI — implementation progress

Evidence date: 11 November 2026. This is a working software product. Synthetic business history, controlled UI demonstrations, software tests, and dispatch benchmarks are separate evidence sources.

## Implemented and Verified

- PostgreSQL/Alembic persistence; authenticated sessions, RBAC, and customer ownership; versioned machine-specific requests; idempotent acceptance and audited work orders.
- Model-specific technician skills, certificate checks, availability/leave, directed travel estimates, CP-SAT and deterministic baselines, independent safe booking, and PostgreSQL conflict protection.
- Assigned-technician visit execution, manager correction/verification, protected closure, and follow-up under the original work order.
- Deterministic private reports from manager-verified visits only. Each indicator exposes period, numerator/denominator, unit, formula version, visit/event ids, exclusions, evidence thresholds, missing data, and unresolved/complexity context. No overall performance score is generated.
- Immutable snapshots/revisions with evidence-set SHA-256. Identical evidence reuses a snapshot; later authenticated feedback creates a new revision. Previous snapshots and source packages remain unchanged.
- Technician ownership, manager team scope, explicit administrator grants, separate evidence/export permissions, customer denial, revocation, and access audit records enforced in the backend.
- Optional authenticated customer feedback with ownership checks; improved operational filtering, equipment-to-request context, linked appointments, keyboard/focus behavior, responsive reporting, and page-change data refresh.
- Final backend regression: 77 passed. Final frontend tests: 9 passed. Production build passed. Final Playwright regression: 10 passed across desktop 1440×900 and mobile 390×844, including preserved Phase 1/2 workflows.
- Reproducible B1–B4 benchmark: three named synthetic scenarios × three repeats × four methods = 36 measured rows; all selections/fixture hashes repeat; zero independent hard-constraint violations. Raw JSON/CSV include actual timing and budgets.

- Ten actual frontend screenshots with English captions and a provenance manifest; the controlled synthetic walkthrough reached manager-verified CLOSED. PNG dimensions were checked for the requested desktop/mobile targets.

## Implemented but Not Fully Verified

- Product UI and permission flows are verified for the named roles and two target viewports, not every browser/device/assistive technology or production tenant configuration.
- The benchmark measures small deterministic synthetic fixtures on this environment. It is not a fleet-scale load test, a randomized study, evidence of statistical significance, or a general algorithm-superiority claim. The scarce-specialist 7→10 comparison does not generalize; Nearest Eligible also achieves 10 in that fixture.
- `service-evidence-v1` contains explicit engineering definitions and minimum-support guards. These indicators have not been externally calibrated as measures of worker ability, independently audited safety compliance, or bases for compensation/discipline.
- Legacy verified visits can use immutable submission evidence plus current order context, labelled as legacy provenance. Missing evidence is excluded or shown as N/A instead of reconstructed.
- This is a local deployment foundation; external penetration testing, production backup/recovery drills, large-scale performance, and regulatory validation are not claimed.

## Planned / Not Implemented

- External LLM summaries, predictive analytics, generic worker scores, automatic compensation or disciplinary decisions.
- GPS/paid map integration, real driving-time measurement, continuous background re-optimization, public-holiday calendars, overnight shifts, and binary evidence uploads.
- Large-fleet routing/continuous-time optimization, fine-grained scheduling locks, comprehensive pagination, and production hosting/observability hardening.

## Reproduction and artifacts

- Run: `docker compose up --build -d` then `make seed`.
- Tests: `make test` with the existing local Python/Node dependencies and Playwright browser installed. Application, test, and benchmark databases are distinct; only disposable test fixtures are reset.
- Benchmark: `make benchmark`; outputs are in [../benchmarks](../benchmarks/benchmark-results.json).
- Figures: `make evidence` captures the actual running frontend and completes one explicitly synthetic request/booking/visit through the real APIs. [Figure captions](figure-captions.md) and the screenshot provenance manifest identify the source and viewport. It does not reset user data.
