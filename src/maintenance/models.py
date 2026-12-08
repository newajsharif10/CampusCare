"""Maintenance Request records and their v0.4 review workflow."""

import uuid
from functools import wraps
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MinLengthValidator, RegexValidator
from django.db import models, router, transaction
from django.db.models import F, Q
from django.db.models.functions import Lower
from django.urls import reverse
from django.utils import timezone

from .evidence import evidence_file_field, retain_upload
from accounts.models import User
from facilities.models import Asset, Facility


category_code_validator = RegexValidator(
    regex=r"^[A-Za-z0-9][A-Za-z0-9._-]*$",
    message="Use letters, numbers, dots, hyphens, or underscores only.",
)


def locked_transition(method):
    """Serialize callers on the persisted state, including direct service calls."""
    @wraps(method)
    def transition(self, *args, **kwargs):
        if not self.pk:
            raise ValidationError("Save the record before changing its state.")
        alias = self._state.db
        with transaction.atomic(using=alias):
            locked = type(self).objects.using(alias).select_for_update().get(pk=self.pk)
            result = method(locked, *args, **kwargs)
            self.refresh_from_db()
            return result
    return transition


class MaintenanceCategory(models.Model):
    """Normalized classification for reported maintenance issues."""

    code = models.CharField(
        max_length=32,
        unique=True,
        validators=[category_code_validator],
    )
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "code"]
        verbose_name_plural = "maintenance categories"
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                name="maintenance_category_name_ci_unique",
            )
        ]

    def __str__(self):
        return f"{self.code} - {self.name}"

    def clean(self):
        super().clean()
        self.code = self.code.strip().upper()
        self.name = self.name.strip()
        if not self.name:
            raise ValidationError({"name": "Category name cannot be blank."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def activate(self):
        self.is_active = True
        self.save()

    def deactivate(self):
        self.is_active = False
        self.save()


class MaintenanceRequest(models.Model):
    """An accountable issue report; it is not authorized maintenance work."""

    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        UNDER_REVIEW = "under_review", "Under Review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    class UrgencySuggestion(models.TextChoices):
        LOW = "low", "Low"
        NORMAL = "normal", "Normal"
        HIGH = "high", "High"
        URGENT = "urgent", "Urgent"

    ACTIVE_ASSET_REQUEST_STATUSES = (
        Status.SUBMITTED,
        Status.UNDER_REVIEW,
        Status.APPROVED,
    )

    submission_key = models.UUIDField(null=True, editable=False)
    reference = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="maintenance_requests",
    )
    facility = models.ForeignKey(
        Facility,
        on_delete=models.PROTECT,
        related_name="maintenance_requests",
    )
    asset = models.ForeignKey(
        Asset,
        on_delete=models.PROTECT,
        blank=True,
        null=True,
        related_name="maintenance_requests",
    )
    category = models.ForeignKey(
        MaintenanceCategory,
        on_delete=models.PROTECT,
        related_name="maintenance_requests",
    )
    requester_urgency = models.CharField(
        max_length=12,
        choices=UrgencySuggestion.choices,
        default=UrgencySuggestion.NORMAL,
        verbose_name="urgency suggestion",
        help_text="This is the Requester's suggestion, not an official work priority.",
    )
    title = models.CharField(max_length=160, validators=[MinLengthValidator(5)])
    description = models.TextField(validators=[MinLengthValidator(10)])
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.SUBMITTED,
        editable=False,
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        blank=True,
        null=True,
        related_name="maintenance_requests_reviewed",
        editable=False,
    )
    review_started_at = models.DateTimeField(blank=True, null=True, editable=False)
    reviewed_at = models.DateTimeField(blank=True, null=True, editable=False)
    rejection_reason = models.TextField(blank=True, editable=False)
    submitted_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-submitted_at"]
        indexes = [
            models.Index(fields=["status", "submitted_at"]),
            models.Index(fields=["facility", "status"]),
        ]
        constraints = [
            models.UniqueConstraint(fields=("requester", "submission_key"), name="maintenance_request_submission_key"),
            models.CheckConstraint(
                condition=Q(status__in=("submitted", "under_review", "approved", "rejected")),
                name="maintenance_request_valid_status",
            ),
            models.CheckConstraint(
                condition=Q(
                    requester_urgency__in=("low", "normal", "high", "urgent")
                ),
                name="maintenance_request_valid_urgency",
            ),
        ]

    def __str__(self):
        return f"MR-{self.reference} - {self.title}"

    def get_absolute_url(self):
        return reverse("maintenance:request-detail", kwargs={"reference": self.reference})

    def clean(self):
        super().clean()
        errors = {}
        self.title = self.title.strip()
        self.description = self.description.strip()
        self.rejection_reason = self.rejection_reason.strip()

        if len(self.title) < 5:
            errors["title"] = "Provide an issue title of at least 5 characters."
        if len(self.description) < 10:
            errors["description"] = (
                "Provide an issue description of at least 10 characters."
            )

        if self.requester_id and self.requester.software_role != User.SoftwareRole.REQUESTER:
            errors["requester"] = "A Maintenance Request must be submitted by a Requester."

        if self.asset_id and self.facility_id and self.asset.facility_id != self.facility_id:
            errors["asset"] = "The selected Asset does not belong to the selected Facility."

        if self._state.adding:
            if self.requester_id and not User.objects.filter(
                pk=self.requester_id, is_active=True, software_role=User.SoftwareRole.REQUESTER
            ).exists():
                errors["requester"] = "Submission requires an active Requester."
            if self.status != self.Status.SUBMITTED:
                errors["status"] = "New requests must start in Submitted status."
            if self.facility_id and not self.facility.is_active:
                errors["facility"] = "New requests require an active Facility."
            if self.category_id and not self.category.is_active:
                errors["category"] = "New requests require an active maintenance category."
            if self.asset_id and (
                not self.asset.is_active
                or self.asset.status == Asset.Status.RETIRED
                or not self.asset.category.is_active
            ):
                errors["asset"] = "New requests require an active, non-retired Asset."

        if self.status == self.Status.SUBMITTED:
            if self.reviewed_by_id or self.review_started_at or self.reviewed_at:
                errors["status"] = "A Submitted request cannot contain review data."
            if self.rejection_reason:
                errors["rejection_reason"] = "A Submitted request cannot have a rejection reason."
        elif self.status == self.Status.UNDER_REVIEW:
            if not self.reviewed_by_id or not self.review_started_at:
                errors["status"] = "Under Review requires a reviewer and review start time."
            if self.reviewed_at:
                errors["reviewed_at"] = "An unfinished review cannot have a decision time."
            if self.rejection_reason:
                errors["rejection_reason"] = "An unfinished review cannot have a rejection reason."
        elif self.status == self.Status.APPROVED:
            if not self.reviewed_by_id or not self.review_started_at or not self.reviewed_at:
                errors["status"] = "Approved requests require complete reviewer accountability."
            if self.rejection_reason:
                errors["rejection_reason"] = "Approved requests cannot retain a rejection reason."
        elif self.status == self.Status.REJECTED:
            if not self.reviewed_by_id or not self.review_started_at or not self.reviewed_at:
                errors["status"] = "Rejected requests require complete reviewer accountability."
            if not self.rejection_reason:
                errors["rejection_reason"] = "A rejection reason is required."

        if self.reviewed_by_id and (
            self.reviewed_by.software_role != User.SoftwareRole.FACILITY_COORDINATOR
        ):
            errors["reviewed_by"] = "Only a Facility Coordinator may review a request."

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk and not getattr(self, "_allow_status_transition", False):
            controlled_fields = (
                "requester_id", "facility_id", "asset_id", "category_id", "reference", "submission_key",
                "status",
                "reviewed_by_id",
                "review_started_at",
                "reviewed_at",
                "rejection_reason",
            )
            persisted = type(self).objects.only(*controlled_fields).get(pk=self.pk)
            if any(
                getattr(persisted, field) != getattr(self, field)
                for field in controlled_fields
            ):
                raise ValidationError(
                    {
                        "status": (
                            "Use a controlled Maintenance Request transition for "
                            "workflow and accountability changes."
                        )
                    }
                )
        try:
            self.full_clean()
            return super().save(*args, **kwargs)
        finally:
            self._allow_status_transition = False

    def _validate_reviewer(self, actor):
        from .permissions import can_review_maintenance_request

        if not actor or not can_review_maintenance_request(actor, self):
            raise ValidationError("Only an active, scoped Facility Coordinator may perform this action.")

    @locked_transition
    def start_review(self, actor):
        self._validate_reviewer(actor)
        if self.status != self.Status.SUBMITTED:
            raise ValidationError("Only a Submitted request can enter review.")
        self.status = self.Status.UNDER_REVIEW
        self.reviewed_by = actor
        self.review_started_at = timezone.now()
        self.reviewed_at = None
        self.rejection_reason = ""
        self._allow_status_transition = True
        self.save()

    @locked_transition
    def approve(self, actor):
        self._validate_reviewer(actor)
        if self.status not in (self.Status.SUBMITTED, self.Status.UNDER_REVIEW):
            raise ValidationError("Only a Submitted or Under Review request can be approved.")
        if not self.review_started_at:
            self.review_started_at = timezone.now()
        self.status = self.Status.APPROVED
        self.reviewed_by = actor
        self.reviewed_at = timezone.now()
        self.rejection_reason = ""
        self._allow_status_transition = True
        self.save()
        Notification.objects.create(
            recipient=self.requester,
            event_type=Notification.EventType.REQUEST_APPROVED,
            title="Maintenance request approved",
            message="Your request was approved and is eligible for Work Order creation.",
            target_path=self.get_absolute_url(),
        )

    @locked_transition
    def reject(self, actor, reason):
        self._validate_reviewer(actor)
        reason = (reason or "").strip()
        if self.status not in (self.Status.SUBMITTED, self.Status.UNDER_REVIEW):
            raise ValidationError("Only a Submitted or Under Review request can be rejected.")
        if not reason:
            raise ValidationError("A rejection reason is required.")
        if not self.review_started_at:
            self.review_started_at = timezone.now()
        self.status = self.Status.REJECTED
        self.reviewed_by = actor
        self.reviewed_at = timezone.now()
        self.rejection_reason = reason
        self._allow_status_transition = True
        self.save()
        Notification.objects.create(
            recipient=self.requester,
            event_type=Notification.EventType.REQUEST_REJECTED,
            title="Maintenance request rejected",
            message="Your request was reviewed and rejected with a recorded reason.",
            target_path=self.get_absolute_url(),
        )


class WorkOrder(models.Model):
    """Authorized work created explicitly from one approved request."""

    class Priority(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"
        URGENT = "urgent", "Urgent"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        ASSIGNED = "assigned", "Assigned"
        IN_PROGRESS = "in_progress", "In Progress"
        ON_HOLD = "on_hold", "On Hold"
        VERIFICATION_PENDING = "verification_pending", "Verification Pending"
        CLOSED = "closed", "Closed"
        REOPENED = "reopened", "Reopened"

    reference = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    maintenance_request = models.OneToOneField(
        MaintenanceRequest,
        on_delete=models.PROTECT,
        related_name="work_order",
    )
    priority = models.CharField(max_length=12, choices=Priority.choices)
    due_at = models.DateTimeField(verbose_name="due date and time")
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.OPEN,
        editable=False,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="work_orders_created",
        editable=False,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    assigned_technician = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        blank=True,
        null=True,
        related_name="work_orders_assigned",
        editable=False,
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        blank=True,
        null=True,
        related_name="work_order_assignments_made",
        editable=False,
    )
    assigned_at = models.DateTimeField(blank=True, null=True, editable=False)
    started_at = models.DateTimeField(blank=True, null=True, editable=False)
    diagnosis = models.TextField(blank=True, editable=False)
    repair_action = models.TextField(blank=True, editable=False)
    materials_used_note = models.TextField(blank=True, editable=False)
    hold_reason = models.TextField(blank=True, editable=False)
    held_at = models.DateTimeField(blank=True, null=True, editable=False)
    resolution_summary = models.TextField(blank=True, editable=False)
    resolution_submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        blank=True,
        null=True,
        related_name="work_order_resolutions_submitted",
        editable=False,
    )
    resolution_submitted_at = models.DateTimeField(
        blank=True,
        null=True,
        editable=False,
    )
    reopen_count = models.PositiveIntegerField(default=0, editable=False)
    reopened_at = models.DateTimeField(blank=True, null=True, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "due_at"]),
            models.Index(fields=["priority", "due_at"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(priority__in=("low", "medium", "high", "urgent")),
                name="maintenance_work_order_valid_priority",
            ),
            models.CheckConstraint(
                condition=Q(
                    status__in=(
                        "open",
                        "assigned",
                        "in_progress",
                        "on_hold",
                        "verification_pending",
                        "closed",
                        "reopened",
                    )
                ),
                name="maintenance_work_order_valid_status",
            ),
            models.CheckConstraint(
                condition=Q(due_at__gte=F("created_at")),
                name="maintenance_work_order_due_not_before_creation",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        status="open",
                        assigned_technician__isnull=True,
                        assigned_by__isnull=True,
                        assigned_at__isnull=True,
                    )
                    | Q(
                        status__in=(
                            "assigned",
                            "in_progress",
                            "on_hold",
                            "verification_pending",
                            "closed",
                            "reopened",
                        ),
                        assigned_technician__isnull=False,
                        assigned_by__isnull=False,
                        assigned_at__isnull=False,
                    )
                ),
                name="maintenance_work_order_assignment_matches_status",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        status__in=("open", "assigned"),
                        started_at__isnull=True,
                    )
                    | Q(
                        status__in=(
                            "in_progress",
                            "on_hold",
                            "verification_pending",
                            "closed",
                            "reopened",
                        ),
                        started_at__isnull=False,
                    )
                ),
                name="maintenance_work_order_start_matches_status",
            ),
            models.CheckConstraint(
                condition=(
                    Q(held_at__isnull=True, hold_reason="")
                    | (Q(held_at__isnull=False) & ~Q(hold_reason=""))
                ),
                name="maintenance_work_order_hold_data_consistent",
            ),
            models.CheckConstraint(
                condition=(~Q(status="on_hold") | Q(held_at__isnull=False)),
                name="maintenance_work_order_on_hold_has_reason",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        status__in=(
                            "verification_pending",
                            "closed",
                            "reopened",
                            "in_progress",
                            "on_hold",
                        ),
                        resolution_submitted_at__isnull=False,
                        resolution_submitted_by__isnull=False,
                    )
                    & ~Q(resolution_summary="")
                    | Q(
                        status__in=("open", "assigned", "in_progress", "on_hold"),
                        resolution_summary="",
                        resolution_submitted_at__isnull=True,
                        resolution_submitted_by__isnull=True,
                    )
                ),
                name="maintenance_work_order_resolution_matches_status",
            ),
            models.CheckConstraint(
                condition=Q(started_at__isnull=True)
                | Q(started_at__gte=F("assigned_at")),
                name="maintenance_work_order_start_after_assignment",
            ),
            models.CheckConstraint(
                condition=Q(held_at__isnull=True) | Q(held_at__gte=F("started_at")),
                name="maintenance_work_order_hold_after_start",
            ),
            models.CheckConstraint(
                condition=Q(resolution_submitted_at__isnull=True)
                | Q(resolution_submitted_at__gte=F("started_at")),
                name="maintenance_work_order_resolution_after_start",
            ),
            models.CheckConstraint(
                condition=(
                    Q(reopen_count=0, reopened_at__isnull=True)
                    | Q(reopen_count__gt=0, reopened_at__isnull=False)
                ),
                name="maintenance_work_order_reopen_data_consistent",
            ),
        ]

    def __str__(self):
        return f"WO-{self.reference} - {self.maintenance_request.title}"

    def get_absolute_url(self):
        return reverse("maintenance:work-order-detail", kwargs={"reference": self.reference})

    @property
    def is_overdue(self):
        """Overdue is derived and remains independent of workflow status."""
        return self.status in {
            self.Status.OPEN,
            self.Status.ASSIGNED,
            self.Status.IN_PROGRESS,
            self.Status.ON_HOLD,
            self.Status.VERIFICATION_PENDING,
            self.Status.REOPENED,
        } and self.due_at < timezone.now()

    @property
    def escalation_level(self):
        from .insights import escalation_level

        return escalation_level(self)

    @property
    def escalation_label(self):
        return {
            0: "",
            1: "Escalation Level 1",
            2: "Escalation Level 2",
        }[self.escalation_level]

    def clean(self):
        super().clean()
        errors = {}
        self.diagnosis = self.diagnosis.strip()
        self.repair_action = self.repair_action.strip()
        self.materials_used_note = self.materials_used_note.strip()
        self.hold_reason = self.hold_reason.strip()
        self.resolution_summary = self.resolution_summary.strip()

        if (
            self.maintenance_request_id
            and self.maintenance_request.status
            != MaintenanceRequest.Status.APPROVED
        ):
            errors["maintenance_request"] = (
                "A Work Order requires an Approved Maintenance Request."
            )

        if self.due_at:
            if timezone.is_naive(self.due_at):
                errors["due_at"] = "Due date and time must be timezone-aware."
            elif self._state.adding and self.due_at <= timezone.now():
                errors["due_at"] = "Due date and time must be in the future."

        if self._state.adding:
            if self.status not in (self.Status.OPEN, self.Status.ASSIGNED):
                errors["status"] = "A new Work Order must start Open or Assigned."
            if self.created_by_id and self.maintenance_request_id:
                from .permissions import can_create_work_order

                if not can_create_work_order(
                    self.created_by, self.maintenance_request
                ):
                    errors["created_by"] = (
                        "Creator is not authorized for this approved request."
                    )

        assignment_values = (
            self.assigned_technician_id,
            self.assigned_by_id,
            self.assigned_at,
        )
        if self.status == self.Status.OPEN and any(assignment_values):
            errors["status"] = "An Open Work Order cannot contain assignment data."
        if self.status != self.Status.OPEN and not all(assignment_values):
            errors["status"] = (
                "Active Work Order status requires complete assignment accountability."
            )

        started_statuses = {
            self.Status.IN_PROGRESS,
            self.Status.ON_HOLD,
            self.Status.VERIFICATION_PENDING,
            self.Status.CLOSED,
            self.Status.REOPENED,
        }
        if self.status in {self.Status.OPEN, self.Status.ASSIGNED} and self.started_at:
            errors["started_at"] = "Work that has not started cannot have a start time."
        if self.status in started_statuses and not self.started_at:
            errors["started_at"] = "Started work requires its first start time."
        if self.started_at and self.assigned_at and self.started_at < self.assigned_at:
            errors["started_at"] = "Work cannot start before assignment."

        if bool(self.hold_reason) != bool(self.held_at):
            errors["hold_reason"] = "Hold reason and hold time must be recorded together."
        if self.status == self.Status.ON_HOLD and not self.hold_reason:
            errors["hold_reason"] = "An On Hold Work Order requires a reason."
        if self.held_at and self.started_at and self.held_at < self.started_at:
            errors["held_at"] = "A hold cannot be recorded before work starts."

        resolution_values = (
            self.resolution_summary,
            self.resolution_submitted_by_id,
            self.resolution_submitted_at,
        )
        if self.status in {
            self.Status.VERIFICATION_PENDING,
            self.Status.CLOSED,
            self.Status.REOPENED,
        }:
            if not all(resolution_values):
                errors["resolution_summary"] = (
                    "Verification Pending requires complete resolution accountability."
                )
            if not self.diagnosis:
                errors["diagnosis"] = "Record a diagnosis before submitting resolution."
            if not self.repair_action:
                errors["repair_action"] = (
                    "Record the repair action before submitting resolution."
                )
        elif self.status in {self.Status.OPEN, self.Status.ASSIGNED} and any(
            resolution_values
        ):
            errors["status"] = (
                "Unstarted work cannot contain resolution accountability."
            )
        if (
            self.resolution_submitted_at
            and self.started_at
            and self.resolution_submitted_at < self.started_at
        ):
            errors["resolution_submitted_at"] = (
                "Resolution cannot be submitted before work starts."
            )

        if bool(self.reopen_count) != bool(self.reopened_at):
            errors["reopen_count"] = (
                "Reopen count and latest reopen time must be recorded together."
            )

        validating_new_assignment = self._state.adding or getattr(
            self, "_allow_assignment_transition", False
        )
        if self.assigned_technician_id and validating_new_assignment:
            if (
                not self.assigned_technician.is_active
                or self.assigned_technician.software_role
                != User.SoftwareRole.MAINTENANCE_TECHNICIAN
            ):
                errors["assigned_technician"] = (
                    "Assigned user must be an active Maintenance Technician."
                )
            elif self.maintenance_request_id:
                from .permissions import technician_is_eligible_for_work_order

                if not technician_is_eligible_for_work_order(
                    self.assigned_technician, self
                ):
                    errors["assigned_technician"] = (
                        "The selected user is not an eligible Technician for this Facility."
                    )

        if self.assigned_by_id and validating_new_assignment and self.maintenance_request_id:
            from .permissions import can_review_maintenance_request

            if not can_review_maintenance_request(self.assigned_by, self.maintenance_request):
                errors["assigned_by"] = "Assignment requires an active Coordinator responsible for this Facility."

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        controlled_change_allowed = any(
            getattr(self, flag, False)
            for flag in (
                "_allow_assignment_transition",
                "_allow_workflow_transition",
                "_allow_work_details_update",
            )
        )
        if self.pk and not controlled_change_allowed:
            controlled_fields = (
                "maintenance_request_id",
                "priority",
                "due_at",
                "status",
                "created_by_id",
                "assigned_technician_id",
                "assigned_by_id",
                "assigned_at",
                "started_at",
                "diagnosis",
                "repair_action",
                "materials_used_note",
                "hold_reason",
                "held_at",
                "resolution_summary",
                "resolution_submitted_by_id",
                "resolution_submitted_at",
                "reopen_count",
                "reopened_at",
            )
            persisted = type(self).objects.only(*controlled_fields).get(pk=self.pk)
            if any(
                getattr(persisted, field) != getattr(self, field)
                for field in controlled_fields
            ):
                raise ValidationError(
                    {
                        "status": (
                            "Use a controlled Work Order action for "
                            "operational changes."
                        )
                    }
                )
        try:
            self.full_clean()
            return super().save(*args, **kwargs)
        finally:
            self._allow_assignment_transition = False
            self._allow_workflow_transition = False
            self._allow_work_details_update = False

    @locked_transition
    def assign(self, technician, actor):
        from .permissions import (
            can_assign_work_order,
            technician_is_eligible_for_work_order,
        )

        if self.status != self.Status.OPEN or self.assigned_technician_id:
            raise ValidationError("Only an unassigned Open Work Order can be assigned.")
        if not can_assign_work_order(actor, self):
            raise ValidationError("Actor is not authorized to assign this Work Order.")
        if not technician_is_eligible_for_work_order(technician, self):
            raise ValidationError(
                "The selected user is not an eligible Technician for this Facility."
            )

        with transaction.atomic(using=router.db_for_write(type(self), instance=self)):
            previous_status = self.status
            self.assigned_technician = technician
            self.assigned_by = actor
            self.assigned_at = timezone.now()
            self.status = self.Status.ASSIGNED
            self._allow_assignment_transition = True
            self.save()
            WorkOrderEvent.objects.create(
                work_order=self,
                event_type=WorkOrderEvent.EventType.ASSIGNED,
                from_status=previous_status,
                to_status=self.status,
                actor=actor,
                note=f"Assigned to {technician.username}.",
                occurred_at=self.assigned_at,
            )
            Notification.objects.create(
                recipient=technician,
                event_type=Notification.EventType.WORK_ASSIGNED,
                title="New Work Order assigned",
                message=f"WO-{self.reference} has been assigned to you.",
                target_path=self.get_absolute_url(),
            )

    @staticmethod
    def _validate_technician_actor(actor, work_order):
        from .permissions import can_execute_work_order

        if not can_execute_work_order(actor, work_order):
            raise ValidationError(
                "Only the assigned, currently authorized Technician may perform this action."
            )

    @locked_transition
    def start_work(self, actor):
        """Atomically acknowledge/start assigned work and its linked Asset."""
        self._validate_technician_actor(actor, self)
        if self.status != self.Status.ASSIGNED:
            raise ValidationError("Only an Assigned Work Order can be started.")

        with transaction.atomic(using=router.db_for_write(type(self), instance=self)):
            previous_status = self.status
            asset_id = self.maintenance_request.asset_id
            if asset_id:
                asset = Asset.objects.select_for_update().get(pk=asset_id)
                if not asset.is_active or asset.status == Asset.Status.RETIRED:
                    raise ValidationError(
                        "The linked Asset cannot enter Under Maintenance."
                    )
                asset.status = Asset.Status.UNDER_MAINTENANCE
                asset.save(update_fields=("status", "updated_at"))

            self.status = self.Status.IN_PROGRESS
            self.started_at = timezone.now()
            self._allow_workflow_transition = True
            self.save()
            WorkOrderEvent.objects.create(
                work_order=self,
                event_type=WorkOrderEvent.EventType.STARTED,
                from_status=previous_status,
                to_status=self.status,
                actor=actor,
                note="Assigned work acknowledged and started.",
                occurred_at=self.started_at,
            )

    @locked_transition
    def update_work_details(self, actor, *, diagnosis, repair_action, materials_used_note=""):
        self._validate_technician_actor(actor, self)
        if self.status != self.Status.IN_PROGRESS:
            raise ValidationError(
                "Work details may only be updated while work is In Progress."
            )
        diagnosis = (diagnosis or "").strip()
        repair_action = (repair_action or "").strip()
        if not diagnosis:
            raise ValidationError("A meaningful diagnosis is required.")
        if not repair_action:
            raise ValidationError("A meaningful repair action is required.")
        self.diagnosis = diagnosis
        self.repair_action = repair_action
        self.materials_used_note = (materials_used_note or "").strip()
        self._allow_work_details_update = True
        self.save()

    @locked_transition
    def place_on_hold(self, actor, reason):
        self._validate_technician_actor(actor, self)
        if self.status != self.Status.IN_PROGRESS:
            raise ValidationError("Only In Progress work can be placed On Hold.")
        reason = (reason or "").strip()
        if not reason:
            raise ValidationError("A meaningful On Hold reason is required.")
        with transaction.atomic(using=router.db_for_write(type(self), instance=self)):
            previous_status = self.status
            self.status = self.Status.ON_HOLD
            self.hold_reason = reason
            self.held_at = timezone.now()
            self._allow_workflow_transition = True
            self.save()
            WorkOrderEvent.objects.create(
                work_order=self,
                event_type=WorkOrderEvent.EventType.HELD,
                from_status=previous_status,
                to_status=self.status,
                actor=actor,
                note=reason,
                occurred_at=self.held_at,
            )

    @locked_transition
    def resume_work(self, actor):
        self._validate_technician_actor(actor, self)
        if self.status != self.Status.ON_HOLD:
            raise ValidationError("Only On Hold work can be resumed.")
        with transaction.atomic(using=router.db_for_write(type(self), instance=self)):
            previous_status = self.status
            self.status = self.Status.IN_PROGRESS
            self._allow_workflow_transition = True
            self.save()
            WorkOrderEvent.objects.create(
                work_order=self,
                event_type=WorkOrderEvent.EventType.RESUMED,
                from_status=previous_status,
                to_status=self.status,
                actor=actor,
                note="Work resumed after On Hold.",
            )

    @locked_transition
    def resume_reopened_work(self, actor):
        self._validate_technician_actor(actor, self)
        if self.status != self.Status.REOPENED:
            raise ValidationError("Only Reopened work can return to In Progress.")
        with transaction.atomic(using=router.db_for_write(type(self), instance=self)):
            previous_status = self.status
            self.status = self.Status.IN_PROGRESS
            self._allow_workflow_transition = True
            self.save()
            WorkOrderEvent.objects.create(
                work_order=self,
                event_type=WorkOrderEvent.EventType.RESUMED,
                from_status=previous_status,
                to_status=self.status,
                actor=actor,
                note="Reopened work returned to active maintenance.",
            )

    def submit_resolution(self, actor, summary, *, evidence_file, caption=""):
        """Create one immutable numbered attempt and transition atomically."""
        if not self.pk:
            raise ValidationError("Save the Work Order before submitting resolution.")
        with transaction.atomic(using=router.db_for_write(type(self), instance=self)):
            locked = (
                type(self)
                .objects.select_for_update(of=("self",))
                .select_related(
                    "maintenance_request",
                    "maintenance_request__facility",
                    "assigned_technician",
                )
                .get(pk=self.pk)
            )
            locked._validate_technician_actor(actor, locked)
            if locked.status != self.Status.IN_PROGRESS:
                raise ValidationError(
                    "Only In Progress work can be submitted for verification."
                )
            summary = (summary or "").strip()
            if not summary:
                raise ValidationError("A meaningful resolution summary is required.")
            if not locked.diagnosis:
                raise ValidationError("Record a diagnosis before submitting resolution.")
            if not locked.repair_action:
                raise ValidationError(
                    "Record the repair action before submitting resolution."
                )
            if not evidence_file:
                raise ValidationError("Resolution image evidence is required by the SRS.")

            next_number = (
                locked.resolution_attempts.aggregate(
                    maximum=models.Max("attempt_number")
                )["maximum"]
                or 0
            ) + 1
            submitted_at = timezone.now()
            attempt = WorkOrderResolutionAttempt(
                work_order=locked,
                attempt_number=next_number,
                diagnosis_snapshot=locked.diagnosis,
                repair_action_snapshot=locked.repair_action,
                materials_used_snapshot=locked.materials_used_note,
                resolution_summary=summary,
                submitted_by=actor,
                submitted_at=submitted_at,
            )
            attempt.save(from_transition=True)
            WorkOrderResolutionEvidence.objects.create(
                resolution_attempt=attempt,
                uploaded_by=actor,
                file=evidence_file,
                caption=(caption or "").strip(),
            )

            locked.status = self.Status.VERIFICATION_PENDING
            locked.resolution_summary = summary
            locked.resolution_submitted_by = actor
            locked.resolution_submitted_at = submitted_at
            locked._allow_workflow_transition = True
            locked.save()
            WorkOrderEvent.objects.create(
                work_order=locked,
                event_type=WorkOrderEvent.EventType.RESOLUTION_SUBMITTED,
                from_status=self.Status.IN_PROGRESS,
                to_status=locked.status,
                actor=actor,
                note=f"Resolution Attempt #{attempt.attempt_number} submitted.",
                occurred_at=submitted_at,
            )
            Notification.objects.create(
                recipient=locked.maintenance_request.requester,
                event_type=Notification.EventType.RESOLUTION_SUBMITTED,
                title="Repair ready for verification",
                message=f"WO-{locked.reference} has resolution evidence ready for review.",
                target_path=reverse(
                    "maintenance:work-order-verify", args=[locked.reference]
                ),
            )

        self.refresh_from_db()
        return attempt

    def verify_resolution(self, actor, outcome, comment="", *, attempt_id):
        """Record the owning Requester's decision and derive final/reopen state."""
        if not self.pk:
            raise ValidationError("Save the Work Order before verification.")
        with transaction.atomic(using=router.db_for_write(type(self), instance=self)):
            locked = (
                type(self)
                .objects.select_for_update(of=("self",))
                .select_related(
                    "maintenance_request",
                    "maintenance_request__requester",
                    "maintenance_request__asset",
                    "assigned_technician",
                    "resolution_submitted_by",
                )
                .get(pk=self.pk)
            )
            if locked.status != self.Status.VERIFICATION_PENDING:
                raise ValidationError(
                    "Only Verification Pending work can be verified."
                )
            attempt = (
                locked.resolution_attempts.select_related("submitted_by")
                .order_by("-attempt_number")
                .first()
            )
            if not attempt or attempt.pk != attempt_id:
                raise ValidationError("This repair attempt is no longer current. Review the latest evidence.")
            if WorkOrderVerification.objects.filter(
                resolution_attempt=attempt
            ).exists():
                raise ValidationError("No unverified resolution attempt is pending.")
            if (
                not actor
                or not actor.is_authenticated
                or not actor.is_active
                or actor.software_role != User.SoftwareRole.REQUESTER
                or not User.objects.filter(pk=actor.pk, is_active=True, software_role=User.SoftwareRole.REQUESTER).exists()
                or actor.pk != locked.maintenance_request.requester_id
            ):
                raise ValidationError(
                    "Only the originating Requester may verify this resolution."
                )
            if actor.pk in {
                locked.assigned_technician_id,
                attempt.submitted_by_id,
                locked.resolution_submitted_by_id,
            }:
                raise ValidationError("A Technician cannot verify their own resolution.")

            outcome = (outcome or "").strip()
            comment = (comment or "").strip()
            if outcome not in WorkOrderVerification.Outcome.values:
                raise ValidationError("Choose Fixed or Not Fixed.")
            if outcome == WorkOrderVerification.Outcome.NOT_FIXED and not comment:
                raise ValidationError("Meaningful feedback is required for Not Fixed.")

            verification = WorkOrderVerification(
                work_order=locked,
                resolution_attempt=attempt,
                verifier=actor,
                outcome=outcome,
                comment=comment,
                verification_method=WorkOrderVerification.Method.REQUESTER,
                verified_at=timezone.now(),
            )

            verification.save(from_transition=True)

            asset_id = locked.maintenance_request.asset_id
            if outcome == WorkOrderVerification.Outcome.FIXED:
                if asset_id:
                    asset = Asset.objects.select_for_update().get(pk=asset_id)
                    if asset.is_active and asset.status != Asset.Status.RETIRED:
                        other_repairs = type(self).objects.filter(
                            maintenance_request__asset_id=asset_id,
                        ).exclude(pk=locked.pk).exclude(status__in=(self.Status.CLOSED, self.Status.OPEN))
                        asset.status = (
                            Asset.Status.UNDER_MAINTENANCE if other_repairs.exists()
                            else Asset.Status.OPERATIONAL
                        )
                        asset.save(update_fields=("status", "updated_at"))
                locked.status = self.Status.CLOSED
            else:
                if asset_id:
                    asset = Asset.objects.select_for_update().get(pk=asset_id)
                    if not asset.is_active or asset.status == Asset.Status.RETIRED:
                        raise ValidationError(
                            "The linked Asset cannot remain in active maintenance."
                        )
                    asset.status = Asset.Status.UNDER_MAINTENANCE
                    asset.save(update_fields=("status", "updated_at"))
                locked.status = self.Status.REOPENED
                locked.reopen_count += 1
                locked.reopened_at = verification.verified_at

            locked._allow_workflow_transition = True
            locked.save()
            event_type = (
                WorkOrderEvent.EventType.CLOSED
                if outcome == WorkOrderVerification.Outcome.FIXED
                else WorkOrderEvent.EventType.REOPENED
            )
            WorkOrderEvent.objects.create(
                work_order=locked,
                event_type=event_type,
                from_status=self.Status.VERIFICATION_PENDING,
                to_status=locked.status,
                actor=actor,
                note=(
                    "Requester verified the repair as Fixed."
                    if outcome == WorkOrderVerification.Outcome.FIXED
                    else comment
                ),
                occurred_at=verification.verified_at,
            )
            if locked.assigned_technician_id:
                Notification.objects.create(
                    recipient=locked.assigned_technician,
                    event_type=(
                        Notification.EventType.WORK_CLOSED
                        if outcome == WorkOrderVerification.Outcome.FIXED
                        else Notification.EventType.WORK_REOPENED
                    ),
                    title=(
                        "Work Order verified and closed"
                        if outcome == WorkOrderVerification.Outcome.FIXED
                        else "Work Order reopened"
                    ),
                    message=(
                        f"WO-{locked.reference} was verified Fixed."
                        if outcome == WorkOrderVerification.Outcome.FIXED
                        else f"WO-{locked.reference} was marked Not Fixed and requires more work."
                    ),
                    target_path=locked.get_absolute_url(),
                )

        self.refresh_from_db()
        return verification


class WorkOrderEvent(models.Model):
    """Append-only actor/status history supplementing immutable repair records."""

    class EventType(models.TextChoices):
        CREATED = "created", "Created"
        ASSIGNED = "assigned", "Assigned"
        STARTED = "started", "Started"
        HELD = "held", "Placed On Hold"
        RESUMED = "resumed", "Resumed"
        RESOLUTION_SUBMITTED = "resolution_submitted", "Resolution Submitted"
        CLOSED = "closed", "Closed"
        REOPENED = "reopened", "Reopened"

    work_order = models.ForeignKey(
        WorkOrder,
        on_delete=models.PROTECT,
        related_name="events",
    )
    event_type = models.CharField(max_length=24, choices=EventType.choices)
    from_status = models.CharField(
        max_length=20,
        choices=WorkOrder.Status.choices,
        blank=True,
    )
    to_status = models.CharField(max_length=20, choices=WorkOrder.Status.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="work_order_events_recorded",
        editable=False,
    )
    note = models.TextField(blank=True, editable=False)
    occurred_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ("occurred_at", "pk")
        indexes = [models.Index(fields=("work_order", "occurred_at"))]
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    event_type__in=(
                        "created",
                        "assigned",
                        "started",
                        "held",
                        "resumed",
                        "resolution_submitted",
                        "closed",
                        "reopened",
                    )
                ),
                name="maintenance_work_order_event_valid_type",
            )
        ]

    def __str__(self):
        return f"{self.get_event_type_display()} — WO-{self.work_order.reference}"

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Work Order events are immutable.")
        self.note = self.note.strip()
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Work Order events are retained for accountability.")


class WorkOrderResolutionAttempt(models.Model):
    """Immutable WorkOrder-local snapshot for one submitted repair attempt."""

    work_order = models.ForeignKey(
        WorkOrder,
        on_delete=models.PROTECT,
        related_name="resolution_attempts",
    )
    attempt_number = models.PositiveIntegerField(editable=False)
    diagnosis_snapshot = models.TextField(blank=True, editable=False)
    repair_action_snapshot = models.TextField(blank=True, editable=False)
    materials_used_snapshot = models.TextField(blank=True, editable=False)
    resolution_summary = models.TextField(editable=False)
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="work_order_resolution_attempts",
        editable=False,
    )
    submitted_at = models.DateTimeField(editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("work_order", "attempt_number")
        constraints = [
            models.UniqueConstraint(
                fields=("work_order", "attempt_number"),
                name="maintenance_unique_resolution_attempt_number",
            ),
            models.CheckConstraint(
                condition=Q(attempt_number__gt=0),
                name="maintenance_resolution_attempt_positive_number",
            ),
        ]

    def __str__(self):
        return f"WO-{self.work_order.reference} attempt {self.attempt_number}"

    def clean(self):
        super().clean()
        self.diagnosis_snapshot = self.diagnosis_snapshot.strip()
        self.repair_action_snapshot = self.repair_action_snapshot.strip()
        self.materials_used_snapshot = self.materials_used_snapshot.strip()
        self.resolution_summary = self.resolution_summary.strip()
        if not self.resolution_summary:
            raise ValidationError(
                {"resolution_summary": "A meaningful resolution summary is required."}
            )
        if self.work_order_id and self.submitted_by_id:
            WorkOrder._validate_technician_actor(self.submitted_by, self.work_order)

    def save(self, *args, from_transition=False, **kwargs):
        if not from_transition:
            raise ValidationError("Use the Work Order transition to record this decision or attempt.")
        if self.pk:
            raise ValidationError("Resolution attempts are immutable.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Resolution attempts are retained for accountability.")


class WorkOrderVerification(models.Model):
    """Immutable accepted verification decision for one resolution attempt."""

    class Outcome(models.TextChoices):
        FIXED = "fixed", "Fixed"
        NOT_FIXED = "not_fixed", "Not Fixed"

    class Method(models.TextChoices):
        REQUESTER = "requester", "Requester"
        AUTHORIZED_FALLBACK = "authorized_fallback", "Authorized Fallback"

    work_order = models.ForeignKey(
        WorkOrder,
        on_delete=models.PROTECT,
        related_name="verifications",
    )
    resolution_attempt = models.OneToOneField(
        WorkOrderResolutionAttempt,
        on_delete=models.PROTECT,
        related_name="verification",
    )
    verifier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="work_order_verifications",
        editable=False,
    )
    outcome = models.CharField(max_length=12, choices=Outcome.choices, editable=False)
    comment = models.TextField(blank=True, editable=False)
    verification_method = models.CharField(
        max_length=24,
        choices=Method.choices,
        editable=False,
    )
    fallback_reason = models.TextField(blank=True, editable=False)
    verified_at = models.DateTimeField(editable=False)

    class Meta:
        ordering = ("verified_at", "pk")
        constraints = [
            models.CheckConstraint(
                condition=Q(outcome__in=("fixed", "not_fixed")),
                name="maintenance_verification_valid_outcome",
            ),
            models.CheckConstraint(
                condition=Q(
                    verification_method__in=("requester", "authorized_fallback")
                ),
                name="maintenance_verification_valid_method",
            ),
        ]

    def __str__(self):
        return f"{self.get_outcome_display()} for {self.resolution_attempt}"

    def clean(self):
        super().clean()
        self.comment = self.comment.strip()
        self.fallback_reason = self.fallback_reason.strip()
        errors = {}
        if (
            self.work_order_id
            and self.resolution_attempt_id
            and self.resolution_attempt.work_order_id != self.work_order_id
        ):
            errors["resolution_attempt"] = (
                "Verification attempt must belong to the same Work Order."
            )
        if self.outcome == self.Outcome.NOT_FIXED and not self.comment:
            errors["comment"] = "Meaningful feedback is required for Not Fixed."
        if self.verification_method == self.Method.REQUESTER:
            if self.fallback_reason:
                errors["fallback_reason"] = (
                    "Requester verification cannot contain a fallback reason."
                )
            if (
                self.verifier_id
                and self.work_order_id
                and self.verifier_id != self.work_order.maintenance_request.requester_id
            ):
                errors["verifier"] = "Requester verification requires the owner."
        else:
            errors["verification_method"] = (
                "Authorized fallback verification is not enabled by the current SRS."
            )
            if not self.fallback_reason:
                errors["fallback_reason"] = (
                    "Authorized fallback verification requires a reason."
                )
        if self.verifier_id and self.resolution_attempt_id and self.verifier_id in {
            self.work_order.assigned_technician_id,
            self.resolution_attempt.submitted_by_id,
        }:
            errors["verifier"] = "A Technician cannot verify their own resolution."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, from_transition=False, **kwargs):
        if not from_transition:
            raise ValidationError("Use the Work Order transition to record this decision or attempt.")
        if self.pk:
            raise ValidationError("Verification records are immutable.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Verification records are retained for accountability.")


class WorkOrderMaintenanceNote(models.Model):
    """Append-only Technician progress note for an active Work Order."""

    work_order = models.ForeignKey(
        WorkOrder,
        on_delete=models.PROTECT,
        related_name="maintenance_notes",
    )
    technician = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="work_order_maintenance_notes",
        editable=False,
    )
    note = models.TextField(validators=[MinLengthValidator(2)])
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "pk")

    def __str__(self):
        return f"Progress note for WO-{self.work_order.reference}"

    def clean(self):
        super().clean()
        self.note = self.note.strip()
        if not self.note:
            raise ValidationError({"note": "A meaningful progress note is required."})
        if self.work_order_id and self.technician_id:
            WorkOrder._validate_technician_actor(self.technician, self.work_order)
            if self.work_order.status != WorkOrder.Status.IN_PROGRESS:
                raise ValidationError(
                    {"work_order": "Progress notes require In Progress work."}
                )

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Maintenance progress notes are append-only.")
        alias = router.db_for_write(type(self), instance=self)
        with transaction.atomic(using=alias):
            self.work_order = WorkOrder.objects.using(alias).select_for_update().get(pk=self.work_order_id)
            self.full_clean()
            return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Maintenance progress notes are retained for accountability.")


def resolution_evidence_upload_to(instance, filename):
    """Generate a safe Work Order evidence name without trusting the client path."""
    extension = Path(filename).suffix.lower()
    return (
        f"maintenance/work-order-evidence/"
        f"{instance.resolution_attempt.work_order.reference}/"
        f"{uuid.uuid4().hex}{extension}"
    )


class WorkOrderResolutionEvidence(models.Model):
    """Protected SRS-required Technician image evidence for resolution."""

    resolution_attempt = models.ForeignKey(
        WorkOrderResolutionAttempt,
        on_delete=models.PROTECT,
        related_name="evidence",
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="work_order_resolution_evidence",
        editable=False,
    )
    image_bytes = models.BinaryField(null=True, editable=False)
    file = evidence_file_field(
        "maintenance:work-order-evidence-view",
        upload_to=resolution_evidence_upload_to,
        validators=[
            FileExtensionValidator(
                allowed_extensions=settings.MAINTENANCE_EVIDENCE_ALLOWED_EXTENSIONS
            )
        ],
    )
    caption = models.CharField(max_length=160, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("uploaded_at", "pk")

    def __str__(self):
        return f"Resolution evidence for {self.resolution_attempt}"

    def clean(self):
        super().clean()
        self.caption = self.caption.strip()
        if self.resolution_attempt_id and self.uploaded_by_id:
            work_order = self.resolution_attempt.work_order
            WorkOrder._validate_technician_actor(self.uploaded_by, work_order)
            if work_order.status != WorkOrder.Status.IN_PROGRESS:
                raise ValidationError(
                    {"resolution_attempt": "Evidence requires In Progress work."}
                )

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Resolution evidence is retained for accountability.")
        retain_upload(self)
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Resolution evidence is retained for accountability.")


class PreventiveMaintenancePlan(models.Model):
    """Basic configured PM schedule without background generation or WorkOrders."""

    title = models.CharField(max_length=160)
    facility = models.ForeignKey(
        Facility,
        on_delete=models.PROTECT,
        related_name="preventive_maintenance_plans",
    )
    asset = models.ForeignKey(
        Asset,
        on_delete=models.PROTECT,
        blank=True,
        null=True,
        related_name="preventive_maintenance_plans",
    )
    category = models.ForeignKey(
        MaintenanceCategory,
        on_delete=models.PROTECT,
        related_name="preventive_maintenance_plans",
    )
    instructions = models.TextField()
    interval_days = models.PositiveIntegerField(verbose_name="frequency (days)")
    next_due_at = models.DateTimeField()
    assigned_technician = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        blank=True,
        null=True,
        related_name="preventive_maintenance_plans_assigned",
    )
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="preventive_maintenance_plans_created",
        editable=False,
    )
    last_completed_at = models.DateTimeField(blank=True, null=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("next_due_at", "title", "pk")
        constraints = [
            models.CheckConstraint(
                condition=Q(interval_days__gt=0),
                name="maintenance_pm_plan_positive_interval",
            ),
            models.CheckConstraint(
                condition=Q(is_active=False) | Q(assigned_technician__isnull=False),
                name="maintenance_active_pm_plan_has_technician",
            ),
        ]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("maintenance:pm-detail", kwargs={"pk": self.pk})

    @property
    def is_due(self):
        return self.is_active and self.next_due_at <= timezone.now()

    @property
    def is_overdue(self):
        return self.is_active and self.next_due_at < timezone.now()

    def clean(self):
        super().clean()
        self.title = self.title.strip()
        self.instructions = self.instructions.strip()
        errors = {}
        if not self.title:
            errors["title"] = "A meaningful PM title is required."
        if not self.instructions:
            errors["instructions"] = "Maintenance instructions are required."
        if self.is_active and self.facility_id and not self.facility.is_active:
            errors["facility"] = "An active PM plan requires an active Facility."
        if self.asset_id:
            if self.facility_id and self.asset.facility_id != self.facility_id:
                errors["asset"] = "The selected Asset does not belong to this Facility."
            if self.is_active and (
                not self.asset.is_active or self.asset.status == Asset.Status.RETIRED
            ):
                errors["asset"] = "An active PM plan requires an active, non-retired Asset."
        if self.is_active and self.category_id and not self.category.is_active:
            errors["category"] = "An active PM plan requires an active category."
        if self.is_active and not self.assigned_technician_id:
            errors["assigned_technician"] = (
                "An active PM plan requires an assigned Technician."
            )
        elif self.is_active and self.assigned_technician_id:
            from .permissions import technicians_eligible_for_facility

            if not technicians_eligible_for_facility(self.facility).filter(
                pk=self.assigned_technician_id
            ).exists():
                errors["assigned_technician"] = (
                    "Assigned Technician requires current exact-Facility authorization."
                )
        if self._state.adding and self.created_by_id and self.facility_id:
            from .permissions import can_manage_preventive_maintenance

            if not can_manage_preventive_maintenance(self.created_by, self.facility):
                errors["created_by"] = (
                    "Creator is not authorized to manage PM for this Facility."
                )
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("PM plans are retained; deactivate the plan instead.")

    def complete(self, actor, note=""):
        if not self.pk:
            raise ValidationError("Save the PM plan before completion.")
        with transaction.atomic(using=router.db_for_write(type(self), instance=self)):
            locked = type(self).objects.select_for_update(of=("self",)).select_related(
                "facility", "asset", "category", "assigned_technician"
            ).get(pk=self.pk)
            from .permissions import can_complete_preventive_maintenance

            if not can_complete_preventive_maintenance(actor, locked):
                raise ValidationError(
                    "Only the assigned, currently authorized Technician may complete this PM."
                )
            if not locked.is_active:
                raise ValidationError("Only an active PM plan can be completed.")
            completed_at = timezone.now()
            if locked.next_due_at > completed_at:
                raise ValidationError("This PM occurrence is not due yet.")
            previous_due_at = locked.next_due_at
            resulting_next_due_at = completed_at + timedelta(
                days=locked.interval_days
            )
            completion = PreventiveMaintenanceCompletion.objects.create(
                preventive_maintenance_plan=locked,
                completed_by=actor,
                completed_at=completed_at,
                note=(note or "").strip(),
                previous_due_at=previous_due_at,
                resulting_next_due_at=resulting_next_due_at,
            )
            locked.next_due_at = resulting_next_due_at
            locked.last_completed_at = completed_at
            locked.save(update_fields=("next_due_at", "last_completed_at", "updated_at"))
        self.refresh_from_db()
        return completion


class PreventiveMaintenanceCompletion(models.Model):
    """Immutable occurrence history for completed assigned PM work."""

    preventive_maintenance_plan = models.ForeignKey(
        PreventiveMaintenancePlan,
        on_delete=models.PROTECT,
        related_name="completions",
    )
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="preventive_maintenance_completions",
        editable=False,
    )
    completed_at = models.DateTimeField(editable=False)
    note = models.TextField(blank=True, editable=False)
    previous_due_at = models.DateTimeField(editable=False)
    resulting_next_due_at = models.DateTimeField(editable=False)

    class Meta:
        ordering = ("completed_at", "pk")
        constraints = [
            models.UniqueConstraint(
                fields=("preventive_maintenance_plan", "previous_due_at"),
                name="maintenance_unique_pm_completion_occurrence",
            ),
            models.CheckConstraint(
                condition=Q(resulting_next_due_at__gt=F("previous_due_at")),
                name="maintenance_pm_completion_advances_due",
            ),
        ]

    def __str__(self):
        return f"Completion for {self.preventive_maintenance_plan} at {self.completed_at}"

    def clean(self):
        super().clean()
        self.note = self.note.strip()
        errors = {}
        if self.preventive_maintenance_plan_id and self.completed_by_id:
            from .permissions import can_complete_preventive_maintenance

            if not can_complete_preventive_maintenance(
                self.completed_by, self.preventive_maintenance_plan
            ):
                errors["completed_by"] = (
                    "Completion requires the assigned, currently authorized Technician."
                )
        if (
            self.previous_due_at
            and self.resulting_next_due_at
            and self.resulting_next_due_at <= self.previous_due_at
        ):
            errors["resulting_next_due_at"] = "Completion must advance the due date."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("PM completion records are immutable.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("PM completion records are retained for accountability.")


def request_evidence_upload_to(instance, filename):
    """Discard the client filename and preserve only its validated extension."""
    extension = Path(filename).suffix.lower()
    return (
        f"maintenance/request-evidence/{instance.maintenance_request.reference}/"
        f"{uuid.uuid4().hex}{extension}"
    )


class MaintenanceRequestAttachment(models.Model):
    """Requester-supplied image evidence protected by parent request access."""

    maintenance_request = models.ForeignKey(
        MaintenanceRequest,
        on_delete=models.CASCADE,
        related_name="attachments",
    )
    image_bytes = models.BinaryField(null=True, editable=False)
    file = evidence_file_field(
        "maintenance:attachment-view",
        upload_to=request_evidence_upload_to,
        validators=[
            FileExtensionValidator(
                allowed_extensions=settings.MAINTENANCE_EVIDENCE_ALLOWED_EXTENSIONS
            )
        ],
    )
    uploader = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="maintenance_request_attachments",
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["uploaded_at", "pk"]

    def __str__(self):
        return f"Evidence for MR-{self.maintenance_request.reference}"

    def clean(self):
        super().clean()
        if (
            self.uploader_id
            and self.maintenance_request_id
            and self.uploader_id != self.maintenance_request.requester_id
        ):
            raise ValidationError(
                {"uploader": "Request evidence must be uploaded by its Requester."}
            )

    def save(self, *args, **kwargs):
        retain_upload(self)
        self.full_clean()
        return super().save(*args, **kwargs)


class Notification(models.Model):
    """Minimal in-app notification with a server-owned safe relative target."""

    class EventType(models.TextChoices):
        REQUEST_APPROVED = "request_approved", "Request Approved"
        REQUEST_REJECTED = "request_rejected", "Request Rejected"
        WORK_ASSIGNED = "work_assigned", "Work Assigned"
        RESOLUTION_SUBMITTED = "resolution_submitted", "Resolution Submitted"
        WORK_CLOSED = "work_closed", "Work Closed"
        WORK_REOPENED = "work_reopened", "Work Reopened"

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="campuscare_notifications",
        editable=False,
    )
    event_type = models.CharField(max_length=24, choices=EventType.choices)
    title = models.CharField(max_length=160, editable=False)
    message = models.CharField(max_length=320, editable=False)
    target_path = models.CharField(max_length=255, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, editable=False)
    read_at = models.DateTimeField(blank=True, null=True, editable=False)

    class Meta:
        ordering = ("-created_at", "-pk")
        indexes = [models.Index(fields=("recipient", "read_at", "created_at"))]

    def __str__(self):
        return f"{self.title} → {self.recipient}"

    @property
    def is_read(self):
        return self.read_at is not None

    def clean(self):
        super().clean()
        self.title = self.title.strip()
        self.message = self.message.strip()
        self.target_path = self.target_path.strip()
        errors = {}
        if not self.title:
            errors["title"] = "A notification title is required."
        if not self.message:
            errors["message"] = "A notification message is required."
        if not self.target_path.startswith("/") or self.target_path.startswith("//"):
            errors["target_path"] = "Notification targets must be safe local paths."
        if self.read_at and self.created_at and self.read_at < self.created_at:
            errors["read_at"] = "A notification cannot be read before it was created."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        allow_read_transition = getattr(self, "_allow_read_transition", False)
        if self.pk and not allow_read_transition:
            raise ValidationError("Notification content and ownership are immutable.")
        try:
            self.full_clean()
            return super().save(*args, **kwargs)
        finally:
            self._allow_read_transition = False

    def mark_read(self, at=None):
        if self.read_at is None:
            self.read_at = at or timezone.now()
            self._allow_read_transition = True
            self.save(update_fields=("read_at",))
