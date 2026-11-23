# CampusCare v0.10.0 defect matrix

Validation date: 2026-09-05

## Confirmed defects

| ID | Area | SRS basis | Reproduction | Expected | Actual | Severity | Reproducible | Security impact | Existing coverage | Authorized action | Final status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| DEF-V010-001 | Asset detail / current maintenance | FR-CFA-04; UC-08 | Create and start an Asset-linked WO, then open the authorized Asset detail page | Core Asset data plus current/open maintenance and history access are visible | Before the fix, history access existed but the current WO was absent | MEDIUM | YES | None; query remains role-scoped | Asset authorization/history tests existed, but no Asset-detail current-WO assertion | Add a role-safe unresolved-WO context query, render a compact current-maintenance table, and add a focused regression test | FIXED / VERIFIED |

Change authorization: criterion A (a final SRS requirement was incompletely implemented) and criterion B (the omission was reproducible). The final live QA retest displayed the exact active WO, and the new PostgreSQL test passed.

## Specification ambiguities and observations (not confirmed defects)

| ID | Area | Severity | SRS basis | Reproducible | Finding | Action | Final status |
|---|---|---|---|---|---|---|---|
| SPEC-V010-001 | Fallback verification | OBSERVATION | FR-SA-08 and SRS Section 9 | YES | The SRS requires fallback controls only where a later validated workflow permits them, but approves no trigger. Current code securely rejects all fallback attempts. | Do not invent a trigger or broaden verifier authority; obtain an approved SRS change before implementation. | SPECIFICATION AMBIGUITY / NON-BLOCKING |
| SPEC-V010-002 | Coordinator Facility/Asset mutation | OBSERVATION | FR-CFA-02, UC-08 and role matrix “Limited*” | YES | The exact coordinator mutation set is not defined. Current behavior is exact-scope read with admin-only registry writes. | Retain fail-closed behavior until the SRS defines allowed mutations. | SPECIFICATION AMBIGUITY / NON-BLOCKING |
| OBS-V010-001 | Escalation notification | NICE-TO-HAVE | FR-MV-04 (Should) | YES | Important workflow notifications exist; derived escalation is visible on management surfaces but does not create a notification. | Consider only after explicit prioritization; no v0.10 code change authorized. | PARTIAL SHOULD / NON-BLOCKING |
| OBS-V010-002 | Deployment TLS controls | OBSERVATION | NFR-S-03 deployment transport wording | YES | `check --deploy` reports HSTS, HTTPS redirect, and secure-cookie warnings in the local HTTP profile. | Configure TLS termination and secure settings in the production deployment profile; enabling them in the required local HTTP launcher would be incorrect. | ENVIRONMENT ACTION / NON-BLOCKING FOR LOCAL UAT |
| OBS-V010-003 | Repository secret-history proof | OBSERVATION | NFR-S-04 | NO (active tree has no `.git`) | Source uses required environment variables and `.env` is excluded from the snapshot, but commit history cannot be proven from this non-Git active tree. | Perform the normal repository secret scan in the separate Git workflow; no Git action is authorized here. | PARTIAL / NON-BLOCKING |
| NA-V010-001 | PostgreSQL restore rehearsal | OBSERVATION | NFR-R-02 | N/A | Requirement is explicitly due before final release; v0.10 establishes readiness for formal UAT, not completed UAT or production release. | Schedule and record backup/restore rehearsal at the final-release gate. | NOT APPLICABLE TO PRE-UAT GATE |
| NA-V010-002 | Five-user task evaluation | OBSERVATION | NFR-U-02 | N/A | This validation cannot truthfully substitute browser automation for five representative human users. | Execute during formal UAT; target at least four successful issue reports. | NOT APPLICABLE / UAT PENDING |
| ENV-V010-001 | Firefox | NICE-TO-HAVE | v0.10 browser target; NFR-C-02 requires Edge/Chrome | NO | Firefox was not installed. | Report as not validated; Edge and Chrome SRS compatibility requirement passed. | NON-BLOCKING |

No cosmetic preference, speculative refactor, new feature, v0.11 scope, model change, migration, or authorization expansion was accepted as a defect fix.
