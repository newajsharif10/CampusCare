"""Read-only v0.8 dashboard, unified search, and operational reporting views."""

from urllib.parse import urlencode

from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import render
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views import View

from accounts.models import User
from facilities.models import Asset, Facility
from facilities.permissions import assets_visible_to, facilities_visible_to

from .forms import WorkOrderReportFilterForm
from .models import (
    MaintenanceRequest,
    Notification,
    PreventiveMaintenancePlan,
    WorkOrder,
)
from .status_guide import issue_filter
from .insights import escalated_work_orders, recurring_fault_assets
from .permissions import (
    maintenance_requests_visible_to,
    overdue_work_orders,
    preventive_maintenance_plans_visible_to,
    work_order_history_visible_to,
    work_orders_visible_to,
)


REPORT_ROLES = {
    User.SoftwareRole.FACILITY_COORDINATOR,
    User.SoftwareRole.MAINTENANCE_TECHNICIAN,
    User.SoftwareRole.ADMINISTRATOR,
}


def counts_by_choice(queryset, field, choices):
    """Return every controlled choice with a database-derived authorized count."""
    observed = {
        row[field]: row["total"]
        for row in queryset.values(field).annotate(total=Count("pk"))
    }
    return [
        {"value": value, "label": label, "count": observed.get(value, 0)}
        for value, label in choices
    ]


def route_query(route_name, **parameters):
    return f"{reverse(route_name)}?{urlencode(parameters)}"


def metric(label, count, url="", description=""):
    return {
        "label": label,
        "count": count,
        "url": url,
        "description": description,
    }


class DashboardView(LoginRequiredMixin, View):
    """One authorization-first dashboard with role-specific, SRS-backed sections."""

    def get(self, request):
        user = request.user
        request_queryset = maintenance_requests_visible_to(user)
        work_order_queryset = work_order_history_visible_to(user)
        pm_queryset = preventive_maintenance_plans_visible_to(user)
        now = timezone.now()

        request_status_counts = counts_by_choice(
            request_queryset, "status", MaintenanceRequest.Status.choices
        )
        work_order_status_counts = counts_by_choice(
            work_order_queryset, "status", WorkOrder.Status.choices
        )
        request_count_map = {
            item["value"]: item["count"] for item in request_status_counts
        }
        work_order_count_map = {
            item["value"]: item["count"] for item in work_order_status_counts
        }
        overdue_count = overdue_work_orders(work_order_queryset, at=now).count()
        pm_due_count = pm_queryset.filter(
            is_active=True, next_due_at__lte=now
        ).count()
        recent_completed = list(
            work_order_queryset.filter(status=WorkOrder.Status.CLOSED)
            .select_related(
                "maintenance_request",
                "maintenance_request__facility",
                "maintenance_request__asset",
            )
            .order_by("-updated_at", "-pk")[:5]
        )

        active_statuses = (
            WorkOrder.Status.ASSIGNED,
            WorkOrder.Status.IN_PROGRESS,
            WorkOrder.Status.ON_HOLD,
            WorkOrder.Status.VERIFICATION_PENDING,
            WorkOrder.Status.REOPENED,
        )
        active_work_orders_count = work_order_queryset.filter(
            status__in=active_statuses
        ).count()

        metrics = {
            "overdue_work_orders": overdue_count,
            "pm_due": pm_due_count,
            "request_total": request_queryset.count(),
            "work_order_total": work_order_queryset.count(),
            "active_work_orders": active_work_orders_count,
        }
        cards = []
        action_work_orders = WorkOrder.objects.none()
        pending_requests = MaintenanceRequest.objects.none()
        technician_work_queue = WorkOrder.objects.none()
        recent_activity = WorkOrder.objects.none()

        if user.software_role == User.SoftwareRole.REQUESTER:
            action_work_orders = work_order_queryset.filter(
                status=WorkOrder.Status.VERIFICATION_PENDING
            ).exclude(assigned_technician=user).exclude(resolution_submitted_by=user).select_related(
                "maintenance_request",
                "maintenance_request__facility",
                "assigned_technician",
            ).order_by("-updated_at")
            awaiting_review_count = request_queryset.filter(
                status__in=[
                    MaintenanceRequest.Status.SUBMITTED,
                    MaintenanceRequest.Status.UNDER_REVIEW,
                ]
            ).count()
            closed_count = work_order_count_map[WorkOrder.Status.CLOSED]
            metrics.update(
                {
                    "needs_verification": action_work_orders.count(),
                    "awaiting_review": awaiting_review_count,
                    "reopened": work_order_count_map[WorkOrder.Status.REOPENED],
                    "resolved_closed": closed_count,
                }
            )
            cards = [
                metric("Total issues", metrics["request_total"], reverse("maintenance:request-list"), "Every issue you reported"),
                metric("Active issues", issue_filter(request_queryset, "active").count(), route_query("maintenance:request-list", status="active"), "From review to verification"),
                metric("Needs your action", metrics["needs_verification"], route_query("maintenance:request-list", status="your_action"), "Repairs ready to check"),
                metric("Completed", closed_count, route_query("maintenance:request-list", status="closed"), "Repairs confirmed fixed"),
            ]
        elif user.software_role == User.SoftwareRole.FACILITY_COORDINATOR:
            pending_review_count = request_queryset.filter(
                status__in=[
                    MaintenanceRequest.Status.SUBMITTED,
                    MaintenanceRequest.Status.UNDER_REVIEW,
                ]
            ).count()
            reopened_count = work_order_count_map[WorkOrder.Status.REOPENED]
            awaiting_work_order = request_queryset.filter(
                status=MaintenanceRequest.Status.APPROVED,
                work_order__isnull=True,
            ).count()
            metrics.update(
                {
                    "pending_review": pending_review_count,
                    "awaiting_review": request_count_map[
                        MaintenanceRequest.Status.SUBMITTED
                    ],
                    "awaiting_work_order": awaiting_work_order,
                    "reopened": reopened_count,
                    "active_work_orders": active_work_orders_count,
                }
            )
            cards = [
                metric(
                    "Awaiting review",
                    pending_review_count,
                    route_query(
                        "maintenance:request-list",
                        status="awaiting_review",
                    ),
                    "Issues ready for a decision",
                ),
                metric(
                    "Active repairs",
                    active_work_orders_count,
                    route_query("maintenance:request-list", status="underway"),
                    "Currently in execution",
                ),
                metric(
                    "Reopened",
                    reopened_count,
                    route_query(
                        "maintenance:request-list",
                        status=WorkOrder.Status.REOPENED,
                    ),
                    "Repairs marked Not Fixed",
                ),
                metric(
                    "Overdue",
                    overdue_count,
                    route_query("maintenance:request-list", status="overdue"),
                    "Past assigned due date",
                ),
            ]
            pending_requests = (
                request_queryset.filter(
                    status__in=[
                        MaintenanceRequest.Status.SUBMITTED,
                        MaintenanceRequest.Status.UNDER_REVIEW,
                    ],
                    work_order__isnull=True,
                )
                .select_related("facility", "requester", "category")
                .order_by("-submitted_at")[:10]
            )
        elif user.software_role == User.SoftwareRole.MAINTENANCE_TECHNICIAN:
            assigned_count = work_order_count_map[WorkOrder.Status.ASSIGNED]
            in_progress_count = work_order_count_map[WorkOrder.Status.IN_PROGRESS]
            on_hold_count = work_order_count_map[WorkOrder.Status.ON_HOLD]
            reopened_count = work_order_count_map[WorkOrder.Status.REOPENED]
            metrics.update(
                {
                    "technician_backlog": assigned_count + in_progress_count + on_hold_count + reopened_count,
                    "assigned": assigned_count,
                    "in_progress": in_progress_count,
                    "on_hold": on_hold_count,
                    "reopened": reopened_count,
                }
            )
            cards = [
                metric(
                    "Assigned",
                    assigned_count,
                    route_query(
                        "maintenance:work-order-list", status=WorkOrder.Status.ASSIGNED
                    ),
                    "Ready to start work",
                ),
                metric(
                    "In Progress",
                    in_progress_count,
                    route_query(
                        "maintenance:work-order-list", status=WorkOrder.Status.IN_PROGRESS
                    ),
                    "Active repairs underway",
                ),
                metric(
                    "On Hold",
                    on_hold_count,
                    route_query(
                        "maintenance:work-order-list", status=WorkOrder.Status.ON_HOLD
                    ),
                    "Awaiting parts or access",
                ),
                metric(
                    "Reopened / Needs Attention",
                    reopened_count,
                    route_query(
                        "maintenance:work-order-list", status=WorkOrder.Status.REOPENED
                    ),
                    "Requires re-inspection",
                ),
            ]
            technician_work_queue = (
                work_order_queryset.filter(
                    status__in=[
                        WorkOrder.Status.ASSIGNED,
                        WorkOrder.Status.IN_PROGRESS,
                        WorkOrder.Status.ON_HOLD,
                        WorkOrder.Status.REOPENED,
                    ]
                )
                .select_related(
                    "maintenance_request",
                    "maintenance_request__facility",
                    "maintenance_request__asset",
                )
                .order_by("due_at")[:10]
            )
        elif user.software_role == User.SoftwareRole.ADMINISTRATOR:
            active_facilities = facilities_visible_to(user).filter(is_active=True).count()
            active_assets = assets_visible_to(user).filter(is_active=True).exclude(
                status=Asset.Status.RETIRED
            ).count()
            escalation_one = escalated_work_orders(work_order_queryset, 1, at=now).count()
            escalation_two = escalated_work_orders(work_order_queryset, 2, at=now).count()
            recurring_candidates = recurring_fault_assets(
                assets_visible_to(user).filter(is_active=True),
                work_order_queryset,
                at=now,
            ).count()
            metrics.update(
                {
                    "active_facilities": active_facilities,
                    "active_assets": active_assets,
                    "verification_pending": work_order_count_map[
                        WorkOrder.Status.VERIFICATION_PENDING
                    ],
                    "reopened": work_order_count_map[WorkOrder.Status.REOPENED],
                    "escalation_level_1": escalation_one,
                    "escalation_level_2": escalation_two,
                    "recurring_fault_candidates": recurring_candidates,
                    "active_work_orders": active_work_orders_count,
                }
            )
            cards = [
                metric(
                    "Total issues",
                    metrics["request_total"],
                    reverse("maintenance:request-list"),
                    "Across campus",
                ),
                metric(
                    "Active repairs",
                    active_work_orders_count,
                    route_query("maintenance:request-list", status="underway"),
                    "All campus active work",
                ),
                metric(
                    "Locations",
                    active_facilities,
                    route_query("facilities:facility-list", active="yes"),
                    "Active campus facilities",
                ),
                metric(
                    "Equipment",
                    active_assets,
                    route_query("facilities:asset-list", active="yes"),
                    "Active campus equipment",
                ),
            ]
            recent_activity = (
                work_order_queryset.select_related(
                    "maintenance_request",
                    "maintenance_request__facility",
                    "assigned_technician",
                )
                .order_by("-updated_at")[:10]
            )

        active_issues = MaintenanceRequest.objects.none()
        attention_repairs = WorkOrder.objects.none()
        waiting_jobs = WorkOrder.objects.none()
        if user.software_role == User.SoftwareRole.REQUESTER:
            active_issues = issue_filter(request_queryset, "active").exclude(
                work_order__status=WorkOrder.Status.VERIFICATION_PENDING
            ).select_related("facility", "work_order").order_by("-submitted_at")[:8]
        elif user.software_role == User.SoftwareRole.FACILITY_COORDINATOR:
            attention_repairs = work_order_queryset.exclude(status=WorkOrder.Status.CLOSED).select_related(
                "maintenance_request__facility"
            ).order_by("due_at", "pk")[:10]
        elif user.software_role == User.SoftwareRole.MAINTENANCE_TECHNICIAN:
            waiting_jobs = work_order_queryset.filter(status=WorkOrder.Status.VERIFICATION_PENDING).select_related(
                "maintenance_request__facility"
            ).order_by("-updated_at")[:5]

        return render(
            request,
            "maintenance/dashboard.html",
            {
                "role_title": user.role_label,
                "active_issues": active_issues,
                "attention_repairs": attention_repairs,
                "waiting_jobs": waiting_jobs,
                "cards": cards,
                "metrics": metrics,
                "request_status_counts": request_status_counts,
                "work_order_status_counts": work_order_status_counts,
                "action_work_orders": action_work_orders,
                "pending_requests": pending_requests,
                "technician_work_queue": technician_work_queue,
                "recent_activity": recent_activity,
                "recent_completed": recent_completed,
                "show_request_summary": user.software_role
                in {
                    User.SoftwareRole.REQUESTER,
                    User.SoftwareRole.FACILITY_COORDINATOR,
                    User.SoftwareRole.ADMINISTRATOR,
                },
            },
        )


class SearchView(LoginRequiredMixin, View):
    PAGE_SIZE = 10

    def paginate_section(self, request, *, label, kind, queryset, parameter):
        page = Paginator(queryset, self.PAGE_SIZE).get_page(request.GET.get(parameter))
        previous_url = next_url = ""
        if page.has_previous():
            values = request.GET.copy()
            values[parameter] = page.previous_page_number()
            previous_url = f"?{values.urlencode()}"
        if page.has_next():
            values = request.GET.copy()
            values[parameter] = page.next_page_number()
            next_url = f"?{values.urlencode()}"
        return {
            "label": label,
            "kind": kind,
            "page": page,
            "previous_url": previous_url,
            "next_url": next_url,
        }

    def get(self, request):
        query = request.GET.get("q", "").strip()
        user = request.user

        requests = maintenance_requests_visible_to(user)
        work_orders = work_order_history_visible_to(user)
        facilities = facilities_visible_to(user)
        assets = assets_visible_to(user)
        plans = preventive_maintenance_plans_visible_to(user)

        if query:
            requests = requests.filter(
                Q(reference__icontains=query)
                | Q(title__icontains=query)
                | Q(facility__code__icontains=query)
                | Q(facility__name__icontains=query)
                | Q(asset__asset_code__icontains=query)
                | Q(asset__name__icontains=query)
                | Q(category__code__icontains=query)
                | Q(category__name__icontains=query)
            ).select_related("facility", "asset", "category")
            work_orders = work_orders.filter(
                Q(reference__icontains=query)
                | Q(maintenance_request__reference__icontains=query)
                | Q(maintenance_request__title__icontains=query)
                | Q(maintenance_request__facility__code__icontains=query)
                | Q(maintenance_request__facility__name__icontains=query)
                | Q(maintenance_request__asset__asset_code__icontains=query)
                | Q(maintenance_request__asset__name__icontains=query)
                | Q(maintenance_request__category__code__icontains=query)
                | Q(maintenance_request__category__name__icontains=query)
            ).select_related(
                "maintenance_request",
                "maintenance_request__facility",
                "maintenance_request__asset",
                "maintenance_request__category",
                "assigned_technician",
            )
            facilities = facilities.filter(
                Q(code__icontains=query) | Q(name__icontains=query)
            ).select_related("parent")
            assets = assets.filter(
                Q(asset_code__icontains=query)
                | Q(name__icontains=query)
                | Q(serial_number__icontains=query)
                | Q(model_number__icontains=query)
                | Q(facility__code__icontains=query)
                | Q(facility__name__icontains=query)
                | Q(category__code__icontains=query)
                | Q(category__name__icontains=query)
            ).select_related("facility", "category")
            plans = plans.filter(
                Q(title__icontains=query)
                | Q(facility__code__icontains=query)
                | Q(facility__name__icontains=query)
                | Q(asset__asset_code__icontains=query)
                | Q(asset__name__icontains=query)
                | Q(category__code__icontains=query)
                | Q(category__name__icontains=query)
            ).select_related("facility", "asset", "category", "assigned_technician")
        else:
            requests = requests.none()
            work_orders = work_orders.none()
            facilities = facilities.none()
            assets = assets.none()
            plans = plans.none()

        sections = [
            self.paginate_section(
                request,
                label="Maintenance Requests",
                kind="request",
                queryset=requests.order_by("-submitted_at", "-pk"),
                parameter="requests_page",
            ),
            self.paginate_section(
                request,
                label="Work Orders",
                kind="work_order",
                queryset=work_orders.order_by("-created_at", "-pk"),
                parameter="work_orders_page",
            ),
            self.paginate_section(
                request,
                label="Facilities",
                kind="facility",
                queryset=facilities.order_by("name", "code"),
                parameter="facilities_page",
            ),
            self.paginate_section(
                request,
                label="Assets",
                kind="asset",
                queryset=assets.order_by("asset_code"),
                parameter="assets_page",
            ),
            self.paginate_section(
                request,
                label="Preventive Maintenance",
                kind="pm",
                queryset=plans.order_by("next_due_at", "pk"),
                parameter="pm_page",
            ),
        ]
        return render(
            request,
            "maintenance/search.html",
            {
                "query": query,
                "sections": sections,
                "work_order_history_mode": user.software_role
                == User.SoftwareRole.REQUESTER,
            },
        )


class WorkOrderReportView(LoginRequiredMixin, View):
    """SRS FR-MV-03 summary report over a pre-authorized WorkOrder queryset."""

    def dispatch(self, request, *args, **kwargs):
        if (
            request.user.is_authenticated
            and request.user.software_role not in REPORT_ROLES
        ):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def get(self, request):
        authorized = work_orders_visible_to(request.user)
        form = WorkOrderReportFilterForm(
            request.GET,
            authorized_queryset=authorized,
            user=request.user,
        )
        if form.is_valid():
            filtered = form.apply(authorized)
        else:
            filtered = authorized.none()

        status_summary = counts_by_choice(
            filtered, "status", WorkOrder.Status.choices
        )
        total = filtered.count()
        overdue_count = overdue_work_orders(filtered).count()
        facility_summary = list(
            filtered.values(
                "maintenance_request__facility__code",
                "maintenance_request__facility__name",
            )
            .annotate(total=Count("pk"))
            .order_by("maintenance_request__facility__name")
        )
        rows = filtered.select_related(
            "maintenance_request",
            "maintenance_request__facility",
            "maintenance_request__asset",
            "maintenance_request__category",
            "assigned_technician",
        )
        page = Paginator(rows, 25).get_page(request.GET.get("page"))
        query_values = request.GET.copy()
        query_values.pop("page", None)

        return render(
            request,
            "maintenance/work_order_report.html",
            {
                "form": form,
                "page_obj": page,
                "work_orders": page.object_list,
                "total": total,
                "overdue_count": overdue_count,
                "status_summary": status_summary,
                "facility_summary": facility_summary,
                "querystring": query_values.urlencode(),
            },
        )


class NotificationListView(LoginRequiredMixin, View):
    PAGE_SIZE = 25

    def get(self, request):
        queryset = Notification.objects.filter(recipient=request.user)
        page = Paginator(queryset, self.PAGE_SIZE).get_page(request.GET.get("page"))
        return render(
            request,
            "maintenance/notification_list.html",
            {"notifications": page.object_list, "page_obj": page},
        )


class NotificationMarkReadView(LoginRequiredMixin, View):
    def post(self, request, pk):
        notification = get_object_or_404(
            Notification,
            pk=pk,
            recipient=request.user,
        )
        notification.mark_read()
        return redirect("notifications")


class NotificationMarkAllReadView(LoginRequiredMixin, View):
    def post(self, request):
        Notification.objects.filter(
            recipient=request.user,
            read_at__isnull=True,
        ).update(read_at=timezone.now())
        return redirect("notifications")
