# CampusCare v0.10.0 requirements traceability matrix

Validation date: 2026-09-05  
Primary authority: `docs/srs/CSE_3200_CampusCare_SRS_Report_Final.pdf`  
Secondary context: `docs/proposal/CSE_3200_CampusCare_Project_Proposal_Final.pdf`

Status vocabulary is the v0.10 validation vocabulary: PASS, PARTIAL, DEFECT, SPECIFICATION AMBIGUITY, and NOT APPLICABLE. A PASS means the requirement was supported by implementation inspection plus automated and/or real-browser evidence. No Proposal wording was allowed to override the SRS.

Test abbreviations: `A` accounts tests; `F` facilities tests; `M4` maintenance request tests; `M5` Work Order tests; `M6` technician workflow tests; `M7` verification/PM tests; `M8` visibility tests; `M9` notification/audit/QR/insight tests; `E2E` dedicated QA-V010 lifecycle; `BR` Edge/Chrome browser matrix.

## Functional requirements (43)

| ID | Requirement summary | Actor | Module | Route/view/service | Model/data | UI reachable | Backend authorization | Automated coverage | Manual/E2E coverage | Status |
|---|---|---|---|---|---|---|---|---|---|---|
| FR-UAM-01 | Authenticate before protected operations | All | accounts/config | `login`; login mixins | User/session | Yes | Django authentication and CSRF | A, M4-M9 | BR public/protected pages | PASS |
| FR-UAM-02 | Support exactly four software roles | All | accounts | profile/admin user views | `User.software_role` | Yes | Role mixins/policies | A, M4-M9 | E2E four-role matrix | PASS |
| FR-UAM-03 | Maintain responsibility assignments and scopes | Admin | accounts/facilities | `responsibility-*`, `binding-*` | ResponsibilityScope, Assignment, FacilityScopeBinding | Yes | Admin-only mutation | A, F | BR admin pages; E2E exact scopes | PASS |
| FR-UAM-04 | Administrator/Facility Manager manages accounts and assignments | Admin | accounts | `user-*`, `responsibility-*` | User, ResponsibilityAssignment/Event | Yes | AdministratorRequiredMixin | A | BR admin account/responsibility pages | PASS |
| FR-UAM-05 | Coordinator/technician actions require current exact scope | Coordinator, Technician | accounts/facilities/maintenance | policy services on all operational views | active assignments/bindings | Yes | Exact Facility policy, fail closed | F, M4-M9 | E2E outside-scope denials | PASS |
| FR-CFA-01 | Maintain common Facility/location hierarchy | Admin | facilities | `facility-*` | Facility | Yes | Registry policy | F | BR facility pages | PASS |
| FR-CFA-02 | Authorized users manage Facility/location records | Coordinator/Admin | facilities | `facility-*` | Facility | Yes for admin; scoped read for coordinator | Admin mutation; exact-scope read | F | BR coordinator/admin pages | SPECIFICATION AMBIGUITY |
| FR-CFA-03 | Register Assets with unique identifiers and lifecycle state | Admin | facilities | `asset-*` | Asset, AssetCategory | Yes | Registry policy and model constraints | F | BR asset pages | PASS |
| FR-CFA-04 | Asset page shows core data, current work, and history | Authorized roles | facilities/maintenance | `asset-detail`, `asset-maintenance-history` | Asset, WorkOrder/history | Yes | Role-safe Asset and WO-history querysets | F, M9 regression | E2E defect reproduction/retest; BR | PASS |
| FR-CFA-05 | Support location-only requests | Requester | maintenance | `request-create` | nullable request Asset | Yes | Server-owned requester identity | M4 | E2E rejected location-only record | PASS |
| FR-CFA-06 | Support QR access to registered Asset | Authorized roles | facilities | `asset-qr`, `asset-detail` | Asset | Yes | Normal Asset visibility applies | F, M9 | E2E SVG check; BR | PASS |
| FR-MRM-01 | Requester submits a maintenance request | Requester | maintenance | `request-create` | MaintenanceRequest | Yes | RequesterRequiredMixin; identity server-owned | M4 | E2E | PASS |
| FR-MRM-02 | Store category, title, description, location/Asset and urgency suggestion | Requester | maintenance | request form/model | MaintenanceRequest | Yes | Form/model validation | M4 | E2E | PASS |
| FR-MRM-03 | Accept valid image evidence | Requester | maintenance | request form, `attachment-view` | MaintenanceRequestAttachment | Yes | MIME/extension/size and owner/scope checks | M4 | E2E valid image | PASS |
| FR-MRM-04 | Warn on possible duplicate without permanent block | Requester | maintenance | request form duplicate confirmation | active request query | Yes | Form validation; explicit confirmation | M4 | E2E warn then confirm | PASS |
| FR-MRM-05 | Requester sees own request status and timeline | Requester | maintenance | `request-list`, `request-detail` | request review timestamps | Yes | requester-owned queryset | M4, M8 | BR requester pages | PASS |
| FR-MRM-06 | Coordinator reviews and approves/rejects in scope | Coordinator | maintenance | `request-start-review/approve/reject` | MaintenanceRequest | Yes | exact Facility scope | M4 | E2E positive/outside denial | PASS |
| FR-MRM-07 | Rejection requires nonempty reason | Coordinator | maintenance | `request-reject` | rejection reason/reviewer/timestamp | Yes | form plus controlled model transition | M4 | E2E blank unchanged, valid accepted | PASS |
| FR-WOT-01 | Create one authorized WO only from Approved request | Coordinator | maintenance | `work-order-create` | one-to-one WorkOrder/request | Yes | approved-state/scope policy and DB uniqueness | M5 | E2E | PASS |
| FR-WOT-02 | Coordinator sets official priority and due date | Coordinator | maintenance | `work-order-create` | priority, due_at | Yes | form/model controlled creation | M5 | E2E urgency/priority separation | PASS |
| FR-WOT-03 | Assign eligible in-scope technician | Coordinator | maintenance | `work-order-assign` | assignment accountability | Yes | current exact Facility eligibility | M5 | E2E forged/valid assignments | PASS |
| FR-WOT-04 | Technician views/acknowledges assigned work | Technician | maintenance | `work-order-list/detail/start` | assigned technician, started_at | Yes | assigned identity plus current scope | M5, M6 | E2E | PASS |
| FR-WOT-05 | Record diagnosis, action, materials and notes | Technician | maintenance | `work-order-details`, `note-add` | WO details, append-only notes | Yes | assigned active technician | M6 | E2E both cycles | PASS |
| FR-WOT-06 | On Hold requires reason and can resume | Technician | maintenance | `work-order-hold/resume` | held_at, hold_reason, status | Yes | controlled state transition | M6 | E2E blank/hold/resume | PASS |
| FR-WOT-07 | Submit resolution and image evidence | Technician | maintenance | `work-order-resolution` | ResolutionAttempt/Evidence | Yes | assigned technician; atomic validation/storage | M6, M7 | E2E two attempts | PASS |
| FR-SA-01 | Preserve timestamped important-action history | Authorized roles | maintenance/accounts | history/event services | WO events, attempts, verifications, assignment events | Yes | append-only models and scoped history | A, M6-M9 | E2E history | PASS |
| FR-SA-02 | Derive Overdue independently from unresolved status | Authorized roles | maintenance | overdue policy/filters | due_at plus unresolved statuses | Yes | authorized base queryset | M5, M8 | BR dashboards/reports | PASS |
| FR-SA-03 | Surface unresolved overdue work | Coordinator/Admin/Technician as scoped | maintenance | dashboard/report/list | WorkOrder | Yes | role-safe querysets | M8, M9 | BR dashboard/report | PASS |
| FR-SA-04 | Record actor, action, time, and status effects | Operational actors | maintenance/accounts | controlled transition services | events/audit fields | Yes | actor from request user/service argument | A, M4-M9 | E2E | PASS |
| FR-SA-05 | Resolution moves WO to Verification Pending | Technician | maintenance | `submit_resolution` | WO, exact attempt/evidence | Yes | atomic assigned-technician service | M6, M7 | E2E | PASS |
| FR-SA-06 | Requester is normal resolution verifier | Requester | maintenance | `work-order-verify` | WorkOrderVerification | Yes | originating requester only | M7 | E2E requester positive/wrong requester denial | PASS |
| FR-SA-07 | Not Fixed reopens same WO and preserves history | Requester | maintenance | `verify_resolution`, `resume-reopened` | same WO, attempts, started_at, reopen fields | Yes | controlled atomic transition | M7, M6 concurrency | E2E same identity/two cycles | PASS |
| FR-SA-08 | Allow fallback verification only where validated workflow permits | Coordinator/Admin | maintenance | verification policy/model | verification method/reason fields | Model-ready; no trigger UI | Current policy rejects all fallback attempts | M7 rejection coverage | E2E rejection | SPECIFICATION AMBIGUITY |
| FR-SA-09 | Technician cannot verify own resolution | Technician | maintenance | `work-order-verify` | attempt submitter/verifier | Yes | explicit self-verification prohibition | M7 | E2E 403 | PASS |
| FR-SA-10 | Surface prolonged unresolved escalation | Coordinator/Admin | maintenance | dashboard/report insights | derived escalation levels | Yes | authorized queryset; no workflow mutation | M9 | BR dashboard/report | PASS |
| FR-ALP-01 | Preserve verified closed repair in Asset history | Authorized roles | maintenance/facilities | Asset/WO history views | closed WO, attempts, verification | Yes | role-safe history queryset | M7-M9 | E2E closed/operational/history | PASS |
| FR-ALP-02 | Identify frequent fault candidates | Coordinator/Admin | maintenance | recurring-fault insight | recent qualifying WO history | Yes | deterministic authorized query | M9 | BR Asset/history | PASS |
| FR-ALP-03 | Create/manage basic PM plans | Coordinator/Admin | maintenance | `pm-*` | PreventiveMaintenancePlan | Yes | exact scope/admin policy | M7, M8 | E2E/BR | PASS |
| FR-ALP-04 | Complete PM occurrence without creating corrective WO | Assigned technician | maintenance | `pm-complete` | PreventiveMaintenanceCompletion | Yes | assigned/current-scope technician; atomic | M7, M6 concurrency | E2E exact completion/WO boundary | PASS |
| FR-MV-01 | Provide role-appropriate dashboards | All authenticated roles | maintenance visibility | `dashboard` | scoped aggregate querysets | Yes | per-role queryset selection | M8, M9 | BR all four roles | PASS |
| FR-MV-02 | Search/filter maintenance data | Authorized roles | maintenance visibility | `search`, list filters | requests/WOs/Assets/PM | Yes | role-safe querysets | M8 | BR all roles | PASS |
| FR-MV-03 | Provide descriptive summaries/charts | Authorized roles | maintenance visibility | dashboard/report | aggregate counts | Yes | scoped aggregate inputs | M8, M9 | BR | PASS |
| FR-MV-04 | Provide in-app notifications for important events | Relevant recipient | maintenance | `notifications`, transition services | Notification | Yes | owner-only read/mutation and safe target | M9 | E2E/BR | PARTIAL |

FR-CFA-02 is ambiguous because the SRS labels coordinator Facility/Asset management “Limited” but does not define which mutations are authorized. CampusCare therefore retains exact-scope read access and admin-only registry mutation rather than inventing a broader security policy. FR-SA-08 is ambiguous because Section 9 expressly says fallback triggers are not approved; the secure implementation rejects fallback while preserving the schema fields. FR-MV-04 is a Should requirement: approval, rejection, assignment, resolution-ready, and closure/reopen notifications exist, while derived escalation does not create a notification.

## Non-functional requirements (13)

| ID | Requirement summary | Actor | Module | Route/view/service | Model/data | UI reachable | Backend control | Automated coverage | Manual/E2E coverage | Status |
|---|---|---|---|---|---|---|---|---|---|---|
| NFR-P-01 | Representative requests complete within 3 seconds at p95 | Concurrent users | all | six representative GET routes | 60 users/300 Assets/1,000 requests/600 WOs | Yes | PostgreSQL query paths | Full regression | 5 Edge sessions, 120 samples, p95 1,199 ms | PASS |
| NFR-S-01 | Protected pages/writes require authorization; forged requests do not mutate | All | all | protected views/actions | all protected records | Yes | auth, role, scope, POST, CSRF | A, F, M4-M9 | E2E negative matrix/BR 404 | PASS |
| NFR-S-02 | Coordinator/technician operations enforce current scope and assignment | Coordinator/Technician | accounts/facilities/maintenance | operational policies | assignments/bindings/WOs | Yes | exact Facility/current eligibility | F, M4-M9 | E2E outside-scope and impersonation denial | PASS |
| NFR-S-03 | Upload allow-list/size/uploader/parent/access controls | Requester/Technician | maintenance | upload and evidence views | attachments/evidence | Yes | validators, server-owned uploader/parent, nosniff | M4, M6 | E2E valid/missing evidence | PASS |
| NFR-S-04 | Do not commit secrets or production credentials | Team | config/repository | environment loading | `.env`, `.gitignore` | No | settings require environment values; snapshot excludes `.env` | launcher secret test | active-source scan only; Git repository out of scope | PARTIAL |
| NFR-R-01 | Invalid validation/state transitions preserve last valid state | Operational actors | maintenance | controlled services | request/WO/PM state | Yes | validation plus atomic transactions | M4-M7 | E2E invalid posts | PASS |
| NFR-R-02 | Rehearse database backup/restore before final release | Release operator | operations | external PostgreSQL procedure | database backup | No | deployment procedure | None | Formal release rehearsal not due in pre-UAT v0.10 | NOT APPLICABLE |
| NFR-R-03 | Failed evidence storage leaves no valid orphan record | Requester/Technician | maintenance | upload services | attachment/evidence rows/files | No | transactional storage rollback | M4, M6 | Cleanup verified tracked files | PASS |
| NFR-U-01 | Clear role UI with no unintended full-page horizontal overflow | All | templates/static | all representative pages | rendered UI | Yes | responsive Bootstrap/CSS | template regressions | 172 browser pages, 4 widths, zero overflow | PASS |
| NFR-U-02 | At least four of five representative users complete issue-report task | Representative users | UAT | formal UAT script | UAT evidence | Yes | Not an automated substitute | None | Formal UAT not performed by this readiness pass | NOT APPLICABLE |
| NFR-M-01 | Understandable modules and committed migrations for model changes | Maintainers | all | code/migrations | source/schema | No | modular apps and migration discipline | migration tests/check | v0.9 hash comparison; no drift | PASS |
| NFR-C-01 | Data model/configuration supports required scale and relationships | Maintainers | all | ORM/services | representative dataset | Indirect | constraints/indexed relations/config thresholds | full regression | 60/300/1,000/600 dataset | PASS |
| NFR-C-02 | Core workflows complete without browser-specific failure | All | templates/static | core routes | rendered UI | Yes | standards-based server rendering | launcher/static tests | Edge 86/86; Chrome 86/86 | PASS |

## Use cases (10)

| ID | Summary | Actor | Module | Primary route/service | Data | UI reachable | Backend authorization | Automated coverage | Manual/E2E coverage | Status |
|---|---|---|---|---|---|---|---|---|---|---|
| UC-01 | Manage Responsibility Assignments | Administrator | accounts/facilities | `responsibility-*`, `binding-*` | scopes/assignments/bindings/events | Yes | admin-only writes | A, F | BR admin | PASS |
| UC-02 | Report Maintenance Issue | Requester | maintenance | `request-create` | request/attachment | Yes | requester identity, validation, CSRF | M4 | E2E/BR | PASS |
| UC-03 | Review and Authorize Request | Coordinator | maintenance | review/approve/reject services | request review fields | Yes | exact Facility scope | M4 | E2E/BR | PASS |
| UC-04 | Create and Assign Work Order | Coordinator | maintenance | create/assign services | WorkOrder assignment | Yes | approved-only, eligible technician | M5 | E2E/BR | PASS |
| UC-05 | Perform Maintenance | Technician | maintenance | start/details/note/hold/resume | WO state/details/events | Yes | assigned active technician | M6 | E2E/BR | PASS |
| UC-06 | Submit Resolution | Technician | maintenance | resolution service | exact attempt/evidence | Yes | assigned active technician | M6 | E2E/BR | PASS |
| UC-07 | Verify or Reopen | Requester; conditional fallback actor | maintenance | verification/resume-reopened | verification/attempt/WO | Yes for requester | requester enforced; undefined fallback rejected | M7, M6 concurrency | E2E two-cycle flow | PARTIAL |
| UC-08 | Manage Facilities/Assets | Authorized Coordinator/Admin | facilities | Facility/Asset CRUD/detail/history/QR | Facility/Asset/history | Yes | admin mutation; exact-scope read | F, M9 | E2E/BR | PARTIAL |
| UC-09 | Manage Preventive Maintenance | Coordinator/Technician/Admin | maintenance | `pm-*` | plan/completion | Yes | scoped manage/assigned completion | M7, M8 | E2E/BR | PASS |
| UC-10 | Dashboard/Search/Reports | Authorized roles | maintenance visibility | dashboard/search/report | scoped aggregates | Yes | role-safe querysets | M8, M9 | BR | PASS |

## Final totals

| Scope | Reviewed | PASS | PARTIAL | DEFECT | SPECIFICATION AMBIGUITY | NOT APPLICABLE |
|---|---:|---:|---:|---:|---:|---:|
| Functional requirements | 43 | 40 | 1 | 0 | 2 | 0 |
| Non-functional requirements | 13 | 10 | 1 | 0 | 0 | 2 |
| Use cases | 10 | 8 | 2 | 0 | 0 | 0 |
| **Total traceability items** | **66** | **58** | **4** | **0** | **2** | **2** |

The single confirmed defect found during validation (FR-CFA-04) was minimally corrected and is therefore PASS in this final-state matrix. No unresolved DEFECT-status requirement remains.
