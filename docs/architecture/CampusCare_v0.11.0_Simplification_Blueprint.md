# CAMPUSCARE v0.11.0 — FINAL SIMPLIFICATION BLUEPRINT & IMPLEMENTATION PLAN

**Course:** CSE 3200 — Software Development Project II  
**Institution:** Rajshahi University of Engineering & Technology (RUET)  
**Target Increment:** v0.11.0 (Core Simplification, Workflow Focus, and Demonstration Polish)  
**Baseline Commit:** `a4dd35c` (`recovery/v0.11.0`)  
**Baseline Test Evidence:** 217 tests passing (0 failures, 0 errors)  
**Document Status:** Approved Architecture Blueprint  

---

## 1. Executive Summary & Simplification Objectives

### 1.1 Context and Background
CampusCare was conceived as a university facility maintenance, asset lifecycle, and service accountability platform for Rajshahi University of Engineering & Technology (RUET). Throughout increments v0.1 through v0.10, the platform incorporated extensive architectural layers, including fine-grained responsibility scopes, scope bindings, multi-tier derived escalations, recurring-fault statistical windows, QR code generators, preventive maintenance (PM) scheduling, and complex multi-status workflows.

While architecturally comprehensive, this feature breadth introduced unnecessary friction for real-world campus users and created cluttered user journeys during demonstrations. The primary goal of **v0.11.0** is to execute a **disciplined simplification**: stripping away peripheral overhead to expose a rock-solid, intuitive, reliable, and demonstrably clear university maintenance system.

### 1.2 Core Product Philosophy
> **"One Issue, One Assignment, One Repair, One Verification."**

CampusCare is focused around its central human workflow:
1. **Report:** A Requester (Student, Teacher, or Staff) reports a campus facility problem with optional photo evidence.
2. **Review & Assign:** A Facility Coordinator reviews the request and in **one single operation** approves it and directly assigns an eligible Maintenance Technician with an official priority and deadline.
3. **Repair:** The assigned Technician acknowledges the work, executes the physical repair, logs materials/notes, and submits resolution details with photo evidence.
4. **Verify / Reopen:** The original Requester inspects the completed repair and either verifies it as **Fixed** (closing the work order and returning the asset to operational status) or marks it **Not Fixed** (reopening the **same** work order for further technician action).

### 1.3 Key Simplification Objectives
1. **Streamline Request Approval & Assignment:** Eliminate the disjointed 2-step process (Approve &rarr; Create Work Order Open &rarr; Assign Technician). Unify approval and technician assignment into a single coordinator action.
2. **Remove Authentication Clutter:** Eliminate the confusing 4-way workspace selector on the login screen. Credentials strictly dictate roles; requesters self-register, while coordinators and technicians are provisioned by the Administrator.
3. **Deactivate Non-Essential Modules Safely:** Gracefully deactivate and hide peripheral features (Preventive Maintenance schedules, QR code generators, recurring-fault statistics, multi-level escalation engines, and complex reports) without destructive database migrations or schema drops.
4. **Tailor Navigation & Dashboards to Roles:** Strip down navigation bars and dashboards to present clean, actionable queues for each of the four roles.
5. **Establish Concrete RUET Demonstration Scenarios:** Ground all system entities in realistic RUET locations (e.g., Dr. Q.K. Ahmad Bhaban / CSE Building, Shahid Shohidul Islam Hall, Central Library, Medical Center) to provide an engaging, flawless live demonstration.
6. **Preserve Database & Test Integrity:** Retain existing models and historical data structures to prevent breaking migrations; adapt tests so the test suite remains 100% green.

---

## 2. Current Architecture & Application Inventory

CampusCare is implemented as a server-rendered Django monolith running Python 3.14 / Django 5.2 with PostgreSQL.

```text
CampusCare/
├── docs/
│   ├── architecture/                  # Architectural blueprints (v0.11.0)
│   ├── proposal/                      # Initial project proposal
│   ├── srs/                           # Software Requirements Specification
│   ├── progress/                      # Historical development logs (v0.1 - v0.9)
│   └── testing/                       # Release readiness and defect matrices (v0.10.0)
├── src/
│   ├── accounts/                      # Identity, roles, responsibility scopes
│   ├── config/                        # Django root settings, URLs, global views
│   ├── facilities/                    # Facility tree, asset registry, scope bindings
│   ├── maintenance/                   # Requests, work orders, workflow engine, visibility
│   ├── static/                        # Bootstrap 5, custom CSS, site assets
│   ├── templates/                     # Role-based Django templates
│   └── manage.py
├── .env.example
├── .gitignore
├── README.md
└── requirements.txt
```

### 2.1 Application Inventory

| App | Core Responsibility | Key Files | Existing Modules |
| :--- | :--- | :--- | :--- |
| **accounts** | Identity, authentication, custom `User` model, role choices, responsibility scopes and assignments | `models.py`, `views.py`, `forms.py`, `permissions.py`, `admin.py`, `urls.py` | `User`, `ResponsibilityScope`, `ResponsibilityAssignment`, `ResponsibilityAssignmentEvent` |
| **facilities** | Facility hierarchy, asset categories, physical assets, QR generation, scope-to-facility bindings | `models.py`, `views.py`, `forms.py`, `permissions.py`, `admin.py`, `urls.py` | `Facility`, `AssetCategory`, `Asset`, `FacilityScopeBinding` |
| **maintenance** | Core maintenance requests, attachments, work orders, events, resolution attempts, verification, notes, PM, insights, visibility | `models.py`, `views.py`, `forms.py`, `permissions.py`, `visibility.py`, `insights.py`, `urls.py` | `MaintenanceCategory`, `MaintenanceRequest`, `MaintenanceRequestAttachment`, `WorkOrder`, `WorkOrderEvent`, `WorkOrderResolutionAttempt`, `WorkOrderResolutionEvidence`, `WorkOrderVerification`, `WorkOrderMaintenanceNote`, `PreventiveMaintenancePlan`, `PreventiveMaintenanceCompletion`, `Notification` |
| **config** | Global settings, top-level routing, standard HTTP handlers, home/help views | `settings.py`, `urls.py`, `views.py` | Home, Help Center, global error handlers |

---

## 3. Existing Model & Database Relationship Analysis

### 3.1 Existing Data Models

```mermaid
erDiagram
    User ||--o{ ResponsibilityAssignment : "holds"
    User ||--o{ MaintenanceRequest : "submits (requester)"
    User ||--o{ MaintenanceRequest : "reviews (coordinator)"
    User ||--o{ WorkOrder : "creates (coordinator)"
    User ||--o{ WorkOrder : "assigned to (technician)"
    User ||--o{ WorkOrderEvent : "logs actor"
    User ||--o{ WorkOrderVerification : "verifies (requester)"

    ResponsibilityScope ||--o{ ResponsibilityAssignment : "scopes"
    ResponsibilityScope ||--o{ FacilityScopeBinding : "binds"

    Facility ||--o{ Facility : "parent/child"
    Facility ||--o{ FacilityScopeBinding : "bound to"
    Facility ||--o{ Asset : "houses"
    Facility ||--o{ MaintenanceRequest : "located at"

    AssetCategory ||--o{ Asset : "classifies"
    Asset ||--o{ MaintenanceRequest : "targets"

    MaintenanceCategory ||--o{ MaintenanceRequest : "categorizes"
    MaintenanceRequest ||--o{ MaintenanceRequestAttachment : "contains"
    MaintenanceRequest ||--o| WorkOrder : "authorizes (1:1)"

    WorkOrder ||--o{ WorkOrderEvent : "records timeline"
    WorkOrder ||--o{ WorkOrderMaintenanceNote : "logs notes"
    WorkOrder ||--o{ WorkOrderResolutionAttempt : "attempts"
    WorkOrderResolutionAttempt ||--o{ WorkOrderResolutionEvidence : "supplies proof"
    WorkOrderResolutionAttempt ||--o| WorkOrderVerification : "verified by (1:1)"

    Facility ||--o{ PreventiveMaintenancePlan : "applies to"
    PreventiveMaintenancePlan ||--o{ PreventiveMaintenanceCompletion : "tracks"
```

### 3.2 Evaluation Against Simplification Principles
1. **Preserve Custom User:** The project already features a robust `accounts.User` (subclassing `AbstractUser`) with a `software_role` field (`requester`, `facility_coordinator`, `maintenance_technician`, `administrator`). There is **no need** for a separate `UserProfile` table.
2. **Do Not Artificially Compress into 6 Models:** Forcing a naive 6-model constraint would destroy critical relational integrity (e.g., dropping `WorkOrderEvent` or `WorkOrderResolutionEvidence`). Retaining these models provides bulletproof auditability and defense against race conditions.
3. **No Destructive Drops:** Models slated for deferral (`PreventiveMaintenancePlan`, `PreventiveMaintenanceCompletion`, `Notification`) remain in the codebase and schema. Their routes and UI triggers are simply hidden or bypassed, guaranteeing zero database migration breakage.

---

## 4. Final Responsibilities & Permissions for All Four Roles

| Feature / Action | Requester | Facility Coordinator | Maintenance Technician | Administrator |
| :--- | :---: | :---: | :---: | :---: |
| **Self-Registration** | Yes (Public) | No (Admin creates) | No (Admin creates) | No (Seeded/Admin) |
| **Login Experience** | Standard form | Standard form | Standard form | Standard form |
| **Submit Maintenance Request** | Yes | No | No | Yes (Testing/Admin) |
| **View Own Requests & Status** | Yes (Own only) | All in assigned scope | All assigned | All campus |
| **Review / Reject Request** | No | Yes (In scope) | No | Yes |
| **Approve & Directly Assign Work** | No | Yes (In scope) | No | Yes |
| **Acknowledge / Start Work Order** | No | No | Yes (Assigned only) | No (Technician only) |
| **Update Work Details & Notes** | No | No | Yes (Assigned only) | No (Technician only) |
| **Place On Hold / Resume Work** | No | No | Yes (Assigned only) | No (Technician only) |
| **Submit Resolution with Evidence** | No | No | Yes (Assigned only) | No (Technician only) |
| **Verify Repair (Fixed / Reopen)** | Yes (Owner only) | No | No | No (Requester only) |
| **Manage Facilities & Assets** | Read-only list | Scoped read-only | Scoped read-only | Full CRUD |
| **Manage Users & Role Assignment**| No | No | No | Full CRUD |

### 4.1 Role Invariants & Safeguards
- **Technician Independence:** A Technician can **never** verify their own work (`can_verify_as_requester` checks `user.pk != work_order.assigned_technician_id`).
- **Coordinator Scope Confinement:** Coordinators can only approve requests and assign work for facilities within their active `ResponsibilityScope` bindings.
- **Requester Ownership:** Only the exact user who submitted the request can execute verification or trigger a reopen.
- **Fail-Closed Permissions:** Unauthenticated users or users lacking required roles receive an immediate HTTP 403 Forbidden.

---

## 5. Simplified Request & Work-Order Lifecycle

```mermaid
stateDiagram-v2
    direction LR

    [*] --> Submitted : Requester submits issue

    state MaintenanceRequest {
        Submitted --> Approved : Coordinator Approves & Assigns
        Submitted --> Rejected : Coordinator Rejects (with reason)
        Rejected --> [*]
    }

    state WorkOrder {
        Approved --> Assigned : Direct atomic creation
        Assigned --> InProgress : Technician starts work
        InProgress --> OnHold : Hold needed (reason required)
        OnHold --> InProgress : Technician resumes
        InProgress --> VerificationPending : Resolution + Photo Evidence submitted
        VerificationPending --> Closed : Requester verifies FIXED
        VerificationPending --> Reopened : Requester reports NOT FIXED
        Reopened --> InProgress : Technician resumes work
        Closed --> [*]
    }
```

### 5.1 The Unified "Approve & Assign" Action
In v0.10.0, a Coordinator had to approve a request, navigate to a separate view to create an unassigned `OPEN` Work Order, and then navigate to a third view to assign a technician. 

In **v0.11.0**, this is unified into a single atomic transaction:
- The Coordinator clicks **"Approve & Assign"** on the Request detail page.
- A single modal or streamlined form captures:
  1. **Work Priority:** `Low`, `Medium`, `High`, `Urgent`
  2. **Due Date & Time:** `due_at` (must be future-dated)
  3. **Assigned Technician:** Dropdown populated exclusively with active Technicians eligible for that facility.
- Upon submission:
  - `MaintenanceRequest.status` transitions from `SUBMITTED` &rarr; `APPROVED`.
  - `WorkOrder` is created atomically in `status=WorkOrder.Status.ASSIGNED`.
  - `WorkOrderEvent` logs both creation and assignment.
  - The system redirects directly to the newly created Work Order detail view.

### 5.2 Requester Verification & Single Work Order Reopening
When a repair is submitted for verification:
- Requester clicks **"Verify Repair"**.
- Choices:
  - **Fixed:** Sets `WorkOrder.status = CLOSED`, updates linked `Asset.status = OPERATIONAL`, records `WorkOrderVerification(outcome="fixed")`, and appends a `CLOSED` event.
  - **Not Fixed:** Requires a detailed comment explaining what remains unresolved. Atomically updates `WorkOrder.status = REOPENED`, increments `WorkOrder.reopen_count += 1`, updates `WorkOrder.reopened_at`, keeps linked `Asset.status = UNDER_MAINTENANCE`, records `WorkOrderVerification(outcome="not_fixed")`, and appends a `REOPENED` event.
- **Strict Rule:** **No new duplicate Work Order is created.** The existing Work Order retains its reference, history, and timeline, and seamlessly transitions back to `IN_PROGRESS` when the technician resumes work.

---

## 6. Feature-by-Feature KEEP / MODIFY / REMOVE / DEFER Decisions

| Component / Feature | Decision | v0.10 State | v0.11 Simplified Implementation | Rationale |
| :--- | :---: | :--- | :--- | :--- |
| **Authentication & Roles** | **MODIFY** | 4-way workspace selector radio buttons on login screen | Clean login form (Username & Password only). Self-registration for Requesters only. | Workspace cards were purely cosmetic, confusing users into thinking roles could be switched at login. |
| **Facility Tree & Assets** | **KEEP** | Full hierarchy + Asset Registry | Retain model structure; Admin manages, others view in context. | Essential for campus maintenance context (buildings, floors, rooms). |
| **Maintenance Requests** | **KEEP** | Title, description, category, facility, asset, photo, duplicate warning | Keep intact with clean styling. | Core entry point for all maintenance activity. |
| **Request Approval & Assignment** | **MODIFY** | 3 separate actions across 3 screens | Unified atomic **"Approve & Assign"** action on Request detail page. | Dramatically speeds up demonstration and mirrors real coordinator workflow. |
| **Technician Repair Execution** | **KEEP** | Start, details (diagnosis, repair action, materials), notes, hold/resume | Keep intact. Straightforward, accountable, and transparent. | Showcases technician responsibility and repair accountability. |
| **Resolution Evidence** | **KEEP** | Required photo evidence + summary | Retain requirement for photo evidence on resolution attempt. | Crucial demonstration feature proving physical work completion. |
| **Requester Verification** | **KEEP** | Fixed or Not Fixed with mandatory comment | Retain intact; Reopens same Work Order. | Key accountability feature distinguishing CampusCare from generic ticketing systems. |
| **Work Order History / Timeline**| **KEEP** | Append-only event log (`WorkOrderEvent`) | Display as clean vertical visual timeline. | High demo impact; provides clear chronological narrative of work. |
| **Overdue Work Indicators** | **KEEP** | Derived overdue status (`due_at < now`) | Simple non-intrusive badge (`Overdue`) in lists and detail headers. | Clear indicator without requiring complex background cron jobs. |
| **Role-Specific Dashboards** | **MODIFY** | Complex metrics with statistical calculations | Clean summary cards showing immediate action queues per role. | Replaces clutter with actionable task counters. |
| **QR Code Generation** | **DEFER** | `AssetQRCodeView`, SVG download | Remove QR button from Asset detail and nav; keep code inactive. | Peripheral feature that distracts from core repair lifecycle demo. |
| **Preventive Maintenance (PM)** | **DEFER** | Schedules, plans, completion logs | Remove PM links from nav and dashboards; retain database models. | PM is secondary to corrective maintenance and clutters the UI. |
| **Recurring-Fault Insights** | **DEFER** | Statistical 90-day window queries | Remove banner from Asset detail; retain helper function. | Unneeded for standard demonstration scenarios. |
| **Two-Level Escalation Engine** | **DEFER** | Level 1/2 escalation filters and badges | Remove escalation badges from UI; rely solely on `Overdue` badge. | Simplifies status vocabulary and avoids arbitrary rule explanations. |
| **Global Search & Custom Reports**| **DEFER** | Advanced multi-filter search and work order report | Remove Search and Reports from navbar; keep in-list filtering. | In-list search/filtering on Requests and Work Orders is sufficient. |
| **In-App Notification Center** | **DEFER** | Notification bell icon and notification list | Remove bell icon from navbar; rely on dashboard action queues. | Dashboard already surfaces pending actions cleanly. |

---

## 7. Final Screen & Navigation Structure for Each Role

### 7.1 Primary Navigation Bar

```text
[Brand: CampusCare]   [Role-Specific Links] ...              [User Menu: Full Name (Role) v]
                                                               ├── Profile
                                                               └── Sign out
```

- **Requester:**
  - `[Dashboard]` &rarr; `/dashboard/`
  - `[Report Issue]` &rarr; `/maintenance/requests/new/`
  - `[My Requests]` &rarr; `/maintenance/requests/`
- **Facility Coordinator:**
  - `[Dashboard]` &rarr; `/dashboard/`
  - `[Requests]` &rarr; `/maintenance/requests/`
  - `[Work Orders]` &rarr; `/maintenance/work-orders/`
  - `[Facilities]` &rarr; `/facilities/`
  - `[Assets]` &rarr; `/facilities/assets/`
- **Maintenance Technician:**
  - `[Dashboard]` &rarr; `/dashboard/`
  - `[My Work Orders]` &rarr; `/maintenance/work-orders/`
- **Administrator:**
  - `[Dashboard]` &rarr; `/dashboard/`
  - `[Requests]` &rarr; `/maintenance/requests/`
  - `[Work Orders]` &rarr; `/maintenance/work-orders/`
  - `[Facilities]` &rarr; `/facilities/`
  - `[Assets]` &rarr; `/facilities/assets/`
  - `[User Accounts]` &rarr; `/accounts/users/`

*Note: Help & Guide remains accessible via the footer.*

### 7.2 Dashboard Layout per Role

Each role lands on a customized `/dashboard/` displaying high-contrast metric cards that link directly to filtered list views:

1. **Requester Dashboard:**
   - **Cards:** `My Total Requests` | `Awaiting Review` | `Action Required: Needs Verification` | `Resolved & Closed`
   - **Queue:** Direct table of Work Orders awaiting the requester's verification.
2. **Facility Coordinator Dashboard:**
   - **Cards:** `Pending Review (Submitted)` | `Active Work Orders` | `Reopened Work Orders` | `Overdue Work Orders`
   - **Queue:** Urgent incoming requests awaiting approval and assignment.
3. **Maintenance Technician Dashboard:**
   - **Cards:** `Assigned (To Start)` | `In Progress` | `On Hold` | `Reopened (Needs Attention)`
   - **Queue:** Prioritized list of work orders assigned to the logged-in technician.
4. **Administrator Dashboard:**
   - **Cards:** `Total Requests` | `Active Work Orders` | `Registered Facilities` | `Total Assets`
   - **Queue:** Recent campus maintenance activity and quick links to user/facility administration.

---

## 8. Required Backend & Frontend Changes

### 8.1 Backend Code Adjustments

#### A. Authentication & Accounts (`src/accounts/`)
1. **`forms.py` (`CampusCareAuthenticationForm`):**
   - Remove `selected_workspace` choice field.
   - Retain standard Bootstrap username and password widgets.
2. **`views.py` (`CampusCareLoginView`):**
   - Remove workspace mismatch message handling in `form_valid()`.
   - On successful login, smoothly redirect to `LOGIN_REDIRECT_URL` (`dashboard`).

#### B. Unified Approval & Assignment (`src/maintenance/`)
1. **`forms.py`:**
   - Create `ApproveAndAssignWorkOrderForm`:
     - `priority`: ChoiceField (`Low`, `Medium`, `High`, `Urgent`)
     - `due_at`: DateTimeField with `DateTimeLocalInput`
     - `assigned_technician`: ModelChoiceField filtered by `technicians_eligible_for_facility(facility)`
2. **`models.py` (`WorkOrder`):**
   - Support creating `WorkOrder` directly with `status=WorkOrder.Status.ASSIGNED`, populating `assigned_technician`, `assigned_by`, and `assigned_at` at creation time.
   - *Compatibility note:* Existing model constraints already support this:
     ```python
     Q(status__in=("assigned", ...), assigned_technician__isnull=False, assigned_by__isnull=False, assigned_at__isnull=False)
     ```
3. **`views.py`:**
   - Update or replace `WorkOrderCreateView` to handle unified approval and assignment:
     - Validates that the request is currently `SUBMITTED`.
     - In one atomic transaction:
       1. Calls `maintenance_request.approve(coordinator)`.
       2. Instantiates `WorkOrder` in `status=ASSIGNED` with assigned technician.
       3. Logs `WorkOrderEvent` (Created & Assigned).
     - Redirects to `work-order-detail`.
   - Retire the old separate `StartReviewView` and orphan `WorkOrderAssignView` from normal navigation.

#### C. Visibility & Insights (`src/maintenance/visibility.py` & `insights.py`)
1. **`visibility.py`:**
   - Simplify `DashboardView`: Remove PM queries, recurring-fault checks, and escalation level metrics.
   - Retain core overdue calculation (`overdue_work_orders`).
2. **`insights.py`:**
   - Retain file for reference, but remove calls from dashboard and asset detail views.

### 8.2 Frontend & Template Adjustments

1. **`src/templates/base.html`:**
   - Clean up top navigation bar: Remove `PM`, `Reports`, `Search`, and the `Notification` bell icon.
   - Ensure clean, mobile-responsive layout for the 4 role menus.
2. **`src/templates/registration/login.html`:**
   - Remove the `<fieldset aria-describedby="workspace-help">` and the 4 workspace radio cards.
   - Present a clean, focused login card with Username, Password, "Sign in" button, and link to Requester Registration.
3. **`src/templates/maintenance/request_detail.html`:**
   - Replace the multi-step review/approve/create-WO buttons with:
     - **"Approve & Assign Technician"** (opens modal or clean embedded form)
     - **"Reject Request"** (opens rejection reason modal)
4. **`src/templates/facilities/asset_detail.html`:**
   - Remove QR code section (`.qr-section`) and recurring-fault warning banners.
   - Preserve asset core data, current active maintenance table, and historical maintenance link.
5. **`src/static/css/site.css`:**
   - Prune unused styles related to `.workspace-grid`, `.workspace-card`, and complex dashboard graphs. Ensure timeline and status badges look sharp and modern.

---

## 9. Database Migration & Backward-Compatibility Considerations

### 9.1 Zero Breaking Migrations Principle
- **No Schema Deletions:** Under no circumstances should `DROP TABLE` or `RemoveField` migrations be run against deferred features (`PreventiveMaintenancePlan`, `Notification`, etc.).
- **Preserve Historical Migrations:** The migration histories across `accounts`, `facilities`, and `maintenance` remain completely untouched.
- **Status Value Continuity:** `WorkOrder.Status.OPEN` remains in `models.py` choice definitions so existing database rows remain valid, even though all new v0.11 work orders transition immediately to `ASSIGNED`.

---

## 10. Security & Authorization Requirements

1. **Role Enforcement:** Strict verification of `user.software_role` across all views using standard mixins (`RequesterRequiredMixin`, `CoordinatorRequiredMixin`, `AdministratorRequiredMixin`, `WorkOrderAccessMixin`).
2. **Scope Boundaries:** Coordinators can only assign technicians to facilities bound to their active responsibility scope.
3. **Technician Isolation:** Technicians can only view and update work orders explicitly assigned to them (`work_orders_visible_to` filters by `assigned_technician=user`).
4. **Verification Safeguards:** Only the originating requester can verify a work order; technicians are strictly prohibited from verifying their own resolutions.
5. **Upload Protection:** Evidence file uploads strictly enforce whitelist extensions (`.jpg`, `.jpeg`, `.png`, `.webp`), size limits (max 5MB), and server-generated unique filenames (`uuid4`) to eliminate directory traversal risks.

---

## 11. RUET Demonstration Scenarios & Sample Data Plan

To deliver an engaging, locally recognizable demonstration for CSE 3200 at RUET, the system will be provisioned with realistic campus entities:

### 11.1 Campus Facility Hierarchy
- **Campus:** RUET Main Campus
  - **Academic Zone:**
    - `FAC-CSE`: Dr. Q.K. Ahmad Bhaban (Department of CSE)
      - `CSE-LAB1`: Software Engineering Lab (Room 301)
      - `CSE-LAB2`: Network & Systems Lab (Room 302)
      - `CSE-SEM`: Department Seminar Library (Room 205)
    - `FAC-ECE`: Electrical & Computer Engineering (ECE) Building
    - `FAC-ME`: Mechanical Engineering Building
    - `FAC-LIB`: Central Library Building
  - **Residential Zone:**
    - `HALL-SI`: Shahid Shohidul Islam Hall
    - `HALL-TA`: Shahid Abdul Hamid Hall
    - `HALL-RH`: Tin Shed Hall / Extension
  - **Administrative & Utility Zone:**
    - `FAC-ADM`: Administrative Building
    - `FAC-MED`: RUET Medical Center
    - `FAC-SUB`: Central Electrical Substation

### 11.2 Maintainable Assets
- `RUET-AC-042`: Split AC 2.0 Ton (Gree) — Software Engineering Lab (Room 301)
- `RUET-PRJ-015`: Ceiling Multimedia Projector (Epson) — Seminar Library (Room 205)
- `RUET-NET-008`: 48-Port Gigabit Core Switch (Cisco) — CSE Server Room
- `RUET-PMP-003`: Water Booster Pump 5HP — Shahid Shohidul Islam Hall
- `RUET-GEN-001`: 500kVA Diesel Standby Generator — Central Substation

### 11.3 Demonstration User Personas

| Username | Full Name | Role | Scope / Specialty |
| :--- | :--- | :--- | :--- |
| `requester.student` | Tanvir Ahmed | Requester | Student, Dept. of CSE |
| `requester.faculty` | Dr. Sayeed Hossain | Requester | Associate Professor, CSE |
| `coordinator.academic` | Engr. Rafiqul Islam | Facility Coordinator | Academic Buildings & Facilities |
| `coordinator.hall` | Mostafa Kamal | Facility Coordinator | Residential Halls |
| `tech.electric` | Kamal Uddin | Maintenance Technician | Electrical & Air Conditioning |
| `tech.network` | Suman Barua | Maintenance Technician | IT & Network Infrastructure |
| `tech.plumbing` | Abul Kashem | Maintenance Technician | Water Supply & Sanitary |
| `admin` | System Administrator | Administrator | Full Campus Operations |

### 11.4 Three Scripted Demonstration Scenarios

```mermaid
sequenceDiagram
    autonumber
    actor R as Requester (Tanvir)
    actor C as Coordinator (Rafiqul)
    actor T as Technician (Kamal)

    Note over R,T: Scenario 1: Flawless First-Time Fix
    R->>C: Submit Request (AC cooling failure in Software Lab)
    Note over C: Reviews request details and attached photo
    C->>T: "Approve & Assign" (Sets High Priority, Due in 2 days, Assigns Kamal)
    Note over T: Logs in, sees assigned work order on dashboard
    T->>T: Acknowledges & Starts Work (Asset -> Under Maintenance)
    T->>T: Logs details: Diagnosis & Capacitor replaced
    T->>R: Submits Resolution + Photo of running AC
    Note over R: Receives prompt on dashboard: "Needs Verification"
    R->>R: Tests AC in lab, clicks "Verify Repair" -> Marks FIXED
    Note over R,T: Work Order Closed, Asset -> Operational

    Note over R,T: Scenario 2: Reopen & Second-Cycle Fix
    R->>C: Submit Request (Projector flickers in Seminar Library)
    C->>T: "Approve & Assign" to Tech (Suman)
    T->>R: Replaces HDMI cable, submits resolution
    R->>T: Inspects, problem persists -> Marks NOT FIXED ("Still flickers when resolution is 1080p")
    Note over T: Same Work Order reopens automatically (reopen_count=1)
    T->>R: Replaces internal projector power board, resubmits resolution
    R->>R: Verifies fixed -> Work Order CLOSED
```

- **Scenario 3: Work Order On-Hold Management:** Technician starts repair on water booster pump, identifies required spare part not in campus inventory, places work order **On Hold** with mandatory reason (*"Awaiting 3-phase contactor delivery from Rajshahi market"*), and subsequently resumes work when parts arrive.

---

## 12. Automated Test & Acceptance Criteria

### 12.1 Existing Test Suite Status
The current baseline contains **217 automated tests**:
- `accounts/tests.py` & `test_v09_auth.py`: 32 tests (user roles, scopes, self-registration, user admin).
- `config/test_v09_ui.py`: 2 tests (UI layout, static resources, Help center).
- `facilities/tests.py`: 31 tests (facilities hierarchy, asset categories, asset lifecycle, scope bindings).
- `maintenance/tests.py`: 35 tests (maintenance categories, requests, attachments).
- `maintenance/test_work_orders.py`: 28 tests (work order creation, assignment, constraints).
- `maintenance/test_technician_workflow.py`: 29 tests (start, hold, resume, notes, resolution attempts).
- `maintenance/test_v07_verification_pm.py`: 24 tests (requester verification, reopen mechanics, PM completions).
- `maintenance/test_v08_visibility.py`: 24 tests (dashboards, search, work order reports).
- `maintenance/test_v09_functional.py`: 12 tests (notifications, QR routes, management indicators).

### 12.2 Test Adaptation Strategy
1. **Login Tests:** Update tests asserting `selected_workspace` to verify standard username/password authentication without workspace errors.
2. **Approval & Assignment Tests:** Add focused unit tests for the unified `ApproveAndAssignWorkOrderForm` and view, verifying atomic transition from `SUBMITTED` &rarr; `APPROVED` + `ASSIGNED`.
3. **Navigation & Dashboard Tests:** Update assertions that previously looked for `PM`, `Reports`, `Search`, or `QR` links in navigation bars.
4. **Regression Invariant:** The full test suite must pass with **0 failures and 0 errors** after simplification.

---

## 13. Sequence of Major Implementation Tasks

```text
Phase 1: Authentication & UI Polish
  └── Task 1.1: Remove 4-Way Login Workspace Selection
  └── Task 1.2: Streamline Global Navigation & Clean Up Layout

Phase 2: Core Workflow Simplification
  └── Task 2.1: Implement Unified "Approve & Direct Assign" Action
  └── Task 2.2: Refine Work Order Lifecycle & Reopen Interface

Phase 3: Role Dashboard Focus & Feature Deactivation
  └── Task 3.1: Streamline Role Dashboards
  └── Task 3.2: Deactivate Peripheral Feature Entry Points (QR, PM, Insights)

Phase 4: Demonstration Data & Seed Management
  └── Task 4.1: Create Comprehensive RUET Campus Seed Command

Phase 5: Automated Verification & Documentation
  └── Task 5.1: Test Suite Alignment & Regression Pass
  └── Task 5.2: Final Documentation & Release Verification
```

---

## 14. Detailed Task Specifications

### Task 1.1: Remove 4-Way Login Workspace Selection
- **Objective:** Eliminate the 4-way workspace radio selector from the login form to streamline user sign-in.
- **Exact Scope:**
  - Update `src/accounts/forms.py` (`CampusCareAuthenticationForm`): Remove `selected_workspace`.
  - Update `src/accounts/views.py` (`CampusCareLoginView`): Remove role-checking logic in `form_valid()`.
  - Update `src/templates/registration/login.html`: Remove workspace fieldset and cards; present clean username/password inputs.
- **Expected Behavior:** Users enter username and password; upon submission, they are authenticated and redirected to their role-tailored dashboard.
- **Files Affected:** `src/accounts/forms.py`, `src/accounts/views.py`, `src/templates/registration/login.html`.
- **Acceptance Criteria:** Login page renders without workspace cards; all 4 roles log in cleanly; invalid credentials display standard error; tests in `test_v09_auth.py` pass.
- **Tests Required:** Update login form tests in `src/accounts/test_v09_auth.py`.
- **Dependencies:** None.

---

### Task 1.2: Streamline Global Navigation & Clean Up Layout
- **Objective:** Remove peripheral links (`PM`, `Reports`, `Search`, `Notifications`) from the navbar and footer.
- **Exact Scope:**
  - Update `src/templates/base.html`: Redefine navbar items strictly according to Section 7.1.
  - Remove bell icon and unread count badge.
  - Retain brand, role-appropriate main links, and user dropdown menu (Profile, Sign Out).
- **Expected Behavior:** Clean, modern navbar showing only essential role-specific links.
- **Files Affected:** `src/templates/base.html`, `src/static/css/site.css`.
- **Acceptance Criteria:** Navigation displays only approved links per role; no broken links; mobile drawer toggles cleanly without overflow.
- **Tests Required:** Update UI navigation tests in `src/config/test_v09_ui.py`.
- **Dependencies:** Task 1.1.

---

### Task 2.1: Implement Unified "Approve & Direct Assign" Action
- **Objective:** Enable a Coordinator to approve a request and directly assign an eligible technician in one atomic operation.
- **Exact Scope:**
  - Create `ApproveAndAssignWorkOrderForm` in `src/maintenance/forms.py` with priority, due date, and technician selector.
  - Implement unified view handling in `src/maintenance/views.py`.
  - Update `src/templates/maintenance/request_detail.html` with the unified action form/modal.
  - Atomic transition: `MaintenanceRequest.status = APPROVED` and `WorkOrder.status = ASSIGNED`.
- **Expected Behavior:** Single submission approves request and spawns assigned Work Order.
- **Files Affected:** `src/maintenance/forms.py`, `src/maintenance/views.py`, `src/templates/maintenance/request_detail.html`.
- **Acceptance Criteria:** Request transitions from `SUBMITTED` &rarr; `APPROVED`; `WorkOrder` created directly in `ASSIGNED` state; `WorkOrderEvent` created; technician receives notification; tests pass.
- **Tests Required:** New unit tests in `src/maintenance/test_work_orders.py` covering positive assignment, invalid technician, past due date, and atomic rollback.
- **Dependencies:** Task 1.2.

---

### Task 2.2: Refine Work Order Lifecycle & Reopen Interface
- **Objective:** Polish the Technician execution and Requester verification UI, ensuring the single-work-order reopen flow is prominent and clear.
- **Exact Scope:**
  - Polish `src/templates/maintenance/work_order_detail.html`:
    - Ensure clear status banner (Assigned, In Progress, On Hold, Verification Pending, Closed, Reopened).
    - Promote the vertical event timeline (`WorkOrderEvent`).
  - Polish `src/templates/maintenance/work_order_verify_form.html`:
    - Prominent choice between "Verify as Fixed" and "Report as Not Fixed".
    - Mandatory feedback field dynamically highlighted when "Not Fixed" is selected.
- **Expected Behavior:** Requester can verify or reopen with zero confusion; technician sees clear history on reopened orders.
- **Files Affected:** `src/templates/maintenance/work_order_detail.html`, `src/templates/maintenance/work_order_verify_form.html`, `src/static/css/site.css`.
- **Acceptance Criteria:** Verification as Fixed closes order and marks Asset Operational; verification as Not Fixed reopens same order, increments count, and logs reason in timeline.
- **Tests Required:** Verification tests in `src/maintenance/test_v07_verification_pm.py`.
- **Dependencies:** Task 2.1.

---

### Task 3.1: Streamline Role Dashboards
- **Objective:** Focus each role's dashboard on immediate actionable queues.
- **Exact Scope:**
  - Update `src/maintenance/visibility.py` (`DashboardView`):
    - Simplify metrics dictionary.
    - Remove queries for PM plans, recurring faults, and complex escalation counts.
  - Update `src/templates/maintenance/dashboard.html`:
    - Present clean cards and direct action tables (e.g. Requester: "Needs Verification" queue; Coordinator: "Requests Awaiting Review"; Technician: "My Active Work").
- **Expected Behavior:** Instant clarity upon login regarding what requires the user's attention.
- **Files Affected:** `src/maintenance/visibility.py`, `src/templates/maintenance/dashboard.html`.
- **Acceptance Criteria:** Dashboard renders without errors for all 4 roles; metric counts match database reality; zero PM or statistical insight references.
- **Tests Required:** Dashboard tests in `src/maintenance/test_v08_visibility.py`.
- **Dependencies:** Task 2.2.

---

### Task 3.2: Deactivate Peripheral Feature Entry Points (QR, PM, Insights)
- **Objective:** Safely hide and deactivate peripheral feature entry points without dropping models.
- **Exact Scope:**
  - Remove QR code section from `src/templates/facilities/asset_detail.html`.
  - Remove recurring-fault review alerts from `src/templates/facilities/asset_detail.html`.
  - Ensure PM routes are omitted from primary navigation.
- **Expected Behavior:** Core asset and facility pages focus exclusively on asset details and maintenance history.
- **Files Affected:** `src/templates/facilities/asset_detail.html`, `src/facilities/views.py`.
- **Acceptance Criteria:** Asset detail displays specs, active work orders, and history link; no QR image or recurring-fault alert rendered.
- **Tests Required:** Update tests in `src/maintenance/test_v09_functional.py`.
- **Dependencies:** Task 3.1.

---

### Task 4.1: Create Comprehensive RUET Campus Seed Command
- **Objective:** Provide a single management command `python manage.py seed_ruet_demo` to populate realistic campus data.
- **Exact Scope:**
  - Create `src/facilities/management/commands/seed_ruet_demo.py`.
  - Seed RUET facilities (Academic, Residential, Administrative).
  - Seed asset categories and maintainable assets.
  - Seed user personas across all 4 roles with known demonstration credentials.
  - Establish responsibility scopes and facility bindings.
  - Create sample maintenance requests and active work orders illustrating different lifecycle stages.
- **Expected Behavior:** Running the command idempotently sets up the full RUET demonstration environment.
- **Files Affected:** `src/facilities/management/commands/seed_ruet_demo.py`.
- **Acceptance Criteria:** Command runs cleanly; sets up all facilities, assets, and users; does not duplicate records if re-run.
- **Tests Required:** Unit test executing `call_command('seed_ruet_demo')`.
- **Dependencies:** Task 3.2.

---

### Task 5.1: Test Suite Alignment & Regression Pass
- **Objective:** Verify and align the automated test suite so all tests reflect simplified flows and pass 100%.
- **Exact Scope:**
  - Run full Django test suite (`python src/manage.py test`).
  - Fix any broken assertions caused by simplified navigation, login form changes, or unified approval.
  - Ensure zero deprecation warnings or unhandled exceptions.
- **Expected Behavior:** 100% green test suite.
- **Files Affected:** Test modules across `accounts`, `facilities`, `maintenance`, and `config`.
- **Acceptance Criteria:** All automated tests pass (`OK`, 0 failures, 0 errors).
- **Tests Required:** Full suite execution.
- **Dependencies:** Tasks 1.1 through 4.1.

---

### Task 5.2: Final Documentation & Release Verification
- **Objective:** Update README and project documentation to reflect v0.11.0 simplification.
- **Exact Scope:**
  - Update `README.md` with v0.11.0 increment details, updated screenshots/descriptions, and demo credentials.
  - Verify Git working tree cleanliness and prepare release summary.
- **Expected Behavior:** Clear, professional documentation ready for project submission.
- **Files Affected:** `README.md`.
- **Acceptance Criteria:** Documentation accurately matches application behavior.
- **Dependencies:** Task 5.1.

---

## 15. Recommended Division of Work Between Codex & Antigravity

To ensure velocity while preventing merge conflicts or overlapping file edits, work is strictly divided:

```text
┌────────────────────────────────────────────────────────┐
│                   ANTIGRAVITY                           │
│  Architecture, Backend Workflows, Permissions & Engine  │
├────────────────────────────────────────────────────────┤
│ • Task 1.1: Authentication form & view logic           │
│ • Task 2.1: Unified Approve & Direct Assign backend    │
│ • Task 3.1: Visibility & Dashboard queryset refinement │
│ • Task 5.1: Automated test suite refactoring & fixes   │
└────────────────────────────────────────────────────────┘
                            ▲
                            │ Coordinated Interfaces
                            ▼
┌────────────────────────────────────────────────────────┐
│                      CODEX                             │
│   Frontend Templates, CSS Styling, Modals & Seed Data  │
├────────────────────────────────────────────────────────┤
│ • Task 1.2: Base layout & navigation bar cleanup       │
│ • Task 2.2: Modal UI for Approve/Assign & Verify forms │
│ • Task 3.2: Asset detail & QR/insight template cleanup │
│ • Task 4.1: RUET seed command & demo walkthrough script│
│ • Task 5.2: README & user documentation polish         │
└────────────────────────────────────────────────────────┘
```

### File Ownership Boundaries
- **Antigravity Exclusive:** `src/accounts/forms.py`, `src/accounts/views.py`, `src/maintenance/views.py`, `src/maintenance/visibility.py`, `src/maintenance/permissions.py`, all `tests.py` and `test_*.py` files.
- **Codex Exclusive:** `src/templates/base.html`, `src/templates/registration/login.html`, `src/templates/maintenance/request_detail.html` (UI modal presentation), `src/templates/maintenance/work_order_detail.html`, `src/templates/facilities/asset_detail.html`, `src/static/css/site.css`, `src/facilities/management/commands/seed_ruet_demo.py`, `README.md`.

---

## 16. Final Integration & Release Checklist

- [ ] **Workspace Boundary Check:** All operations strictly within `D:\3-2\CSE 3200\v0.11.0\CampusCare`.
- [ ] **Protected File Audit:** `.env`, `.venv`, and `test_accounts.local.txt` remain untouched and untracked.
- [ ] **Database Integrity:** No migrations introduced that drop existing tables or alter historical migrations.
- [ ] **Clean Login:** 4-way workspace selector removed; self-registration for Requesters operational.
- [ ] **Unified Workflow:** Approval and technician assignment operate in one smooth atomic transaction.
- [ ] **Single Work Order Reopen:** Requester verification handles Fixed and Not Fixed correctly without duplicating work orders.
- [ ] **Navigation & Dashboards:** Clean navigation menus; role dashboards display direct action queues.
- [ ] **Peripheral Deactivation:** QR generation, PM schedules, and complex statistics hidden from user interface.
- [ ] **RUET Seed Demonstration:** `seed_ruet_demo` populates realistic RUET departments, halls, and assets.
- [ ] **Automated Test Suite:** 100% tests passing (`python src/manage.py test`).
- [ ] **Git Repository State:** Clean working tree, clear incremental commits, no unauthorized branch or tag manipulation.

---
*End of CampusCare v0.11.0 Simplification Blueprint.*

