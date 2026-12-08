"""Account and responsibility models for CampusCare."""

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone


class User(AbstractUser):
    """CampusCare authentication identity with one application role."""

    demo_identity = models.UUIDField(null=True, unique=True, editable=False)

    class SoftwareRole(models.TextChoices):
        REQUESTER = "requester", "Requester"
        FACILITY_COORDINATOR = "facility_coordinator", "Facility Coordinator"
        MAINTENANCE_TECHNICIAN = (
            "maintenance_technician",
            "Maintenance Technician",
        )
        ADMINISTRATOR = "administrator", "Administrator / Facility Manager"

    software_role = models.CharField(
        max_length=32,
        choices=SoftwareRole.choices,
        default=SoftwareRole.REQUESTER,
    )

    class Meta(AbstractUser.Meta):
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    software_role__in=(
                        "requester",
                        "facility_coordinator",
                        "maintenance_technician",
                        "administrator",
                    )
                ),
                name="accounts_user_valid_software_role",
            ),
        ]

    @property
    def role_label(self):
        return {
            self.SoftwareRole.FACILITY_COORDINATOR: "Coordinator",
            self.SoftwareRole.MAINTENANCE_TECHNICIAN: "Technician",
            self.SoftwareRole.ADMINISTRATOR: "Administrator",
        }.get(self.software_role, self.get_software_role_display())

    @property
    def is_campuscare_administrator(self):
        return self.software_role == self.SoftwareRole.ADMINISTRATOR

    def clean(self):
        super().clean()
        if (
            self.pk
            and self.responsibility_assignments.filter(is_active=True)
            .exclude(capacity=self.software_role)
            .exists()
        ):
            raise ValidationError(
                {
                    "software_role": (
                        "Deactivate assignments that conflict with the new role first."
                    )
                }
            )

    def active_responsibility_assignments(self):
        return self.responsibility_assignments.current().select_related("scope")


class ResponsibilityScope(models.Model):
    """Named authorization boundary awaiting concrete later-module bindings."""

    class ScopeType(models.TextChoices):
        CAMPUS = "campus", "Campus"
        FACILITY = "facility", "Facility / Zone"
        SERVICE_CATEGORY = "service_category", "Service Category"
        ASSIGNED_WORK = "assigned_work", "Assigned Work"

    name = models.CharField(max_length=120, unique=True)
    scope_type = models.CharField(max_length=24, choices=ScopeType.choices)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.get_scope_type_display()})"


class ResponsibilityAssignmentQuerySet(models.QuerySet):
    def current(self, at=None):
        """Return assignments effective at the supplied time."""
        at = at or timezone.now()
        return self.filter(is_active=True, starts_at__lte=at).filter(
            Q(ends_at__isnull=True) | Q(ends_at__gt=at)
        )


class ResponsibilityAssignment(models.Model):
    """Connect a coordinator or technician capacity to one scope."""

    class Capacity(models.TextChoices):
        FACILITY_COORDINATOR = "facility_coordinator", "Facility Coordinator"
        MAINTENANCE_TECHNICIAN = (
            "maintenance_technician",
            "Maintenance Technician",
        )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="responsibility_assignments",
    )
    capacity = models.CharField(max_length=32, choices=Capacity.choices)
    scope = models.ForeignKey(
        ResponsibilityScope,
        on_delete=models.PROTECT,
        related_name="assignments",
    )
    is_active = models.BooleanField(default=True)
    starts_at = models.DateTimeField(default=timezone.now)
    ends_at = models.DateTimeField(blank=True, null=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="responsibility_assignments_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ResponsibilityAssignmentQuerySet.as_manager()

    class Meta:
        ordering = ["-is_active", "user__username", "scope__name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    capacity__in=(
                        "facility_coordinator",
                        "maintenance_technician",
                    )
                ),
                name="accounts_assignment_valid_capacity",
            ),
            models.CheckConstraint(
                condition=Q(ends_at__isnull=True) | Q(ends_at__gt=models.F("starts_at")),
                name="accounts_assignment_valid_dates",
            ),
            models.UniqueConstraint(
                fields=["user", "capacity", "scope"],
                condition=Q(is_active=True),
                name="accounts_unique_active_responsibility",
            ),
        ]

    def __str__(self):
        return f"{self.user} — {self.get_capacity_display()} — {self.scope.name}"

    @property
    def is_current(self):
        now = timezone.now()
        return (
            self.is_active
            and self.starts_at <= now
            and (self.ends_at is None or self.ends_at > now)
        )

    def clean(self):
        super().clean()
        errors = {}

        if self.user_id:
            allowed_roles = {
                User.SoftwareRole.FACILITY_COORDINATOR,
                User.SoftwareRole.MAINTENANCE_TECHNICIAN,
            }
            if self.user.software_role not in allowed_roles:
                errors["user"] = (
                    "Responsibility assignments are only for Facility Coordinators "
                    "and Maintenance Technicians."
                )
            elif self.capacity != self.user.software_role:
                errors["capacity"] = "Assignment capacity must match the user's software role."

        if self.scope_id and self.is_active and not self.scope.is_active:
            errors["scope"] = "An active assignment requires an active scope."

        if self.ends_at and self.starts_at and self.ends_at <= self.starts_at:
            errors["ends_at"] = "The end time must be later than the start time."

        if self.is_active and self.ends_at and self.ends_at <= timezone.now():
            errors["is_active"] = "An assignment that has ended cannot remain active."

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def deactivate(self, at=None):
        at = at or timezone.now()
        self.is_active = False
        if self.starts_at <= at and (self.ends_at is None or self.ends_at > at):
            self.ends_at = at
        elif self.starts_at > at:
            self.ends_at = None
        self.save()


class ResponsibilityAssignmentEvent(models.Model):
    """Append-only actor/action history for responsibility changes."""

    class EventType(models.TextChoices):
        CREATED = "created", "Created"
        UPDATED = "updated", "Updated"
        DEACTIVATED = "deactivated", "Deactivated"

    assignment = models.ForeignKey(
        ResponsibilityAssignment,
        on_delete=models.PROTECT,
        related_name="events",
    )
    event_type = models.CharField(max_length=16, choices=EventType.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="responsibility_assignment_events_recorded",
        editable=False,
    )
    summary = models.TextField(blank=True, editable=False)
    occurred_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ("occurred_at", "pk")
        constraints = [
            models.CheckConstraint(
                condition=Q(event_type__in=("created", "updated", "deactivated")),
                name="accounts_responsibility_event_valid_type",
            )
        ]

    def __str__(self):
        return f"{self.get_event_type_display()} — {self.assignment}"

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Responsibility history events are immutable.")
        self.summary = self.summary.strip()
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Responsibility history is retained for accountability.")
