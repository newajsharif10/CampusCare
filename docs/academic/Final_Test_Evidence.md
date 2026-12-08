# CampusCare final test evidence

For the latest submission run, four-role checks and source-file inventory, see the [focused UX verification](Focused_UX_Verification.md). The results below document the preceding submission revision.

**Executed 1 December 2026, Asia/Dhaka.** Working tree based on release v0.11.0. Windows, Python 3.14.7, Django 5.2.17, PostgreSQL 18.6. All Django commands used the repository virtual environment. No schema migration was generated or applied during the submission audit.

## Regression and configuration

| Run | Discovered | Passed | Failed | Skipped | Errors | Runner time |
|---|---:|---:|---:|---:|---:|---:|
| Before submission changes | 255 | 255 | 0 | 0 | 0 | 114.046 s |
| Final repository suite | 258 | 258 | 0 | 0 | 0 | 122.927 s |

Run from the project root:

```powershell
.\.venv\Scripts\python.exe src\manage.py check
.\.venv\Scripts\python.exe src\manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe src\manage.py migrate --check
.\.venv\Scripts\python.exe src\manage.py showmigrations --plan --settings=config.demo_settings
.\.venv\Scripts\python.exe src\manage.py test
```

The system check returned **0 issues, 0 silenced**. The drift check returned **No changes detected**. Migration plans contained **0 pending migrations** on both persistent database connections. The test entry point selected `config.test_settings`, created disposable PostgreSQL databases for the default and demo aliases, then destroyed them. The reported test duration excludes environment setup and teardown. The final runner summary was:

```text
Ran 258 tests in 122.927s

OK
```

Three new regressions cover a private duplicate warning, searching by the displayed request or work order reference, and keeping the administrator’s navigation while editing a requester. The existing confirmation test also checks the owner’s link. Navigation and history tests check the staff menu and the technician’s return route. No test was skipped or disabled for submission.

## Functional and authorization evidence

| Area | Exercised behavior | Source |
|---|---|---|
| Authentication | Public requester registration, hashed password, invalid login, all four roles, session logout, privileged user management and CSRF | [Authentication](../../src/accounts/test_v09_auth.py), [access and logout](../../src/maintenance/test_work_orders.py) |
| Requester | Facility-only and asset reports, confirmation, restricted request details, image content and size validation, authorized evidence | [Request tests](../../src/maintenance/tests.py) |
| Coordinator | Approve and assign in one operation, reject with reason, enforce official priority, due time and facility/technician eligibility, prevent double creation | [Work orders](../../src/maintenance/test_work_orders.py), [review](../../src/maintenance/tests.py) |
| Technician | Assigned and covered work, first start, hold reason and resume, progress notes, diagnosis/repair fields, mandatory image, blocked edits during pending verification | [Technician workflow](../../src/maintenance/test_technician_workflow.py) |
| Verification | Fixed closes and records a decision. Not Fixed retains comment and attempt, increments reopen count, resumes and closes under the same work order. Concurrent closure and multiple active repairs reconcile asset state. | [Integration](../../src/maintenance/test_v011_workflows.py), [verification](../../src/maintenance/test_v07_verification_pm.py), [concurrency](../../src/maintenance/test_technician_workflow.py) |
| Administration | Staff assignment creation/deactivation, role restrictions, facility and asset lifecycle rules and campus dashboard | [Accounts](../../src/accounts/tests.py), [registry](../../src/facilities/tests.py), [role dashboards](../../src/maintenance/test_v011_workflows.py) |
| Security boundaries | Anonymous redirects, direct URL restrictions including 403s, evidence delivery by authorized query, CSRF-protected mutations, stale decisions, database constraints and transaction rollback | [Request permissions](../../src/maintenance/permissions.py), [evidence implementation](../../src/maintenance/evidence.py), [technician workflow](../../src/maintenance/test_technician_workflow.py) |

Two supplementary Django test-client acceptance cases ran on a separate disposable PostgreSQL database. Both passed in **0.799 s**. One created a facility, category, asset and technician through the administrator forms, edited the asset, assigned the technician to an area, added and deactivated facility coverage, and checked all four dashboard card totals against the test data. The other submitted an incomplete report, checked the five required field errors and then submitted a valid facility-only report. These two cases are additional execution evidence and are excluded from the 258-test repository count.

## Demonstration data and launcher

- Verified the dedicated `campuscare_ruet_demo` database, its distinction from development and all five deterministic scenario identities. None of the four seeded usernames appeared in development.
- Actual inventory was **10 facilities, 5 assets, 4 accounts, 6 requests and 5 work orders**. The five seeded requests span Submitted, Assigned, In Progress, Verification Pending and Reopened. One additional request has a Closed order from an earlier rehearsal.
- Ran `.\.venv\Scripts\python.exe src\manage.py seed_ruet_demo --database demo --confirm` via its Django management-command interface twice. Both executions reported **Accounts already exist**. All rows in the demo accounts, facilities and maintenance apps compared equal before and after each rerun. The corresponding development table counts also stayed equal.
- The first sandbox invocation encountered Git’s checkout ownership check. The successful verification used the desktop account and the seed command’s normal ignore-file protection.
- From the actual repository root, ran `.\run_campuscare_demo.bat 8716`. Its dependency, configuration and Django checks passed. It started the application at `http://127.0.0.1:8716/` with `config.demo_settings`. This was a loopback demonstration with the existing Windows launcher.

## Browser evidence

Playwright controlled local Microsoft Edge against the running demo. All four users signed in through the real login form, landed on `/dashboard/` with their expected queue, and signed out through the account menu at phone width. The browser made 28 direct page visits. Separate same-session HTTP GET checks covered 54 distinct non-fragment dashboard links counted per role. All returned 200 without redirects. Page and static-resource checks found no script exception or failing stylesheet, script or image on those visits.

| Account | Browser operations |
|---|---|
| `ruet_student` | Login and registration screens, own dashboard, request list and detail, report form and verification. Changed facility through all 10 choices, observed only its assets, checked stale selection clearing and counted the 5 registered choices. Opened the pending attempt and fetched its protected image successfully. |
| `ruet_coordinator` | Incoming requests, assignment detail, technician control and native date-time input. |
| `ruet_technician` | Current queue, active work order, More actions menu, diagnosis/repair form and resolution form. |
| `ruet_admin` | Campus dashboard, facilities, assets, users, staff assignments and facility coverage. |

A separate Django test-client link check followed same-origin anchors recursively from each role dashboard on the demo dataset. It found two navigation defects: the technician history page returned to a request page outside the role, and the administrator account-edit form allowed the edited user to shadow the signed-in user in the template context. The corrections retain server authorization. After correction, all **215 linked GET targets** and **197 fragment targets** resolved, counted per role.

| Role | Linked GET targets | Fragment targets |
|---|---:|---:|
| Requester | 24 | 20 |
| Coordinator | 62 | 57 |
| Technician | 25 | 21 |
| Administrator | 104 | 99 |

Edge also confirmed that copied MR-/WO- labels retrieved their original records, technician history returned to the authorized work order, and the administrator retained their identity while editing the requester.

The layout checks used **1366 × 900** and **390 × 844** CSS pixels. Tested pages fit the viewport without document-level horizontal overflow. Wide tables use their own scroll regions. Sixteen PNG captures show the desktop pages or the resolution panel. [Screenshot directory](evidence/) · [Numbered figures and captions](CampusCare_Final_Project_Report.md#appendix-b--application-screens)

Business-state mutations for the two complete repair branches and administrative edits ran through Django’s real views in disposable databases. The browser visited the existing demo scenarios and exercised login, navigation, asset filtering and logout. The pump’s image is a synthetic one-pixel PNG. The results do not measure performance under campus load, physical repair quality or accessibility conformance.

## Git and deliverable integrity

| Item | Observation |
|---|---|
| Initial checkout | Clean `recovery/v0.11.0`. Staged, tracked-change and untracked inventories were empty. Ignoring end-of-line differences also yielded an empty diff. The archive’s 28 modified files were absent here. |
| Submission branch | `submission/final-polish`, local, with uncommitted edits. |
| HEAD and peeled release tag | Both resolve to `9113f5abea06db1516a904d7e8cbff451103dd7f`. |
| Changed areas | README, request form and asset-filter script, duplicate-warning and link handling, dashboard/list references, work order action grouping, administrative labels/help and associated tests. New academic Markdown files and screenshot evidence. The final inventory is 21 modified tracked files and 21 untracked files (four guides/report files, 16 PNGs and one JavaScript file). |
| Final checks | Reviewed tracked changes and new artifacts. Whitespace checks passed. Git has `core.autocrlf=true` and issued informational conversion notices for some existing LF working copies. |
| Exclusions | No staged changes, commit, push or tag update. No model, migration, launcher, proposal or SRS edits. Git still ignores the environment, virtual environment, local credentials and media. |

## Academic handoff

The report is complete in Markdown. Its organization follows the template outline supplied in the brief. No Word template file was available in the checkout or accessible attachment set. The official section, supervisor signature/date and any required Word pagination are the remaining academic handoff items.
