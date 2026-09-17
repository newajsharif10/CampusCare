# Week 07 - Verification, Reopening, History, and Preventive Maintenance

## Implemented increment

CampusCare v0.7 adds the SRS-defined verification loop after Technician resolution submission.
Each submission now creates an immutable `WorkOrderResolutionAttempt` with a WorkOrder-local,
positive attempt number; snapshot fields preserve diagnosis, repair action, materials, summary,
submitter, and server time. The WorkOrder row is locked while the next attempt number is derived.
Resolution image evidence belongs to that exact attempt instead of directly to the WorkOrder.

Migration `0006_migrate_v06_resolution_attempts` converts each complete v0.6 resolution to
Attempt #1 and re-associates its existing evidence. The migration refuses to continue if any old
evidence cannot be associated. Migration `0007` then removes the obsolete evidence-to-WorkOrder
field. Migrations `0001` through `0004` were not edited.

## Verification and reopening

`WorkOrderVerification` is an immutable one-to-one record for a resolution attempt. The normal
verifier is the originating authenticated Requester, taken from the session. An outcome of Fixed
atomically records verification, closes the WorkOrder, and returns an active linked Asset to
Operational. Not Fixed requires meaningful feedback, records the decision, reopens the same
WorkOrder, increments reopen accountability, and keeps an active linked Asset Under Maintenance.
The public reference, Maintenance Request relation, assignment, and first `started_at` are
preserved. The assigned and currently exact-Facility-authorized Technician resumes Reopened work;
the next submission creates Attempt #2 without changing earlier records.

Technicians, attempt submitters, Coordinators, Administrators, other Requesters, anonymous users,
and forged form identities cannot perform normal Requester verification. The SRS does not approve
a fallback role, trigger, waiting period, or scope rule for this increment, so no fallback action
or UI is enabled. The model rejects an attempted authorized-fallback record until that policy is
validated in a later authorized increment.

## Maintenance history

Authorized WorkOrder history groups each attempt with its snapshot, evidence, and accepted
verification. Asset and Facility maintenance-history routes reuse current role and exact-Facility
visibility. The originating Requester can see the history and protected resolution evidence for
the Requester's own WorkOrder. Retained attempt, evidence, verification, PM plan, and PM completion
records have no ordinary delete operation.

## Preventive Maintenance

`PreventiveMaintenancePlan` records Facility, optional compatible Asset, category, instructions,
frequency in days, next due time, assigned Technician, active state, creator, and last completion.
Coordinator management is limited to current exact-Facility scope; Administrator management is
global; Technician access is limited to currently assigned and authorized plans. Due and overdue
are derived values.

The SRS requires PM completion tracking and next-due advancement, so
`PreventiveMaintenanceCompletion` retains the assigned Technician, server completion time, note,
previous due time, and resulting due time. Completion locks the plan, rechecks authorization and
eligibility, prevents completing a future occurrence, creates one retained occurrence record,
and advances `next_due_at` atomically. PM completion does not create a WorkOrder because the SRS
does not require that integration; corrective WorkOrder architecture remains unchanged.

## Verification evidence

The developer suite includes Fixed and Not Fixed transitions, same-WorkOrder reopening,
`started_at` preservation, Attempt #2 creation, exact evidence and verification association,
one-verification-per-attempt, actor forgery and CSRF negatives, fallback rejection, history scope,
Asset final states, PM authorization/completion/recurrence, PM-to-WorkOrder separation, and an
actual v0.6-to-v0.7 data-migration preservation test. PostgreSQL is the sole configured database.
Formal UAT, deployment, production usage, stakeholder acceptance, and performance claims are not
part of this engineering record.
