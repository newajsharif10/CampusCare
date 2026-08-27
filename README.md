# CampusCare

**A Web-Based Facility Maintenance, Asset Lifecycle and Service Accountability Platform for University Campuses**

CampusCare is a university facility-maintenance platform planned around traceable requests,
authorized work, repair evidence, and verified closure. The current software provides its
project, authentication, responsibility-access, Facility hierarchy, and Asset Registry
foundations; later maintenance workflows are intentionally not implemented yet.

Course: CSE 3200 — Software Development Project II  
University: Rajshahi University of Engineering & Technology (RUET)

## Architecture and Technology

CampusCare uses a simple server-rendered Django monolith:

- Python with Django 5.2
- PostgreSQL through psycopg
- Django Templates, HTML5, CSS3, Bootstrap 5, and Vanilla JavaScript
- Git and GitHub for version control

## Current Increment

`v0.3.0 — Facilities & Assets`

This increment adds normalized Facility master data, a validated self-referencing hierarchy,
Asset Categories, stable Asset records, explicit ResponsibilityScope-to-Facility bindings,
scope-filtered read access, and Administrator registry management. Maintenance requests, work
orders, history workflows, preventive maintenance, notifications, and dashboards remain later
increments.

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

## Current Status

The v0.3 Facilities and Assets increment is implemented. PostgreSQL migration
`facilities.0001_initial` is applied with the earlier account migrations unchanged. Django's
system check, migration-drift check, and full PostgreSQL developer test suite pass. Formal UI
validation and UAT remain later shared team activities; consult the Week 03 progress records for
exact evidence.
