"""Role- and scope-aware query helpers for Facilities and Assets."""

from accounts.models import User
from accounts.permissions import (
    AdministratorRequiredMixin,
    current_responsibility_assignments,
    is_campuscare_administrator,
)

from .models import Asset, Facility


def can_manage_facility_registry(user):
    return is_campuscare_administrator(user)


def facilities_visible_to(user):
    if not user.is_authenticated:
        return Facility.objects.none()
    if is_campuscare_administrator(user):
        return Facility.objects.all()
    if user.software_role == User.SoftwareRole.REQUESTER:
        return Facility.objects.active()
    if user.software_role in {
        User.SoftwareRole.FACILITY_COORDINATOR,
        User.SoftwareRole.MAINTENANCE_TECHNICIAN,
    }:
        current_assignments = current_responsibility_assignments(user).filter(
            scope__is_active=True
        )
        return Facility.objects.filter(
            is_active=True,
            scope_bindings__is_active=True,
            scope_bindings__responsibility_scope_id__in=current_assignments.values(
                "scope_id"
            ),
        ).distinct()
    return Facility.objects.none()


def visible_location_paths(facilities):
    """Stop each breadcrumb at the first ancestor outside the visible queryset."""
    nodes = {pk: (name, parent) for pk, name, parent in facilities.values_list("pk", "name", "parent_id")}
    paths = {}
    for pk in nodes:
        names = []
        seen = set()
        current = pk
        while current in nodes and current not in seen:
            seen.add(current)
            name, current = nodes[current]
            names.append(name)
        paths[pk] = " › ".join(reversed(names))
    return paths


def assets_visible_to(user):
    if not user.is_authenticated:
        return Asset.objects.none()
    if is_campuscare_administrator(user):
        return Asset.objects.all()
    return Asset.objects.filter(
        is_active=True,
        facility__in=facilities_visible_to(user),
        facility__is_active=True,
        category__is_active=True,
    ).exclude(status=Asset.Status.RETIRED)


class FacilityAdministratorRequiredMixin(AdministratorRequiredMixin):
    """CampusCare Administrator role required for registry mutations."""

    pass
