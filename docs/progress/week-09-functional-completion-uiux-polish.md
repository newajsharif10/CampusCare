# Week 09 — Functional Completion, UI/UX Polish, and Pre-Release Quality

## Scope and source audit

The audit used only the submitted final documents:

- `docs/srs/CSE_3200_CampusCare_SRS_Report_Final.pdf`
- `docs/proposal/CSE_3200_CampusCare_Project_Proposal_Final.pdf`

The final SRS was authoritative where Proposal wording differed. The existing v0.1–v0.8
architecture and permanent workflow invariants were retained. The untouched starting point passed
188 tests against a fresh PostgreSQL test database, Django system checks, migration-drift checks,
and a Django `SELECT 1` connectivity probe.

The audit confirmed two Must-level implementation gaps: a configurable recurring-fault review
rule and complete append-only Work Order/responsibility transition history. It also selected three
directly useful first-release Should items: minimal in-app notifications, actual QR generation for
the stable Asset route, and derived two-level overdue escalation. The final SRS did not require a
reassignment workflow or printable/exportable summary, so neither was added. Fallback verification
and Administrator override remain policy-deferred because no validated trigger/authority policy is
defined.

## Functional gap closure

- Added immutable `WorkOrderEvent` records for accountable creation, assignment, start, hold,
  resume, resolution submission, closure, and reopening transitions.
- Added immutable `ResponsibilityAssignmentEvent` records for creation, update, and deactivation.
- Added owner-only in-app `Notification` records for request decisions, Technician assignment,
  resolution submission, verified closure, and reopening. Targets are safe relative paths and
  normal target authorization still applies.
- Added server-generated SVG Asset QR identity using the existing stable Asset route. The QR does
  not contain secrets or an authorization bypass.
- Added derived, configurable Escalation Level 1 and Level 2 management visibility. Escalation is
  not a Work Order status.
- Added deterministic, configurable recurring-fault review based on qualifying corrective Work
  Orders for the same Asset within a historical window. The result is advisory and does not mutate
  Asset or workflow state.
- Reverified retired-Asset request restrictions at queryset, validation, forged POST, and test
  levels.
- Added Requester-only self-registration under documented change control CR-002 and operational
  Administrator account management for privileged users.

Following these changes, the functional gate passed 210 PostgreSQL tests and was declared the
functional feature freeze before UI work began.

## Design system and application shell

The interface now uses a restrained university-operations visual system: navy/blue/teal tokens,
consistent typography and spacing, reusable cards, metric cards, page headers, filter panels,
status badges, contextual-help panels, empty states, alerts, forms, tables, and pagination. The
shared shell includes a skip link, responsive role-aware navigation, current user identity and
software role, profile access, unread notification count, and POST-only sign-out.

No ordinary page is labeled with an implementation version. No JavaScript framework, SPA layer,
external notification service, or decorative BI layer was introduced.

## Authentication and role experience

Sign In and Create Account share a clear two-tab experience. Four workspace cards explain the
available profiles but never grant or alter role authority. After valid authentication, a visual
workspace mismatch redirects to the account's real role with a neutral message. Invalid
credentials do not reveal an account's role.

Requester self-registration requires names, unique username/email, password confirmation, and
Django password validation. Privileged roles are absent from the form and server-forced role
handling prevents forged escalation. Administrator account management explicitly separates
software role from responsibility assignment and Facility scope.

The profile page explains and displays software role, active responsibility assignments, scope
type, effective date, and human-readable Facilities covered.

## Help and page polish

The authenticated `/help/` route provides role-specific getting-started guidance and shared
explanations for request reporting, Request-versus-Work-Order separation, verification/reopening,
Preventive Maintenance, search, and reports. Repetitive page-level “How to use” panels were removed
from operational pages; concise field help, validation, confirmation text, and useful empty-state
guidance remain where they support the immediate task.

Operational pages now consistently use page titles, explanatory subtitles, clear actions,
preserved filter selection, responsive table containers, text-bearing status badges, empty-state
guidance, protected evidence language, and business-invariant explanations. Professional 403, 404,
and 500 templates avoid diagnostic leakage.

## Responsive and accessibility work

CSS breakpoints cover 1440px-class desktop, 1024px laptop, 768px tablet, and 375px-class mobile
layouts. Navigation collapses for narrower widths; cards and form actions reflow; tables use
controlled overflow; authentication workspace cards and workflow steps reduce columns. The source
implements semantic headings, associated labels, keyboard-visible focus, a skip link, meaningful
controls, readable validation errors, ARIA navigation labels, and status text that does not rely on
color alone.

Source-level responsive review was completed. A local headless Edge pass rendered the home,
Sign In, and Requester registration routes at 1440×900, 1024×768, 768×900, and 375×812; all 12
route/viewport combinations had a visible main heading/landmark and zero document-width overflow.
That initial pass exposed that the isolated browser could not load the CDN-hosted Bootstrap CSS or
JavaScript. Bootstrap 5.3.3 is now vendored under Django static assets, and the local launcher serves
those reviewed assets during the demo run. The final headless Edge acceptance pass rendered 112
public and authenticated role/page combinations across the same four viewport classes. It exercised
real mobile navigation open/close behavior and the profile dropdown, found no document-width
overflow or failed static requests, and confirmed the skip link remains visually clipped until
focused. Physical-device and final cross-browser certification remain post-freeze
release-validation activities and are not represented as UAT.

## Professional UI/UX Redesign / Visual Acceptance Pass

The earlier interface was not treated as final. Real-browser diagnosis showed that inaccessible
CDN Bootstrap assets removed the grid, navigation, form, dropdown, and responsive foundations even
though `site.css` itself loaded. That failure amplified weak contrast, raw radio controls, cramped
account controls, oversized whitespace, and tutorial-heavy operational pages.

The rescue pass established a restrained navy/blue operations-portal palette, a 1240px centered
content container, compact typography and spacing, restrained cards and badges, and a coherent
application shell. It redesigned `base.html`, the public home, sign-in and registration experience,
all four role dashboards, workflow lists/forms/details, search, reports, administrative records,
Asset identity/QR presentation, and the 403/404/500 pages. The four workspace choices remain
keyboard-accessible radio inputs presented as deliberate selectable tiles; the authoritative
database role remains unchanged.

Accessibility was retained through semantic headings and landmarks, associated labels, visible
focus, text-bearing status, a focus-revealed skip link, keyboard-compatible Bootstrap controls, and
responsive overflow containment. Help is now secondary in the profile menu and footer instead of
primary operational navigation. No model, migration, role, authorization rule, or workflow state
was changed by this visual pass.

## Database, migrations, and testing

Genuine schema additions are isolated in:

- `accounts.0003_responsibilityassignmentevent`
- `maintenance.0008_notification_workorderevent`

Earlier migrations were not rewritten and no historical event rows were fabricated. PostgreSQL
remains the only configured database backend; there is no SQLite fallback.

New tests cover registration/authentication security, Administrator account management,
responsibility history, notification ownership and target safety, Work Order event sequences,
QR authorization, escalation boundaries, recurring-fault logic, retired-Asset forged submissions,
Help authentication, role-specific navigation, identity display, and accessibility landmarks.
The functional gate passed 210 tests. After UI tests were added, the final discovered suite passed
all 216 tests in 237.630 seconds against a fresh PostgreSQL test database. Django system checks
reported zero issues, `makemigrations --check` reported no changes, every migration was applied,
and Django's direct `SELECT 1` probe returned the PostgreSQL backend and value `1`.

## Remaining release work

Formal stakeholder UAT, physical mobile-device and cross-browser certification, performance/load
testing, backup/restore rehearsal, production deployment and HTTPS validation, release-history
publishing, user-manual finalization, final report, presentation/demo, and viva remain outside the
v0.9 development freeze.
