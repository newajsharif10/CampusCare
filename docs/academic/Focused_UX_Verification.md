# Focused UX and registry verification

**CampusCare · 1 December 2026 · local Windows and PostgreSQL demonstration**

## Submission changes

The Help Center opens the signed-in role’s instructions and provides an eight-stage workflow, a status guide, a glossary and expandable questions. A shared status summary uses the model’s four request stages and seven work-order stages. Text identifies the next actor. The overdue indicator includes the deadline and elapsed time. The work-order timeline orders logged transitions, progress notes and retained milestones by their timestamps. The request detail shows the assigned technician, official priority and due time.

The issue form shows the visible location path, filters equipment to the exact facility and explains how to submit without equipment. Location paths stop at the first inaccessible ancestor. Administrator forms reject duplicate sibling location names. Category pages explain equipment type and fault type separately. Existing foreign keys, case-insensitive category constraints, retirement rules, role checks and transition endpoints continue to govern writes.

## Database verification

The guarded seed ran on the dedicated RUET PostgreSQL database. It corrected recognized earlier seed labels in place, attached ECE to Academic Building-1, added the other six CSE labs and their demo coverage, labelled representative equipment and populated blank category descriptions. No migrations or changes to the development schema were required.

The demo ended with **16 facilities, 5 assets, 7 maintenance requests and 6 work orders**. The seven reports include the five deterministic scenarios. Before committing the registry update, the verification compared all existing facility identities, asset IDs/codes/locations/categories/states, user rows and maintenance-history records. The second run compared all application rows with the first result. All comparisons passed, including the development table counts. Historical scenario titles were retained. [Source-by-source registry notes](RUET_Registry.md)

## Tests

| Check | Result |
|---|---|
| Baseline on the actual dirty checkout | 258 passed in 108.428 s |
| Help and workflow group | 9 passed |
| Facilities, requester and seed group | 78 passed |
| Pending-verification regression and final seed tests | 14 passed |
| Full suite after corrections | 262 passed in 125.881 s, zero failures, errors or skips |
| Django checks, migration drift and applied migrations | Zero system issues. No model changes detected. Development and demo migration checks passed. |
| Extra registry acceptance case on disposable PostgreSQL | Created and edited a facility, registered an associated asset, checked protected deletions, deactivated records and verified that the original request retained all three references. Passed. |

The first integrated run exposed a technician read-only regression assertion when the new status text repeated the literal requester decision labels. The correction describes the requester’s next action without presenting those labels on the technician detail page. The original regression assertion passes.

To repeat the backend checks from the repository root:

```powershell
.\.venv\Scripts\python.exe src\manage.py check
.\.venv\Scripts\python.exe src\manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe src\manage.py migrate --check --settings=config.demo_settings
.\.venv\Scripts\python.exe src\manage.py test
```

## Browser and navigation

Local Edge signed in as each synthetic user, opened the matching dashboard and Help Center role guide, toggled a help question by keyboard and signed out through the mobile menu. Layout checks used 390, 820 and 1366 CSS pixels. All 58 dashboard HTTP link checks returned 200. An additional Django test-client walk checked each role’s reachable links and in-page destinations.

| Role | Browser exercise | Linked pages / fragment targets |
|---|---|---:|
| Requester | Checked all 16 facility choices, five exact asset associations, clearing stale choices, the building-only message and the Software Lab path. In a separate disposable browser session, submitted a room-only report and an equipment report and checked required-field feedback. PostgreSQL confirmed both saved associations. | 27 / 27 |
| Coordinator | Read the shared work stages, next actors and separate overdue indicators on the work-order list. | 78 / 77 |
| Technician | Opened assigned work and inspected its chronological repair timeline. | 25 / 25 |
| Administrator | Searched the facility registry, checked the CSE hierarchy and viewed the five labelled demonstration assets. | 126 / 125 |

The full Django suite covers assignment eligibility, CSRF and role/scope boundaries, technician actions, resolution evidence, closure and reopening the same work order. Browser submissions ran on a disposable database. The live demo walkthrough used existing records.

## Screenshots

[Help Center](evidence/focused-ux/01-help.png) · [Mobile Help Center](evidence/focused-ux/02-help-mobile.png) · [Building-only report](evidence/focused-ux/03-building-issue.png) · [Laboratory equipment selection](evidence/focused-ux/04-lab-issue.png) · [Work stages and overdue indicators](evidence/focused-ux/05-work-stages.png) · [Repair timeline](evidence/focused-ux/06-repair-timeline.png) · [Facilities](evidence/focused-ux/07-facilities.png) · [Assets](evidence/focused-ux/08-assets.png)

## Limits and handoff

The eight laboratory names are verified. The CSE hierarchy organizes the demonstration, and exact laboratory room and floor assignments require university confirmation. The electrical substation example and five equipment identities remain demonstration data. The screenshots and browser checks establish behavior at the tested widths. First-time student comprehension still requires observation with students.

The branch is `submission/final-polish`. HEAD and the peeled `v0.11.0` tag resolve to `9113f5abea06db1516a904d7e8cbff451103dd7f`. At entry there were 21 modified tracked files plus existing untracked academic materials, a Word template and the asset-filter script. Existing files were edited in place. The Word template was outside the scope of this pass. No changes were staged, committed or pushed.

## Files changed in this pass

Paths are relative to the repository root and are compared with the working files present at the start of this pass.

- `README.md`
- `docs/academic/CampusCare_Final_Project_Report.md`
- `docs/academic/Final_Demonstration_Guide.md`
- `docs/academic/Final_Test_Evidence.md`
- `docs/academic/Focused_UX_Verification.md`
- `docs/academic/RUET_Registry.md`
- `docs/academic/evidence/focused-ux/01-help.png`
- `docs/academic/evidence/focused-ux/02-help-mobile.png`
- `docs/academic/evidence/focused-ux/03-building-issue.png`
- `docs/academic/evidence/focused-ux/04-lab-issue.png`
- `docs/academic/evidence/focused-ux/05-work-stages.png`
- `docs/academic/evidence/focused-ux/06-repair-timeline.png`
- `docs/academic/evidence/focused-ux/07-facilities.png`
- `docs/academic/evidence/focused-ux/08-assets.png`
- `src/config/test_v09_ui.py`
- `src/config/views.py`
- `src/facilities/forms.py`
- `src/facilities/permissions.py`
- `src/facilities/tests.py`
- `src/facilities/views.py`
- `src/maintenance/forms.py`
- `src/maintenance/management/commands/seed_ruet_demo.py`
- `src/maintenance/status_guide.py`
- `src/maintenance/templates/maintenance/asset_maintenance_history.html`
- `src/maintenance/templates/maintenance/category_list.html`
- `src/maintenance/templates/maintenance/dashboard.html`
- `src/maintenance/templates/maintenance/facility_maintenance_history.html`
- `src/maintenance/templates/maintenance/request_detail.html`
- `src/maintenance/templates/maintenance/request_form.html`
- `src/maintenance/templates/maintenance/request_list.html`
- `src/maintenance/templates/maintenance/status_summary.html`
- `src/maintenance/templates/maintenance/work_order_detail.html`
- `src/maintenance/templates/maintenance/work_order_history.html`
- `src/maintenance/templates/maintenance/work_order_list.html`
- `src/maintenance/templates/maintenance/work_order_report.html`
- `src/maintenance/templatetags/__init__.py`
- `src/maintenance/templatetags/maintenance_status.py`
- `src/maintenance/test_seed_ruet_demo.py`
- `src/maintenance/views.py`
- `src/static/css/site.css`
- `src/static/js/request-assets.js`
- `src/templates/facilities/asset_category_list.html`
- `src/templates/facilities/asset_detail.html`
- `src/templates/facilities/asset_list.html`
- `src/templates/facilities/facility_detail.html`
- `src/templates/facilities/facility_list.html`
- `src/templates/help.html`
