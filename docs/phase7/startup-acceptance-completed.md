# Phase 7.2D-4C — Blocked startup acceptance completed: PASS

2026-12-14, Europe/Istanbul. Base `fae11d3`; existing final `stage-9c33bc8`
backend/frontend image IDs reused unchanged. No image rebuild, application DB
write, migration, general seeder, reset or full regression was performed.
The earlier blocked report remains unchanged as historical evidence.

| Check | Exact result |
| --- | --- |
| Previously failed role scenarios | **6/6 PASS**, administrator/manager/technician, desktop and mobile Chromium |
| Interrupted analytics scenario | **1/1 PASS**, reproducible snapshot, frozen evidence, export and scoped denials |
| Original desktop operational scenario | **1/1 PASS**, request → CP-SAT booking → technician → private evidence → manager approval → follow-up → second verified visit → closure |
| Additional resolved/closure variant | **1/1 PASS**; temporary project alias initially selected this branch rather than desktop follow-up |
| Browser execution totals | **11 executions: 9 passed, 2 initially failed and corrected**; no unresolved failures |
| Prior customer cases | Both earlier passes retained; not rerun. Customer actions also exercised in operational scenarios |
| Isolated attachment integrity | **8/8** private objects match metadata sizes/checksums, UID/GID 0:0, directory 0700/files 0600 |
| Completed follow-up work order | CLOSED, **2 VERIFIED visits / 4 attachments**, immutable submission/review evidence preserved |
| Isolated booking consistency | **0** confirmed/completed booking overlaps |
| Production configuration | Nginx syntax and standalone Compose validation PASS; fixed config mounted read-only, no automatic migrations |
| Application preservation | Exact **34 tables / 557 rows / 24 sequence states** unchanged against pre-start manifest; sessions 21, audits 106, bookings 20, visits 20 |
| Application identity | `workbalance`, PostgreSQL 16, system ID `7706900682057609250`, Alembic `e64a1b7c903d` |
| Original backup | All final checkpoint checksum entries unchanged |
| Final service/gate state | Production backend/frontend stopped, `startup_authorized=false`; new disposable smoke services stopped |

## Missing fixtures, completed only in an independent clone

Existing test source: `workbalance-ai-test-db-1`, container
`ebc40964d8a6852f5ca6fa01c64c4025d52c713cd35c0d3139e13263c7570d2b`,
DB `workbalance_test`, system ID `7718782765317279779`, head `e64a1b7c903d`.
Its incomplete regression-test contents explained the earlier missing qualification
label and empty manager report selector; those were not application defects.

A read-only copy was restored once into a NEW tmpfs clone with independently
verified system ID **7719159623036485673**, the same migration head, no application
network, no application credentials/mounts and only loopback test publication.
Writes required DB name/user/127.0.0.1:5432 and the exact new system ID; both
application and original test-source system IDs were explicitly rejected.

Only missing fixture dependencies were completed: primary site/profile fields,
model qualification and verified skills, working hours/availability, directed
travel entries in a new matrix version, team/report permissions, three missing
synthetic users, the original request's valid manager acceptance and CP-SAT
booking, historical visits/feedback and one initial report. Existing unrelated
rows and immutable history were not deleted or overwritten. No `seed`,
`seed_phase2`, `seed_phase3`, `seed_demo_tr` or migration entry point was called;
the existing `_history` helper constructed only uniquely keyed missing examples.
The original test DB was not modified or reseeded.

Fixture completion added 9 bookings/visits, 4 availability intervals, 4 skill
claims, 2 teams/4 technician memberships/1 manager membership, and reporting
history with 6 verified visits, 3 customer responses and a %66,67 resolution rate.
Only the failed/interrupted/unexecuted browser paths were selected. Previously
passed analytics, customer and role paths were not rerun after success.

## Confirmed fixes

1. **Deployment defect:** production Nginx appended `X-Content-Type-Options` to the
   backend's existing value, producing `nosniff, nosniff` on authenticated downloads.
   Hide the upstream header and emit one canonical Nginx `nosniff` value. Existing
   download assertions now pass unchanged. Standalone deployment mounts the fixed
   Nginx configuration read-only, allowing reuse of the verified image without a
   rebuild. New image builds will also include the corrected source configuration.
2. **Test race:** the evidence test read a visit version before the asynchronous
   ON_SITE transaction finished, then attributed the legitimate version increment
   to a rejected upload. Await the actual Turkish “Tesiste” UI state before taking
   the baseline. Invalid-file preservation assertions were not weakened.

One verification-only lookup initially used the temporary project alias; restoring
the original `desktop` name also ensured the previously unexecuted follow-up branch
actually ran. Neither lookup/selection issue represented an application defect.

## Evidence and readiness

Protected evidence (directory 0700, files 0600):
`/Users/ismailtatli/WorkBalance-AI-Deployment-Staging/stage-9c33bc8-drno5hu5/startup-acceptance-completed-xd7shri3/`.
Includes exact fixture deltas, guarded completion script, browser JSON reports,
application fingerprints, configuration validation, integrity results and SHA-256
manifest. The synthetic post-test dump/file archive preserves test attempts and
is **not an application recovery backup**; archive/checksums were verified, but
no extra recovery rehearsal was claimed or run. Original backups are unchanged.

No unresolved critical defect remains from these scoped checks. Controlled local
startup is ready using the existing guarded standalone configuration and private
storage. Production services remain stopped and the protected startup gate remains
false; no live login or other state-changing application action was performed.
Main and Midterm remain `bc34ab416e96f03b49edbd14c30f31671d9561a9`.
Coverage here is installed Chromium desktop/mobile only; external publication,
other browsers and full regression reruns remain outside this scoped acceptance.
