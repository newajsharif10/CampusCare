# Week 03 — Project Foundation

## Planned for This Week

- Establish the CampusCare repository structure at the start of Core Product Development.
- Preserve and organize the submitted Proposal and SRS as read-only references.
- Create the Django 5.2/PostgreSQL project foundation under `src/`.
- Configure `accounts.User` before the first migration.
- Add a small shared template and authentication shell.
- Add and run foundation checks and tests without starting later product features.
- Prepare the working tree for human review before the first commit.

## Completed

- Inspected the workspace, its parent, Git state, Python tooling, and PostgreSQL availability.
- Confirmed that `D:\3-2\CSE 3200\CampusCare` was already the correctly named project root;
  the separate sibling `Project v0` was left untouched.
- Read the submitted Proposal and SRS and used the SRS as the requirements authority.
- Moved the original PDFs, without renaming or content changes, to `docs/proposal/` and
  `docs/srs/`; SHA-256 hashes matched before and after each move.
- Created `docs/design/`, `docs/progress/`, and `docs/testing/`.
- Initialized a local Git repository without staging, committing, tagging, pushing, or adding a
  remote.
- Created `.venv` with Python 3.14.7 and installed the three pinned v0.1 dependencies.
- Created the Django `config` project and only the `accounts` custom application under `src/`.
- Added `accounts.User` as an `AbstractUser` subclass and registered it with Django admin.
- Set `AUTH_USER_MODEL = "accounts.User"` before generating any migration.
- Configured PostgreSQL-only settings loaded from environment variables and added a short,
  configurable connection timeout.
- Added the shared Bootstrap template, home page, login page, authenticated navigation, logout,
  messages area, and one protected foundation page.
- Added five foundation tests, including a database-backed custom-user/authentication test.
- Generated and reviewed `accounts/migrations/0001_initial.py`; a later migration-drift check
  reported no model changes.
- Added `.gitignore`, `.env.example`, pinned `requirements.txt`, and project setup instructions.

## In Progress

- Installing and configuring a local PostgreSQL server/database, then applying migrations.
- Running the database-backed custom-user/authentication test after PostgreSQL is available.
- Human team review of the uncommitted v0.1 working tree.

## Issues / Decisions

- No PostgreSQL service, `psql`, or `pg_isready` command was discoverable in this workspace.
  Django connection attempts to `127.0.0.1:5432` ended with `connection timeout expired`.
- PostgreSQL remains the only configured database. SQLite was not substituted, and no migration
  was reported as applied.
- The custom user contains only Django's standard `AbstractUser` fields. Software roles,
  Responsibility Assignments, and Responsibility Scopes remain separate future work for v0.2.
- Requiring environment variables prevents source-controlled secrets and makes missing local
  configuration fail with a clear message. `.env` and `.venv/` are confirmed ignored by Git.
- `manage.py` changes its working directory to `src/` so the documented root-level command
  `python src/manage.py test` discovers the application tests reliably.
- The design and testing directories contain only `.gitkeep` placeholders so Git can preserve
  them; no invented design or testing artifacts were added.

## Verification

- Proposal SHA-256: `FDA2B05E2216AB4E5AB197BA9BB4267904B73F765CED470317C927ABD7EB63E2`.
- SRS SHA-256: `A74615F8A8FA5186D1B77D69F47D07F3C6C0DF0C37507CAC08605058D83D66DA`.
- Pre-migration identity check: PostgreSQL engine, `AUTH_USER_MODEL = accounts.User`, resolved
  model `accounts.User`, and `AbstractUser` inheritance all confirmed.
- `python src/manage.py makemigrations accounts --dry-run --verbosity 3`: proposed only the
  custom `User` model; PostgreSQL history check warned that the connection timed out.
- `python src/manage.py makemigrations --check --dry-run --skip-checks`: no changes detected;
  PostgreSQL history check still warned that the connection timed out.
- `python src/manage.py check`: passed with no issues.
- Python compilation check completed successfully for `src/`.
- Django `findstatic` resolved `src/static/css/site.css`, and the custom User was confirmed as
  registered with Django admin.
- `python src/manage.py test accounts.tests.FoundationSmokeTests --verbosity 2`: four tests
  passed; Django skipped the unused database.
- `python src/manage.py test --verbosity 2`: found five tests but exited before running them
  because the PostgreSQL test database connection timed out.
- `python src/manage.py migrate --noinput`: failed before applying migrations because the
  PostgreSQL connection timed out.
- Directory review confirmed that `facilities`, `maintenance`, and `dashboard` apps do not exist.

## Next

- Install/start PostgreSQL and make its client tools available on `PATH`.
- Create the local CampusCare PostgreSQL role/database and populate an ignored `.env` from
  `.env.example` with local credentials.
- Run `python src/manage.py migrate`, `python src/manage.py check`, and
  `python src/manage.py test`; record the real results before declaring v0.1 complete.
- Review the complete working tree as a team before creating the first branch/commit.
- Plan v0.2 separately only after the v0.1 verification gate is complete; no v0.2 work has begun.
