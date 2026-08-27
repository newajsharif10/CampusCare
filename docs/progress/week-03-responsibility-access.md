# Week 03 — Responsibility-Based Access & Profiles

## Planned

- Verify the v0.1 PostgreSQL database gate before changing business models.
- Implement exactly four CampusCare Software Roles.
- Keep Software Role, Responsibility Scope, and Responsibility Assignment separate.
- Add responsibility-based profiles and minimal Administrator assignment management.
- Add developer-level model, authorization, rendering, migration, and system checks.
- Stop without implementing the Facilities or maintenance modules.

## Implemented

- Extended `accounts.User` with Requester, Facility Coordinator, Maintenance Technician, and
  Administrator / Facility Manager choices. Existing users receive the Requester default.
- Added a database constraint that rejects any fifth or invalid application role.
- Added standalone `ResponsibilityScope` records with SRS-level scope types and active state.
- Added `ResponsibilityAssignment` with user, matching coordinator/technician capacity, scope,
  active state, effective dates, creator, and timestamps.
- Added database constraints for capacity values, valid effective dates, and duplicate active
  user/capacity/scope assignments.
- Added model validation on every normal assignment save that rejects Requester/Administrator
  assignments, role/capacity mismatch, inactive scope use, invalid dates, and conflicting role
  changes.
- Added current-assignment query helpers and a small reusable Administrator authorization mixin.
- Added an authenticated profile showing the user's account, Software Role, and current scope
  summaries.
- Added Administrator-only assignment list, create, schedule/edit, and POST-only deactivate
  interfaces with CSRF protection and server-side authorization.
- Added Software Role, Responsibility Scope, and Responsibility Assignment support in Django
  admin with useful list displays, filters, and search.
- Updated navigation, login redirection, the home page, README, and access-denied presentation.

## Design Decisions

- Software Role is stored on the custom User because it describes the user's application-level
  class. It is not used as a responsibility assignment.
- Responsibility Assignment is a separate accountable relationship limited to Coordinator and
  Technician capacities, matching the SRS.
- Responsibility Scope is a separate relational record. v0.2 stores its operational name and
  SRS-level type but no facility IDs, comma-separated lists, or generic relations.
- Concrete facility, service-category, or assigned-work binding is deferred. Later modules can
  add explicit relation tables pointing to the existing scope without rewriting assignments.
- CampusCare Administrator authorization depends on the application Software Role, not Django
  `is_staff` or `is_superuser`. No impersonation behavior exists.
- Assignment identity (user, capacity, and scope) is not changed through the edit screen;
  administrators deactivate an obsolete assignment and create a new accountable record.

## Migration

- Created `accounts.0002_responsibilityassignment_responsibilityscope_and_more`.
- Reviewed its plan before execution.
- Applied it successfully to the configured PostgreSQL CampusCare database.
- Confirmed `accounts.0001` and `accounts.0002` are applied.
- A migration-drift check reported no model changes.

## Developer Checks

- Direct Django PostgreSQL connection and `SELECT 1`: passed.
- v0.1 preflight `showmigrations`, `migrate`, `check`, and five-test suite: passed.
- Django system check after v0.2 implementation: passed with no issues.
- Fresh PostgreSQL test-database migration, including `accounts.0002`: passed.
- Developer test suite: 17 tests passed both before and after the production migration was
  applied.
- Tests cover exact roles, invalid-role rejection, model creation, assignment validation,
  duplicate prevention, profile authentication/rendering, Administrator management, and
  Requester/Technician denial.

## Known Limitations

- Scope records do not yet bind to concrete facilities, service categories, or work records;
  those domain entities belong to later increments.
- Scope creation is supported through Django admin, while the CampusCare-facing v0.2 UI focuses
  only on assignment management.
- Formal UI verification, stakeholder validation, and UAT were not performed or claimed.
- No full audit-log subsystem exists; v0.2 records the assignment creator and timestamps only.

## Next

- Perform human code review before creating v0.2 Git history.
- In a separately authorized v0.3 increment, connect scopes to the validated Facilities design.
- Do not begin Maintenance Requests, Work Orders, or other later workflows during this increment.
