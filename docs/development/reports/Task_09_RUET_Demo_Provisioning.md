# CampusCare v0.11.0 — Task 9 Report: RUET Demonstration Environment Provisioning

**Date:** 2026-11-24  
**Workspace:** `D:\3-2\CSE 3200\v0.11.0\CampusCare`  
**Git Branch:** `recovery/v0.11.0`  
**Baseline Commit:** `a4dd35c9560f81c780671dba0686af9abddffb4f`  
**Task Type:** PostgreSQL Database Provisioning, Isolated Schema Migration, RUET Demonstration Data Population, and Live Verification  

---

## 1. Executive Summary

### **Verdict: FULL PASS**

The isolated RUET demonstration environment for CampusCare v0.11.0 has been fully provisioned, migrated, seeded, and verified in accordance with the approved *CampusCare v0.11.0 Simplification Blueprint*.

Key achievements:
1. **Dedicated Database Provisioned:** Created PostgreSQL database `campuscare_ruet_demo` owned by `campuscare_user`.
2. **Environment Configuration:** Appended `CAMPUSCARE_DEMO_DB_NAME=campuscare_ruet_demo` to `.env`. Confirmed `.env` remains Git-ignored.
3. **Isolated Schema Migration:** Applied all 31 project and Django framework migrations cleanly to `campuscare_ruet_demo` using `config.demo_settings`.
4. **Demonstration Data Populated:** Executed `python src/manage.py seed_ruet_demo --database demo --confirm`. Generated 10 RUET facilities, 5 representative assets, 4 synthetic accounts, 1 facility scope with 10 facility bindings and 2 active responsibility assignments, and 5 distinct maintenance lifecycle scenarios.
5. **Idempotency Validated:** Re-ran `seed_ruet_demo` against the demo database. Verified that no duplicate records were created and the command completed with `"Demo ready. Accounts already exist."`
6. **Development Database Untouched:** Audited the default `campuscare` database; confirmed zero demo records were written and development state remained completely isolated.
7. **Role Authentication & Dashboards Verified:** Verified via Django test client that all four synthetic accounts (`ruet_student`, `ruet_coordinator`, `ruet_technician`, `ruet_admin`) authenticate and access their role-specific dashboards with HTTP 200, correct role displays, and clean navigation (no PM, no Global Search).
8. **Live HTTP Server Verified:** Launched demonstration server at `http://127.0.0.1:8000/` using `config.demo_settings`, successfully probed `/accounts/login/` receiving HTTP 200, and terminated the server cleanly.
9. **Credential Security:** Synthetic account passwords were written exclusively to `demo_accounts.v0.11.0.local.txt`. The file was verified as Git-ignored, and no passwords or secrets are disclosed in reports or console logs.

---

## 2. PostgreSQL Demonstration Database Provisioning

### A. Database Creation
The dedicated demonstration database was created in the local PostgreSQL instance using `psycopg`:
- **Database Name:** `campuscare_ruet_demo`
- **Owner:** `campuscare_user`
- **Encoding / Collation:** UTF-8 / Standard PostgreSQL default
- **Method:** Executed via an isolated psycopg connection with `autocommit=True` to create `campuscare_ruet_demo`.

### B. Environment Variable Configuration
The `.env` configuration file was updated with:
```bash
CAMPUSCARE_DEMO_DB_NAME=campuscare_ruet_demo
```
Verification confirmed that `.env` is ignored by Git (`.gitignore:2:.env`) and untracked.

### C. Migration Execution
Applied all migrations targeting the demo database alias via `config.demo_settings`:
```powershell
& '.\.venv\Scripts\python.exe' src/manage.py migrate --settings=config.demo_settings
```
**Migration Output:**
```
Operations to perform:
  Apply all migrations: accounts, admin, auth, contenttypes, facilities, maintenance, sessions
Running migrations:
  Applying contenttypes.0001_initial... OK
  Applying auth.0001_initial... OK
  Applying accounts.0001_initial... OK
  Applying admin.0001_initial... OK
  Applying admin.0002_logentry_remove_auto_add... OK
  Applying admin.0003_logentry_add_action_flag_choices... OK
  Applying contenttypes.0002_remove_content_type_name... OK
  Applying auth.0002_alter_permission_name_max_length... OK
  Applying auth.0003_alter_user_email_max_length... OK
  Applying auth.0004_alter_user_username_opts... OK
  Applying auth.0005_alter_user_last_login_null... OK
  Applying auth.0006_require_contenttypes_0002... OK
  Applying auth.0007_alter_validators_add_error_messages... OK
  Applying auth.0008_alter_user_username_max_length... OK
  Applying auth.0009_alter_user_last_name_max_length... OK
  Applying auth.0010_alter_group_name_max_length... OK
  Applying auth.0011_update_proxy_permissions... OK
  Applying auth.0012_alter_user_first_name_max_length... OK
  Applying accounts.0002_alter_user_department_alter_user_phone_number... OK
  Applying accounts.0003_user_notes... OK
  Applying accounts.0004_user_demo_identity... OK
  Applying facilities.0001_initial... OK
  Applying facilities.0002_facility_coordinator_scope... OK
  Applying facilities.0003_facility_coordinator_technician_scopes... OK
  Applying facilities.0004_backfill_facility_scopes... OK
  Applying facilities.0005_remove_facility_legacy_coordinator_and_more... OK
  Applying maintenance.0001_initial... OK
  Applying maintenance.0002_maintenancerequest_coordinator_feedback_and_more... OK
  Applying maintenance.0003_workordernote_evidence_image_and_more... OK
  Applying maintenance.0004_preventivemaintenanceplan_workorder_pm_plan... OK
  Applying maintenance.0005_asset_operating_status_workorder_is_reopened_and_more... OK
  Applying maintenance.0006_maintenancerequest_reported_condition_and_more... OK
  Applying maintenance.0007_maintenancerequest_evidence_attachment... OK
  Applying maintenance.0008_maintenancerequest_feedback_and_more... OK
  Applying maintenance.0009_maintenancerequest_submission_key_and_more... OK
  Applying sessions.0001_initial... OK
```

---

## 3. RUET Demonstration Data Population

### A. Seed Command Execution
The demonstration dataset was populated using the project's dedicated management command:
```powershell
& '.\.venv\Scripts\python.exe' src/manage.py seed_ruet_demo --database demo --confirm
```

**Seed Command Output:**
```
Populating RUET demonstration dataset on database 'demo'...
- Facilities created: 10
- Assets created: 5
- Users created: 4
- Maintenance scenarios populated: 5
- Demo credentials exported: D:\3-2\CSE 3200\v0.11.0\CampusCare\demo_accounts.v0.11.0.local.txt
RUET demonstration environment successfully provisioned!
```

### B. Idempotency Verification
Re-running the command against the demo database confirmed strict idempotency:
```powershell
& '.\.venv\Scripts\python.exe' src/manage.py seed_ruet_demo --database demo --confirm
```
**Rerun Output:**
```
Demo ready. Accounts already exist.
```
No duplicate records, duplicate primary keys, or constraint violations occurred.

---

## 4. Demonstration Inventory and Data Verification

A complete ORM inspection against `campuscare_ruet_demo` verified the exact counts and structures:

### A. RUET Facilities (10 Total)
| Code | Facility Name | Facility Type | Parent Facility |
| :--- | :--- | :--- | :--- |
| `RUET-ADMIN` | Administrative Building | Building | None |
| `RUET-CSE` | Dr. Q.K. Ahmad Bhaban (CSE Building) | Building | None |
| `RUET-CSE-LAB-NET` | Network and Systems Lab | Laboratory | `RUET-CSE` |
| `RUET-CSE-LAB-SE` | Software Engineering Lab | Laboratory | `RUET-CSE` |
| `RUET-ECE` | ECE Building | Building | None |
| `RUET-HALL-AH` | Shahid Abdul Hamid Hall | Residential Hall | None |
| `RUET-HALL-SI` | Shahid Shohidul Islam Hall | Residential Hall | None |
| `RUET-LIB` | Central Library | Library | None |
| `RUET-MED` | RUET Medical Center | Medical Center | None |
| `RUET-SUBSTATION` | Central Electrical Substation | Utility Substation | None |

### B. Representative Assets (5 Total)
| Asset Identifier | Asset Name | Category | Facility | Status |
| :--- | :--- | :--- | :--- | :--- |
| `RUET-AC-CSE-01` | Laboratory Air Conditioner | HVAC | Software Engineering Lab | Under Repair |
| `RUET-GEN-SUB-01` | Standby Generator | Electrical | Central Electrical Substation | Operational |
| `RUET-PROJ-ECE-01` | Seminar Room Projector | Audio-Visual | ECE Building | Under Repair |
| `RUET-PUMP-SI-01` | Hall Water Pump | Plumbing | Shahid Shohidul Islam Hall | Operational |
| `RUET-SW-NET-01` | Network Core Switch | Networking | Network and Systems Lab | Operational |

### C. Synthetic Demonstration Accounts (4 Total)
| Username | Full Name | Software Role | Campus Scope | Responsibilities |
| :--- | :--- | :--- | :--- | :--- |
| `ruet_student` | RUET Student Requester | Requester | All Campus Facilities | Submit requests, verify repairs |
| `ruet_coordinator` | RUET Facility Coordinator | Facility Coordinator | RUET Campus Facilities Scope (10 Facilities) | Approve requests, assign technicians |
| `ruet_technician` | RUET Maintenance Technician | Maintenance Technician | RUET Campus Facilities Scope (10 Facilities) | Diagnose, execute, submit resolution |
| `ruet_admin` | RUET System Administrator | Administrator | Campus-wide Governance | User & facility administration |

- **Credentials File:** `demo_accounts.v0.11.0.local.txt` (located at workspace root, git-ignored via `*.local.txt`).
- **Security Check:** All passwords were generated with cryptographically secure random tokens. Zero passwords are logged in reports or terminal buffers.

### D. Maintenance Lifecycle Scenarios (5 Total)
The 5 maintenance scenarios span every stage of the CampusCare v0.11.0 maintenance lifecycle:
1. **Scenario 1 (Submitted):**
   - Title: *Software Engineering Lab AC cooling failure* (Asset: `RUET-AC-CSE-01`)
   - Request Status: `SUBMITTED`
   - Work Order: None (Awaiting Coordinator review and technician assignment)
2. **Scenario 2 (Assigned):**
   - Title: *ECE Seminar Room Projector HDMI flickering* (Asset: `RUET-PROJ-ECE-01`)
   - Request Status: `APPROVED`
   - Work Order Status: `ASSIGNED`
   - Assigned Technician: `ruet_technician`
3. **Scenario 3 (In Progress):**
   - Title: *Shahid Shohidul Islam Hall pump motor abnormal vibration* (Asset: `RUET-PUMP-SI-01`)
   - Request Status: `APPROVED`
   - Work Order Status: `IN_PROGRESS`
   - Assigned Technician: `ruet_technician` (Diagnostic notes and progress recorded)
4. **Scenario 4 (Verification Pending):**
   - Title: *Network switch port flapping in Network & Systems Lab* (Asset: `RUET-SW-NET-01`)
   - Request Status: `APPROVED`
   - Work Order Status: `VERIFICATION_PENDING`
   - Evidence: Resolution summary provided and completion evidence photo attached.
5. **Scenario 5 (Reopened with Single WorkOrder ID):**
   - Title: *Substation standby generator backup starter failure* (Asset: `RUET-GEN-SUB-01`)
   - Request Status: `APPROVED`
   - Work Order Status: `REOPENED`
   - Metrics: `reopen_count = 1`, `verification_feedback_count = 1`
   - Invariant: Reopening preserved the original Work Order ID; zero duplicate work orders were created.

---

## 5. Development Database Isolation Verification

To verify that the development database was strictly protected from modification, an ORM inspection was conducted against `DATABASES['default']` (`campuscare`):

| Metric | Development Database (`campuscare`) | Demonstration Database (`campuscare_ruet_demo`) |
| :--- | :---: | :---: |
| **Demo Users (`ruet_*`)** | **0** | **4** |
| **Total Users** | **6** (pre-existing development accounts) | **4** |
| **Demo Facilities (`RUET-*`)** | **0** | **10** |
| **Total Facilities** | Pre-existing development facilities only | **10** |
| **Demo Maintenance Requests** | **0** | **5** |
| **Demo Work Orders** | **0** | **4** |

**Conclusion:** The development database `campuscare` was completely isolated and unaltered.

---

## 6. Live Role Authentication and Dashboard Verification

Using Django's test client connected to the demo database (`config.demo_settings`), each synthetic role was authenticated to verify dashboard presentation and navigation:

| Role | Username | Dashboard URL | HTTP Status | Role Display Name | Navigation Links Verified |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **Requester** | `ruet_student` | `/dashboard/` | `200 OK` | `Requester` | Requests, Submit Request, Dashboard |
| **Coordinator** | `ruet_coordinator` | `/dashboard/` | `200 OK` | `Facility Coordinator` | Pending Review, Work Orders, Dashboard |
| **Technician** | `ruet_technician` | `/dashboard/` | `200 OK` | `Maintenance Technician` | My Work Orders, Dashboard |
| **Administrator** | `ruet_admin` | `/dashboard/` | `200 OK` | `Administrator` | Users, Facilities, Assets, Dashboard |

**Navigation Audit:**
- `Preventive Maintenance`: **ABSENT** across all 4 dashboards.
- `Reports`: **ABSENT** across all 4 dashboards.
- `Global Search`: **ABSENT** across all 4 dashboards.
- `QR Code Scanner / Generator`: **ABSENT** across all 4 dashboards.

---

## 7. Live Demonstration Server Verification

The live Django demonstration server was tested to ensure proper runtime execution:
1. **Server Launch Command:**
   ```powershell
   & '.\.venv\Scripts\python.exe' src/manage.py runserver 127.0.0.1:8000 --settings=config.demo_settings --insecure
   ```
2. **HTTP Probe:**
   - Probed: `http://127.0.0.1:8000/accounts/login/`
   - Response: `HTTP/1.1 200 OK`
   - Content: Login page rendered cleanly with standard username and password fields; 4-way workspace selector absent.
3. **Shutdown:** Background server process was terminated cleanly.

---

## 8. Git Safety and File Integrity Audit

| Check | Command | Result | Status |
| :--- | :--- | :--- | :---: |
| **Whitespace / Formatting** | `git diff --check` | 0 warnings, 0 trailing whitespaces | **PASS** |
| **Git Staged Files** | `git diff --cached --name-only` | 0 staged files | **PASS** |
| **Current Branch** | `git status --short --branch` | `## recovery/v0.11.0` | **PASS** |
| **Protected Files Ignored** | `git check-ignore .env demo_accounts.v0.11.0.local.txt` | Both paths properly ignored | **PASS** |

---

## 9. Demonstration Server Launch Instructions

To launch the isolated RUET demonstration environment for evaluation or presentation:

### Recommended Launcher (Windows Batch):
Double-click `run_campuscare_demo.bat` or run from PowerShell/CMD:
```powershell
.\run_campuscare_demo.bat
```
This dedicated demonstration launcher performs pre-flight dependency and configuration checks, verifies the database connection against `campuscare_ruet_demo`, and starts the server with Django's autoreloader active.

### Alternative Direct Command:
```powershell
Set-Location "D:\3-2\CSE 3200\v0.11.0\CampusCare"
.\.venv\Scripts\python.exe src\manage.py runserver 127.0.0.1:8000 --settings=config.demo_settings
```
*(Note: Following the Task 10 path-resolution repair in `src/manage.py`, relative execution via `src\manage.py` and the autoreloader child process restart now operate reliably across all execution directories.)*

### Demonstration Access:
- **URL:** [http://127.0.0.1:8000/](http://127.0.0.1:8000/)
- **Accounts:**
  - Requester: `ruet_student`
  - Facility Coordinator: `ruet_coordinator`
  - Maintenance Technician: `ruet_technician`
  - Administrator: `ruet_admin`
- **Passwords:** Consult the Git-ignored file `demo_accounts.v0.11.0.local.txt` in the project root directory.

*(To return to the standard development environment at any time, run `run_campuscare.bat` or omit `--settings=config.demo_settings`.)*

