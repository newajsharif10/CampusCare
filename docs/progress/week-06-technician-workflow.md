# Week 06 - Technician Maintenance Workflow

## Planned

- Verify the complete v0.1-v0.5 PostgreSQL, migration, test, authentication, session, CSRF, and
  password-security baseline before changing source.
- Implement only assigned-Technician execution from Assigned through Verification Pending.
- Preserve Work Order cardinality, coordinator-controlled priority/due date/assignment, current
  Responsibility Assignment semantics, and exact Facility Scope Binding authorization.
- Stop before verification, closure/reopening, final Asset outcome, PM, dashboards, reporting, and
  notifications.

## SRS Decisions

- FR-WOT-05 through FR-WOT-07 and UC-05/06 require diagnosis, progress, repair action, a simple
  materials-used note where relevant, resolution evidence, and Verification Pending. Diagnosis,
  repair action, and optional materials detail are controlled Work Order fields; progress notes are
  a small append-only child model.
- Resolution evidence is mandatory. UC-05/06 places evidence submission in the main flow and
  explicitly rejects invalid/failed evidence; FR-WOT-07 and BR-05 likewise require Technician
  resolution evidence. A resolution cannot enter Verification Pending without a valid image.
- The SRS/proposal Asset lifecycle defines Under Maintenance and makes Asset-linked maintenance a
  tracked lifecycle concern. Starting active Asset-linked work therefore atomically moves that
  Asset to Under Maintenance. The Asset stays there through On Hold and Verification Pending;
  v0.7 verification will decide the final outcome.
- The existing Assigned state represents the v0.5 assignment/acknowledgement boundary. v0.6 Start
  is the explicit Assigned to In Progress action and records the first server-generated
  `started_at` exactly once.
- The assigned Technician remains authorized only while a current Technician responsibility,
  active scope, and active exact-Facility binding still exist. Historical Work Order assignment
  does not permanently grant execution rights.

## Implemented

- Extended Work Order status only with In Progress, On Hold, and Verification Pending. Overdue
  remains derived; Closed and Reopened are absent.
- Added controlled `started_at`, diagnosis, repair action, materials-used note, hold reason/time,
  and resolution summary/actor/time fields with model validation and database constraints for
  static state/accountability invariants.
- Added transaction-safe, persisted-state-checked Start, Hold, Resume, and resolution actions.
  Workflow POST views lock the Work Order row; Start also locks and updates the linked Asset in the
  same transaction.
- Added `WorkOrderMaintenanceNote` as an append-only, server-authored progress record and
  `WorkOrderResolutionEvidence` as protected SRS-required image evidence.
- Reused the request-evidence size, MIME, extension, and image-signature policy. Work Order
  evidence uses generated storage names and a protected parent-authorization download route.
- Added role-aware work queue/detail presentation, explicit next actions, controlled work-detail,
  progress-note, hold, resume, and resolution interfaces, plus Coordinator/Administrator read-only
  oversight.
- Replaced the stale homepage v0.3 label with the stable descriptor "Campus Facility Maintenance
  Platform" without redesigning the page.
- Added migration
  `maintenance.0004_workordermaintenancenote_workorderresolutionevidence_and_more`; no existing
  migration was edited.

## Verification

- Pre-flight Django PostgreSQL `SELECT 1`, applied migrations, system check, and all 118 existing
  tests passed before implementation.
- Added focused v0.6 tests for exact states, controlled fields, Start/accountability, Asset atomic
  behavior, current responsibility denial, Hold/Resume, diagnosis/repair/progress notes, mandatory
  evidence, protected downloads, Verification Pending read-only behavior, CSRF, actor forgery,
  stale/double actions, and simultaneous Start submissions.
- Added 26 focused v0.6 tests. The final freshly migrated PostgreSQL test database passed all 144
  discovered tests in 242.693 seconds; Django system checks and migration-drift checks were clean.
  No UAT, production deployment, or interactive launcher double-click/browser verification is
  claimed.

## Deferred

- No Requester verification, Fixed/Not Fixed, Closed, Reopened, verification fallback, final Asset
  status, maintenance-history dashboard, preventive maintenance, notifications, dashboards,
  reports, analytics, exports, or reassignment workflow was added.
- Git history remains for separate human handling; development used Git status inspection only.
