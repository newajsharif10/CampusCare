# Week 03 — Facilities & Assets

## Planned

- Verify the v0.1/v0.2 PostgreSQL baseline before adding the Facilities module.
- Implement normalized Facility, Asset Category, Asset, and Facility Scope Binding records.
- Preserve the exact four-role contract and existing Responsibility Assignment lifecycle.
- Add scope-filtered, server-rendered Facility and Asset pages.
- Add Administrator registry management and focused negative authorization tests.
- Stop before Maintenance Requests or any later maintenance workflow.

## Implemented

- Created the `facilities` Django app under `src/`.
- Added authoritative Facility records with controlled type, unique normalized code, optional
  parent, descriptive fields, active state, and timestamps.
- Added a self-referencing hierarchy with direct self-parent and indirect ancestry-cycle
  validation and no hard-coded maximum depth.
- Added normalized Asset Categories with unique normalized code, case-insensitive unique name,
  active state, and timestamps.
- Added Asset records with a stable unique normalized asset code, category, Facility, core
  descriptive fields, installation date, controlled lifecycle status, active state, and
  timestamps.
- Added Operational, Needs Attention, Under Maintenance, Out of Service, and Retired lifecycle
  statuses. Retirement retains the Asset while making it inactive.
- Added the stable `/facilities/assets/<asset-code>/` QR-ready lookup target without a QR library,
  mobile scanner, external service, or Maintenance Request action.
- Added explicit `FacilityScopeBinding` records connecting one Responsibility Scope to one
  Facility with active/inactive state and timestamps.
- Added Administrator pages for Facility, Asset, Asset Category, and binding management.
- Added authenticated Facility/Asset lists and details with lightweight v0.3 search/filtering.
- Registered all four models in Django admin with conservative deletion disabled.

## Authorization Design

- Administrator / Facility Manager, using the existing `administrator` role, can inspect all
  active and inactive registry records and use all v0.3 management actions.
- Coordinator and Technician visibility composes the existing
  `ResponsibilityAssignmentQuerySet.current()` behavior with active Responsibility Scopes,
  active Facility Scope Bindings, and active Facilities. Assignment dates/lifecycle were not
  copied or redesigned.
- A scope with no Facility binding grants zero Facility access. There is no campus-wide fallback.
- Bindings authorize only their explicit Facility; hierarchy descendants are not added
  implicitly, preventing silent scope expansion.
- Requesters see active user-facing Facility and Asset identity information but no administrative
  fields or mutation routes.
- Direct detail URLs use the same filtered QuerySets as lists. Template visibility is not relied
  upon as authorization.
- No fifth Facility Manager role, role switching, viewing-as, or impersonation behavior exists.

## Validation and Retention

- Facility codes, category codes, and Asset codes are normalized to uppercase and validated.
- Facility hierarchy validation rejects self-parenting, indirect cycles, and active children of
  inactive parents.
- A Facility cannot deactivate while it has active children or Assets. Deactivation retains the
  record and deactivates its active Facility Scope Bindings.
- Active Assets require active Facilities and categories; installation dates cannot be future;
  lifecycle values are database constrained.
- Active categories cannot deactivate while referenced by active Assets.
- Active Facility Scope Bindings require active Facility/Campus scopes and active Facilities.
- Duplicate equivalent active scope/facility bindings are prevented, while inactive historical
  bindings remain stored.
- Application and Django admin interfaces prefer deactivation/retirement and disable hard-delete
  controls for registry records.

## Migration

- Created and reviewed `facilities.0001_initial`.
- The migration depends on, but does not modify, `accounts.0002`.
- Applied `facilities.0001_initial` successfully to PostgreSQL.
- Confirmed all account and facility migrations are applied.
- Migration-drift and Django system checks reported no issues.

## Developer Verification

- PostgreSQL connection and `SELECT 1`: passed.
- Pre-flight Django system check and all 17 existing tests: passed.
- Fresh PostgreSQL test database applied all existing and new migrations successfully.
- The pre-application full suite passed 45 tests.
- The final post-migration suite passed all 46 tests after the retention hardening check was
  added.
- Tests cover hierarchy cycles, uniqueness, lifecycle validation, inactive behavior, exact scope
  resolution, unbound/inactive/non-current denial, role behavior, cross-scope denial, direct URL
  protection, POST protection, registry management, QR-ready routing, and prior regression tests.
- Formal stakeholder validation, UAT, performance testing, and cross-browser testing were not
  performed or claimed.

## Deferred

- QR image generation is deferred because the stable authorized lookup route satisfies the v0.3
  foundation without adding another dependency.
- Asset maintenance history is not displayed because no verified Work Order history exists yet.
- Maintenance Requests, Work Orders, technician repair workflow, verification, preventive
  maintenance, notifications, dashboards, analytics, and reports were not implemented.
- Git history remains for separate human review and handling.
