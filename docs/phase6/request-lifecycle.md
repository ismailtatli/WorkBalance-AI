# Phase 6.2B — service request lifecycle

Base: `b1c8db6`; branch: `phase6.2/administrator-users`.

## Contract

| Transition | Actor / endpoint | Preconditions |
| --- | --- | --- |
| New → DRAFT | Customer, `POST /api/requests/drafts` | Owned active machine and latest active machine-model template; incomplete content allowed, supplied answers must be valid |
| DRAFT / NEEDS_INFORMATION → same state | Owning customer, `PUT /api/requests/{id}` | Strong current `If-Match`; complete replacement of editable content only; machine, organization, creator and template links immutable |
| DRAFT / NEEDS_INFORMATION → SUBMITTED | Owning customer, `POST /api/requests/{id}/submit` | Current `If-Match`, complete intake/assessment, active machine and non-retired pinned template |
| New → SUBMITTED | Customer or staff, existing `POST /api/requests` | Complete intake and latest active machine-model template; staff may still act for the machine's customer |
| SUBMITTED → NEEDS_INFORMATION | Manager/administrator, existing `/review` | Current `If-Match`, `REQUEST_INFORMATION`, meaningful note; creates no work order |
| SUBMITTED → ACCEPTED / REJECTED | Manager/administrator, existing `/review` | Current `If-Match`, priority and note; acceptance atomically creates the unique linked work order and its requirements |

Drafts are private to the owning customer organization: staff lists, details and review cannot expose them. Technicians have no request access. Accepted/rejected requests cannot be edited or resubmitted. Current-version repeated submit/accept is a no-op; missing/stale versions return 409 before any change, including retries. A simultaneous acceptance has one winner and never creates a second work order. Trusted existing seed/service calls retain the established internal-precondition convention; HTTP routes always pass the client's header.

The shared scheduling transaction lock precedes request row locks. Rows reload under the lock; database triggers increment versions even for raw SQL. Existing authorization revalidation after waiting protects revoked sessions/roles. Template creation still locks the model against publication; saved requests retain their immutable form snapshot after newer versions appear. A retired form blocks customer submission with a Turkish explanation; a new request using the current form is required. Historical accepted workflows and manager review of already-submitted legacy requests remain available.

Service types: repair, maintenance, inspection. Submission requires a contact name and at least one validated phone/email, plus the existing summary, description, urgency and required machine answers. A preferred service window is optional, must have both timezone-aware endpoints and positive duration, and is normalized to UTC. It is a preference, not a booking or planning constraint. The form explicitly shows the input timezone and the detail uses the site's timezone. Customer urgency remains separate from manager priority.

Draft creation, content updates, submissions/resubmissions and decisions append audit entries. Content edits retain before/after values; each submission records its answers/intake and resubmission records the pinned form snapshot. Existing audits/evidence are not rewritten. Audit failure rolls back acceptance, version and work-order creation together.

## UI

Turkish request list/filter statuses, intake and draft forms, manager information requests, customer correction/resubmission, detail/history, validation and stale-edit messages. Forms retain rejected changes. An explicit **Güncel kaydı yükle** action discards an open editor and loads current server state. Saving edited content and submitting are two separately versioned requests; submission uses the version returned by the save. A failed submission retains the committed save version for retry. The two-column field groups collapse on small screens and use the existing scrollable/focus-managed modal with Turkish accessibility labels.

Existing browser fixtures/selectors were adapted for the Turkish request UI, new intake and versioned review API. Browser execution is deferred to the requested final acceptance step.

## Migration and safety

`c4a28f9d6e12` follows `9a72f6d31b04`. Adds request `version` (default 1) and trigger, nullable intake/preference columns, expanded status checks and paired-window/service-type checks. Existing rows are not assigned invented contact details or preferences. Legacy submitted requests can still be accepted/rejected without these new fields; customer resubmission must supply complete intake. No rows are deleted or reseeded by the migration. Downgrade refuses to discard in-progress draft/information states; no downgrade was run.

Only two new disposable databases were used in the already verified `test-db` container:
`workbalance_requests_test` (additive lifecycle fixtures and pre-migration sentinel records),
`workbalance_request_compat_test` (existing request tests using their normal synthetic reset fixture).
Container ID: `ebc40964d8a6852f5ca6fa01c64c4025d52c713cd35c0d3139e13263c7570d2b`;
tmpfs PGDATA; host `127.0.0.1:5434`; PostgreSQL system identifier `7718782765317279779`, verified through both host and container before writes. Application/preview/benchmark databases and persistent volumes were not accessed or changed. Application migration remains unapplied. `main` and Midterm tag remain unchanged.

## Targeted checks (2026-12-13)

Set both `DATABASE_URL` and `TEST_DATABASE_URL` to the independently verified isolated destination. Lifecycle run used:
`postgresql+psycopg://workbalance:isolated-test-only@127.0.0.1:5434/workbalance_requests_test`
and `TEST_POSTGRES_SYSTEM_IDENTIFIER=7718782765317279779` (use the independently verified identifier for another environment).

From `backend/`:

```sh
../.venv/bin/python -m pytest tests/requests -q -x --tb=short
../.venv/bin/alembic check
```

**40 passed**. Includes pre-migration submitted/accepted/rejected data and existing work-order preservation, full information round trip, all roles/ownership, CSRF, immutable links, incomplete/invalid intake, timezone boundaries, pinned/retired forms, inactive machines, customer/manager preconditions, current-version no-ops, concurrent submit/edit/review, raw-update cached-row protection and audit rollback. Alembic: **No new upgrade operations detected**.

Against `workbalance_request_compat_test` (both URL variables changed):

```sh
../.venv/bin/python -m pytest tests/test_workflow.py \
  -k 'customer_isolation or invalid_templates or acceptance or order_transitions or rejection or dynamic_form or template_version or dashboard' \
  tests/test_evidence_policies.py::test_manager_can_create_request_on_behalf_of_machine_customer \
  -q -x --tb=short
```

**14 passed, 11 deselected** by that selection. Existing review clients now supply explicit versions; the concurrent acceptance expectation is one success and three stale conflicts. New tests separately verify direct staff creation for both staff roles.

From `frontend/`:

```sh
npm test -- src/features/RequestLifecycle.test.tsx src/App.test.tsx src/components.test.tsx
./node_modules/.bin/tsc --noEmit
```

**16 passed**, TypeScript **passed**. Full regression, production build and browser E2E were not run, as requested. No application migration or deployment is authorized by these checks.
