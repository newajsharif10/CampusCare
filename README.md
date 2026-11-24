# CampusCare v0.11.0

**A Web-Based Campus Maintenance Request and Tracking Platform for University Facilities**

CampusCare is a focused, accountable university facility maintenance and request-tracking system developed for Rajshahi University of Engineering & Technology (RUET). It provides a streamlined maintenance lifecycle centered around traceable issue reports, coordinator-approved technician assignments, verified photographic repair evidence, and direct requester verification.

- **Course:** CSE 3200 — Software Development Project II
- **Institution:** Rajshahi University of Engineering & Technology (RUET)
- **Current Version:** `v0.11.0 — Core Workflow Simplification & Demonstration Release`

---

## 1. Architecture and Technology

CampusCare is built as a robust, server-rendered Django monolithic application:

- **Backend:** Python 3.12+ / Django 5.2 (LTS)
- **Database:** PostgreSQL via `psycopg` (with transactional row-level locking for concurrent safety)
- **Frontend:** Django Templates, HTML5, CSS3, Bootstrap 5, and Vanilla JavaScript
- **Security:** Session-based authentication, CSRF protection, strict server-side role validation, and responsibility-scoped access controls

---

## 2. Four User Roles & Responsibilities

CampusCare defines four distinct, non-overlapping software roles:

| Role | Responsibility & Access Scope | Primary Actions |
| :--- | :--- | :--- |
| **Requester** (`REQUESTER`) | Students, faculty, and campus staff. Self-registration available. | Submit issue reports; view personal requests; inspect resolution evidence; verify repairs as **Fixed** or **Not Fixed**. |
| **Facility Coordinator** (`FACILITY_COORDINATOR`) | Facility officers authorized over designated buildings or labs. | Review incoming campus requests; atomically **Approve & Assign** an eligible technician with priority and due date. |
| **Maintenance Technician** (`MAINTENANCE_TECHNICIAN`) | Trade specialists (electrical, HVAC, plumbing, IT networking). | View assigned work orders; **Start Work**; record diagnostic and repair notes; attach photo evidence and submit resolution. |
| **Administrator** (`ADMINISTRATOR`) | Central Maintenance and Facility Administration. | Campus-wide operational oversight; provision Coordinator/Technician accounts; manage facility hierarchies, assets, and responsibility scopes. |

---

## 3. Simplified Maintenance Lifecycle

CampusCare v0.11.0 streamlines maintenance operations into an intuitive, accountable 4-step lifecycle:

```
[Requester]           [Facility Coordinator]          [Technician]               [Requester]
Submit Request  ───►  Approve & Assign       ───►    Start Work & Repair  ───►  Verify Resolution
(Submitted)           Technician (Assigned)          Submit Evidence (Pending)  ┌──┴──┐
                                                                           Fixed    Not Fixed
                                                                             │          │
                                                                          (Closed)  (Reopened)
                                                                                        │
                                                                                Second Repair Cycle
```

1. **Issue Reporting (Submitted):**
   - The Requester reports a facility or asset defect with an issue title, category, description, urgency, and optional photo attachment.
2. **Unified Approval & Assignment (Assigned):**
   - An authorized Facility Coordinator reviews the request and performs a single atomic **Approve & Assign** action, specifying priority, due date, and an eligible technician scoped to that facility.
   - Exactly one `WorkOrder` is created in `ASSIGNED` status with PostgreSQL row-level locks.
3. **Repair Execution & Evidence Submission (In Progress → Verification Pending):**
   - The assigned Technician starts the repair (`IN_PROGRESS`), records diagnostic notes, and submits resolution with mandatory photographic repair evidence (`VERIFICATION_PENDING`).
4. **Requester Verification & Single-ID Closure (Closed or Reopened):**
   - The originating Requester inspects the technician's resolution summary and evidence.
   - If **Fixed**, the Work Order transitions to `CLOSED` and eligible linked equipment returns to `OPERATIONAL` when no other active repair remains on that asset.
   - If **Not Fixed**, the requester provides feedback, reopening the **same** Work Order (`REOPENED`, `reopen_count = 1`). No duplicate records or orphaned IDs are created.

---

## 4. Local Installation and Setup

### Prerequisites
- Python 3.12 or later
- PostgreSQL 14+ database server and client tools
- PowerShell (Windows) or Bash (Linux/macOS)

### Step 1: Clone and Virtual Environment
```powershell
# Navigate to the project root
cd "D:\3-2\CSE 3200\v0.11.0\CampusCare"

# Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### Step 2: Install Pinned Dependencies
```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Step 3: Configure Environment Variables
Copy the environment template:
```powershell
Copy-Item .env.example .env
```
Update `.env` with your PostgreSQL database credentials and generate a safe secret key:
```powershell
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```
Place the output in `SECRET_KEY` inside `.env`. (Note: `.env` is ignored by Git).

### Step 4: Database Initialization
Run database migrations and Django system checks:
```powershell
.\.venv\Scripts\python.exe src\manage.py migrate
.\.venv\Scripts\python.exe src\manage.py check
```

### Step 5: Run Automated Tests
The test entry point creates two uniquely named disposable PostgreSQL databases and a temporary media directory. The configured PostgreSQL role needs permission to create test databases.
```powershell
.\.venv\Scripts\python.exe src\manage.py test
```

### Step 6: Start Local Development Server
On Windows, you can launch the application directly using the launcher script from the repository root:
`cmd
run_campuscare.bat
`
Alternatively, start the server manually using PowerShell:
`powershell
.\.venv\Scripts\python.exe src\manage.py runserver 127.0.0.1:8000
`
Open http://127.0.0.1:8000/ in your browser.

---

## 5. RUET Demonstration Environment Setup

Provision an empty PostgreSQL database owned by the application database role. Choose a name distinct from the development database configured in `DATABASE_NAME`. The following example assumes a DBA has already created `campuscare_ruet_demo` on the configured PostgreSQL server. Run these commands from the repository root after installing the pinned requirements in your application environment.

```powershell
$env:CAMPUSCARE_DEMO_DB_NAME = "campuscare_ruet_demo"
python src/manage.py migrate --settings=config.demo_settings
python src/manage.py seed_ruet_demo --database demo --confirm
`

On Windows, start the demonstration server with the dedicated launcher:
`cmd
run_campuscare_demo.bat
`
Alternatively, start the server manually using demo settings:
`powershell
python src/manage.py runserver 127.0.0.1:8000 --settings=config.demo_settings
```

The first command invoking Django applies migrations explicitly to the demo database. Seeding uses the regular settings and checks the selected alias, configured names and connected PostgreSQL database. The server uses the single-database demo settings so all four roles see the seeded data.

The first seed writes random passwords to the project-root file `demo_accounts.v0.11.0.local.txt`. Restrict access to this file using the local account's filesystem permissions. The demo administrator has the CampusCare Administrator role. Existing passwords and repair progress survive ordinary reruns. If additional accounts need provisioning, supply a fresh ignored project-root filename with `--output-credentials`. An existing destination is preserved. An interrupted or failed first run can leave a reserved credential filename; use a fresh ignored filename on retry. Production markers prevent seeding. Previously created demo accounts without release provenance require a fresh dedicated database.

New uploads are decoded using Pillow and stored as bounded binary evidence in the same database transaction as the maintenance record. Historical file-backed evidence continues to use the configured media directory. Include both the database and historical media when backing up an installation.

---

## 6. Demonstration Walkthrough

After seeding the RUET demonstration data, you can walk through the complete campus lifecycle across all four user perspectives:

### 1. Requester Self-Service & Issue Submission
- Sign in as `ruet_student`.
- Inspect the **Requester Dashboard** showing `My Total Requests`, `Awaiting Review`, and `Needs Verification`.
- Click **Report an issue** to log an issue report in Dr. Q.K. Ahmad Bhaban (CSE Building).
- Verify the request appears under `Awaiting Review` with status `SUBMITTED`.

### 2. Coordinator Unified Review & Assignment
- Sign in as `ruet_coordinator`.
- Inspect the **Facility Coordinator Dashboard** with incoming requests in the review queue.
- Open the submitted request and use the single **Approve & Assign** form:
  - Select Priority (`High` or `Urgent`).
  - Choose a future completion date/time.
  - Select an authorized technician (`ruet_technician`).
- Click **Approve & Assign Technician** to transition the request to `APPROVED` and generate the assigned `WorkOrder` in one atomic operation.

### 3. Technician Repair & Photographic Evidence
- Sign in as `ruet_technician`.
- Inspect the **Technician Dashboard** with active assigned work in `My Assigned Work Queue`.
- Open the work order and click **Start Work** (status changes to `IN_PROGRESS`).
- Record diagnosis details and append progress notes.
- Click **Submit Resolution**: summarize the repair and upload before/after photographic evidence.
- The work order transitions to `VERIFICATION_PENDING`.

### 4. Requester Verification & Single-ID Reopening
- Sign in back as `ruet_student`.
- The item appears in the dashboard's **Needs verification** direct action queue.
- Click **Review resolution** to inspect the technician's repair summary and attached evidence photo.
- **Fixed pathway.** Select `Fixed` to close this Work Order. If its linked asset is active and has not been retired, it stays Under Maintenance while another repair on that asset is Assigned, In Progress, On Hold, Verification Pending, or Reopened. It becomes Operational once none of those repairs remain. Closure preserves the condition of an inactive or retired asset.
- **Not Fixed Pathway:** Select `Not Fixed` with feedback; the same work order transitions to `REOPENED` with `reopen_count = 1`. The technician can resume repair and submit Attempt #2 under the same accountable Work Order reference.

### 5. Administrator Oversight
- Sign in as `ruet_admin`.
- View campus-wide metrics: `Total Requests`, `Active Work Orders`, `Registered Facilities`, and `Total Assets`.
- Access central administration to manage users, facility scope bindings, and asset inventories.

---

## 7. Project Documentation

Comprehensive technical documentation is maintained under the `docs/` directory:

- **Implementation Blueprint:** [`docs/architecture/CampusCare_v0.11.0_Simplification_Blueprint.md`](docs/architecture/CampusCare_v0.11.0_Simplification_Blueprint.md)
- **Progress Tracking:** [`docs/development/v0.11.0_Implementation_Progress.md`](docs/development/v0.11.0_Implementation_Progress.md)
- **Task Reports:**
  - [Task 1: Authentication & Navigation Simplification](docs/development/reports/Task_01_Authentication_Navigation.md)
  - [Task 2: Maintenance Workflow Simplification](docs/development/reports/Task_02_Maintenance_Workflow.md)
  - [Task 3: Dashboards, Assets & Feature Simplification](docs/development/reports/Task_03_Dashboards_Feature_Simplification.md)
  - [Task 4: RUET Demonstration Environment](docs/development/reports/Task_04_RUET_Demonstration.md)
  - [Task 5: Final Release Verification](docs/development/reports/Task_05_Final_Release_Verification.md)
  - [Task 6: Final Audit Remediation](docs/development/reports/Task_06_Final_Audit_Remediation.md)
  - [Task 7: Windows Launcher Repair](docs/development/reports/Task_07_Windows_Launcher_Repair.md)
  - [Task 8: Final Acceptance Audit](docs/development/reports/Task_08_Final_Acceptance_Audit.md)
  - [Task 9: RUET Demo Provisioning](docs/development/reports/Task_09_RUET_Demo_Provisioning.md)
  - [Task 10: Demo Launcher Repair](docs/development/reports/Task_10_Demo_Launcher_Repair.md)
  - [Task 11: Practical Usability & Workflow Evaluation](docs/development/reports/Task_11_Practical_Usability_Evaluation.md)
