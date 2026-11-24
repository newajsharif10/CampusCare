# CampusCare v0.11.0 — Task 3 Report: Dashboards, Assets & Feature Simplification

**Date:** 2026-11-24  
**Workspace:** `D:\3-2\CSE 3200\v0.11.0\CampusCare`  
**Branch:** `recovery/v0.11.0`  
**Reference Document:** `docs/architecture/CampusCare_v0.11.0_Simplification_Blueprint.md` (Sections 7.2, 7.3)

---

## 1. Summary of Changes

Task 3 simplified the user experience across all four user roles by implementing focused, role-specific dashboards, adding direct action queues, deactivating peripheral feature clutter, and streamlining asset pages while preserving existing core functionality.

### A. Role-Specific Dashboards (`src/maintenance/visibility.py`, `src/maintenance/templates/maintenance/dashboard.html`)
- **Requester Dashboard:**
  - Metrics cards: `My Total Requests`, `Awaiting Review`, `Needs Verification`, `Resolved & Closed`.
  - Queue: Direct verification queue with table showing pending work orders and an immediate "Review resolution" button.
  - Role data strictly scoped to records owned by the requesting user.
- **Facility Coordinator Dashboard:**
  - Metrics cards: `Pending Review`, `Active Work Orders`, `Reopened Work Orders`, `Overdue Work Orders`.
  - Queue: `Incoming Requests Awaiting Review & Assignment` table with an immediate "Review & Assign" button linking directly to the unified approval action.
  - Strictly scoped to the coordinator's facility responsibility boundaries.
- **Maintenance Technician Dashboard:**
  - Metrics cards: `Assigned`, `In Progress`, `On Hold`, `Reopened / Needs Attention`.
  - Queue: `My Assigned Work Queue` prioritizing active work orders by due date with an immediate "Open Work Order" button.
  - Strictly scoped to work orders assigned to the technician within their authorized facilities.
- **Administrator Dashboard:**
  - Metrics cards: `Total Requests`, `Active Work Orders`, `Registered Facilities`, `Total Assets`.
  - Queue: `Recent Campus Maintenance Activity` showing recent campus-wide work orders.
  - Full campus-wide visibility without workflow execution impersonation.

### B. Peripheral UI Deactivation
- **QR Code Generation:** Removed QR code display and download sections from `asset_detail.html` and cleaned up CSS rules in `site.css`. Backend route preserved.
- **Preventive Maintenance Entry Points:** Deactivated PM metric cards from dashboards; PM routes preserved in backend without UI clutter.
- **Recurring-Fault Insight Banners:** Removed recurring-fault candidate banners from `asset_detail.html` and `asset_maintenance_history.html`. Underlying analytical functions preserved.
- **Complex Escalation Badges:** Removed escalation level badges from `work_order_detail.html` and removed management watch section from dashboard.
- **Global Search & Notifications:** Removed from primary navigation in Task 1; preserved in backend.

### C. Asset and Facility Pages (`src/templates/facilities/asset_detail.html`, `src/static/css/site.css`)
- Streamlined `asset_detail.html` to clearly emphasize:
  - Asset code identifier and name.
  - Facility and room location with direct link.
  - Current condition with Bootstrap badge styling (`Operational`, `Under Maintenance`, `Retired`).
  - Active maintenance: preserved the v0.10.0 `Current maintenance` table displaying authorized open work orders.
  - Maintenance history quick link button.
- Cleaned up unused styles in `src/static/css/site.css`.

---

## 2. Changed Files

1. `src/maintenance/visibility.py`
2. `src/maintenance/templates/maintenance/dashboard.html`
3. `src/templates/facilities/asset_detail.html`
4. `src/maintenance/templates/maintenance/work_order_detail.html`
5. `src/maintenance/templates/maintenance/asset_maintenance_history.html`
6. `src/static/css/site.css`
7. `src/maintenance/test_v08_visibility.py`

---

## 3. Automated Test Evidence

### A. Dashboard & Visibility Test Suite
```
.venv\Scripts\python.exe src\manage.py test maintenance.test_v08_visibility.DashboardVisibilityTests
Ran 11 tests in 15.726s
OK
```
Tests verified:
- Independent metric cards and queues across all four roles.
- Cross-role authorization isolation (users cannot access or see unauthorized records).
- Deactivation of peripheral UI features (QR code, recurring-fault banners, PM cards, escalation badges).
- Overdue metric accuracy and accountability.

### B. Full Test Suite Across All Project Applications
```
.venv\Scripts\python.exe src\manage.py test accounts config facilities maintenance
Ran 226 tests in 356.205s
OK (0 failures, 0 errors)
```

---

## 4. Git Diff Summary (Task 3 files)

```
 src/maintenance/templates/maintenance/asset_maintenance_history.html |   1 -
 src/maintenance/templates/maintenance/dashboard.html                 | 233 ++++++++++++++++---
 src/maintenance/templates/maintenance/work_order_detail.html         |   1 -
 src/maintenance/test_v08_visibility.py                               |  67 ++++++
 src/maintenance/visibility.py                                        | 246 ++++++++++++++-------
 src/static/css/site.css                                              |   2 -
 src/templates/facilities/asset_detail.html                           | 105 +++++++--
 7 files changed, 524 insertions(+), 131 deletions(-)
```

---

## 5. Security & Boundary Verification
- Local development databases, `.env`, `.venv`, and `test_accounts.local.txt` remain untouched.
- Facility responsibility boundaries strictly verified across all role views.
- No schema migrations or model deletions.
- Working tree uncommitted on branch `recovery/v0.11.0`.

