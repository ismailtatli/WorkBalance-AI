# Phase 7.1A — Turkish presentation

Date: 2026-12-14. Verified base `1335127` in `/Users/ismailtatli/WorkBalance-AI`.

- All four roles' navigation, authentication, catalog, requests, scheduling,
  qualifications, visits, attachments, feedback, analytics and report-access
  screens now use Turkish controls, headings, accessibility labels and notices.
  Service requests, work orders, assignments, reservations, verification and
  follow-up use consistent domain terms. Document language is `tr`.
- Shared presentation catalogs translate status/reason codes and known legacy
  form labels, competencies, checklist items, metric titles and published
  formulas. IDs, API field names, enum values, solver/policy/formula identifiers,
  timezone names and hashes are unchanged. Notes, answers, filenames and other
  user-authored historical content are retained in their original language.
- Displayed dates/times retain their original site/technician timezone and use
  `tr-TR`; report boundaries remain UTC. Display numbers use Turkish grouping,
  decimal commas and percentage placement. HTML input/transport timestamps
  remain ISO; JSON numeric/date values remain machine-readable.
- CSV export headings, metric text, units, numbers and UTC dates are localized.
  JSON export localizes descriptive text on a deep copy, preserving wire keys,
  numeric values, statuses, references and hashes. Stored snapshots and formula
  definitions remain untouched, including their original hash inputs.
- Existing user-visible API errors and validation messages are Turkish with
  status codes, headers and structured reason identifiers retained. Native form
  validation receives Turkish application messages. Network/permission/empty
  states are consistent. Operational and binary-download HTTP 401 responses
  close the private workspace and show a Turkish expiry notice; login failures
  and initial authentication probes do not trigger that transition. HTTP 403
  preserves the session and displays the permission error.

## Verification

| Targeted check | Result |
| --- | --- |
| Final backend localization/error/export/immutability tests | **15 passed**, 0.09 s |
| Affected frontend tests | **87 passed**, 12 files, 2.62 s |
| Final legacy-form/error/technical-option checks after last presentation corrections | **38 passed**, 6 files, 2.05 s; includes one new catalog contract case |
| Final session restoration and test typing check | **16 passed**, 2 files, 899 ms |
| Distinct frontend coverage | **88 cases have passing results**, no unresolved failures |
| Production frontend build | **PASS**, TypeScript + Vite, 1,650 modules |
| Updated E2E sources + Playwright config, explicit TypeScript check | **PASS** |
| Whitespace/diff validation | **PASS** |

The initial frontend run had **73 passed, 3 failed**: old dialog/visit labels and
an ambiguous selector after translation. Those assertions were corrected; the
affected files and new localization tests passed, followed by the final targeted
run after shared presentation changes. Backend cases were narrowed from an
initial 84 passing catalog combinations to focused protocol, export, validation
and unchanged-hash scenarios rather than repetitive dictionary checks.
The final scan also caught one nested Manager-selection error message and legacy
form-name displays; these were corrected before the final targeted checks and
production rebuild. Localized template option labels still submit original
technical type codes, as the added contract test verifies.
One Testing Library option was corrected during the final TypeScript check;
its focused tests and production build passed afterward. Expiry also clears
prior search, filters, focused order and request-machine selection before a
new login. The final build is recorded in `build-final-verified.log`.

Backend tests override the parent integration migration/reset fixtures and block
`psycopg.connect`. Both URLs point to an intentionally unavailable local test
endpoint (`127.0.0.1:1/localization_test`); presentation exports use in-memory
stand-ins. No database was accessed, migrated, seeded or reset. No Docker
services or persistent volumes were touched. Models, migrations, seed code,
historical reports, main and Midterm tag were not changed. No other repository
was accessed. Logs are in `/tmp/workbalance-phase71a.rUKwKV/`.

## Remaining boundaries

No known application-controlled English UI strings remain in the inspected
surfaces. Technical identifiers, proper names and original free text are
deliberately preserved. Unknown future user-created labels/formulas are not
machine-translated. Browser/OS file and date pickers follow the device language;
Playwright locale is now `tr-TR`. Existing browser assertions were updated and
type-checked, but E2E and database-backed regression were not run in this phase.
