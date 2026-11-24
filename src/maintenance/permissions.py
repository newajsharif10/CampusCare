"""Fail-closed role and scope policies for requests and Work Orders."""

from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.utils import timezone

from accounts.models import ResponsibilityAssignment, User
from accounts.permissions import is_campuscare_administrator
from facilities.permissions import facilities_visible_to

from .models import MaintenanceRequest, PreventiveMaintenancePlan, WorkOrder


REQUEST_ACCESS_ROLES = {
    User.SoftwareRole.REQUESTER,
    User.SoftwareRole.FACILITY_COORDINATOR,
    User.SoftwareRole.ADMINISTRATOR,
}


def can_access_maintenance_requests(user):
    return bool(user.is_authenticated and user.software_role in REQUEST_ACCESS_ROLES)


def maintenance_requests_visible_to(user):
    if not user.is_authenticated:
        return MaintenanceRequest.objects.none()
    if is_campuscare_administrator(user):
        return MaintenanceRequest.objects.all()
    if user.software_role == User.SoftwareRole.REQUESTER:
        return MaintenanceRequest.objects.filter(requester=user)
    if user.software_role == User.SoftwareRole.FACILITY_COORDINATOR:
        return MaintenanceRequest.objects.filter(facility__in=facilities_visible_to(user))
    return MaintenanceRequest.objects.none()


def can_review_maintenance_request(user, maintenance_request):
    return bool(
        user.is_authenticated
        and User.objects.filter(pk=user.pk, is_active=True, software_role=User.SoftwareRole.FACILITY_COORDINATOR).exists()
        and user.software_role == User.SoftwareRole.FACILITY_COORDINATOR
        and facilities_visible_to(user).filter(
            pk=maintenance_request.facility_id
        ).exists()
    )


class MaintenanceRequestAccessMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return can_access_maintenance_requests(self.request.user)


class RequesterRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return self.request.user.software_role == User.SoftwareRole.REQUESTER


class CoordinatorRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return self.request.user.software_role == User.SoftwareRole.FACILITY_COORDINATOR


WORK_ORDER_ACCESS_ROLES = {
    User.SoftwareRole.FACILITY_COORDINATOR,
    User.SoftwareRole.MAINTENANCE_TECHNICIAN,
    User.SoftwareRole.ADMINISTRATOR,
}

WORK_ORDER_UNRESOLVED_STATUSES = (
    WorkOrder.Status.OPEN,
    WorkOrder.Status.ASSIGNED,
    WorkOrder.Status.IN_PROGRESS,
    WorkOrder.Status.ON_HOLD,
    WorkOrder.Status.VERIFICATION_PENDING,
    WorkOrder.Status.REOPENED,
)


def overdue_work_orders(queryset, *, at=None):
    """Apply the authoritative derived-overdue rule to an authorized queryset."""
    return queryset.filter(
        status__in=WORK_ORDER_UNRESOLVED_STATUSES,
        due_at__lt=at or timezone.now(),
    )


def can_access_work_orders(user):
    return bool(
        user.is_authenticated and user.software_role in WORK_ORDER_ACCESS_ROLES
    )


def work_orders_visible_to(user):
    if not user.is_authenticated:
        return WorkOrder.objects.none()
    if is_campuscare_administrator(user):
        return WorkOrder.objects.all()
    if user.software_role == User.SoftwareRole.FACILITY_COORDINATOR:
        return WorkOrder.objects.filter(
            maintenance_request__facility__in=facilities_visible_to(user)
        )
    if user.software_role == User.SoftwareRole.MAINTENANCE_TECHNICIAN:
        return WorkOrder.objects.filter(
            assigned_technician=user,
            maintenance_request__facility__in=facilities_visible_to(user),
        )
    return WorkOrder.objects.none()


def work_order_history_visible_to(user):
    """Role-safe history visibility, including a Requester's own Work Orders."""
    if not user.is_authenticated:
        return WorkOrder.objects.none()
    if user.software_role == User.SoftwareRole.REQUESTER:
        return WorkOrder.objects.filter(maintenance_request__requester=user)
    return work_orders_visible_to(user)


def can_create_work_order(user, maintenance_request):
    return bool(
        can_review_maintenance_request(user, maintenance_request)
        and MaintenanceRequest.objects.filter(
            pk=maintenance_request.pk, facility_id=maintenance_request.facility_id,
            status=MaintenanceRequest.Status.APPROVED,
        ).exists()
        and not WorkOrder.objects.filter(
            maintenance_request=maintenance_request
        ).exists()
    )


def technicians_eligible_for_facility(facility):
    eligible_assignments = ResponsibilityAssignment.objects.current().filter(
        capacity=ResponsibilityAssignment.Capacity.MAINTENANCE_TECHNICIAN,
        user__is_active=True,
        user__software_role=User.SoftwareRole.MAINTENANCE_TECHNICIAN,
        scope__is_active=True,
        scope__facility_bindings__is_active=True,
        scope__facility_bindings__facility=facility,
        scope__facility_bindings__facility__is_active=True,
    )
    return User.objects.filter(
        pk__in=eligible_assignments.values("user_id")
    ).distinct()


def technicians_eligible_for_work_order(work_order):
    return technicians_eligible_for_facility(
        work_order.maintenance_request.facility
    )


def technician_is_eligible_for_work_order(technician, work_order):
    return bool(
        technician
        and technicians_eligible_for_work_order(work_order).filter(
            pk=technician.pk
        ).exists()
    )


def can_execute_work_order(user, work_order):
    """Require current assignment identity and exact-Facility authorization."""
    return bool(
        user
        and user.is_authenticated
        and user.is_active
        and user.software_role == User.SoftwareRole.MAINTENANCE_TECHNICIAN
        and work_order.assigned_technician_id == user.pk
        and technician_is_eligible_for_work_order(user, work_order)
    )


def can_verify_as_requester(user, work_order):
    return bool(
        user
        and user.is_authenticated
        and user.is_active
        and user.software_role == User.SoftwareRole.REQUESTER
        and work_order.status == WorkOrder.Status.VERIFICATION_PENDING
        and work_order.maintenance_request.requester_id == user.pk
        and user.pk
        not in {
            work_order.assigned_technician_id,
            work_order.resolution_submitted_by_id,
        }
    )


def can_assign_work_order(user, work_order):
    return bool(
        user.is_authenticated
        and user.is_active
        and User.objects.filter(pk=user.pk, is_active=True, software_role=User.SoftwareRole.FACILITY_COORDINATOR).exists()
        and user.software_role == User.SoftwareRole.FACILITY_COORDINATOR
        and work_order.status == WorkOrder.Status.OPEN
        and not work_order.assigned_technician_id
        and facilities_visible_to(user).filter(
            pk=work_order.maintenance_request.facility_id
        ).exists()
    )


class WorkOrderAccessMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return can_access_work_orders(self.request.user)


def can_access_preventive_maintenance(user):
    return bool(
        user.is_authenticated
        and user.software_role
        in {
            User.SoftwareRole.FACILITY_COORDINATOR,
            User.SoftwareRole.MAINTENANCE_TECHNICIAN,
            User.SoftwareRole.ADMINISTRATOR,
        }
    )


def preventive_maintenance_plans_visible_to(user):
    if not user.is_authenticated:
        return PreventiveMaintenancePlan.objects.none()
    if is_campuscare_administrator(user):
        return PreventiveMaintenancePlan.objects.all()
    if user.software_role == User.SoftwareRole.FACILITY_COORDINATOR:
        return PreventiveMaintenancePlan.objects.filter(
            facility__in=facilities_visible_to(user)
        )
    if user.software_role == User.SoftwareRole.MAINTENANCE_TECHNICIAN:
        return PreventiveMaintenancePlan.objects.filter(
            assigned_technician=user,
            facility__in=facilities_visible_to(user),
        )
    return PreventiveMaintenancePlan.objects.none()


def can_manage_preventive_maintenance(user, facility):
    return bool(
        user
        and user.is_authenticated
        and user.is_active
        and (
            is_campuscare_administrator(user)
            or (
                user.software_role == User.SoftwareRole.FACILITY_COORDINATOR
                and facilities_visible_to(user).filter(pk=facility.pk).exists()
            )
        )
    )


def can_complete_preventive_maintenance(user, plan):
    return bool(
        user
        and user.is_authenticated
        and user.is_active
        and user.software_role == User.SoftwareRole.MAINTENANCE_TECHNICIAN
        and plan.assigned_technician_id == user.pk
        and technicians_eligible_for_facility(plan.facility).filter(pk=user.pk).exists()
    )


class PreventiveMaintenanceAccessMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return can_access_preventive_maintenance(self.request.user)
