@echo off
setlocal

rem Resolve project root using %~dp0 and set working directory
set "PROJECT_ROOT=%~dp0"
cd /d "%PROJECT_ROOT%"

rem Resolve absolute paths to Python executable and manage.py
set "PYTHON_EXE=%PROJECT_ROOT%.venv\Scripts\python.exe"
set "MANAGE_PY=%PROJECT_ROOT%src\manage.py"

rem Verify that the virtual environment exists
if not exist "%PYTHON_EXE%" (
    echo ERROR: CampusCare virtual-environment Python was not found.
    echo Expected: "%PYTHON_EXE%"
    echo Create the project virtual environment and install requirements first.
    pause
    exit /b 1
)

rem Verify that manage.py exists
if not exist "%MANAGE_PY%" (
    echo ERROR: CampusCare manage.py was not found.
    echo Expected: "%MANAGE_PY%"
    pause
    exit /b 1
)

rem Verify that .env exists
if not exist "%PROJECT_ROOT%.env" (
    echo ERROR: CampusCare environment configuration was not found.
    echo Expected: "%PROJECT_ROOT%.env"
    echo Configure .env with CAMPUSCARE_DEMO_DB_NAME pointing to campuscare_ruet_demo.
    pause
    exit /b 1
)

echo Checking required Python dependencies...
"%PYTHON_EXE%" -c "import django, psycopg, dotenv, qrcode, PIL; from PIL import Image, UnidentifiedImageError" >nul 2>&1
if errorlevel 1 (
    echo ERROR: One or more required dependencies are missing or damaged in .venv.
    echo Verifying missing module:
    "%PYTHON_EXE%" -c "import django, psycopg, dotenv, qrcode, PIL; from PIL import Image, UnidentifiedImageError"
    echo.
    echo Please install requirements into the project virtual environment:
    echo   "%PYTHON_EXE%" -m pip install -r requirements.txt
    pause
    exit /b 1
)

echo Verifying RUET demonstration database configuration...
"%PYTHON_EXE%" -c "import os, dotenv; dotenv.load_dotenv(); db_name = os.getenv('CAMPUSCARE_DEMO_DB_NAME'); dev_db = os.getenv('DATABASE_NAME', 'campuscare'); assert db_name, 'CAMPUSCARE_DEMO_DB_NAME is not set in .env'; assert db_name != dev_db, 'CAMPUSCARE_DEMO_DB_NAME must not match development DATABASE_NAME'" >nul 2>&1
if errorlevel 1 (
    echo ERROR: RUET demonstration database configuration verification failed.
    "%PYTHON_EXE%" -c "import os, dotenv; dotenv.load_dotenv(); db_name = os.getenv('CAMPUSCARE_DEMO_DB_NAME'); dev_db = os.getenv('DATABASE_NAME', 'campuscare'); assert db_name, 'CAMPUSCARE_DEMO_DB_NAME is not set in .env'; assert db_name != dev_db, 'CAMPUSCARE_DEMO_DB_NAME must not match development DATABASE_NAME'"
    echo.
    echo Please ensure CAMPUSCARE_DEMO_DB_NAME in .env points to a dedicated demo database.
    pause
    exit /b 1
)

echo Checking CampusCare demo configuration...
"%PYTHON_EXE%" "%MANAGE_PY%" check --settings=config.demo_settings
if errorlevel 1 (
    echo ERROR: Django system checks failed with config.demo_settings. The server was not started.
    pause
    exit /b 1
)

set "CAMPUSCARE_PORT=8000"
if not "%~1"=="" set "CAMPUSCARE_PORT=%~1"

echo.
echo ===============================================================================
echo CampusCare v0.11.0 -- RUET Demonstration Server
echo Environment: Isolated RUET Demonstration
echo Database:    campuscare_ruet_demo
echo Settings:    config.demo_settings
echo URL:         http://127.0.0.1:%CAMPUSCARE_PORT%/
echo ===============================================================================
echo.
echo Starting CampusCare demonstration server at http://127.0.0.1:%CAMPUSCARE_PORT%/
start "" "http://127.0.0.1:%CAMPUSCARE_PORT%/"

if "%CAMPUSCARE_PORT%"=="8000" (
    "%PYTHON_EXE%" "%MANAGE_PY%" runserver 127.0.0.1:8000 --settings=config.demo_settings --insecure
) else (
    "%PYTHON_EXE%" "%MANAGE_PY%" runserver 127.0.0.1:%CAMPUSCARE_PORT% --settings=config.demo_settings --insecure
)
set CAMPUSCARE_SERVER_EXIT=%ERRORLEVEL%

echo.
echo CampusCare demo server exited with code %CAMPUSCARE_SERVER_EXIT%.
pause
exit /b %CAMPUSCARE_SERVER_EXIT%

