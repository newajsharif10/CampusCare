# CampusCare

**RUET Campus Maintenance Request and Tracking System**

CSE 3200 — Software Development Project II

A requester reports a fault. A facility coordinator authorizes a repair and assigns a technician. The technician submits a diagnosis, repair record and image. The requester closes the work order or returns it for another attempt under the same reference.

## Run the RUET demonstration

From the configured Windows project root, run:

```powershell
.\run_campuscare_demo.bat
```

Open the localhost URL printed by the launcher. It defaults to port 8000 and accepts a port argument. The dedicated demo uses PostgreSQL and `config.demo_settings`. The four synthetic accounts and sign-in instructions are in the demonstration guide. Use the Git-ignored local credentials file privately.

## Submission materials

- [Final project report](docs/academic/CampusCare_Final_Project_Report.md)
- [Demonstration guide and role sequence](docs/academic/Final_Demonstration_Guide.md)
- [Installation and user guide](docs/academic/Installation_and_User_Guide.md)
- [Final test evidence and release integrity](docs/academic/Final_Test_Evidence.md)
- [Current verification and changed files](docs/academic/Focused_UX_Verification.md)
- [RUET registry sources](docs/academic/RUET_Registry.md)
- [Application screenshots](docs/academic/evidence/)

## Verify the checkout

```powershell
.\.venv\Scripts\python.exe src\manage.py check
.\.venv\Scripts\python.exe src\manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe src\manage.py test
```

Django 5.2.17 renders HTML templates with local Bootstrap and vanilla JavaScript. The test command uses disposable PostgreSQL databases and temporary media. On 1 December 2026, all 262 tests passed after the Help Center, registry and status updates. The Windows launchers serve a local development or demonstration session.
