# Phase 7.2D-4C — STARTUP BLOCKED: isolated acceptance fixture mismatch

2026-12-14, Europe/Istanbul. Started from clean `68cfb52` using the existing
`stage-9c33bc8` images, pinned by their verified image IDs. No rebuild, Alembic
execution, seeding, application-data mutation or automatic rollback occurred.

| Check | Result |
| --- | --- |
| Application identity | `workbalance`, PostgreSQL 16.15, system ID `7706900682057609250`, Alembic `e64a1b7c903d` |
| Guarded authorization | Protected 0600 release file; original gate validated DB/head, immutable images and exact private inventory before Uvicorn |
| Actual backend UID/GID and private storage | 0:0, directories 0700, 0 objects/0 metadata; no permission corrections needed |
| Container health | Backend/frontend healthy before acceptance shutdown |
| Host checks after network fix | 6/6 PASS: backend health, frontend HTML, proxied health, and expected anonymous 401 for identity, requests and attachment download |
| Live Turkish login page | Desktop/mobile 2/2 PASS; no overflow or browser errors; no login submitted |
| Isolated four-role login | All four roles signed in on desktop/mobile before fixture-specific assertions |
| Targeted browser smoke | **2 passed, 6 failed, 1 interrupted, 1 not run**; no retries/full regression |
| Exact application preservation | **34 tables / 557 rows**, all table payloads, schema manifests and all 24 sequence states identical before/after startup |
| Existing state | Sessions 21→21; audit events 106→106; bookings/visits 20→20 each; private objects 0→0 |
| Runtime logs | No critical errors or HTTP 5xx in the final application logs |
| Final safety state | Final backend/frontend and all three new isolated smoke containers stopped; release `startup_authorized=false`; PostgreSQL remains running |

## Verified configuration correction

The original staging configuration made Nginx internally healthy, but its
host-loopback port 8080 refused connections while backend port 8000 worked.
Frontend was attached only to a Docker `internal` network. Adding a separate
bridge `edge` network to frontend fixed host port forwarding. The shared `web`
network remains internal, frontend remains off the application database network,
and both published ports remain bound strictly to **127.0.0.1**. Images and
application logic were unchanged. This narrow configuration fix was verified
by all six host checks and both live browser viewport checks.

## Acceptance blocker, not a demonstrated application regression

The existing test DB was verified independently: `workbalance_test`, system ID
`7718782765317279779`, head `e64a1b7c903d`. Its current contents are not the Turkish
E2E baseline expected by the existing browser tests. A read-only dump was copied
once into NEW disposable tmpfs PostgreSQL, system ID `7719157754324938792`.
Only that clone received login/session and other test writes. It had no
application network or persistent application mounts. Both final application
images were reused; isolated Nginx changed only its upstream to shared-namespace
loopback. No existing test DB was reset or reseeded.

Six desktop/mobile administrator, manager and technician cases failed at
`frontend/e2e/acceptance.spec.ts:80`: the fixture has no expected
`MX-500 CNC servis yetkinliği`; the original synthetic technician has no
qualification records. Both customer navigation cases passed. Analytics was
interrupted with its technician selector empty; the CP-SAT/visit/attachment
workflow did not run. Full authorized navigation, scheduling execution, private
upload/authenticated download and manager review therefore remain **unverified**
in this startup acceptance. Assertions were not weakened and no seed/reset was
performed to force a pass.

After observing failures, the affected live services were safely stopped and
startup approval disabled. No automatic restore/downgrade was attempted.
Prepare and verify suitable isolated deterministic fixtures, then rerun only the
failed/interrupted/unrun checks before an explicitly controlled restart.

Configured URLs (currently **stopped**, not an available preview):

- UI: `http://127.0.0.1:8080/`
- API health: `http://127.0.0.1:8000/api/health`
- Proxied health: `http://127.0.0.1:8080/api/health`

Protected acceptance evidence, logs, fingerprints and checksums:
`/Users/ismailtatli/WorkBalance-AI-Deployment-Staging/stage-9c33bc8-drno5hu5/startup-acceptance-a6jcbpvu/`.
The verified pre-migration backup and its final checksums were rechecked unchanged.
Main and Midterm remain `bc34ab416e96f03b49edbd14c30f31671d9561a9`.
External publication, non-Chromium coverage and a full regression rerun were not
performed. Preserve the loopback-only HTTP/secure-cookie limitation documented in
the staging procedure.
