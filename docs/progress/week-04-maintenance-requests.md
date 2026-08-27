# Week 04 - Maintenance Requests

## Planned

- Verify the complete v0.1-v0.3 PostgreSQL baseline before changing source.
- Implement only the SRS Maintenance Request reporting and review increment.
- Preserve the distinction between a reported Maintenance Request and an Authorized Work Order.
- Reuse current Responsibility Assignments and exact Facility Scope Bindings.
- Add focused model, workflow, upload, permission, and regression tests.
- Stop before Work Orders and every v0.5-or-later workflow.

## Implemented

- Created the `maintenance` Django app with normalized `MaintenanceCategory`,
  `MaintenanceRequest`, and `MaintenanceRequestAttachment` records.
- Used a UUID-backed unique public request reference suitable for stable detail routes and future
  linkage without count-based generation.
- Required one Facility and allowed an optional Asset, with model and form checks that the Asset
  belongs to that Facility and is active/non-retired for a new report.
- Added the SRS category, short title, description, requester urgency suggestion, creation time,
  and optional requester image evidence.
- Added an explicit duplicate-active-Asset warning with an intentional confirmation path.
- Added only Submitted, Under Review, Approved, and Rejected request states. Controlled domain
  actions reject arbitrary, stale, or invalid transitions.
- Recorded submission, review-start, decision, coordinator, and rejection-reason accountability
  sufficient for a simple requester-visible timeline without introducing a general audit system.
- Added requester list, submission, detail, status timeline, and protected evidence pages.
- Added one scope-filtered coordinator list/detail path with POST-only start-review, approve, and
  reject actions protected by row locking and current-state checks.
- Added Administrator oversight plus Maintenance Category configuration pages; the Administrator
  is not a review decision actor because UC-03 and FR-MRM-06 assign that responsibility to the
  Facility Coordinator.
- Registered the three v0.4 models in Django admin with operational requests and evidence retained
  and workflow fields read-only.

## Authorization and Security

- Requesters see only their own records; other requester detail and evidence URLs fail closed.
- Coordinator visibility starts with the authorized request QuerySet and reuses
  `ResponsibilityAssignmentQuerySet.current()`, active Responsibility Scopes, active Facility
  Scope Bindings, and exact explicitly bound Facilities.
- Inactive/unbound scopes, inactive bindings, future/expired/inactive assignments, and descendant
  Facilities grant zero implicit access.
- Technicians have no operational request pages or review actions in v0.4.
- Workflow actions require authentication, the exact coordinator role, an in-scope request, POST,
  CSRF, a valid current status, and a locked current database row.
- Requester forms do not expose requester, status, reviewer, decision time, or rejection fields.
- Evidence accepts configured JPG/PNG/WebP MIME types and extensions, checks image signatures and
  size, replaces client filenames, records the uploader and parent, and is served only through the
  same parent request policy. A simulated storage failure rolls back the database records.
- Service Category authorization binding was not invented. The SRS says exact responsibility
  boundaries remain configurable/later validated; the established exact Facility authorization
  remains the operational v0.4 rule.

## Migration and Developer Verification

- Created and reviewed `maintenance.0001_initial`; it depends on existing migrations without
  rewriting them.
- Baseline: PostgreSQL `SELECT 1`, Django check, applied migration inspection, and all 46 existing
  tests passed before implementation.
- Added 35 focused v0.4 tests covering model validation, safe submission, upload behavior,
  requester isolation, exact coordinator scope, non-current/inactive denial, workflow transitions,
  accountability, CSRF, stale decisions, administrator policy, technician denial, regression, and
  absence of Work Order models/tables.
- The final PostgreSQL developer suite passed all 81 tests (46 prior tests plus 35 v0.4 tests),
  with no migration drift or Django system-check issue.
- Formal stakeholder acceptance, UAT, performance testing, cross-browser testing, deployment, and
  production use are not claimed.

## Deferred

- No Work Order model or creation, technician assignment, priority/due date, overdue calculation,
  repair/diagnosis, resolution, verification/reopening, preventive maintenance, notification,
  dashboard, report, or analytics feature was added.
- Approval means only that a reviewed request is eligible for later Work Order creation.
- Git history remains for separate human handling.
