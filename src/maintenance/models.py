"""Maintenance Request records and their v0.4 review workflow."""

import uuid
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MinLengthValidator, RegexValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from facilities.models import Asset, Facility


category_code_validator = RegexValidator(
    regex=r"^[A-Za-z0-9][A-Za-z0-9._-]*$",
    message="Use letters, numbers, dots, hyphens, or underscores only.",
)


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

    @staticmethod
    def _validate_reviewer(actor):
        if (
            not actor
            or not actor.is_authenticated
            or actor.software_role != User.SoftwareRole.FACILITY_COORDINATOR
        ):
            raise ValidationError("Only a Facility Coordinator may perform this action.")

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

    def approve(self, actor):
        self._validate_reviewer(actor)
        if self.status != self.Status.UNDER_REVIEW:
            raise ValidationError("Only an Under Review request can be approved.")
        self.status = self.Status.APPROVED
        self.reviewed_by = actor
        self.reviewed_at = timezone.now()
        self.rejection_reason = ""
        self._allow_status_transition = True
        self.save()

    def reject(self, actor, reason):
        self._validate_reviewer(actor)
        reason = (reason or "").strip()
        if self.status != self.Status.UNDER_REVIEW:
            raise ValidationError("Only an Under Review request can be rejected.")
        if not reason:
            raise ValidationError("A rejection reason is required.")
        self.status = self.Status.REJECTED
        self.reviewed_by = actor
        self.reviewed_at = timezone.now()
        self.rejection_reason = reason
        self._allow_status_transition = True
        self.save()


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
    file = models.FileField(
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
        self.full_clean()
        return super().save(*args, **kwargs)
