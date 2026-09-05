# Week 05 - Work Orders & Assignment

## Planned

- Verify the complete v0.1-v0.4 PostgreSQL and Django security baseline before changing source.
- Implement only explicit Work Order creation from Approved Maintenance Requests and initial
  eligible Technician assignment.
- Preserve current Responsibility Assignment and exact Facility Scope Binding semantics.
- Add the permanent Windows launcher using the reliable `src` working-directory layout.
- Stop before Technician execution, resolution, verification, PM, and management dashboards.

## SRS Decisions

- Cardinality is one approved Maintenance Request to at most one Work Order. The SRS repeatedly
  describes creating an Authorized Work Order from the approved request, models one lifecycle,
  says each Work Order references exactly one approved request, and later reopens the same Work
  Order. It never defines multiple Work Orders from one request. A `OneToOneField` therefore
  enforces the smallest supported interpretation.
- UC-04 and FR-WOT-01 through FR-WOT-03 make the Facility Coordinator the creator/assigner. The
  Administrator / Facility Manager is assigned oversight/configuration and only explicitly
  permitted exceptional actions, so v0.5 does not grant ordinary creation or assignment authority.
- The SRS does not define reassignment. v0.5 implements initial assignment only and rejects stale
  attempts to overwrite an existing assignment.
- The SRS leaves exact combined Service Category boundaries subject to later validation. v0.5
  continues using the established exact Facility binding; unresolved Service Category scopes
  grant zero access.
- The SRS does not explicitly grant Requesters operational Work Order visibility at this stage.
  Requesters continue tracking their Maintenance Requests but have no Work Order controls/views.

## Implemented

- Added `WorkOrder` inside the existing `maintenance` app with a UUID public reference, protected
  one-to-one approved request, official controlled priority, mandatory timezone-aware due date,
  Open/Assigned status, creator accountability, and assignment accountability.
- Kept approval and Work Order creation as separate explicit actions. Work Order creation starts
  Open and never happens from Submitted, Under Review, or Rejected requests.
- Implemented derived `is_overdue`; Overdue is not a status and creates no notification,
  escalation, dashboard, or report.
- Added transaction and request-row locking plus database one-to-one enforcement for duplicate
  creation safety.
- Added an initial assignment action that locks the Work Order row, rechecks current assignability
  and Technician eligibility, records Technician/actor/time, and transitions Open to Assigned.
- Technician eligibility requires an active user with the exact Technician role, a current active
  Technician-capacity assignment, active scope, active Facility binding, and the exact Work Order
  Facility. Role alone, unbound scopes, inactive configuration, non-current assignments, other
  Facilities, and descendant Facilities grant zero eligibility.
- Added authorization-first Work Order list/detail pages, approved-request creation UI, assignment
  UI, lightweight filters/search, coordinator scoped access, assigned-only current-scope
  Technician visibility, and Administrator oversight.
- Registered Work Orders in Django admin as retained/read-only operational records.
- Created `maintenance.0002_workorder` and a focused follow-up database constraint migration,
  `maintenance.0003_workorder_maintenance_work_order_due_not_before_creation`; no earlier
  migration was rewritten.
- Created `run_campuscare.bat`, which resolves `%~dp0`, validates `.venv` and `.env`, changes to
  `src`, runs `check`, applies reviewed migrations with `migrate --noinput`, opens the local URL,
  and starts the server through the project virtual environment. It never runs `makemigrations` or
  exposes configuration contents.

## Verification

- Baseline PostgreSQL `SELECT 1`, applied-migration inspection, Django check, and all 81 v0.1-v0.4
  tests passed before implementation.
- Added 37 focused v0.5 tests covering cardinality/database uniqueness, stale duplicate creation,
  approved-only eligibility, official priority, due-date validation, derived overdue, controlled
  fields, coordinator authorization, current responsibility denial, Technician eligibility,
  assignment accountability, stale assignment, assigned-only visibility, CSRF, sessions, password
  hashing, exact roles, and launcher safety.
- The final PostgreSQL developer suite passed all 118 tests on a freshly migrated test database.
- Formal stakeholder acceptance, UAT, performance testing, production deployment, and interactive
  launcher double-click/browser testing are not claimed.

## Deferred

- No Technician acknowledgement/start, In Progress, On Hold, diagnosis, repair notes/actions,
  Asset Under Maintenance side effect, resolution evidence/submission, Verification Pending,
  verification, Closed/Reopened, reassignment, PM, notification, dashboard, report, or analytics
  behavior was added.
- Git history remains for separate human handling.
