# CampusCare

**A Web-Based Facility Maintenance, Asset Lifecycle and Service Accountability Platform for University Campuses**

CampusCare is a university facility-maintenance platform planned around traceable requests,
authorized work, repair evidence, and verified closure. The current software provides its
project, authentication, responsibility-access, Facility hierarchy, Asset Registry, Maintenance
Request review, scoped Work Orders, verified repair cycles, maintenance history, Preventive
Maintenance, management visibility, in-app notifications, Asset QR identity, contextual help,
and a responsive role-aware interface.

Course: CSE 3200 — Software Development Project II  
University: Rajshahi University of Engineering & Technology (RUET)

## Architecture and Technology

CampusCare uses a simple server-rendered Django monolith:

- Python with Django 5.2
- PostgreSQL through psycopg
- Django Templates, HTML5, CSS3, Bootstrap 5, and Vanilla JavaScript

## Current Increment

`v0.9.0 — Functional Completion, Professional UI/UX Polish & Pre-Release Quality`

This pre-release increment closes confirmed first-release gaps with append-only Work Order and
responsibility history, minimal in-app notifications, Asset QR identity, configurable derived
two-level escalation, and configurable recurring-fault review. It also adds Requester-only
self-registration, Administrator account management, a Help Center, contextual guidance, and a
reusable responsive design system. Existing request/work separation, scope authorization,
verification, reopening, Asset transitions, and Preventive Maintenance boundaries remain intact.

## Repository Structure

```text
CampusCare/
├── docs/
│   ├── proposal/
│   ├── srs/
│   ├── design/
│   ├── progress/
│   └── testing/
├── src/
│   ├── accounts/
│   ├── facilities/
│   ├── maintenance/
│   ├── config/
│   ├── static/
│   ├── templates/
│   └── manage.py
├── .env.example
├── .gitignore
├── run_campuscare.bat
├── requirements.txt
└── README.md
```

## Prerequisites

- A Python version compatible with Django 5.2 (the foundation was created with Python 3.14.7)
- PostgreSQL server and PostgreSQL client tools
- PowerShell commands below, or equivalent commands for another shell

## Local Setup

Create and activate a repository-local virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install the pinned project dependencies:

```powershell
python -m pip install -r requirements.txt
```

Copy the environment template and replace every placeholder with a local value:

```powershell
Copy-Item .env.example .env
```

Generate a secret key without placing it in source code:

```powershell
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Put that value in `SECRET_KEY` inside `.env`. The `.env` file is ignored by Git.

## PostgreSQL Setup Assumptions

Create a local PostgreSQL role and database that match the values you place in `.env`. For
example, while connected as a PostgreSQL administrator:

```sql
CREATE ROLE campuscare_user WITH LOGIN PASSWORD 'choose-a-local-password';
CREATE DATABASE campuscare OWNER campuscare_user;
```

Do not commit the chosen password. CampusCare is deliberately not configured to fall back to
SQLite when PostgreSQL is unavailable.

## Database and Development Commands

Run Django commands from `src` so Windows autoreload resolves `manage.py` reliably:

```powershell
cd "D:\3-2\CSE 3200\CampusCare\src"
..\.venv\Scripts\python.exe .\manage.py makemigrations --check
..\.venv\Scripts\python.exe .\manage.py migrate
..\.venv\Scripts\python.exe .\manage.py check
..\.venv\Scripts\python.exe .\manage.py test
```

## Windows Launch

Recommended: open `D:\3-2\CSE 3200\CampusCare` and double-click
`run_campuscare.bat`. The launcher verifies the project virtual environment and `.env`, changes
to `src`, runs Django checks and reviewed migrations, opens `http://127.0.0.1:8000/`, and keeps the
development server console visible.

Manual PowerShell alternative:

```powershell
cd "D:\3-2\CSE 3200\CampusCare\src"
..\.venv\Scripts\python.exe .\manage.py check
..\.venv\Scripts\python.exe .\manage.py migrate
..\.venv\Scripts\python.exe .\manage.py runserver 127.0.0.1:8000 --insecure
```

Then open `http://127.0.0.1:8000/`. The login route is `/accounts/login/`, Requester registration
is `/accounts/register/`, the authenticated Help Center is `/help/`, and Django admin is
available at `/admin/` after a superuser is created from the same `src` working directory.

## Responsibility-Based Access

- Every authenticated user can view only the user's own operational profile at
  `/accounts/profile/`.
- New users may self-register only as Requesters at `/accounts/register/`. Coordinator,
  Technician, and Administrator accounts can be created only through authenticated Administrator
  account management at `/accounts/users/`.
- A user with the CampusCare `Administrator / Facility Manager` Software Role can manage
  Responsibility Assignments at `/accounts/responsibilities/`.
- Responsibility Scope definitions remain managed data. Explicit Facility bindings and current
  responsibility assignments work together with the user's software role; a role change never
  grants Facility access automatically.
- Django `is_staff` and `is_superuser` remain framework administration flags; they are not
  CampusCare Software Roles.
- Role changes are not available through the operational profile or assignment forms.

## Facilities and Assets

- `/facilities/` lists Facilities visible to the authenticated user and supports name/code search
  plus Facility Type filtering.
- `/facilities/assets/` lists visible Assets and supports code/name/serial search plus category,
  facility, and lifecycle-status filters.
- `/facilities/assets/<asset-code>/` is the stable Asset identity route. Its generated SVG QR
  encodes only that safe route, and scanning still applies ordinary viewer authorization.
- Administrator / Facility Manager can create, edit, activate, or deactivate Facilities and
  Assets, manage Asset Categories, and manage Facility Scope Bindings.
- Coordinators and Technicians receive read-only access only through currently effective
  Responsibility Assignments and active, explicit Facility Scope Bindings.
- Requesters can view active user-facing Facility and Asset identity information but cannot use
  registry management pages.
- A Facility binding authorizes only that exact Facility. Descendant access is never granted
  implicitly; each additional Facility must be bound explicitly.
- Retired Assets, inactive Facilities, inactive categories, and deactivated bindings remain stored
  for future historical integrity. Ordinary user-facing querysets exclude inactive records.

## Maintenance Requests

- `/maintenance/requests/` lists only requests visible to the current role and responsibility
  scope, with lightweight search and filters.
- Requesters submit at `/maintenance/requests/new/` using an active Facility, optional compatible
  active Asset, Maintenance Category, urgency suggestion, issue details, and optional JPG/PNG/WebP
  evidence.
- Duplicate active Asset requests produce a warning and require explicit confirmation, without
  silently blocking a legitimate additional report.
- Requesters see only their own request list, detail, status timeline, evidence, and decision
  outcome. Submitted reports have no ordinary edit or delete route.
- Facility Coordinators see only requests for Facilities reached through current assignments and
  active explicit Facility Scope Bindings. Review actions are POST-only and allow only Submitted
  to Under Review, then Under Review to Approved or Rejected.
- Rejection requires a reason. Approval and rejection record the coordinator and decision time;
  approved requests do not create Work Orders, assignments, priorities, or due dates.
- Administrator / Facility Manager has all-request oversight and manages Maintenance Categories,
  but is not a normal request decision actor under the current SRS. Technicians have no v0.4
  operational request access.
- Evidence is stored under generated names, validated by extension, MIME type, image signature,
  and configurable size limit, and delivered only through parent-request authorization.
- Service Category scope binding is deferred: the SRS leaves exact combined boundaries subject to
  later validation, while v0.4 preserves the existing exact Facility-binding authorization.

## Work Orders and Assignment

- `/maintenance/work-orders/` provides authorization-first search/filtering and
  `/maintenance/work-orders/<work-order-reference>/` provides role-appropriate details.
- An in-scope Facility Coordinator explicitly creates one Open Work Order from an Approved
  Maintenance Request. Approval never creates it automatically.
- Each Maintenance Request can have at most one Work Order, enforced with a database one-to-one
  relationship and transactional request-row locking during creation.
- The Coordinator explicitly selects official Low, Medium, High, or Urgent priority and a future,
  timezone-aware due date/time. Requester urgency remains advisory and is not copied.
- Overdue is derived from the due date for every unresolved v0.7 Work Order state; it is not a
  status and does not block valid Technician workflow.
- An Open Work Order may be assigned once to an active Maintenance Technician with a current
  Technician responsibility, active scope, and active binding to that exact Facility. Assignment
  records the Technician, assigning Coordinator, and timestamp and changes Open to Assigned.
- Technicians see only their own assigned Work Orders while their current exact-Facility scope
  remains valid. Assigned work may move through In Progress, optional On Hold/Resume, and
  Verification Pending. First Start records immutable `started_at` and moves an active linked
  Asset to Under Maintenance atomically; facility-only work has no Asset side effect.
- In Progress work supports controlled diagnosis, repair action, optional materials-used detail,
  and append-only progress notes. On Hold requires a meaningful reason and retains the first start
  and latest hold context when resumed.
- Resolution requires a meaningful summary, saved diagnosis and repair action, and valid image
  evidence as required by the SRS. Evidence uses generated names, shared image validation, and a
  protected authorization-aware delivery route. Submission records actor/time and moves only to
  Verification Pending.
- Technician execution uses POST for mutations, CSRF protection, database transactions, Work
  Order row locks, persisted-state rechecks, and the existing assigned-user plus current exact-
  Facility responsibility rule. Priority, due date, assignment, and accountability fields remain
  server-controlled.
- Administrator / Facility Manager has all-Work-Order oversight but no ordinary creation or
  assignment or Technician execution authority. Coordinators retain scoped oversight but cannot
  impersonate a Technician. Requesters have no operational Work Order controls in v0.6.
- Initial assignment only is implemented. Reassignment is deferred because the SRS does not
  define a reassignment workflow.
- Each resolution submission creates an immutable WorkOrder-local numbered attempt and binds its
  protected evidence to that exact attempt. Existing v0.6 resolution data is migrated as Attempt
  #1 without replacing the WorkOrder reference or first start time.
- The originating Requester can record one Fixed or Not Fixed decision for the pending attempt.
  Fixed closes the WorkOrder and returns an active linked Asset to Operational. Not Fixed requires
  feedback, reopens the same WorkOrder, and keeps its linked Asset Under Maintenance.
- The assigned, currently authorized Technician resumes a Reopened WorkOrder to In Progress.
  Later resolution submissions create Attempt #2 and beyond while retaining earlier snapshots,
  evidence, and verification decisions.
- Accountable Work Order transitions are also recorded as immutable server-owned events. Initial
  assignment notifies the selected Technician; approval/rejection, resolution submission, closure,
  and reopening notify the relevant user through `/notifications/` without bypassing target
  authorization.

## Maintenance History and Preventive Maintenance

- WorkOrder history groups diagnosis/repair snapshots, evidence, and verification by numbered
  resolution attempt. Authorized Asset and Facility history routes derive from the same scoped
  WorkOrder visibility rules.
- Facility Coordinators manage PM plans only for currently authorized exact Facilities;
  Administrators have global PM oversight. Technicians see only their currently authorized plans.
- An active PM plan records Facility, optional compatible Asset, category, instructions,
  frequency in days, next due time, active state, and assigned eligible Technician. Due/overdue is
  derived from `next_due_at`.
- Only the assigned, currently authorized Technician can complete a due occurrence. Completion is
  immutable, advances `next_due_at`, and retains the actor, server time, prior due time, resulting
  due time, and note.
- PM completion does not create or alter a corrective WorkOrder; the SRS does not require that
  boundary crossing in v0.7.

## Dashboard, Search, and Reports

- `/dashboard/` is a single read-only, role-aware dashboard. Requesters see only their request
  status, linked progress, verification actions, reopened work, and recent completion. Facility
  Coordinators see exact-Facility request, Work Order, overdue, and PM visibility. Technicians see
  only their currently authorized assigned work and assigned PM due items. Administrators receive
  global operational totals and summaries.
- Dashboard counts are calculated from authoritative records. Overdue means an unresolved Work
  Order whose `due_at` is in the past; due PM means an active plan whose `next_due_at` has passed.
  Neither condition is stored as a separate status or counter.
- `/search/` performs a simple database-backed search across authorized Maintenance Requests,
  Work Orders, Facilities, Assets, and Preventive Maintenance plans. It searches controlled
  identity and classification fields, groups and paginates results by entity, and returns no
  results for an empty query. Users, responsibility assignments, evidence metadata, and other
  sensitive internal objects are excluded.
- `/reports/work-orders/` provides a read-only operational summary to Facility Coordinators,
  Maintenance Technicians, and Administrators. The base rows and every Facility, Asset, category,
  and Technician filter option come from the authorized Work Order queryset. Requesters are
  denied. Filters cover date, Facility, Asset, category, status, priority, assignee where
  applicable, and derived overdue state; sorting is restricted to a fixed allowlist and rows are
  paginated.
- Administrator visibility includes configurable derived Escalation Level 1/2 counts and
  configurable recurring-fault review candidates. These indicators do not become workflow or
  Asset states and do not require a scheduler.
- The SRS requires basic descriptive charts **or** summary reports; CampusCare uses the summary
  report path, so Chart.js and persisted analytics counters are not needed. Printable/exportable
  reports, scheduled delivery, and external search infrastructure are not required by the final
  SRS baseline and were not added.

## Interface, Help, and Accessibility

- The shared application shell exposes the current user's name and authoritative software role,
  role-specific navigation, unread notification count, profile access, and POST-only sign-out.
- `/help/` provides role-specific onboarding plus shared explanations for requests versus Work
  Orders, verification/reopening, Preventive Maintenance, search, and reports.
- Major operational pages use reusable page headers, compact filter tools, responsive table
  overflow, explicit status labels, empty states, concise field help, and consistent feedback.
- The interface includes semantic headings and labels, a skip link, visible keyboard focus,
  responsive navigation, readable errors, and breakpoints designed for desktop, laptop, tablet,
  and narrow mobile layouts.

## Current Status

CampusCare v0.9 is the functional and interface freeze candidate before formal UAT and release
validation. The increment adds `accounts.0003_responsibilityassignmentevent` and
`maintenance.0008_notification_workorderevent`; earlier migrations remain unchanged. Django
system checks, zero migration drift, PostgreSQL connectivity, role-focused developer QA, and the
full PostgreSQL suite are required before the freeze verdict. Formal stakeholder UAT, physical
device/cross-browser certification, deployment, backup rehearsal, and release publishing remain
post-v0.9 delivery work; consult the Week 09 progress record for exact evidence.
