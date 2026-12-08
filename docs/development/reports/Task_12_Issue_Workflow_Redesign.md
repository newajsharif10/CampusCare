# CampusCare issue workflow redesign

**Development verification · 1 December 2026 · Windows, Django and PostgreSQL**

All 266 regression tests passed. An independent Edge rehearsal also completed a repair that required two attempts. The same job retained both photos and the requester’s feedback. The isolated RUET demo contains examples of all five normal stages.

## Starting point and design decisions

CampusCare uses server-rendered Django templates, local Bootstrap, vanilla JavaScript and PostgreSQL. Accounts supplies role and responsibility assignments. Facilities holds the location tree, equipment and coverage bindings. Maintenance owns reports, one-to-one repair jobs, transitions, evidence and verification. The review endpoint and model methods already enforce eligibility, locking and record history. The old dashboard exposed those separate records through two status tables. A student could see an approved report without knowing whether a technician had started.

The redesign uses **Location** for a place, **Equipment** for an optional registered item at that exact place and **Issue** for the problem being tracked. A location can stand alone or have a parent. The issue reference follows the reporter through verification. Existing URLs and database identities continue to work. The change required no migration or new runtime dependency.

## Phase 1 · One issue from report to closure

| Visible stage | Stored condition | Who acts next |
|---|---|---|
| Pending | Submitted or under review, approved without a job, or an open unassigned job | Coordinator reviews or assigns. Under Review and Awaiting assignment give the additional context. |
| Assigned | Assigned repair | Technician starts work. |
| In Progress | In progress, on hold or reopened | Technician continues, waits for the obstacle to clear, or reads feedback and resumes. |
| Needs Verification | Repair evidence submitted and a decision pending | Requester checks the result and confirms it or returns it with feedback. |
| Closed | Closed repair after verification | The issue and its attempts remain available in history. |

Rejection ends review and displays its reason. The rejected detail has no current normal stage. Overdue is a separate indicator with a deadline. The shared stepper uses numbered stages, check marks and an accessible current-step marker. Lists use a compact stage and next action.

| Role | Previous primary menu after Dashboard | Current primary menu after Dashboard |
|---|---|---|
| Requester | Report issue, My requests | Report issue, My issues |
| Coordinator | Requests, Work orders, Facilities, Assets | Issues |
| Technician | My work | My jobs |
| Administrator | Requests, Work orders, Facilities, Assets, Users | Issues, Locations, Equipment, Users |

Profile and Help remain in the account menu. Coordinators can browse their locations and equipment from the dashboard. Administrators retain access to staff assignments, coverage and both sets of categories.

## Phase 2 · Role tasks, forms and demo data

- **Requester.** The dashboard shows action needed, other active issues and recently completed repairs. Total counts all owned issues. Active excludes rejected and closed issues. Needs your action counts verification decisions the requester may make. Completed counts closed repairs. Verification can be both active and actionable. Each card links to its matching filter.
- **Coordinator.** The review queue opens the existing approval and assignment form. The issue list can filter pending, assigned, ongoing, overdue, held, reopened and completed work. The detail page offers an assignment action on an open legacy repair.
- **Technician.** The dashboard distinguishes jobs to work on from repairs awaiting a requester. Detail pages expose eligible actions, including start, hold, resume and submit repair for verification.
- **Administrator.** The dashboard links campus issues and active repairs to their lists, alongside location, equipment and user management. Category, staff and coverage shortcuts open the existing restricted screens.
- **Reporting and tracking.** The form groups location, symptoms, urgency and the optional photo. It clears incompatible equipment choices as the location changes. The server independently validates the association. The confirmation checkbox appears when a duplicate needs a decision. The issue page brings assignment, evidence, timeline and feedback together.
- **Help.** A short overview introduces the three concepts and the five stages. Expandable guidance covers each role, next actions and exceptions, including a lab AC fault and a washroom leak with no registered equipment.

### RUET registry and verification

| Demo record | Before | After |
|---|---:|---:|
| Locations | 16 | 23 |
| Equipment items | 5 | 10 |
| Issues | 7 | 10 |
| Repair jobs | 6 | 9 |

The seven added locations are Central Auditorium, Cafeteria, Central Mosque, Shahid Lt. Selim Hall, Shahid President Ziaur Rahman Hall, Sher-e-Bangla A K Fazlul Huq Hall and Tin Shed Hall (Extension). The university’s hall page describes seven halls while listing additional provost entries. Its accommodation page also lists earlier names. An authoritative current total of nine could not be established. The registry includes individually documented examples. [Provost directory](https://www.ruet.ac.bd/list/provosts-of-residential-halls) · [Accommodation](https://hum.ruet.ac.bd/page/accommodation) · [RUET campus facilities](https://ruet.ac.bd/) · [Director of Student Welfare](https://ece.ruet.ac.bd/section/DSW)

The eight CSE lab names follow the department directory. The demonstration groups them under the CSE building. Exact laboratory room and floor placements still require university confirmation. The substation is marked as a demo location. [CSE laboratory directory](https://www.cse.ruet.ac.bd/page/laboratories) · [Previously verified registry entries](../../academic/RUET_Registry.md)

Added illustrative items include a ceiling fan, laboratory computer, monitor, drinking water filter and entrance light. The equipment registry identifies the demo dataset. Five earlier item identities and their maintenance links were preserved. Building repairs, furniture, cleaning and a general issue category supplement the existing five service categories. These are CampusCare classifications.

New examples cover a location-only washbasin repair with a confirmed outcome, a lighting repair in progress and a fan repair on hold. The final demo shows 1 Pending, 2 Assigned, 3 In Progress, 1 Needs Verification and 3 Closed. Of the three In Progress repairs, one is on hold and one was reopened.

## Phase 3 · Screens and browser behavior

The location registry groups names by visible parent path. The equipment registry puts names first and fits search, category, location, condition and actions into one desktop toolbar. The requester profile offers reporting and tracking. Staff profiles show authorized locations. The public homepage illustrates four actions in plain language. Sign-in and registration share a responsive layout with a keyboard-accessible password visibility control.

Edge checks used **390, 820 and 1366 CSS pixels**. The captured screens passed the page-width overflow check. The four role menus and Help defaults, dashboard destinations, keyboard FAQ, mobile menu and sign-out worked. The requester exercise selected all 23 locations and observed the 10 exact equipment associations and optional empty state. The administrator filtered equipment to one fan, cleared the filter and found eight laboratory locations. The technician opened a job’s actions. The coordinator opened a pending assignment form.

A separate live-server rehearsal used disposable PostgreSQL data and real HTML form submissions with CSRF. The requester submitted a location-only issue and an equipment issue. The coordinator rejected the first with a reason and assigned the second. The technician started, held, resumed and submitted a repair photo. The requester selected Still Not Fixed. The technician resumed the same job, submitted another photo and the requester selected Confirm Fixed. Database assertions confirmed the two associations, one job, two repair attempts, one reopening and final closure.

## Commands and outcomes

Commands below use the project virtual environment from the repository root.

```powershell
.\.venv\Scripts\python.exe src\manage.py check
.\.venv\Scripts\python.exe src\manage.py check --settings=config.demo_settings
.\.venv\Scripts\python.exe src\manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe src\manage.py migrate --check
.\.venv\Scripts\python.exe src\manage.py migrate --check --settings=config.demo_settings
.\.venv\Scripts\python.exe src\manage.py test config.test_v09_ui maintenance.test_issue_progress maintenance.test_v011_workflows
.\.venv\Scripts\python.exe src\manage.py test maintenance.test_seed_ruet_demo maintenance.test_v08_visibility maintenance.test_technician_workflow maintenance.test_v07_verification_pm maintenance.tests config.test_v09_ui
.\.venv\Scripts\python.exe src\manage.py test maintenance.tests.RequesterSubmissionAndIsolationTests maintenance.test_technician_workflow.ResolutionAndEvidenceTests
.\.venv\Scripts\python.exe src\manage.py test maintenance.test_seed_ruet_demo
.\.venv\Scripts\python.exe src\manage.py test
.\run_campuscare_demo.bat 8727
git diff --check
```

| Check | Actual result |
|---|---|
| Full pre-change suite | 262 passed in 112.527 s |
| Phase 1 workflow, role shell and integration | 12 passed after updating an administrator-title assertion |
| Phase 2 integration group | 135 of 139 passed on the first run. Four assertions still expected earlier duplicate, location-validation and technician read-only wording. The corrected focused groups passed all 20 tests. |
| First integrated redesign suite | 262 of 265 passed. Three assertions still expected the former profile title, dashboard heading or repair-creation label. Updated assertions check the current role heading and exact creation and detail URLs. |
| Final disposable seed suite | 13 passed in 45.299 s |
| Final full suite | **266 passed in 160.231 s**, zero failures, errors or skips |
| Separate Edge write-through rehearsal | Passed in 27.206 s |
| System, configuration and migration checks | Zero system issues. No drift or pending migrations in the development or demo database. |
| Actual Windows demo launcher | Served the redesigned homepage with the demo indicator on loopback port 8727. The temporary launcher process was stopped after verification. |

New regression coverage exercises the model-to-stage mapping, consistency across linked records, requester counts against filtered destinations, and location-scoped equipment choices. Existing checks cover identity, current scope, CSRF, legitimate transitions, historical access, protected records, concurrent submissions and same-job reopening.

## Database, Git and handoff

The existing guarded seed was tested on disposable PostgreSQL before use on the explicit `demo` alias. A transaction compared every existing Accounts, Facilities and Maintenance row with its pre-seed value in both databases. A second seed compared every resulting application row. These checks passed for the inventory update and for the four additional issue categories. Demo account credentials were byte-identical. No data dump or credentials are part of this report.

The active branch is `submission/final-polish`. HEAD and the peeled `v0.11.0` tag remain at `9113f5abea06db1516a904d7e8cbff451103dd7f`. The starting checkout contained tracked edits and untracked code and academic material. A Git-ignored local ZIP checkpoint contains the 193 nonignored project files present before editing. Its repository-root filename is `.redesign-checkpoint-20261201-040458.tmp`. It passed archive integrity verification. Existing academic documents, protected configuration, credentials and migrations were excluded from the redesign. The index is empty. Nothing was staged, committed, tagged or pushed.

**Limits.** This is a local development verification. Browser checks used Edge at the three named widths. First-time student comprehension, screen-reader use and physical campus inventory still require direct observation. The screenshots show the then-current demo issues, so a newly seeded record can appear first in an after view. Historical reporter-entered titles retain their original wording.

## Screenshot comparisons

| Screen | Before | After |
|---|---|---|
| Dashboard · Admin | [Before](../evidence/issue-redesign/before/dashboard-admin.png) | [After](../evidence/issue-redesign/after/dashboard-admin.png) |
| Dashboard · Coordinator | [Before](../evidence/issue-redesign/before/dashboard-coordinator.png) | [After](../evidence/issue-redesign/after/dashboard-coordinator.png) |
| Dashboard · Student (Mobile) | [Before](../evidence/issue-redesign/before/dashboard-student-mobile.png) | [After](../evidence/issue-redesign/after/dashboard-student-mobile.png) |
| Dashboard · Student | [Before](../evidence/issue-redesign/before/dashboard-student.png) | [After](../evidence/issue-redesign/after/dashboard-student.png) |
| Dashboard · Technician | [Before](../evidence/issue-redesign/before/dashboard-technician.png) | [After](../evidence/issue-redesign/after/dashboard-technician.png) |
| Equipment (Mobile) | [Before](../evidence/issue-redesign/before/equipment-mobile.png) | [After](../evidence/issue-redesign/after/equipment-mobile.png) |
| Equipment | [Before](../evidence/issue-redesign/before/equipment.png) | [After](../evidence/issue-redesign/after/equipment.png) |
| Help | [Before](../evidence/issue-redesign/before/help.png) | [After](../evidence/issue-redesign/after/help.png) |
| Home | [Before](../evidence/issue-redesign/before/home.png) | [After](../evidence/issue-redesign/after/home.png) |
| Issue (Mobile) | [Before](../evidence/issue-redesign/before/issue-mobile.png) | [After](../evidence/issue-redesign/after/issue-mobile.png) |
| Issue | [Before](../evidence/issue-redesign/before/issue.png) | [After](../evidence/issue-redesign/after/issue.png) |
| Locations | [Before](../evidence/issue-redesign/before/locations.png) | [After](../evidence/issue-redesign/after/locations.png) |
| Login | [Before](../evidence/issue-redesign/before/login.png) | [After](../evidence/issue-redesign/after/login.png) |
| Profile | [Before](../evidence/issue-redesign/before/profile.png) | [After](../evidence/issue-redesign/after/profile.png) |
| Registration | — | [After](../evidence/issue-redesign/after/registration.png) |
| Report | [Before](../evidence/issue-redesign/before/report.png) | [After](../evidence/issue-redesign/after/report.png) |

## Modified-file inventory

Compared against the verified pre-change working files, including the uncommitted content at entry. Paths are relative to the repository root. The screenshot table above accounts for every changed PNG.

- `docs/development/reports/Task_12_Issue_Workflow_Redesign.md`
- `src/accounts/models.py`
- `src/accounts/tests.py`
- `src/accounts/views.py`
- `src/config/demo_settings.py`
- `src/config/test_v09_ui.py`
- `src/config/views.py`
- `src/facilities/forms.py`
- `src/facilities/presentation.py`
- `src/facilities/tests.py`
- `src/facilities/views.py`
- `src/maintenance/context_processors.py`
- `src/maintenance/forms.py`
- `src/maintenance/management/commands/seed_ruet_demo.py`
- `src/maintenance/status_guide.py`
- `src/maintenance/templates/maintenance/asset_maintenance_history.html`
- `src/maintenance/templates/maintenance/category_form.html`
- `src/maintenance/templates/maintenance/category_list.html`
- `src/maintenance/templates/maintenance/dashboard.html`
- `src/maintenance/templates/maintenance/dashboard_issues.html`
- `src/maintenance/templates/maintenance/dashboard_jobs.html`
- `src/maintenance/templates/maintenance/facility_maintenance_history.html`
- `src/maintenance/templates/maintenance/preventive_maintenance_detail.html`
- `src/maintenance/templates/maintenance/preventive_maintenance_form.html`
- `src/maintenance/templates/maintenance/preventive_maintenance_list.html`
- `src/maintenance/templates/maintenance/repair_evidence.html`
- `src/maintenance/templates/maintenance/repair_timeline.html`
- `src/maintenance/templates/maintenance/request_detail.html`
- `src/maintenance/templates/maintenance/request_form.html`
- `src/maintenance/templates/maintenance/request_list.html`
- `src/maintenance/templates/maintenance/status_summary.html`
- `src/maintenance/templates/maintenance/work_order_assign_form.html`
- `src/maintenance/templates/maintenance/work_order_detail.html`
- `src/maintenance/templates/maintenance/work_order_form.html`
- `src/maintenance/templates/maintenance/work_order_history.html`
- `src/maintenance/templates/maintenance/work_order_hold_form.html`
- `src/maintenance/templates/maintenance/work_order_list.html`
- `src/maintenance/templates/maintenance/work_order_report.html`
- `src/maintenance/templates/maintenance/work_order_resolution_form.html`
- `src/maintenance/templates/maintenance/work_order_verification_form.html`
- `src/maintenance/templates/maintenance/workflow.html`
- `src/maintenance/templatetags/maintenance_status.py`
- `src/maintenance/test_issue_progress.py`
- `src/maintenance/test_seed_ruet_demo.py`
- `src/maintenance/test_technician_workflow.py`
- `src/maintenance/test_v011_workflows.py`
- `src/maintenance/test_v08_visibility.py`
- `src/maintenance/test_work_orders.py`
- `src/maintenance/tests.py`
- `src/maintenance/views.py`
- `src/maintenance/visibility.py`
- `src/static/css/site.css`
- `src/static/js/password-visibility.js`
- `src/static/js/request-assets.js`
- `src/templates/accounts/profile.html`
- `src/templates/accounts/responsibility_assignment_list.html`
- `src/templates/accounts/user_list.html`
- `src/templates/base.html`
- `src/templates/facilities/asset_category_list.html`
- `src/templates/facilities/asset_detail.html`
- `src/templates/facilities/asset_list.html`
- `src/templates/facilities/facility_detail.html`
- `src/templates/facilities/facility_list.html`
- `src/templates/facilities/facility_scope_binding_list.html`
- `src/templates/facilities/model_form.html`
- `src/templates/help.html`
- `src/templates/home.html`
- `src/templates/registration/login.html`
