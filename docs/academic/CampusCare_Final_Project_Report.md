# CampusCare — A Web-Based Campus Maintenance Request and Tracking System

**Final project report**

CSE 3200 — Software Development Project II

Department of Computer Science & Engineering

Rajshahi University of Engineering & Technology (RUET)

Section — **[Insert official section]**

Submission date — **02 December 2026**

| Submitted by | Roll |
|---|---|
| Md. Newaj Sharif | 2203173 |
| Amanur Rahman Akash | 2203138 |
| Md. Maruf Ur Rahman | 2203140 |

**Submitted to**

Utsha Das, Assistant Professor

Department of CSE, RUET

## Certification

For supervisor endorsement upon review:

This is to certify that the project entitled *CampusCare — A Web-Based Campus Maintenance Request and Tracking System* has been submitted by Md. Newaj Sharif, Amanur Rahman Akash and Md. Maruf Ur Rahman in partial fulfilment of the requirements of CSE 3200 — Software Development Project II, Department of Computer Science & Engineering, Rajshahi University of Engineering & Technology.

Supervisor signature __________________________

Date __________________________

Utsha Das, Assistant Professor, Department of CSE, RUET

## Abstract

A campus fault can pass through several hands before anyone confirms that a room or item of equipment is usable again. A message can describe the symptom, but the person who reported it also needs to know who accepted the job, what was repaired and whether a second visit is required. CampusCare addresses this handover through a web application developed for a Rajshahi University of Engineering & Technology course project.

A requester identifies a facility, optionally selects a registered asset and describes the issue. A facility coordinator reviews the report, selects an eligible technician and records the official priority and due time. The technician records the diagnosis and repair action and submits an image with a resolution summary. The requester can accept the repair or return it with feedback. Each subsequent attempt retains its evidence and decision under the original work order reference. An administrator manages the registry and staff coverage and can inspect campus activity.

The implementation uses Django, PostgreSQL and server-rendered templates with locally served Bootstrap assets. Database constraints, transactions and role-specific queries support accountable transitions. The submission revision filters asset choices by facility, clarifies the next technician action and links duplicate reports only when the requester can view them. On 1 December 2026, all 262 regression tests passed, including closure, reopening and concurrent transition cases. Browser checks used four synthetic accounts in an isolated RUET demonstration database and covered desktop and narrow layouts. The results establish that the tested local workflows preserve maintenance history across handovers. Evaluating repair times, adoption and sustained use would require an operational campus trial.

## Contents

1. Introduction
2. Background and Related Work
3. Requirements and Team Workflow
4. Project Management and Finance
5. System Design and Architecture
6. Implementation
7. Testing and Results
8. Discussion and Analysis
9. Lifelong Learning Impact
10. Conclusion

References · Appendix A — Demonstration and reproduction · Appendix B — Application screens

## List of figures

- Figure 5.1. Browser, Django applications and storage.
- Figure 5.2. Selected entity relationships for access and corrective maintenance.
- Figure 5.3. Request review, repair and verification transitions.
- Figure B.1. The shared sign-in page for all four roles.
- Figure B.2. The requester’s own reports and repairs awaiting verification.
- Figure B.3. Issue submission with the asset choices restricted to the selected facility.
- Figure B.4. Incoming requests within the coordinator’s facility coverage.
- Figure B.5. Review of the lab air-conditioner request with priority, due time and eligible technician.
- Figure B.6. The technician’s current queue grouped by work status.
- Figure B.7. The network-lab repair record with Submit Resolution as its next action.
- Figure B.8. Saved diagnosis and repair action for the network-lab switch.
- Figure B.9. The hall pump resolution snapshot and its protected evidence link.
- Figure B.10. The requester’s decision form for the submitted pump repair.
- Figure B.11. Campus-wide totals and recent work orders.
- Figure B.12. The RUET facility registry and facility hierarchy.
- Figure B.13. Registered assets, operating condition and facility association.
- Figure B.14. Administration of the four synthetic user accounts.
- Figure B.15. Current coordinator and technician assignments.
- Figure B.16. The explicit facilities covered by the seeded assignment area.

## List of tables

- Table 2.1. Information continuity in two maintenance workflows.
- Table 3.1. Functional requirements and acceptance conditions.
- Table 3.2. Team responsibilities.
- Table 4.1. Work packages and release evidence.
- Table 4.2. Risks and controls.
- Table 7.1. Test and environment results.
- Table 7.2. Selected acceptance cases.

## Chapter 1 — Introduction

### Problem and motivation

Consider a projector that fails during a seminar. The student can describe the dark screen but cannot determine whether a technician has accepted the repair. The coordinator needs the room, the registered item and the technician’s coverage. After replacement, a technician can confirm that the lamp illuminates while the requester may still observe a fault during actual use. Losing any of these observations makes it difficult to distinguish a second fault from an unfinished repair.

### Objectives and contributions

The project provides one place to submit faults, authorize work, record repairs and obtain confirmation. Its core contributions are an atomic approval-and-assignment operation, access restricted by responsibility and facility, and an evidence-backed verification cycle with a stable work order identity. Short references in lists and context-sensitive actions reduce the information a demonstrator must explain before a user can proceed.

### Report organization

Chapters 2–4 establish the problem, requirements and development record. Chapters 5–6 explain the schema and implementation. Chapter 7 presents reproducible results. Chapters 8–10 discuss the limits of those results, engineering lessons and achievement of the objectives.

## Chapter 2 — Background and Related Work

Corrective maintenance begins with an observed failure. A work order typically records the authorized task, location, assignee, priority and expected completion. CampusCare uses a separate request because a reporter can identify a symptom before a coordinator has authorized any work. [IBM, *What is a work order?*](https://www.ibm.com/think/topics/work-order)

Role-based access control associates an organizational role with permissible operations. CampusCare adds a second question for operational staff: which facility does the current assignment cover? Two coordinators with the same role can therefore see different incoming queues. [NIST, *Role Based Access Control*](https://csrc.nist.gov/projects/role-based-access-control)

**Table 2.1. Information continuity in two maintenance workflows**

| Decision | Illustrative paper or message workflow | CampusCare |
|---|---|---|
| Identify the item | A room name and free-text item description must be reconciled later. | A report identifies a registered facility and may link an existing asset. |
| Authorize work | A coordinator passes instructions to a technician and separately tracks the deadline. | The same approval records the technician, priority and due time. |
| Accept or return | Follow-up messages must be matched to the original job. | A decision belongs to one numbered resolution attempt on the original order. |

The comparison identifies a design gap in traceability between reporting and acceptance. It is an analytical example. No field survey or measured comparison of RUET maintenance times was available for this submission.

## Chapter 3 — Requirements and Team Workflow

**Table 3.1. Functional requirements and acceptance conditions**

| Actor | Required operation | Observable acceptance condition |
|---|---|---|
| Requester | Register, report and track a fault | Only requester registration is public. A valid report creates a Submitted request and appears in the reporter’s list. |
| Coordinator | Review a covered facility’s request | Rejection retains a reason. Approval records official priority and due time and creates one assigned work order. |
| Technician | Execute an eligible assignment | Start, hold, resume, diagnosis, repair action and notes follow the order’s status. A summary and valid image are required for resolution. |
| Requester | Verify an attempt | Fixed closes the work. Not Fixed preserves feedback and reopens the original order. |
| Administrator | Maintain accounts, registry and coverage | Active facilities and assets appear in the registry. Staff permissions follow the software role and current assignment. |

Non-functional requirements include confidential requester records, consistent transitions when users retry actions, retained repair evidence, keyboard-operable controls and useful layouts at narrow widths. The local demonstration must launch reliably from Windows with no internet dependency for page styling. The existing PostgreSQL schema, migration history and Django templates constrain the final implementation.

**Table 3.2. Team responsibilities provided for the project**

| Team member | Responsibility |
|---|---|
| Md. Newaj Sharif | Django backend, authentication and role-based access, maintenance and work order business logic, integration, Git and primary technical documentation. |
| Amanur Rahman Akash | HTML, CSS, Bootstrap and JavaScript frontend, requester and coordinator interfaces, forms, interaction design, frontend integration and UI testing. |
| Md. Maruf Ur Rahman | PostgreSQL design, schema and migration support, technician and work order interface support, dashboards and charts, deployment support. |

The shared work comprised requirements discussion, design review, integration, debugging, testing, user acceptance, presentation preparation and understanding the complete system. Integration points included agreement on form fields, role boundaries and the meaning of a completed repair. Table 3.2 records assigned responsibilities. The release history below dates project increments at team level.

## Chapter 4 — Project Management and Finance

**Table 4.1. Work packages and dated evidence from the local Git history**

| Date | Work package | Deliverable or evidence |
|---|---|---|
| 27 Aug 2026 | Baseline, access and registry | Requirements baseline, responsibility profiles, facility and asset management, request workflow commits. |
| 5 Sep 2026 | Authorize and execute work | Work order assignment and technician workflow increments. |
| 17 Sep 2026 | Close the feedback loop and expose activity | Verification, reopening and history, followed by dashboard and management visibility increments. |
| 24 Sep 2026 | Integrate the interface | Version 0.9 functional completion and interface polish. |
| 23–24 Nov 2026 | Stabilize and simplify | Validation release followed by the v0.11.0 corrective workflow and RUET demo release. |
| 1 Dec 2026 | Prepare submission | Local interface revision, regression runs, launcher check, browser captures and academic documents. |

These dates identify recorded changes. They do not measure individual effort or establish continuous working periods. The work breakdown proceeded through registry and identity, authorization, repair execution, verification, integration and submission evidence.

**Finance.** The implementation uses open-source software and runs on a local Windows machine with PostgreSQL. The demonstration has no dependency on a paid hosting service. The available project records supply no itemized invoices, staff-hour ledger or attributable hardware costs. A monetary total or cost saving cannot be substantiated. A future hosted deployment would require estimates for storage, backups, operations and administration.

**Table 4.2. Risks and controls**

| Risk | Engineering decision | Check |
|---|---|---|
| Double approval or repeated decision | Lock the record inside a transaction and impose uniqueness on request-to-order and attempt-to-verification relationships. | Run repeated and concurrent transition tests on PostgreSQL. |
| Work visible outside a person’s responsibility | Apply role- and facility-filtered querysets before rendering details or serving evidence. | Exercise direct URLs with unrelated accounts. |
| Demo preparation disturbs existing work | Use dedicated database settings and deterministic seeding with identity checks. | Compare demo rows and development counts before and after two reruns. |
| Last-minute schema breakage | Retain prior migrations and shorten references only when displaying lists. | Compare model state to migrations and inspect the final diff. |

## Chapter 5 — System Design and Architecture

### Component interaction

```mermaid
flowchart LR
    B[Browser] -->|GET or CSRF-protected POST| D[Django URL routing and middleware]
    D --> A[accounts]
    D --> F[facilities]
    D --> M[maintenance]
    M -->|facility coverage and asset eligibility| F
    F -->|current staff assignments| A
    A --> P[(Selected PostgreSQL database)]
    F --> P
    M --> P
    M -->|historical file-backed evidence| H[Private media storage]
    D --> T[Django templates and local static assets]
    T --> B
```

**Figure 5.1. Browser, Django applications and storage.** The demo server selects a single database through its settings module. The seed command, invoked with normal settings, explicitly selects the demo alias.

### Data design

```mermaid
erDiagram
    User ||--o{ ResponsibilityAssignment : holds
    ResponsibilityScope ||--o{ ResponsibilityAssignment : defines
    ResponsibilityScope ||--o{ FacilityScopeBinding : covers
    Facility ||--o{ FacilityScopeBinding : participates
    Facility ||--o{ Asset : contains
    AssetCategory ||--o{ Asset : classifies
    User ||--o{ MaintenanceRequest : reports
    Facility ||--o{ MaintenanceRequest : locates
    Asset o|--o{ MaintenanceRequest : identifies
    MaintenanceCategory ||--o{ MaintenanceRequest : classifies
    MaintenanceRequest ||--o{ MaintenanceRequestAttachment : supports
    MaintenanceRequest ||--o| WorkOrder : authorizes
    User o|--o{ WorkOrder : assigned_technician
    WorkOrder ||--o{ WorkOrderMaintenanceNote : records
    WorkOrder ||--o{ WorkOrderEvent : logs
    WorkOrder ||--o{ WorkOrderResolutionAttempt : retains
    WorkOrderResolutionAttempt ||--o{ WorkOrderResolutionEvidence : supports
    WorkOrderResolutionAttempt ||--o| WorkOrderVerification : receives
    WorkOrder ||--o{ WorkOrderVerification : retains
```

**Figure 5.2. Selected entity relationships.** The diagram shows operational relationships. Additional foreign keys identify reviewers, creators, uploaders and verifiers. A facility can have a parent facility. The resolution operation requires image evidence even though a foreign key alone cannot enforce a minimum number of child rows.

### Lifecycle and authorization

```mermaid
stateDiagram-v2
    [*] --> Submitted
    Submitted --> Rejected : reason recorded
    Submitted --> Assigned : request approved and order assigned
    Assigned --> InProgress : technician starts
    InProgress --> OnHold : reason recorded
    OnHold --> InProgress : resume
    InProgress --> VerificationPending : submit numbered attempt and image
    VerificationPending --> Closed : requester selects Fixed
    VerificationPending --> Reopened : Not Fixed and feedback
    Reopened --> InProgress : technician resumes same order
    Rejected --> [*]
    Closed --> [*]
```

**Figure 5.3. Request review, repair and verification transitions.** Submitted and Rejected describe the request. From Assigned onward, status belongs to its work order. Earlier records may also use Under Review or an Open order awaiting assignment. Overdue is derived from due time and unresolved status.

The request detail view obtains records from the same visibility policy used by its list. Staff roles additionally require current coverage where applicable. Technician operations check both assignment and state. The verifier must own the originating request. State-changing views use POST with CSRF protection, and sensitive transitions recheck the actor and status against locked records.

## Chapter 6 — Implementation

### Environment and modules

The verified environment used Python 3.14.7, Django 5.2.17, PostgreSQL 18.6 and the pinned Python dependencies. The shared template defines navigation, keyboard landmarks and a message area. HTML forms post to named Django views. The asset selector uses existing authorized choices, each annotated with its facility ID. JavaScript removes unrelated options when the facility changes. The form independently checks the submitted relationship.

The `accounts` app implements session authentication, requester registration, privileged account management and dated staff assignments. The `facilities` app stores locations, parent-child relationships, asset categories, assets and the facility bindings for each assignment area. An inactive or retired item cannot be selected for a new requester report.

### Request, repair and evidence

The `maintenance` app keeps initial observations separate from authorized repair data. A submission key lets the server recognize retries from the same reporter. A possible duplicate on an asset triggers an explicit confirmation step. When the existing request belongs to somebody else, the warning omits its link. The coordinator’s combined operation checks eligibility and records the approved request and assigned order in one transaction. Django’s atomic blocks support rollback if a dependent write fails. [Django 5.2 transaction documentation](https://docs.djangoproject.com/en/5.2/topics/db/transactions/)

Starting an eligible asset repair marks the item under maintenance. The technician saves diagnosis and action, adds progress notes and submits a numbered attempt. Pillow checks the uploaded image’s size, format and decodability. New evidence bytes are stored with the database record. Protected views also support historical file-backed evidence. Verification belongs to a specific attempt, preventing a stale form from deciding a newer repair. Closing the final active repair can restore an eligible asset to Operational. Another active repair, inactivity or retirement changes that outcome.

### Version control and integration

The submission was prepared from the tagged release on a separate local branch. No model or migration changes were required. Existing tests continued through the project’s normal command, which selects disposable PostgreSQL databases. The two Windows launchers serve different purposes: local development against ordinary settings and demonstration against the isolated RUET settings.

## Chapter 7 — Testing and Results

**Table 7.1. Execution on 1 December 2026, Asia/Dhaka**

| Check | Result |
|---|---|
| Tagged checkout before edits | 255 passed, 0 failed, 0 skipped, 0 errors, 114.046 s |
| Before the focused UX update | 258 passed, 0 failed, 0 skipped, 0 errors, 122.927 s |
| Focused UX final regression | 262 passed, 0 failed, 0 skipped, 0 errors. |
| Separate disposable-database acceptance checks | 2 passed in 0.799 s. Administrator forms and required fields/facility-only submission. |
| Django and migration checks | Zero system issues, zero silenced, no model drift, zero unapplied migrations in development and demo. |
| Local demonstration | Four real browser sign-ins and role dashboards. All 54 dashboard link checks returned HTTP 200. Sixteen screenshots captured. |

**Table 7.2. Selected acceptance cases**

| Case and stimulus | Expected and observed outcome | Evidence |
|---|---|---|
| Public user registers or supplies invalid credentials | Public registration yields a requester. Login rejects incorrect credentials. Each demo account reaches its role queue. | Authentication tests and Edge sign-ins |
| Request with optional asset or invalid input | Facility-only submission succeeds. Mismatched asset, bad image, oversized file and missing fields receive validation errors. | Request tests and supplementary form check |
| Active asset fault belongs to a different requester | Confirmation warning appears without the existing request link. A visible duplicate links to the reporter’s record. | Request submission regressions |
| Coordinator approves, rejects or selects an ineligible technician | Valid approval sets the due time, priority and assigned technician. Rejection retains a reason. Invalid or repeated actions preserve integrity. | Work order and request review tests |
| Assigned technician holds and resumes, then submits evidence | First start time survives the hold. A valid resolution enters Verification Pending and technician execution is locked. | Technician workflow tests |
| Original requester selects Fixed | Decision remains on the attempt. Eligible asset condition is reconciled with remaining active repairs. | Verification and concurrent closure tests |
| Original requester selects Not Fixed, then verifies a later attempt | Reopen count increases, feedback and evidence survive, and a second attempt closes the same work order. | Two complete Django test-client workflow branches |
| Unrelated account requests a protected action, record or image | Role checks deny the action or a scoped query hides the record. CSRF checks reject unprotected writes. | Authorization, evidence and CSRF tests |

The test suite exercised database writes on uniquely named PostgreSQL test databases. Browser checks on the persistent demo used real session cookies, a local Edge browser and the Windows demo launcher. The checks made 28 direct page visits, tested desktop and phone-width layouts and exercised the facility filter using all five assets. A separate role-by-role link check found and corrected a technician history return link and an administrator edit page that displayed the edited person’s navigation. All 215 reachable GET targets and 197 fragment targets in that check then resolved. The seeded pump evidence returned an image response. Appendix B reproduces the browser screens. [Detailed test evidence](Final_Test_Evidence.md)

## Chapter 8 — Discussion and Analysis

The projector example illustrates the main benefit of stable identity. When the first repair fails, the technician can inspect the feedback and the earlier attempt before taking another action. A second outcome is recorded alongside the first. This allows a coordinator to distinguish repeated attempts on one job from separate jobs on the same asset.

The asset selector reduces irrelevant choices while preserving server validation for clients without JavaScript. Short displayed prefixes make dense queues easier to scan and can be entered directly in the request and work order list filters. A prefix may collide, so the detail pages and routes retain the full UUID. Separate staff assignments and facility coverage require administrative setup but permit temporary coverage and exact facility boundaries.

The local checks demonstrate functional behavior for the recorded examples. Synthetic scenarios, a small registry and one desktop browser do not establish operational performance, accessibility conformance or acceptance by a university workforce. A next evaluation could observe users completing a report and a verification without prompting, record where they hesitate and compare the findings with the current usability review. Capacity planning and a backup restoration exercise would be necessary before operational adoption.

## Chapter 9 — Lifelong Learning Impact

The project gives the team a concrete way to explain the difference between a page restriction and a data restriction. A technician’s queue, a direct detail link and an evidence download each require an authorization decision. Tracing these three paths builds practical experience with Django querysets, session identity and object-level access.

The repair cycle also connects database design to a user-visible result. A one-to-one relationship prevents a second work order, while one-to-many attempts retain the history a requester needs. Reproducing simultaneous submissions and observing the resulting rows develops skills in transaction boundaries and regression testing. Frontend work on facility selection similarly connects browser behavior to a server-side invariant.

The integration exercise requires all three contributors to follow the same issue across their areas of responsibility. Preparing a reproducible demonstration, separating historical claims from fresh results and documenting the limits of synthetic evidence are professional practices the team can carry into later projects.

## Chapter 10 — Conclusion

CampusCare supports the complete local corrective-maintenance workflow from initial report to requester verification. Its central contribution is preserving one accountable work order across assignment, repair, return and closure. The final regression runs and live role checks support presenting those behaviors in the CSE 3200 demonstration. The local evidence provides a baseline for a future supervised campus trial.

## References

1. IBM. [*What is a work order?*](https://www.ibm.com/think/topics/work-order)
2. National Institute of Standards and Technology. [*Role Based Access Control*, archived project overview](https://csrc.nist.gov/projects/role-based-access-control)
3. Django Software Foundation. [*Django 5.2 documentation — Database transactions*](https://docs.djangoproject.com/en/5.2/topics/db/transactions/)
4. CampusCare project repository. Release v0.11.0 and submission working tree. [Accounts models](../../src/accounts/models.py), [facility models](../../src/facilities/models.py), [maintenance models](../../src/maintenance/models.py), [authorization policies](../../src/maintenance/permissions.py).
5. CampusCare project records. [Implementation reports and practical usability evaluation](../development/reports/), [integration tests](../../src/maintenance/test_v011_workflows.py), [demo provisioning command](../../src/maintenance/management/commands/seed_ruet_demo.py).

## Appendix A — Demonstration and reproduction

The [demonstration guide](Final_Demonstration_Guide.md) identifies the accounts and actions for both verification outcomes. The [installation and user guide](Installation_and_User_Guide.md) documents local startup and reprovisioning. The [test evidence](Final_Test_Evidence.md) identifies commands, results and the release reference. Passwords are available to the presenter through the local ignored file.

## Appendix B — Application screens

The [current Help Center, status, form and registry screenshots](evidence/focused-ux/) document the final focused update. The captioned figures below record the preceding submission revision. [Current verification](Focused_UX_Verification.md) · [Registry sources and verification dates](RUET_Registry.md)

The figures show the isolated RUET demo on 1 December 2026. They use synthetic accounts. Figure B.9 is a crop of the actual resolution panel. The seed command supplies a one-pixel PNG for download testing.

![The shared sign-in page for all four roles.](evidence/01-login.png)

**Figure B.1.** The shared sign-in page for all four roles.

![The requester’s own reports and repairs awaiting verification.](evidence/02-requester-dashboard.png)

**Figure B.2.** The requester’s own reports and repairs awaiting verification.

![Issue submission with the asset choices restricted to the selected facility.](evidence/03-report-issue.png)

**Figure B.3.** Issue submission with the asset choices restricted to the selected facility.

![Incoming requests within the coordinator’s facility coverage.](evidence/04a-coordinator-dashboard.png)

**Figure B.4.** Incoming requests within the coordinator’s facility coverage.

![Review of the lab air-conditioner request with priority, due time and eligible technician.](evidence/04-review-assignment.png)

**Figure B.5.** Review of the lab air-conditioner request with priority, due time and eligible technician.

![The technician’s current queue grouped by work status.](evidence/05-technician-dashboard.png)

**Figure B.6.** The technician’s current queue grouped by work status.

![The network-lab repair record with Submit Resolution as its next action.](evidence/06-work-order.png)

**Figure B.7.** The network-lab repair record with Submit Resolution as its next action.

![Saved diagnosis and repair action for the network-lab switch.](evidence/06a-repair-details.png)

**Figure B.8.** Saved diagnosis and repair action for the network-lab switch.

![The hall pump resolution snapshot and its protected evidence link.](evidence/07-resolution-evidence.png)

**Figure B.9.** The hall pump resolution snapshot and its protected evidence link.

![The requester’s decision form for the submitted pump repair.](evidence/08-requester-verification.png)

**Figure B.10.** The requester’s decision form for the submitted pump repair.

![Campus-wide totals and recent work orders.](evidence/09-admin-dashboard.png)

**Figure B.11.** Campus-wide totals and recent work orders.

![The RUET facility registry and facility hierarchy.](evidence/10-facilities.png)

**Figure B.12.** The RUET facility registry and facility hierarchy.

![Registered assets, operating condition and facility association.](evidence/10a-assets.png)

**Figure B.13.** Registered assets, operating condition and facility association.

![Administration of the four synthetic user accounts.](evidence/11-users.png)

**Figure B.14.** Administration of the four synthetic user accounts.

![Current coordinator and technician assignments.](evidence/11a-staff-assignments.png)

**Figure B.15.** Current coordinator and technician assignments.

![The explicit facilities covered by the seeded assignment area.](evidence/11b-facility-coverage.png)

**Figure B.16.** The explicit facilities covered by the seeded assignment area.
