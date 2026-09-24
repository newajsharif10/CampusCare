@echo off
setlocal

cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo ERROR: CampusCare virtual-environment Python was not found.
    echo Expected: %~dp0.venv\Scripts\python.exe
    echo Create the project virtual environment and install requirements first.
    pause
    exit /b 1
)

if not exist ".env" (
    echo ERROR: CampusCare environment configuration was not found.
    echo Copy .env.example to .env and configure it without sharing credentials.
    pause
    exit /b 1
)

cd /d "%~dp0src"
if errorlevel 1 (
    echo ERROR: Could not enter the CampusCare src directory.
    pause
    exit /b 1
)

echo Checking CampusCare configuration...
"..\.venv\Scripts\python.exe" manage.py check
if errorlevel 1 (
    echo ERROR: Django system checks failed. The server was not started.
    pause
    exit /b 1
)

echo Applying reviewed CampusCare migrations...
"..\.venv\Scripts\python.exe" manage.py migrate --noinput
if errorlevel 1 (
    echo ERROR: Database migration failed. The server was not started.
    pause
    exit /b 1
)

echo Starting CampusCare at http://127.0.0.1:8000/
start "" "http://127.0.0.1:8000/"
"..\.venv\Scripts\python.exe" manage.py runserver 127.0.0.1:8000 --insecure
set CAMPUSCARE_SERVER_EXIT=%ERRORLEVEL%

echo.
echo CampusCare server exited with code %CAMPUSCARE_SERVER_EXIT%.
pause
exit /b %CAMPUSCARE_SERVER_EXIT%
