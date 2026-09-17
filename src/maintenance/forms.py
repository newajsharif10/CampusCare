"""Safe request-submission, review, and category forms."""

from pathlib import Path

from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.utils import timezone

from accounts.models import User
from facilities.models import Asset, Facility
from facilities.permissions import assets_visible_to, facilities_visible_to

from .models import (
    MaintenanceCategory,
    MaintenanceRequest,
    PreventiveMaintenancePlan,
    WorkOrder,
    WorkOrderVerification,
)
from .permissions import (
    technicians_eligible_for_facility,
    technicians_eligible_for_work_order,
)


class BootstrapFormMixin:
    def apply_bootstrap_classes(self):
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            elif isinstance(field.widget, forms.Select):
                field.widget.attrs["class"] = "form-select"
            else:
                field.widget.attrs["class"] = "form-control"


def validate_evidence_image(evidence):
    """Apply the shared CampusCare size, MIME, extension, and signature policy."""
    if evidence.size > settings.MAINTENANCE_EVIDENCE_MAX_BYTES:
        raise ValidationError("The image exceeds the configured upload-size limit.")

    allowed_mimes = set(settings.MAINTENANCE_EVIDENCE_ALLOWED_MIME_TYPES)
    if evidence.content_type not in allowed_mimes:
        raise ValidationError("Upload a JPG, PNG, or WebP image.")

    header = evidence.read(16)
    evidence.seek(0)
    extension = Path(evidence.name).suffix.lower()
    signatures = {
        ".jpg": header.startswith(b"\xff\xd8\xff"),
        ".jpeg": header.startswith(b"\xff\xd8\xff"),
        ".png": header.startswith(b"\x89PNG\r\n\x1a\n"),
        ".webp": header.startswith(b"RIFF") and header[8:12] == b"WEBP",
    }
    if not signatures.get(extension, False):
        raise ValidationError("The uploaded content is not a valid supported image.")
    return evidence


class MaintenanceRequestForm(BootstrapFormMixin, forms.ModelForm):
    evidence = forms.FileField(
        required=False,
        help_text="Optional JPG, PNG, or WebP image; maximum 5 MB.",
        validators=[
            FileExtensionValidator(
                allowed_extensions=settings.MAINTENANCE_EVIDENCE_ALLOWED_EXTENSIONS
            )
        ],
    )
    confirm_duplicate = forms.BooleanField(
        required=False,
        label="Submit anyway if an active request already exists for this Asset",
        help_text="Leave unchecked unless the form warns you about a possible duplicate.",
    )

    class Meta:
        model = MaintenanceRequest
        fields = (
            "facility",
            "asset",
            "category",
            "requester_urgency",
            "title",
            "description",
        )
        widgets = {"description": forms.Textarea(attrs={"rows": 5})}

    def __init__(self, *args, user, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        self.fields["facility"].queryset = facilities_visible_to(user).filter(
            is_active=True
        )
        self.fields["asset"].queryset = assets_visible_to(user).select_related(
            "facility", "category"
        )
        self.fields["category"].queryset = MaintenanceCategory.objects.filter(
            is_active=True
        )
        self.fields["asset"].required = False
        self.apply_bootstrap_classes()

    def clean_evidence(self):
        evidence = self.cleaned_data.get("evidence")
        if not evidence:
            return evidence
        return validate_evidence_image(evidence)

    def clean(self):
        cleaned_data = super().clean()
        facility = cleaned_data.get("facility")
        asset = cleaned_data.get("asset")
        if asset and facility and asset.facility_id != facility.pk:
            self.add_error(
                "asset",
                "The selected Asset does not belong to the selected Facility.",
            )
        if asset and not cleaned_data.get("confirm_duplicate"):
            duplicate_exists = MaintenanceRequest.objects.filter(
                asset=asset,
                status__in=MaintenanceRequest.ACTIVE_ASSET_REQUEST_STATUSES,
            ).exists()
            if duplicate_exists:
                raise ValidationError(
                    "This Asset already has an active Maintenance Request. "
                    "Review it first, or select the confirmation checkbox to submit anyway."
                )
        return cleaned_data


class RejectMaintenanceRequestForm(BootstrapFormMixin, forms.Form):
    rejection_reason = forms.CharField(
        label="Rejection reason",
        strip=True,
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_bootstrap_classes()


class MaintenanceCategoryForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = MaintenanceCategory
        fields = ("code", "name", "description")
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_bootstrap_classes()


class WorkOrderCreateForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = WorkOrder
        fields = ("priority", "due_at")
        widgets = {
            "due_at": forms.DateTimeInput(
                attrs={"type": "datetime-local"},
                format="%Y-%m-%dT%H:%M",
            )
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["due_at"].input_formats = ("%Y-%m-%dT%H:%M",)
        self.fields["priority"].help_text = (
            "Official operational priority; choose it independently of requester urgency."
        )
        self.apply_bootstrap_classes()

    def clean_due_at(self):
        due_at = self.cleaned_data.get("due_at")
        if due_at and due_at <= timezone.now():
            raise ValidationError("Due date and time must be in the future.")
        return due_at


class WorkOrderAssignmentForm(BootstrapFormMixin, forms.Form):
    technician = forms.ModelChoiceField(queryset=User.objects.none())

    def __init__(self, *args, work_order, **kwargs):
        self.work_order = work_order
        super().__init__(*args, **kwargs)
        self.fields["technician"].queryset = technicians_eligible_for_work_order(
            work_order
        ).order_by("username")
        self.apply_bootstrap_classes()


class WorkOrderDetailsForm(BootstrapFormMixin, forms.Form):
    diagnosis = forms.CharField(
        strip=True,
        widget=forms.Textarea(attrs={"rows": 4}),
    )
    repair_action = forms.CharField(
        label="Repair action / work performed",
        strip=True,
        widget=forms.Textarea(attrs={"rows": 4}),
    )
    materials_used_note = forms.CharField(
        label="Materials used (if relevant)",
        required=False,
        strip=True,
        widget=forms.Textarea(attrs={"rows": 2}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_bootstrap_classes()


class WorkOrderMaintenanceNoteForm(BootstrapFormMixin, forms.Form):
    note = forms.CharField(
        label="Progress note",
        strip=True,
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_bootstrap_classes()


class WorkOrderHoldForm(BootstrapFormMixin, forms.Form):
    hold_reason = forms.CharField(
        label="On Hold reason",
        strip=True,
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_bootstrap_classes()


class WorkOrderResolutionForm(BootstrapFormMixin, forms.Form):
    resolution_summary = forms.CharField(
        strip=True,
        widget=forms.Textarea(attrs={"rows": 4}),
    )
    evidence = forms.FileField(
        required=True,
        help_text="Required by the SRS: JPG, PNG, or WebP image; maximum 5 MB.",
        validators=[
            FileExtensionValidator(
                allowed_extensions=settings.MAINTENANCE_EVIDENCE_ALLOWED_EXTENSIONS
            )
        ],
    )
    caption = forms.CharField(required=False, max_length=160, strip=True)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_bootstrap_classes()

    def clean_evidence(self):
        return validate_evidence_image(self.cleaned_data["evidence"])


class WorkOrderVerificationForm(BootstrapFormMixin, forms.Form):
    outcome = forms.ChoiceField(choices=WorkOrderVerification.Outcome.choices)
    comment = forms.CharField(
        label="Feedback",
        required=False,
        strip=True,
        widget=forms.Textarea(attrs={"rows": 4}),
        help_text="Required when the issue is Not Fixed.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_bootstrap_classes()

    def clean(self):
        cleaned_data = super().clean()
        if (
            cleaned_data.get("outcome") == WorkOrderVerification.Outcome.NOT_FIXED
            and not cleaned_data.get("comment")
        ):
            self.add_error("comment", "Meaningful feedback is required for Not Fixed.")
        return cleaned_data


class PreventiveMaintenancePlanForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = PreventiveMaintenancePlan
        fields = (
            "title",
            "facility",
            "asset",
            "category",
            "instructions",
            "interval_days",
            "next_due_at",
            "assigned_technician",
            "is_active",
        )
        widgets = {
            "instructions": forms.Textarea(attrs={"rows": 4}),
            "next_due_at": forms.DateTimeInput(
                attrs={"type": "datetime-local"},
                format="%Y-%m-%dT%H:%M",
            ),
        }

    def __init__(self, *args, user, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        self.fields["next_due_at"].input_formats = ("%Y-%m-%dT%H:%M",)
        self.fields["facility"].queryset = facilities_visible_to(user).filter(
            is_active=True
        )
        self.fields["asset"].queryset = assets_visible_to(user).filter(
            is_active=True
        ).exclude(status=Asset.Status.RETIRED)

        facility = None
        facility_id = self.data.get("facility") if self.is_bound else None
        if facility_id and str(facility_id).isdigit():
            facility = self.fields["facility"].queryset.filter(pk=facility_id).first()
        elif self.instance and self.instance.pk:
            facility = self.instance.facility
        self.fields["assigned_technician"].queryset = (
            technicians_eligible_for_facility(facility).order_by("username")
            if facility
            else User.objects.none()
        )
        self.apply_bootstrap_classes()

    def clean(self):
        cleaned_data = super().clean()
        facility = cleaned_data.get("facility")
        asset = cleaned_data.get("asset")
        if facility and asset and asset.facility_id != facility.pk:
            self.add_error("asset", "The selected Asset does not belong to this Facility.")
        return cleaned_data


class PreventiveMaintenanceCompletionForm(BootstrapFormMixin, forms.Form):
    note = forms.CharField(
        required=False,
        strip=True,
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_bootstrap_classes()
