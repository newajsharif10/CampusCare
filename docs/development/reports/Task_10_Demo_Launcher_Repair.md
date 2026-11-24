# CampusCare v0.11.0 — Task 10 Report: Autoreloader Path Resolution & RUET Demonstration Launcher

**Date:** 2026-11-24  
**Workspace:** `D:\3-2\CSE 3200\v0.11.0\CampusCare`  
**Git Branch:** `recovery/v0.11.0`  
**Baseline Commit:** `a4dd35c9560f81c780671dba0686af9abddffb4f`  
**Task Type:** Autoreloader Path Resolution Bugfix, Dedicated Demonstration Launcher Creation, Database Isolation Verification, and Real Execution Validation  

---

## 1. Executive Verdict: FULL PASS

The path-resolution failure encountered by Django's autoreloader when starting the demonstration server with relative paths has been permanently diagnosed and resolved at the root cause. A dedicated, robust Windows batch launcher (`run_campuscare_demo.bat`) has been created, tested, and verified across all required operating conditions.

Key Results:
1. **Root Cause Resolved:** Fixed `src/manage.py` so that `sys.argv[0]` is explicitly resolved to the absolute file path upon directory change. Django's autoreloader now reliably locates `manage.py` and restarts child processes without path-resolution errors.
2. **Autoreloading Fully Maintained:** Autoreload was not disabled or masked (`--noreload` was not used). The server runs with active file-watching and live reloader child process initialization.
3. **Dedicated Demonstration Launcher Implemented:** Created `run_campuscare_demo.bat` adhering to all structural requirements: `%~dp0` directory resolution, CMD-compatible navigation, absolute path resolution, quoting for path spaces, pre-flight dependency and demo database checks, Django system check via `config.demo_settings`, URL launch, pause on exit, and meaningful exit codes.
4. **Development Launcher Preserved:** `run_campuscare.bat` remains completely intact and verified for normal development database operation.
5. **Database Safety Confirmed:** `run_campuscare_demo.bat` exclusively targets `campuscare_ruet_demo` via `config.demo_settings`. Normal startup executes zero migrations, zero flushes, zero resets, and zero seed operations. All previously seeded RUET demo entities remain intact, and the development database `campuscare` remains completely isolated.
6. **Mandatory Real Execution Tests (8/8 Passed):** Verified root launch, unrelated directory launch (`%TEMP%`), autoreloader child process spawning, HTTP 200 from `/accounts/login/`, server persistence after initialization, database identity verification, demonstration record integrity, and development launcher non-regression.

---

## 2. Root Cause Analysis

### A. The Failure
When executing:
```powershell
.\.venv\Scripts\python.exe src\manage.py runserver 127.0.0.1:8000 --settings=config.demo_settings
```
Django halted immediately with:
```
RuntimeError: Script src\manage.py does not exist.
```

### B. Detailed Technical Traceback
```
  File "D:\3-2\CSE 3200\v0.11.0\CampusCare\src\manage.py", line 25, in <module>
    main()
  File "D:\3-2\CSE 3200\v0.11.0\CampusCare\src\manage.py", line 21, in main
    execute_from_command_line(sys.argv)
...
  File "D:\3-2\CSE 3200\v0.11.0\CampusCare\.venv\Lib\site-packages\django\utils\autoreload.py", line 672, in run_with_reloader
    exit_code = restart_with_reloader()
  File "D:\3-2\CSE 3200\v0.11.0\CampusCare\.venv\Lib\site-packages\django\utils\autoreload.py", line 271, in restart_with_reloader
    args = get_child_arguments()
  File "D:\3-2\CSE 3200\v0.11.0\CampusCare\.venv\Lib\site-packages\django\utils\autoreload.py", line 258, in get_child_arguments
    raise RuntimeError("Script %s does not exist." % py_script)
RuntimeError: Script src\manage.py does not exist.
```

### C. Mechanism of the Defect
1. When the user executes `python src\manage.py ...` from the project root (`D:\3-2\CSE 3200\v0.11.0\CampusCare`), Python populates `sys.argv[0]` with the literal string `'src\\manage.py'`.
2. Inside `src/manage.py`, `main()` executed:
   ```python
   os.chdir(Path(__file__).resolve().parent)
   ```
   This changed the process's working directory to `D:\3-2\CSE 3200\v0.11.0\CampusCare\src`.
3. When Django initialized the autoreloader, `get_child_arguments()` evaluated:
   ```python
   py_script = Path(sys.argv[0])
   if not py_script.exists():
       ...
       raise RuntimeError("Script %s does not exist." % py_script)
   ```
4. Because the working directory was now `src/`, checking `Path('src\\manage.py').exists()` resolved to `D:\3-2\CSE 3200\v0.11.0\CampusCare\src\src\manage.py`.
5. Since that path does not exist, `py_script.exists()` returned `False`, raising the `RuntimeError`.

---

## 3. Path Resolution Fix in `src/manage.py`

Rather than disabling autoreloading, `src/manage.py` was updated to explicitly resolve `sys.argv[0]` to its absolute path upon changing directory:

```python
def main():
    """Run administrative tasks."""
    manage_file = Path(__file__).resolve()
    os.chdir(manage_file.parent)
    sys.argv[0] = str(manage_file)
    settings_module = "config.test_settings" if sys.argv[1:2] == ["test"] else "config.settings"
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", settings_module)
    try:
        from django.core.management import execute_from_command_line
    ...
```

**Effects of the Fix:**
- `sys.argv[0]` is guaranteed to be the fully resolved absolute path to `manage.py`.
- `Path(sys.argv[0]).exists()` evaluates to `True` regardless of what directory the process subsequently navigates to.
- Django's autoreload child process receives the absolute path (`[python.exe, "D:\...\src\manage.py", "runserver", ...]`), ensuring uninterrupted reloads when code files are modified.

---

## 4. Dedicated Demonstration Launcher: `run_campuscare_demo.bat`

A new launcher was created at the workspace root: `run_campuscare_demo.bat`.

### A. Key Architectural Features
1. **Directory Independence:** Uses `%~dp0` to establish `PROJECT_ROOT` and navigates using `cd /d "%PROJECT_ROOT%"`.
2. **Absolute Path Resolution:** Defines `PYTHON_EXE="%PROJECT_ROOT%.venv\Scripts\python.exe"` and `MANAGE_PY="%PROJECT_ROOT%src\manage.py"`.
3. **Space-Safe Quoting:** All executable paths, arguments, and targets are quoted.
4. **Pre-flight Health Checks:**
   - Confirms `.venv\Scripts\python.exe` exists.
   - Confirms `src\manage.py` exists.
   - Confirms `.env` exists.
   - Validates required Python packages (`django`, `psycopg`, `dotenv`, `qrcode`, `PIL`).
5. **Database Safety Assurance:**
   - Validates that `CAMPUSCARE_DEMO_DB_NAME` is defined in `.env`.
   - Validates that `CAMPUSCARE_DEMO_DB_NAME` is strictly distinct from the primary development database `DATABASE_NAME`.
   - Executes Django system checks via `"%PYTHON_EXE%" "%MANAGE_PY%" check --settings=config.demo_settings`.
6. **No Destructive Operations:** Does **not** include `migrate`, `makemigrations`, `flush`, `reset`, or `seed_ruet_demo` commands.
7. **Custom Port Flexibility:** Accepts an optional port argument (e.g. `run_campuscare_demo.bat 8080`), defaulting cleanly to `8000`.
8. **User Feedback & Process Control:** Displays informative startup banner, automatically opens the browser URL, captures `%ERRORLEVEL%`, pauses upon exit, and returns the server's exit code.

---

## 5. Mandatory Real Execution Tests

All 8 mandatory verification tests were executed against the live environment:

| Test # | Description | Execution Method | Observed Result | Status |
| :---: | :--- | :--- | :--- | :---: |
| **1** | Launch from project root | `cmd.exe /c run_campuscare_demo.bat` from `D:\3-2\CSE 3200\v0.11.0\CampusCare` | Server started; child worker spawned; HTTP 200 returned | **PASS** |
| **2** | Launch from unrelated working directory | `cmd.exe /c run_campuscare_demo.bat` with cwd = `C:\Users\Open\AppData\Local\Temp` | Root resolved via `%~dp0`; server started; HTTP 200 returned | **PASS** |
| **3** | Autoreloader child process | Inspect Windows process table via `Get-CimInstance Win32_Process` | Parent PID (31756) spawned Child PID (17968) running `manage.py runserver` | **PASS** |
| **4** | HTTP 200 verification | `Invoke-WebRequest -Uri "http://127.0.0.1:8000/accounts/login/"` | `StatusCode: 200, StatusDescription: OK, ContentLength: 3860` | **PASS** |
| **5** | Continuous server execution | Process state inspection 2s after request probe | `proc.HasExited == False`; server continued listening | **PASS** |
| **6** | Configured application database | Django shell query under `config.demo_settings` | `settings.DATABASES['default']['NAME'] == 'campuscare_ruet_demo'` | **PASS** |
| **7** | Demonstration record integrity | ORM count query on `campuscare_ruet_demo` | Facilities: 10, Assets: 5, Users: 4, Requests: 5, WorkOrders: 4 | **PASS** |
| **8** | Existing development launcher preservation | Launch `run_campuscare.bat` in test runner | `StatusCode: 200 OK`, `HasExited == False`, zero modifications to launcher | **PASS** |

---

## 6. Demonstration Data Safety Verification

The demonstration database and development database were inspected to ensure zero data loss or crossover:

| Entity | `campuscare_ruet_demo` | `campuscare` (Development) |
| :--- | :---: | :---: |
| **Active DB Name** | `campuscare_ruet_demo` | `campuscare` |
| **Total Facilities** | **10** (all RUET demo facilities) | Unaltered development facilities (0 RUET) |
| **Total Assets** | **5** (representative demo assets) | Unaltered development assets (0 RUET) |
| **Demonstration Users** | **4** (`ruet_student`, `ruet_coordinator`, `ruet_technician`, `ruet_admin`) | **0** |
| **Total Users** | **4** | **6** (unaltered baseline accounts) |
| **Maintenance Requests** | **5** (5 lifecycle scenarios) | Unaltered development requests |
| **Work Orders** | **4** | Unaltered development work orders |

---

## 7. Automated Test Suite Verification

The regression test suite was run to ensure full compliance:
- **Suite:** `WindowsLauncherTests` (`src/maintenance/test_work_orders.py`)
- **Tests Ran:** 4 tests
  - `test_launcher_has_required_safe_src_based_commands` (for `run_campuscare.bat`)
  - `test_launcher_contains_no_secret_values_or_sqlite_fallback` (for `run_campuscare.bat`)
  - `test_demo_launcher_has_required_safe_commands` (for `run_campuscare_demo.bat`)
  - `test_demo_launcher_contains_no_secret_values_or_sqlite_fallback` (for `run_campuscare_demo.bat`)
- **Result:** `4/4 passed in 0.020s (OK)`

---

## 8. Summary of Files Changed

| File | Status | Description |
| :--- | :---: | :--- |
| `src/manage.py` | Modified | Added absolute path resolution for `sys.argv[0]` to fix autoreloader |
| `run_campuscare_demo.bat` | Added | New dedicated RUET demonstration launcher |
| `src/maintenance/test_work_orders.py` | Modified | Added unit tests verifying `run_campuscare_demo.bat` safety and commands |
| `docs/development/reports/Task_09_RUET_Demo_Provisioning.md` | Modified | Updated recommended demo startup instructions |
| `docs/development/reports/Task_10_Demo_Launcher_Repair.md` | Added | Detailed diagnostic and verification report for Task 10 |
| `docs/development/v0.11.0_Implementation_Progress.md` | Modified | Recorded Task 10 execution and verification status |

---

## 9. Launch Instructions

To launch the isolated RUET demonstration environment:
```powershell
.\run_campuscare_demo.bat
```
To launch the normal development environment:
```powershell
.\run_campuscare.bat
```

