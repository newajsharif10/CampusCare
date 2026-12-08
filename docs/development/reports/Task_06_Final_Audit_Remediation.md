# Task 6 independent audit remediation

CampusCare v0.11.0 · 24 November 2026 · `recovery/v0.11.0` · baseline `a4dd35c`

## Release decision

**PASS for the complete working-tree release.** All three high-severity findings, the medium-severity findings and the low-severity findings have implemented corrections and passing regression coverage. The release is ready for a demonstration on an explicitly provisioned demo database and for academic submission including the tracked modifications and required untracked sources. The branch tip still points to the pre-release baseline. A submission that contains only that commit is incomplete.

## Findings, corrections and regression coverage

The initial independent audit found three high-severity issues. It also identified five medium-severity entries, two low-severity entries, a separate file-storage integrity issue and a submission packaging issue. The references below are relative to the repository root.

| Severity and finding | Root cause and correction | Implementation and test evidence |
|---|---|---|
| High · stale requester decision | POST identified only a work order. GET now binds a hidden attempt key to the exact snapshot rendered. The service locks the order, selects its latest attempt, compares its key, checks the requester and rejects stale or foreign keys before inserting a decision. The one-to-one verification constraint remains. | `src/maintenance/forms.py`, `views.py`, `models.py`, `templates/maintenance/work_order_verification_form.html` under the maintenance app. `test_old_verification_tab_cannot_decide_second_attempt` checks order, asset and decision history. |
| High · incorrect shared-asset state | A successful verification unconditionally restored Operational. The service locks the work order then the asset, considers other assigned, started, held, pending or reopened repairs and retains Under Maintenance while any remain. Closing can preserve an inactive or retired asset without reactivating it. | `src/maintenance/models.py`. `test_close_preserves_other_active_repair_and_allows_new_fault_after_last_close`, `test_fixed_decision_preserves_retired_asset`, `test_concurrent_closures_reconcile_one_asset`. |
| High · seed could write to development and create a Django superuser | The command formerly used default routing. It now requires confirmation, the explicit demo alias, a distinct configured name and a matching live PostgreSQL database name. A context-local database router covers manager calls, related objects and model validation. Explicit transactions use the selected connection. A transaction-scoped PostgreSQL advisory lock serializes concurrent seed commands. The demo administrator is an ordinary Django user with the CampusCare administrator role. | `src/config/settings.py`, `database_routing.py`, `demo_settings.py`, `src/maintenance/management/commands/seed_ruet_demo.py`. `test_seed_has_no_default_database_queries` fails on any SQL on the default connection. `test_default_missing_alias_and_mismatched_names_fail_closed` and `test_initial_execution_creates_complete_ruet_environment` check guards and privilege flags. |
| Medium · unrelated records could be adopted | Username or title alone previously selected existing records. Accounts carry an immutable-form, unique demo identity. Reuse checks identity, role, active state and Django privilege flags. Each scenario has a stable reference and a separate provenance key. Existing scenarios must match their expected relationships. Registry lookups check identifying attributes, and an existing demo scope with unrelated members is rejected. Scenario transitions execute only on initial creation. | `src/accounts/models.py`, `src/accounts/migrations/0004_user_demo_identity.py`, seed command. `test_scenario_identifier_collision_aborts_rerun`, `test_rejects_unrelated_user_and_unsafe_credential_paths`, `test_progress_and_credentials_survive_rerun`. |
| Medium · credential exposure, truncation or loss after commit | User-selected output previously used an unrestricted replacing write after commit. The command checks a direct project-root child, the local suffix, Git ignore status and link/reparse restrictions. It exclusively reserves a new file before mutations and flushes and synchronizes random credentials before committing. Existing account passwords and credential files survive reruns. A failed reservation or write rolls back the database. A failed first run can leave a reserved file, requiring a fresh ignored filename on retry. | Seed command. `test_rejects_unrelated_user_and_unsafe_credential_paths`, `test_symlink_destination_is_refused_before_writes`, `test_output_failure_rolls_back_all_seed_rows`, `test_preserves_existing_account_passwords_on_subsequent_runs`. The symlink-specific unit test simulates link detection for Windows accounts lacking link creation rights. |
| Medium · duplicate submissions and permanent duplicate warnings | The original warning used a pre-insert lookup and considered approved requests active indefinitely. Each form now has a submission UUID unique per requester. The POST transaction locks the requester, resolves retries to the original request and locks the selected asset before form validation. Reports without assets are covered. Closed repairs are excluded from the warning. Separate genuine faults use a fresh form, with explicit confirmation for a currently active asset. | `src/maintenance/forms.py`, `views.py`, `models.py`, `templates/maintenance/request_form.html`, migration 0009. `test_simultaneous_assetless_request_retry_creates_one_row` and the two-repair test above. |
| Medium · invalid uploaded and seeded evidence | File prefixes could pass validation despite corrupt image data. New evidence is checked for allowed format, declared MIME when available, size and decoded dimensions. Pillow verifies the structure and loads the pixels. Model saves perform the same checks for direct service callers. The supplied PNG now has valid chunks and pixels. | `requirements.txt`, `src/maintenance/evidence.py`, `forms.py`, `models.py`, seed command. `test_direct_resolution_rejects_damaged_image` and `test_initial_execution_creates_complete_ruet_environment`, which decodes evidence from both seeded orders. |
| Medium · direct model calls could bypass checks or act on stale state | Review methods now validate current coordinator identity and scope. Direct assignment, start, detail updates, hold and resume reload the work order under a row lock. Creation checks persisted request eligibility. Technician execution checks current facility eligibility and assignment. Verification checks active requester identity and excludes the technician. Progress-note writes reload and lock the parent. Attempt and verification creation use their work-order transitions. | `src/maintenance/models.py`, `permissions.py`. `test_direct_review_rechecks_facility_and_active_account`, `test_concurrent_approval_creates_one_assignment`, existing concurrent start, resolution and verification tests, and the role boundary suites. |
| Medium · orphan files after rollback | Filesystem writes previously survived outer SQL rollbacks. New uploads store their bounded bytes on the evidence row in the same transaction. Historical rows retain their original media paths. Protected downloads support both representations. Test settings and seed tests isolate media in temporary directories. This design increases database storage for new images and keeps the historical media directory part of backups. | `src/maintenance/evidence.py`, `models.py`, maintenance migration 0009, `src/config/test_settings.py`. `test_evidence_rolls_back_with_outer_transaction`, `test_storage_failure_rolls_back_request_and_attachment`, `test_legacy_file_backed_attachment_remains_readable`. |
| Low · count, queue and filter mismatches | Awaiting review includes both submitted and under-review requests. Active work-order destinations exclude open and closed records. Closed requests and active registry cards have matching filtered destinations. Coordinator and technician badges use the full scoped backlog while displaying ten rows. | `src/maintenance/visibility.py`, `views.py`, `templates/maintenance/dashboard.html`, `src/facilities/views.py`. `test_review_badge_and_destination_include_full_backlog`, `test_active_card_excludes_closed_work`, role dashboard tests. |
| Low · Help taught the legacy path as the primary action | Coordinator instructions now lead with Approve & Assign. Older approved requests with no order still have the separate creation path. | `src/templates/help.html`, `test_coordinator_navigation_and_guidance`, `test_end_to_end_workflow_fixed_closes_work_order`. |
| Submission · baseline omits the release | Tasks 1–4 and subsequent remediation exist in the working tree. The previous clean-tree claim was inaccurate. A submission from the branch tip alone omits the release. The user authorized a working-tree deliverable and prohibited committing or pushing. | Git inventory below, historical Task 5 report and progress tracker. |

## Authorization and lifecycle

The normal Fixed and second-attempt Fixed integration tests exercise request submission, coordinator approval, assignment, technician work, evidence and requester verification through Django views. Not Fixed retains the original work-order reference and first attempt, evidence and decision. Public registration still fixes the role to Requester. Scoped lists, protected evidence downloads, current assignments and requester ownership remain enforced. Application administrators have oversight without corrective-workflow impersonation. The release suites include anonymous requests, cross-role calls, other requesters, out-of-scope coordinators, unassigned technicians and CSRF checks. The scope of this assessment is the reviewed application interfaces and model services. Database administration and arbitrary trusted Python code remain privileged.

## Demo and database setup

Provision a separate empty PostgreSQL database first. Use an application environment with the versions pinned in `requirements.txt`. From the project root, with the normal development connection variables present, select the independent database explicitly.

```powershell
$env:CAMPUSCARE_DEMO_DB_NAME = "campuscare_ruet_demo"
python src/manage.py migrate --settings=config.demo_settings
python src/manage.py seed_ruet_demo --database demo --confirm
python src/manage.py runserver 127.0.0.1:8000 --settings=config.demo_settings
```

The seed command neither creates databases nor applies migrations. The explicit provisioning and serving settings use only the demonstration database. The seed uses the regular settings to validate both target names. The default credential destination is `demo_accounts.v0.11.0.local.txt` in the project root. Protect the local filesystem account and retain existing files. A new ignored filename is required when provisioning additional credentials. Keep local credentials and historical media out of a source submission.

## Independent verification

| Check | Independently observed result |
|---|---|
| Complete PostgreSQL regression | **253 passed in 145.783 seconds**, zero failures, errors or skips. Both disposable databases were destroyed by Django. |
| Focused integration rerun | **46 passed in 68.801 seconds**. Selection included RUET seed guards and filesystem policy, the two end-to-end repair paths, requester verification, evidence and PostgreSQL concurrency. These overlap the full suite. |
| Concurrency | Separate PostgreSQL connections exercised competing approval, start, submission and verification, two repairs closing on one asset, assetless POST retry and preventive-maintenance completion. |
| Schema | Django system check reported zero issues. `makemigrations --check --dry-run` reported no changes. The test runner applied the additive migrations on disposable databases. The legacy migration preservation test ran. |
| Source and protected files | `git diff --check` passed. Git confirmed ignore protection for local environment and credential paths. No tracked or staged protected-file changes. The full inventory below includes previously untracked work. |

Focused command:

```text
python src/manage.py test maintenance.test_seed_ruet_demo maintenance.test_v011_workflows maintenance.test_v07_verification_pm.VerificationAndReopeningTests maintenance.test_technician_workflow.TechnicianWorkflowConcurrencyTests maintenance.test_technician_workflow.ResolutionAndEvidenceTests --noinput
```


Tests ran with bytecode writes disabled. The protected repository virtual environment supplied Django and psycopg. Its installed packages lacked Pillow. The verification processes loaded the pinned Pillow 12.3.0 from the existing Python 3.14 user installation through a process-local import path. A fresh release environment should install the pinned requirements. On this workstation, a PowerShell session can use the existing installations without changing the protected virtual environment:

```powershell
$env:PYTHONDONTWRITEBYTECODE = "1"
$env:PYTHONPATH = python -B -m site --user-site
.\.venv\Scripts\python.exe -B src/manage.py test --noinput
```

The full Django test entry point names fresh PostgreSQL databases for both aliases and supplies temporary media storage. Tests include the historical migration forward path and restore the latest schema afterward. The original independent audit's 224 SQLite passes and Task 5's reported 234 tests describe earlier states. Neither is the current release result.

## Protected state and source inventory

No seed, migration, or data changes were applied to the development database. Tests generated synthetic credentials only inside temporary test locations. The audit did not print credentials, modify the repository virtual environment or local configuration, replace local credential files, or make a Git commit. Mobile navigation has template and integration coverage. A physical-device walkthrough was outside the executed tests.

Git reported 35 modified tracked files and 20 untracked files. Nothing was staged. HEAD remained `a4dd35c9560f81c780671dba0686af9abddffb4f`. All pre-existing untracked paths were retained. The table accounts for the complete working-tree delta against the baseline.

| Git | Path | Task 6 activity |
|---|---|---|
| `M` | `.gitignore` | Preserved from earlier work |
| `M` | `README.md` | Updated |
| `M` | `requirements.txt` | Updated |
| `M` | `src/accounts/forms.py` | Preserved from earlier work |
| `M` | `src/accounts/models.py` | Updated |
| `M` | `src/accounts/test_v09_auth.py` | Preserved from earlier work |
| `M` | `src/accounts/views.py` | Preserved from earlier work |
| `M` | `src/config/settings.py` | Updated |
| `M` | `src/config/test_v09_ui.py` | Preserved from earlier work |
| `M` | `src/facilities/views.py` | Updated |
| `M` | `src/maintenance/forms.py` | Updated |
| `M` | `src/maintenance/models.py` | Updated |
| `M` | `src/maintenance/permissions.py` | Updated |
| `M` | `src/maintenance/templates/maintenance/asset_maintenance_history.html` | Preserved from earlier work |
| `M` | `src/maintenance/templates/maintenance/dashboard.html` | Updated |
| `M` | `src/maintenance/templates/maintenance/request_detail.html` | Preserved from earlier work |
| `M` | `src/maintenance/templates/maintenance/request_form.html` | Updated |
| `M` | `src/maintenance/templates/maintenance/work_order_detail.html` | Preserved from earlier work |
| `M` | `src/maintenance/templates/maintenance/work_order_verification_form.html` | Updated |
| `M` | `src/maintenance/test_technician_workflow.py` | Updated |
| `M` | `src/maintenance/test_v07_migrations.py` | Updated |
| `M` | `src/maintenance/test_v07_verification_pm.py` | Updated |
| `M` | `src/maintenance/test_v08_visibility.py` | Updated |
| `M` | `src/maintenance/test_v09_functional.py` | Updated |
| `M` | `src/maintenance/test_work_orders.py` | Updated |
| `M` | `src/maintenance/tests.py` | Updated |
| `M` | `src/maintenance/urls.py` | Preserved from earlier work |
| `M` | `src/maintenance/views.py` | Updated |
| `M` | `src/maintenance/visibility.py` | Updated |
| `M` | `src/manage.py` | Updated |
| `M` | `src/static/css/site.css` | Preserved from earlier work |
| `M` | `src/templates/base.html` | Preserved from earlier work |
| `M` | `src/templates/facilities/asset_detail.html` | Preserved from earlier work |
| `M` | `src/templates/help.html` | Updated |
| `M` | `src/templates/registration/login.html` | Preserved from earlier work |
| `??` | `docs/architecture/CampusCare_v0.11.0_Simplification_Blueprint.md` | Preserved from earlier work |
| `??` | `docs/development/reports/Task_01_Authentication_Navigation.md` | Preserved from earlier work |
| `??` | `docs/development/reports/Task_02_Maintenance_Workflow.md` | Preserved from earlier work |
| `??` | `docs/development/reports/Task_03_Dashboards_Feature_Simplification.md` | Preserved from earlier work |
| `??` | `docs/development/reports/Task_04_RUET_Demonstration.md` | Preserved from earlier work |
| `??` | `docs/development/reports/Task_05_Final_Release_Verification.md` | Updated |
| `??` | `docs/development/reports/Task_06_Final_Audit_Remediation.md` | Created |
| `??` | `docs/development/v0.11.0_Implementation_Progress.md` | Updated |
| `??` | `src/accounts/migrations/0004_user_demo_identity.py` | Created |
| `??` | `src/config/database_routing.py` | Created |
| `??` | `src/config/demo_settings.py` | Created |
| `??` | `src/config/test_settings.py` | Created |
| `??` | `src/maintenance/evidence.py` | Created |
| `??` | `src/maintenance/management/__init__.py` | Preserved from earlier work |
| `??` | `src/maintenance/management/commands/__init__.py` | Preserved from earlier work |
| `??` | `src/maintenance/management/commands/seed_ruet_demo.py` | Updated |
| `??` | `src/maintenance/migrations/0009_maintenancerequest_submission_key_and_more.py` | Created |
| `??` | `src/maintenance/test_images.py` | Created |
| `??` | `src/maintenance/test_seed_ruet_demo.py` | Updated |
| `??` | `src/maintenance/test_v011_workflows.py` | Updated |
