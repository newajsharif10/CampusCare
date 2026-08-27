"""Small reusable authorization helpers for CampusCare accounts."""

from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin

from .models import ResponsibilityAssignment, User


def is_campuscare_administrator(user):
    return bool(
        user.is_authenticated
        and user.software_role == User.SoftwareRole.ADMINISTRATOR
    )


def can_manage_responsibility_assignments(user):
    return is_campuscare_administrator(user)


def current_responsibility_assignments(user):
    if not user.is_authenticated:
        return ResponsibilityAssignment.objects.none()
    return user.active_responsibility_assignments()


class AdministratorRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Redirect anonymous users and deny authenticated non-administrators."""

    def test_func(self):
        return can_manage_responsibility_assignments(self.request.user)
