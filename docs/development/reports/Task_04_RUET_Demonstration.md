# CampusCare v0.11.0 — Task 4 Report: RUET Demonstration Environment

**Date:** 2026-11-24  
**Workspace:** `D:\3-2\CSE 3200\v0.11.0\CampusCare`  
**Branch:** `recovery/v0.11.0`  
**Reference Document:** `docs/architecture/CampusCare_v0.11.0_Simplification_Blueprint.md` (Section 8)

---

## 1. Summary of Implementation

Task 4 implemented the idempotent RUET demonstration data management command:
```bash
python src/manage.py seed_ruet_demo --confirm
```

The command establishes a representative, fully articulated RUET campus maintenance environment adhering to all core v0.11.0 simplification architectural principles and security boundaries.

### A. RUET Facility Hierarchy
The seeded hierarchy covers three distinct zones without unnecessary structural bloating:
1. **Academic Buildings:**
   - `RUET-CSE`: Dr. Q.K. Ahmad Bhaban (CSE Building)
     - `RUET-CSE-LAB-SE`: Software Engineering Lab (Room 304, child of CSE Building)
     - `RUET-CSE-LAB-NET`: Network and Systems Lab (Room 306, child of CSE Building)
   - `RUET-ECE`: ECE Building (North Campus Academic Complex)
2. **Residential Halls:**
   - `RUET-HALL-SI`: Shahid Shohidul Islam Hall (East Campus)
   - `RUET-HALL-AH`: Shahid Abdul Hamid Hall (East Campus)
3. **Campus Services & Utilities:**
   - `RUET-LIB`: Central Library
   - `RUET-ADMIN`: Administrative Building
   - `RUET-MED`: RUET Medical Center
   - `RUET-SUBSTATION`: Central Electrical Substation

### B. Representative Asset Inventory
A compact set of identifiable RUET assets across distinct maintenance categories:
- `RUET-AC-CSE-01`: Laboratory Air Conditioner (General AUG-24ABAS, SE Lab) — `NEEDS_ATTENTION`
- `RUET-PROJ-ECE-01`: Seminar Room Projector (Epson EB-X49, ECE Building) — `UNDER_MAINTENANCE`
- `RUET-SW-NET-01`: Network Core Switch 24-Port (Cisco Catalyst 2960X, Network Lab) — `UNDER_MAINTENANCE`
- `RUET-PUMP-SI-01`: Hall Water Pump #1 (Pedrollo HF 5B, Shahid Shohidul Islam Hall) — `UNDER_MAINTENANCE`
- `RUET-GEN-SUB-01`: Standby Diesel Generator 500 kVA (Perkins 2506A-E15TAG2, Substation) — `UNDER_MAINTENANCE`

### C. Synthetic Demonstration Accounts & Role Scopes
Created dedicated demonstration accounts across all four user roles:
- `ruet_student`: Requester (submits and verifies maintenance requests)
- `ruet_coordinator`: Facility Coordinator (reviews and assigns requests)
- `ruet_technician`: Maintenance Technician (executes work, notes, and resolution evidence)
- `ruet_admin`: Administrator (full system oversight)

**Authorization Scopes & Bindings:**
- Created `RUET Campus Facilities Scope` (`ResponsibilityScope`).
- Bound all 10 RUET facilities to this scope (`FacilityScopeBinding`).
- Assigned active responsibility to `ruet_coordinator` as `FACILITY_COORDINATOR` and `ruet_technician` as `MAINTENANCE_TECHNICIAN`.

### D. Five Accountable Maintenance Lifecycle Scenarios
1. **Scenario 1 (Submitted):**
   - Requester reported AC cooling failure in Software Engineering Lab (`MaintenanceRequest.Status.SUBMITTED`).
   - Work order not yet created; appears in Coordinator's incoming review queue.
2. **Scenario 2 (Assigned):**
   - Projector bulb failure in ECE Building.
   - Approved by coordinator; WorkOrder created directly in `Status.ASSIGNED` to `ruet_technician`.
3. **Scenario 3 (In Progress):**
   - Core switch port flapping in Network Lab.
   - Assigned, work started by technician (`Status.IN_PROGRESS`), diagnosis and repair notes recorded.
4. **Scenario 4 (Verification Pending):**
   - Water pump abnormal vibration in Shahid Shohidul Islam Hall.
   - Technician completed repair, uploaded 1x1 PNG resolution evidence image (`pump_bearing_replaced.png`), and submitted resolution (`Status.VERIFICATION_PENDING`).
   - Appears in Requester's direct verification queue.
5. **Scenario 5 (Reopened):**
   - Central Substation generator startup failure.
   - Work completed and resolution submitted; Requester verified with `Outcome.NOT_FIXED`.
   - Reopened with incremented `reopen_count = 1` and single WorkOrder ID retained (`Status.REOPENED`).
   - Appears in Coordinator and Technician attention queues.

### E. Safety, Idempotency & Protection Guards
- **Mandatory Flag (`--confirm`):** Refuses execution without explicit `--confirm` argument.
- **Production Guard:** Refuses execution if `CAMPUSCARE_ENV=production`, `DJANGO_ENV=production`, or `IS_PRODUCTION=True` unless explicitly overridden.
- **Idempotency:** Re-running the command against the same database creates zero duplicate facilities, assets, accounts, or work orders.
- **Account Protection:** Existing users and superusers are never deleted or reset; custom passwords on existing accounts are strictly preserved.
- **Credential Storage:** If new accounts are provisioned, generated passwords are written exclusively to `demo_accounts.v0.11.0.local.txt` (or custom `--output-credentials` path), which is excluded from Git via `.gitignore`.
- **Database Boundary:** Command was validated exclusively within Django's isolated test database harness (`manage.py test maintenance.test_seed_ruet_demo`) and was not run against the local development database.

---

## 2. Changed and Created Files

### Created Files:
1. `src/maintenance/management/commands/seed_ruet_demo.py` (Idempotent seed management command)
2. `src/maintenance/management/commands/__init__.py`
3. `src/maintenance/management/__init__.py`
4. `src/maintenance/test_seed_ruet_demo.py` (5 automated test cases)
5. `docs/development/reports/Task_04_RUET_Demonstration.md` (This report)

### Modified Files:
1. `.gitignore` (Added `demo_accounts.v0.11.0.local.txt` and `*.local.txt`)
2. `docs/development/v0.11.0_Implementation_Progress.md` (Updated progress log)

---

## 3. Automated Test Evidence

### A. Isolated Command Test Suite
```bash
.venv\Scripts\python.exe src\manage.py test maintenance.test_seed_ruet_demo
```
**Output:**
```
Creating test database for alias 'default'...
.....
----------------------------------------------------------------------
Ran 5 tests in 23.918s

OK
Destroying test database for alias 'default'...
Found 5 test(s).
System check identified no issues (0 silenced).
```
**Tests Covered:**
1. `test_refuses_execution_without_confirm_flag`: Ensures command cannot be run without `--confirm`.
2. `test_refuses_execution_in_production_environment`: Asserts production environment execution block.
3. `test_initial_execution_creates_complete_ruet_environment`: Verifies complete hierarchy, assets, demo accounts, scoping bindings, and 5 scenarios.
4. `test_idempotent_repeated_execution_preserves_records_and_counts`: Verifies repeated runs produce no duplicate records.
5. `test_preserves_existing_account_passwords_on_subsequent_runs`: Confirms existing passwords remain unaltered.

### B. Full Project Regression Test Pass
```bash
.venv\Scripts\python.exe src\manage.py test accounts config facilities maintenance
```
**Output:**
```
Creating test database for alias 'default'...
.......................................................................................................................................................................................................................................
----------------------------------------------------------------------
Ran 231 tests in 377.276s

OK
Destroying test database for alias 'default'...
Found 231 test(s).
System check identified no issues (0 silenced).
```
**Baseline:** 217 tests passed  
**Current:** 231 tests passed (0 failures, 0 errors, 0 regressions)

---

## 4. Git Diff Summary

```
 .gitignore                                            |   2 +
 src/maintenance/management/__init__.py               |   0
 src/maintenance/management/commands/__init__.py      |   0
 src/maintenance/management/commands/seed_ruet_demo.py | 666 ++++++++++++++++++++
 src/maintenance/test_seed_ruet_demo.py               | 239 +++++++
 5 files changed, 907 insertions(+)
```

---

## 5. Security & Boundary Verification
- Local development database and credentials (`.env`, `.venv`, `test_accounts.local.txt`) were untouched.
- Generated demonstration account credential pattern verified gitignored via `git check-ignore -v demo_accounts.v0.11.0.local.txt`.
- No schema migrations generated or required.
- Working tree remains on branch `recovery/v0.11.0` without any unapproved commits.

