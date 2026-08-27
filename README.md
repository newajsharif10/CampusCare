# CampusCare

**A Web-Based Facility Maintenance, Asset Lifecycle and Service Accountability Platform for University Campuses**

CampusCare is a university facility-maintenance platform planned around traceable requests,
authorized work, repair evidence, and verified closure. The current software provides its
project, authentication, responsibility-access, Facility hierarchy, Asset Registry, and
Maintenance Request review foundations. Authorized Work Orders and later operational workflows
are intentionally not implemented yet.

Course: CSE 3200 — Software Development Project II  
University: Rajshahi University of Engineering & Technology (RUET)

## Architecture and Technology

CampusCare uses a simple server-rendered Django monolith:

- Python with Django 5.2
- PostgreSQL through psycopg
- Django Templates, HTML5, CSS3, Bootstrap 5, and Vanilla JavaScript
- Git and GitHub for version control

## Current Increment

`v0.4.0 — Maintenance Requests`

This increment adds normalized Maintenance Categories, stable UUID-backed Maintenance Requests,
optional protected requester image evidence, requester tracking, explicit scoped coordinator
review, and controlled Submitted / Under Review / Approved / Rejected transitions. Approval marks
a request as eligible for later Work Order creation; it does not create authorized work.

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

After PostgreSQL is running and `.env` is configured:

```powershell
python src/manage.py makemigrations --check
python src/manage.py migrate
python src/manage.py check
python src/manage.py test
python src/manage.py runserver
```

Open `http://127.0.0.1:8000/`. The login route is `/accounts/login/`, and Django admin is
available at `/admin/` after a superuser is created with `python src/manage.py createsuperuser`.

## Responsibility-Based Access

- Every authenticated user can view only the user's own operational profile at
  `/accounts/profile/`.
- A user with the CampusCare `Administrator / Facility Manager` Software Role can manage
  Responsibility Assignments at `/accounts/responsibilities/`.
- Responsibility Scope definitions are configured through Django admin in v0.2. Concrete
  facility, service-category, and assigned-work bindings belong to their later modules.
- Django `is_staff` and `is_superuser` remain framework administration flags; they are not
  CampusCare Software Roles.
- Role changes are not available through the operational profile or assignment forms.

## Facilities and Assets

- `/facilities/` lists Facilities visible to the authenticated user and supports name/code search
  plus Facility Type filtering.
- `/facilities/assets/` lists visible Assets and supports code/name/serial search plus category,
  facility, and lifecycle-status filters.
- `/facilities/assets/<asset-code>/` is the stable QR-ready Asset identity route. No secret,
  database primary key, or privileged operation is embedded in the route.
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

## Current Status

The v0.4 Maintenance Requests increment is implemented. PostgreSQL migration
`maintenance.0001_initial` is applied with earlier account and facility migrations unchanged.
Django's system check, migration-drift check, and full PostgreSQL developer test suite pass.
Formal UI validation and UAT remain later shared team activities; consult the Week 04 progress
record for exact evidence.
