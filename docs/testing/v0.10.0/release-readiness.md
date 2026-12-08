# CampusCare v0.10.0 release-readiness evidence

Validation date: 2026-09-05  
Starting baseline: v0.9.0  
Target: v0.10.0 local validated source snapshot, ready for formal UAT

## Baseline

- Active workspace: `D:\3-2\CSE 3200\CampusCare`
- Python 3.14.7; Django 5.2.17.
- Database connection: PostgreSQL (`django.db.backends.postgresql`); direct `SELECT 1` succeeded.
- Baseline suite: 216/216 passed in 155.501 seconds on a fresh PostgreSQL test database.
- `manage.py check`: zero issues.
- `makemigrations --check --dry-run`: no changes detected.
- All accounts, facilities, maintenance, Django auth/admin/contenttypes/sessions migrations applied.
- Launcher regression: 2/2 tests passed.
- Site CSS, vendored Bootstrap CSS/JS, and favicon resolved through static discovery.
- Frozen v0.9.0 snapshot was present and remained untouched.

## Dedicated lifecycle and authorization validation

The manifest-controlled QA-V010 run exercised:

1. requester report with evidence;
2. exact-scope coordinator review and approval;
3. separate WO creation, official priority/due date, and eligible assignment;
4. assigned technician start, Asset transition, details, append-only notes, mandatory hold reason, hold, and resume;
5. required resolution evidence and Attempt #1;
6. technician self-verification, wrong requester, and unapproved fallback denials;
7. requester **Not Fixed**, reopening the same WO while retaining `started_at`;
8. second maintenance cycle and exact Attempt #2;
9. requester **Fixed**, final Closed WO, Operational Asset, and complete history;
10. rejected location-only request, duplicate warning/confirmation, QR access, internal-field privacy, CSRF, and exact-scope denials;
11. PM plan creation, one completion, duplicate denial, and proof that PM completion did not create a corrective WO.

Lifecycle evidence:

- Request reference: `a20a2ee0-1840-43fd-8b7a-c603d8ea3550`
- Work Order reference: `c81767cf-9121-4a69-a7d4-e2f049ccd0e5`
- Work Order database identity preserved through reopen: yes.
- Attempts: 1 and 2, each with exactly one evidence record.
- Verification outcomes: Not Fixed, then Fixed; exactly one accepted verification per attempt.
- Final state: Work Order Closed; linked Asset Operational.

## Confirmed defect and retest

DEF-V010-001 reproduced the missing current/open maintenance display required by FR-CFA-04. The minimal fix modified only the Asset detail query/template and added one focused test. The test passed on PostgreSQL, migration drift remained zero, and the live QA Asset page displayed the exact active WO. No other application change was authorized.

## Edge, security, and concurrency

- Dedicated security/workflow suite: 43/43 passed in 29.406 seconds.
- Concurrent start: one atomic transition.
- Concurrent resolution: one numbered attempt.
- Concurrent verification: exactly one accepted decision.
- Concurrent PM completion: exactly one occurrence.
- Invalid/stale transitions preserved the previous valid state.
- Forged actor, out-of-scope coordinator/technician, unassigned technician, administrator impersonation, wrong requester, self-verification, unapproved fallback, invalid assignment, and CSRF attempts were denied without protected mutation.
- Upload validation/rollback and protected evidence access remain covered by the full PostgreSQL suite.

## Representative performance

- Dataset: 60 QA users, 300 QA Assets, 1,000 QA requests, 600 QA Work Orders.
- Driver: five concurrently authenticated Microsoft Edge sessions against the real Django/PostgreSQL server.
- Routes: dashboard, requests, Work Orders, Assets, search, and report.
- Samples: 120; HTTP failures: 0.
- Average: 922 ms; p95: 1,199 ms; maximum: 1,298 ms.
- SRS threshold: p95 below 3,000 ms. Result: PASS.

## Browser and responsive evidence

| Browser | Mode | Pages | Viewport widths | Result |
|---|---|---:|---|---|
| Microsoft Edge 152.0.4191.62 | Real browser, headless | 86 | 1440, 1024, 768, 375 | PASS, zero failures |
| Google Chrome 152.0.7977.82 | Real browser, headless | 86 | 1440, 1024, 768, 375 | PASS, zero failures |
| Mozilla Firefox | Not installed | 0 | None | NOT VALIDATED; not inferred |

The matrix covered public pages and authenticated Requester, Coordinator, Technician, and Administrator dashboards, lists, details, forms/actions, history, PM, search, reports, notifications, accounts, Facilities, Assets, an intentional scoped 404, and mobile navigation. Automated checks found no unexpected status, full-page horizontal overflow, broken image, server-error content, browser page error, or unexpected console error. Representative screenshots were also visually inspected; no additional defect was found.

## QA data safety

- Pre-QA counts were recorded for 21 application models.
- Cleanup deleted only manifest IDs/files and decoded only QA-user sessions.
- Deleted: 60 users, 300 Assets, 1,000 requests, 600 WOs, 15 WO events, 3 attempts, 3 evidence rows, 2 verifications, 1 PM plan/completion, 13 notifications, 83 sessions, and all four tracked upload files, plus exact supporting rows.
- Every post-cleanup model count exactly matched its pre-QA value.
- QA-prefixed records remaining: zero.
- Unrelated records accidentally modified: no.

## Known non-blocking boundaries

- The SRS does not approve fallback-verification triggers or define the coordinator’s “Limited” Facility/Asset mutation set; fail-closed behavior remains.
- Escalation notification is a partial Should requirement; escalation itself is visibly derived and tested.
- Formal five-person usability evaluation belongs to UAT and has not been claimed complete.
- Backup/restore rehearsal is due before production/final release, after UAT.
- Production TLS/HSTS/secure-cookie settings belong to the HTTPS deployment profile; local UAT intentionally uses HTTP.
- Repository history secret scanning belongs to the separate Git workflow; this task performed no Git operation.

## Final-gate record

- Final full PostgreSQL suite: 217/217 passed in 142.094 seconds (216 baseline tests plus one confirmed-defect regression).
- Focused security/workflow/concurrency suite: 43/43 passed; launcher suite: 2/2 passed.
- `migrate`: no migrations to apply; `showmigrations`: every migration applied.
- `makemigrations --check --dry-run`: no changes detected; migration file hashes matched frozen v0.9 (zero differences).
- `manage.py check`: zero issues; four deployment-only HTTPS warnings were separately classified by `check --deploy`.
- Static discovery resolved site CSS, vendored Bootstrap CSS/JS, and favicon.
- Root/public/authenticated routing was exercised in both browser matrices.
- PostgreSQL remained the sole configured backend; direct `SELECT 1` returned 1; SQLite implementation references: zero.
- Final QA residue query: zero users, Facilities, Assets, requests, WOs, and PM plans.
- Snapshot: `D:\3-2\CSE 3200\v0.10.0\CampusCare`.
- Snapshot comparison: 131 active meaningful files and 131 frozen files; zero path/hash/length differences.
- Snapshot exclusions verified absent: `.git`, `.env`, `.venv`, `staticfiles`, `media`, `__pycache__`, `*.pyc`, and `*.pyo`.
- Frozen v0.9 remained untouched.

Final readiness verdict: **CAMPUSCARE v0.10.0 SYSTEM VALIDATION & RELEASE READINESS APPROVED — UAT-READY**.
