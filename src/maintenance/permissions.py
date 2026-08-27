"""Fail-closed role and scope policies for Maintenance Requests."""

from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin

from accounts.models import User
from accounts.permissions import is_campuscare_administrator
from facilities.permissions import facilities_visible_to

from .models import MaintenanceRequest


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
