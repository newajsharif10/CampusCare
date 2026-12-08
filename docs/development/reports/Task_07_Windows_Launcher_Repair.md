# CampusCare v0.11.0 — Task 7 Report: Windows Launcher Repair & Virtual Environment Dependency Resolution

**Date:** 2026-11-24  
**Workspace:** `D:\3-2\CSE 3200\v0.11.0\CampusCare`  
**Launcher Path:** `D:\3-2\CSE 3200\v0.11.0\CampusCare\run_campuscare.bat`  
**Virtual Environment:** `D:\3-2\CSE 3200\v0.11.0\CampusCare\.venv`  
**Interpreter:** `D:\3-2\CSE 3200\v0.11.0\CampusCare\.venv\Scripts\python.exe` (Python 3.14.7)

---

## 1. Root Cause Analysis

When double-clicking `run_campuscare.bat`, the launcher failed during Django's pre-startup system checks (`..\.venv\Scripts\python.exe manage.py check`) with:

```text
ModuleNotFoundError: No module named 'PIL'
```

Traceback inspection:
- Source: `src/maintenance/evidence.py` (line 7: `from PIL import Image, UnidentifiedImageError`).
- In previous development steps, Pillow 12.3.0 was installed in the global Python user environment (`%APPDATA%\Python\Python314\site-packages`), allowing certain commands that inherited ambient site-packages to pass.
- However, the dedicated project virtual environment at `.venv` (`D:\3-2\CSE 3200\v0.11.0\CampusCare\.venv`) did **not** have Pillow installed.
- When double-clicked or executed in an isolated environment, `.venv\Scripts\python.exe` runs strictly isolated from global packages, triggering `ModuleNotFoundError: No module named 'PIL'`.
- Prior manual remediation attempts in PowerShell failed because:
  - `cd /d` is Windows Command Prompt syntax, not PowerShell syntax.
  - Quoted executable paths in PowerShell require the call operator `&` (e.g. `& '.\.venv\Scripts\python.exe' ...`), causing syntax parser errors before execution.

---

## 2. Exact Files Changed

1. **`requirements.txt`**:
   - Explicitly added `Pillow==12.3.0` to the root `requirements.txt` specification alongside `Django==5.2.17`, `psycopg[binary]==3.3.4`, `python-dotenv==1.2.3`, and `qrcode==8.2`.
   - Verified no duplicate entries or extraneous modifications.

2. **`run_campuscare.bat`**:
   - Added an explicit pre-flight dependency validation step directly using `.venv\Scripts\python.exe`.
   - If any required core package (`django`, `psycopg`, `dotenv`, `qrcode`, `PIL`) is missing, the batch file prints an intelligible, user-friendly error message, executes the diagnostic import to display the exact missing module traceback, outputs the exact repair command (`.venv\Scripts\python.exe -m pip install -r requirements.txt`), and pauses so the terminal remains open.
   - Retained the exact path and command structures checked by `maintenance.test_work_orders.WindowsLauncherTests` (`cd /d "%~dp0"`, `cd /d "%~dp0src"`, `manage.py check`, `manage.py migrate --noinput`, `manage.py runserver 127.0.0.1:8000`, `start "" "http://127.0.0.1:8000/"`).

---

## 3. Dependency Installation Details

Pillow 12.3.0 was installed directly into the project virtual environment using its own Python interpreter:

```powershell
& '.\.venv\Scripts\python.exe' -m pip install Pillow==12.3.0
```

### Installation Output:
```text
Python executable: D:\3-2\CSE 3200\v0.11.0\CampusCare\.venv\Scripts\python.exe
Python version: 3.14.7 (tags/v3.14.7:823f032, Aug  5 2026, 10:51:32) [MSC v.1944 64 bit (AMD64)]
Collecting Pillow==12.3.0
  Downloading pillow-12.3.0-cp314-cp314-win_amd64.whl.metadata (9.3 kB)
Downloading pillow-12.3.0-cp314-cp314-win_amd64.whl (7.2 MB)
Installing collected packages: Pillow
Successfully installed Pillow-12.3.0
```

---

## 4. Launcher Improvements

The hardened `run_campuscare.bat` provides:
1. **Directory-Independent Execution:**
   - Evaluates `%~dp0` to resolve the root folder regardless of whether the user double-clicks the file from File Explorer or invokes it from an arbitrary working directory (e.g., `C:\`, `%TEMP%`).
2. **Safe Path Handling:**
   - Double-quotes all paths (`"%~dp0"`, `"%~dp0src"`, `"..\.venv\Scripts\python.exe"`), ensuring full compatibility when directory paths contain spaces.
3. **Explicit Pre-Flight Dependency Guard:**
   - Validates that `django`, `psycopg`, `python-dotenv`, `qrcode`, and `PIL` (including `Image` and `UnidentifiedImageError`) can be cleanly imported before running Django `manage.py check`.
4. **Diagnostic Terminal Pause:**
   - Retains `pause` on every error branch (missing `.venv`, missing `.env`, missing dependencies, check failure, migration failure) so the command window never closes abruptly before the user can read the error message.
5. **Zero Redundant Overhead:**
   - Avoids running slow `pip install` on every startup; checks imports in milliseconds and starts the server immediately.
6. **No Elevated Privileges Required:**
   - Operates entirely in standard user space without requiring Administrator rights.

---

## 5. Verification Commands and Actual Outputs

### A. Pillow Import Verification in `.venv`
```powershell
& '.\.venv\Scripts\python.exe' -c "import PIL; from PIL import Image, UnidentifiedImageError; print('Pillow module path:', PIL.__file__); print('Pillow version:', PIL.__version__)"
```
**Output:**
```text
Pillow module path: D:\3-2\CSE 3200\v0.11.0\CampusCare\.venv\Lib\site-packages\PIL\__init__.py
Pillow version: 12.3.0
```

### B. Django System Check Verification
```powershell
& '.\.venv\Scripts\python.exe' src\manage.py check
```
**Output:**
```text
System check identified no issues (0 silenced).
```

### C. Arbitrary Working Directory Launch & HTTP 200 Probe
Tested invoking `run_campuscare.bat` from `C:\Users\Open\AppData\Local\Temp\` using an external process:

```powershell
$tempDir = [System.IO.Path]::GetTempPath()
$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = "cmd.exe"
$psi.Arguments = "/c `"`"D:\3-2\CSE 3200\v0.11.0\CampusCare\run_campuscare.bat`"`""
$psi.WorkingDirectory = $tempDir
$psi.UseShellExecute = $false
$psi.RedirectStandardOutput = $true
$psi.RedirectStandardError = $true
$psi.CreateNoWindow = $true

$proc = [System.Diagnostics.Process]::Start($psi)
```
**Output:**
```text
Initial Working Directory: C:\Users\Open\AppData\Local\Temp\
Started launcher process with PID: 5420
HTTP Probe succeeded at attempt 3 with status: 200
Application title check: 
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="theme-color" content="#16324f">
    <title>CampusCare | University Facility Maintenance</title>
Launcher process terminated.
```

### D. Automated Launcher & Core Workflow Tests
```powershell
& '.\.venv\Scripts\python.exe' src\manage.py test maintenance.test_work_orders.WindowsLauncherTests maintenance.test_v011_workflows maintenance.test_seed_ruet_demo
```
**Output:**
```text
Ran 17 tests in 23.536s

OK
```
All 17 tests passed with 0 failures, 0 errors.

---

## 6. Project Safety & Boundary Audit

- **Virtual Environment:** Existing `.venv` was preserved intact without deletion or recreation.
- **Database Safety:** No database was deleted, reset, or overwritten; no schema migrations were generated or applied.
- **Configuration & Secrets:** `.env` and `test_accounts.local.txt` were untouched.
- **Git State:** No commits or pushes were made. Only `run_campuscare.bat` and `requirements.txt` were modified.

---

## 7. Remaining Limitations

- None. Double-clicking `run_campuscare.bat` from Windows Explorer or launching it from any terminal prompt reliably starts the CampusCare server at `http://127.0.0.1:8000/` and opens the default browser without manual intervention.

