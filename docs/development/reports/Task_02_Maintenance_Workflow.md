# CampusCare v0.11.0 — Task 2 Report: Complete Maintenance Workflow Simplification

**Date:** 2026-11-24  
**Workspace:** `D:\3-2\CSE 3200\v0.11.0\CampusCare`  
**Branch:** `recovery/v0.11.0`  
**Reference Document:** `docs/architecture/CampusCare_v0.11.0_Simplification_Blueprint.md` (Sections 6.2, 6.3, 6.4)

---

## 1. Summary of Changes

Task 2 implements the core maintenance workflow simplification for CampusCare v0.11.0, unifying request approval and technician assignment into a single coordinator transaction, streamlining technician task execution, and reinforcing requester verification accountability with single-work-order reopening.

### A. Unified Coordinator Approval & Assignment
- **Model Adjustments (`src/maintenance/models.py`):**
  - Updated `MaintenanceRequest.approve(actor)` and `reject(actor, reason)` to allow execution from either `SUBMITTED` or `UNDER_REVIEW` states, automatically setting `review_started_at` if not already populated.
  - Updated `WorkOrder.clean()` to permit new instances to be initialized directly in `Status.ASSIGNED` (in addition to `Status.OPEN`), preserving PostgreSQL check constraints.
  - Added facility technician eligibility validation during `WorkOrder.clean()` when assigned.
- **Form Implementation (`src/maintenance/forms.py`):**
  - Created `ApproveAndAssignWorkOrderForm` with:
    - `priority`: Controlled choices (Low, Medium, High, Urgent).
    - `due_at`: Timezone-aware datetime-local field with future-date validation (`clean_due_at`).
    - `assigned_technician`: Filtered dropdown showing only active technicians eligible for the request's facility via current `ResponsibilityAssignment` and `FacilityScopeBinding`.
- **View & Transaction Handling (`src/maintenance/views.py`):**
  - Implemented `ApproveAndAssignView(CoordinatorRequiredMixin, View)`:
    - Validates coordinator responsibility scope for the facility.
    - Validates `ApproveAndAssignWorkOrderForm`.
    - In an atomic transaction (`transaction.atomic()`):
      - Locks the request row via `select_for_update(of=("self",))`.
      - Verifies the request is in `SUBMITTED` or `UNDER_REVIEW` and has no existing `WorkOrder`.
      - Approves the request (`locked_request.approve(request.user)`).
      - Creates a `WorkOrder` directly in `Status.ASSIGNED` with assignment metadata (`assigned_technician`, `assigned_by`, `assigned_at`).
      - Records a `WorkOrderEvent` with `event_type=ASSIGNED`.
      - Issues a `Notification` to the assigned technician.
    - Gracefully handles PostgreSQL locking, database duplicate prevention, and form validation errors with inline feedback.
  - Registered route `requests/<uuid:reference>/approve-and-assign/` in `src/maintenance/urls.py`.
- **Template (`src/maintenance/templates/maintenance/request_detail.html`):**
  - Replaced the multi-step "Start Review" / "Approve Request" flow with a unified "Approve & Assign Technician" card and "Reject Request" card with rejection reason field.

### B. Technician Workflow
- Preserved and verified the scoped lifecycle for assigned technicians:
  - Viewing assigned work orders scoped strictly to their facility responsibilities.
  - Starting work orders (`Status.ASSIGNED` &rarr; `Status.IN_PROGRESS`).
  - Updating diagnostic notes, repair actions, and materials used.
  - Adding timestamped, append-only progress notes.
  - Placing work on hold with an accountable reason (`Status.ON_HOLD`) and resuming work.
  - Submitting resolution with mandatory image evidence (`Status.VERIFICATION_PENDING`).

### C. Requester Verification & Reopening
- Verified and reinforced requester verification accountability:
  - If verified as **Fixed**:
    - `WorkOrder.status` transitions to `CLOSED`.
    - Associated `Asset.status` automatically transitions to `OPERATIONAL`.
    - Verification and closure events recorded.
  - If verified as **Not Fixed**:
    - Reopens the **exact same WorkOrder** (`status` &rarr; `REOPENED`).
    - Increments `reopen_count += 1` and records `reopened_at`.
    - Preserves historical attempts and WorkOrder PK identity without duplicate WorkOrders.
    - Linked `Asset` remains `UNDER_MAINTENANCE`.
    - Assigned technician resumes work and submits subsequent resolution attempts under the same WorkOrder.

---

## 2. Changed Files

1. `src/maintenance/models.py`
2. `src/maintenance/forms.py`
3. `src/maintenance/views.py`
4. `src/maintenance/urls.py`
5. `src/maintenance/templates/maintenance/request_detail.html`
6. `src/maintenance/test_work_orders.py`
7. `src/maintenance/test_v08_visibility.py`

---

## 3. Automated Test Evidence

### A. Focused Maintenance Test Suite
```
.venv\Scripts\python.exe src\manage.py test maintenance.test_work_orders.UnifiedApproveAndAssignTests
Ran 6 tests in 30.517s
OK
```
Tests verified:
- `test_approve_and_assign_success`: Atomic request approval + direct WorkOrder creation in ASSIGNED state with event and technician notification.
- `test_approve_and_assign_past_due_date_rejected`: Validation error for past due dates; atomic rollback.
- `test_approve_and_assign_ineligible_technician_rejected`: Facility authorization scope boundary enforcement.
- `test_approve_and_assign_duplicate_prevented`: Multiple submissions prevented; no duplicate WorkOrder created.
- `test_approve_and_assign_unauthorized_roles_forbidden`: Requesters and technicians forbidden (HTTP 403).
- `test_request_detail_shows_approve_and_assign_form_for_coordinator`: UI card rendered only for authorized coordinators.

### B. Navigation Visibility Test Suite
```
.venv\Scripts\python.exe src\manage.py test maintenance.test_v08_visibility.VisibilityNavigationTests
Ran 1 test in 10.355s
OK
```

### C. Regression Test Suite across Modified Apps
```
.venv\Scripts\python.exe src\manage.py test accounts config maintenance
Ran 195 tests in 333.871s
OK (0 failures, 0 errors)
```

---

## 4. Git Diff Summary

```
 src/maintenance/forms.py                           |  49 +++++++
 src/maintenance/models.py                          |  25 +++-
 src/maintenance/templates/maintenance/request_detail.html |  80 +++++++++---
 src/maintenance/test_v08_visibility.py             |   9 +-
 src/maintenance/test_work_orders.py                | 144 ++++++++++++++++++++-
 src/maintenance/urls.py                            |   5 +
 src/maintenance/views.py                           | 132 ++++++++++++++++++-
 7 files changed, 411 insertions(+), 33 deletions(-)
```

---

## 5. Security & Boundary Verification
- Local dev database and credentials remained untouched.
- `.env`, `.venv`, and `test_accounts.local.txt` remain completely excluded and intact.
- Facility responsibility boundaries strictly maintained across coordinators and technicians.
- Working tree uncommitted on branch `recovery/v0.11.0`.

