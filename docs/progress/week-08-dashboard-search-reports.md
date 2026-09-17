# Week 08 — Dashboard, Search, Reports & Final Management Visibility

## Increment boundary

CampusCare v0.8 is the final core increment. It adds read-only management visibility over the
existing v0.7 domain and does not create an alternative maintenance workflow. No model or
migration was required: dashboards, search results, summaries, and filters are derived from the
authoritative PostgreSQL records.

## SRS traceability

- **FR-MV-01 / UC-10:** implemented one `/dashboard/` endpoint with role-specific cards,
  summaries, action links, overdue work, and recently completed work. Every query starts with an
  existing role/scope visibility helper.
- **FR-MV-02 / UC-10:** implemented `/search/` for controlled fields on Maintenance Requests,
  Work Orders, Facilities, Assets, and Preventive Maintenance plans. Results are grouped and
  independently paginated. Empty queries return no records.
- **FR-MV-03 / UC-10:** implemented `/reports/work-orders/`, a basic descriptive operational
  summary with authorized totals, status and Facility groupings, derived overdue totals,
  controlled filters, allowlisted sorting, and pagination.
- The SRS wording permits descriptive charts **or** summary reports. The report satisfies this
  requirement, so Chart.js was not added.
- FR-MV-04 notifications are a Should-level capability and are explicitly outside the v0.8
  authorized scope. Export, scheduled delivery, saved analytics, and external search services are
  likewise deferred.

## Role behavior

- **Requester:** own Maintenance Requests and linked Work Order history only; verification and
  reopened-work visibility; no management report.
- **Facility Coordinator:** current exact-Facility Maintenance Requests, Work Orders, Assets, and
  PM visibility through effective responsibility assignments and active explicit bindings.
- **Maintenance Technician:** only currently authorized assigned Work Orders and assigned PM
  plans. The report is limited to that same personal assignment scope.
- **Administrator / Facility Manager:** global operational visibility without dashboard/report
  mutation powers.

## Security and query design

Authorization is applied before search terms, aggregation, report filters, grouping, sorting, or
pagination. Report ModelChoice options are derived from the authorized Work Order queryset, and
invalid or forged filters fail closed to zero rows. Search excludes users, role assignments,
scope definitions, attachment/evidence internals, and security/accountability metadata.

Derived overdue uses one shared rule: `due_at` is before the current time and status is one of
Open, Assigned, In Progress, On Hold, Verification Pending, or Reopened. Closed work is therefore
not overdue. PM due visibility is derived from active plans whose `next_due_at` is at or before
the current time. Related objects displayed in result and report rows are loaded with
`select_related`, and potentially long result sets use Django pagination.

## Verification coverage

The v0.8 regression module covers anonymous access, each of the four roles, requester ownership,
exact-Facility scope revocation, Technician assignment isolation, Administrator global visibility,
derived overdue correctness, PM counts, empty search input, cross-module result isolation,
per-section search pagination, report denial, authorized filter choices, forged and invalid
filters, allowlisted sorting, read-only GET behavior, report pagination, and navigation visibility.

The release gate remains PostgreSQL-only and includes migration drift, migration application and
state, Django checks, the complete test suite, and launcher regression inspection. No SQLite
fallback, reporting schema, persisted counter, chart dependency, export path, notification system,
or v0.9 feature was introduced.
