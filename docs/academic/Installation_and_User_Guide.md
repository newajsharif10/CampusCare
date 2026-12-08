# CampusCare installation and user guide

## Start an existing installation

Open PowerShell in the directory containing `requirements.txt` and both launchers. On the submission machine this is `D:\3-2\CSE 3200\v0.11.0\CampusCare`. Start PostgreSQL using the existing local service. Run `.\run_campuscare_demo.bat` and use the localhost address it prints. For an occupied port, use `.\run_campuscare_demo.bat 8716` or another free port. Use Ctrl+C in the launcher window to stop the server.

The demo launcher selects the dedicated database and checks the environment before serving. The separate development launcher, `.\run_campuscare.bat`, applies reviewed migrations to the configured development database before serving. All commands below use the project root as their starting directory.

## First installation

The verified combination was Windows, Python 3.14.7, Django 5.2.17 and PostgreSQL 18.6. Install Python, Git and PostgreSQL. Git is required for the seed command to confirm that the local credential destination is ignored. Run setup as the normal owner of the checkout.

1. For a fresh checkout, create the environment and install the pinned packages.

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

2. Have the database owner provision a development database and a separate demo database named `campuscare_ruet_demo`. The application role needs access to these databases. The regression runner also requires permission to create and remove its own test databases.
3. If the repository-root `.env` is absent, copy `.env.example` there. Configure `SECRET_KEY`, `DATABASE_NAME`, `DATABASE_USER`, `DATABASE_PASSWORD`, `DATABASE_HOST`, `DATABASE_PORT` and `CAMPUSCARE_DEMO_DB_NAME` privately. Keep loopback hosts allowed. On an existing installation use the existing configuration and credentials.
4. Apply the project migrations to the intended databases. Use ordinary settings for the explicit demo-alias seed command.

   ```powershell
   .\.venv\Scripts\python.exe src\manage.py check
   .\.venv\Scripts\python.exe src\manage.py migrate
   .\.venv\Scripts\python.exe src\manage.py migrate --settings=config.demo_settings
   .\.venv\Scripts\python.exe src\manage.py seed_ruet_demo --database demo --confirm
   ```

5. First provisioning writes synthetic credentials to the ignored project-root file `demo_accounts.v0.11.0.local.txt`. Limit filesystem access to the local operator. Subsequent normal runs preserve account passwords and repair progress.
6. Run the demo launcher. A successful sign-in opens the dashboard for the account's software role. The server binds to loopback for local demonstration.

## Operating the four roles

| Role | Task | What to look for |
|---|---|---|
| Requester | Use **Create requester account** or sign in. Choose **Report an issue**, select a facility and supply category, urgency, title and description. Attach a registered asset or issue photograph if relevant. | The facility selection narrows the asset menu. The confirmation checkbox allows a separate fault on an asset with active work. **My requests** shows the submitted record. |
| Facility Coordinator | Open **Review & Assign** in the incoming queue. Choose priority, a future due date/time and an eligible technician. Submit **Approve & Assign Technician**, or reject the request with a reason. | Assignment creates the work order. Use **Work orders** to inspect status and overdue work. Due times follow the configured Asia/Dhaka time zone. |
| Maintenance Technician | Open **My work** and select the assigned order. Start it, save diagnosis and repair action, append a note, then submit a summary with an image. Use **More actions** for hold or history. | A hold requires a reason. Resume an order before submitting a resolution. Verification Pending leaves execution locked while the requester reviews it. |
| Requester verifying | Open **Review resolution**. Inspect the repair snapshot and protected image. Select **Fixed** or **Not Fixed**, entering feedback for the latter. | Fixed closes that order. Not Fixed retains the decision and returns the same order to the technician. |
| Administrator | Open **Facilities** or **Assets** to register or edit records. Open the account menu for **Users**, **Staff Assignments** and **Facility Coverage**. | An operational user needs a matching role, a current assignment and explicit coverage of the facility. A parent building alone does not grant access to all its rooms. |

To look up an issue from a queue, copy its displayed MR- or WO- reference into the corresponding list’s search field. Detail pages and links retain the full reference.

## Data and recovery

- **No eligible technician.** Check the user's active status, software role, assignment dates, active assignment area and exact facility coverage.
- **Image validation error.** Select a decodable JPG, PNG or WebP with matching extension and content. The default byte limit is 5 MiB and the pixel limit is 25 million. Re-select the file after a failed form submission.
- **Database connection error.** Confirm the PostgreSQL service is running, the two databases exist and the privately configured role can connect. Use `showmigrations --settings=config.demo_settings` to inspect applied migrations.
- **Seed refuses to proceed.** Read the diagnostic. Verify the selected alias, repository ownership and Git ignore rules. An existing local credential file is intentionally preserved. For an authorized partial provisioning that needs new credentials, select a fresh ignored project-root filename with `--output-credentials`.
- **Evidence backup.** Back up PostgreSQL and the configured media directory together. New uploads use database-backed bytes. Older installations can still have file-backed images.
- **Acceptance check.** Run `.\.venv\Scripts\python.exe src\manage.py test` from the root without an overriding settings environment variable. The entry point selects `config.test_settings`. Record results separately from development or demo data.
