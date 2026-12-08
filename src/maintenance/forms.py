"""Safe request-submission, review, and category forms."""

import uuid
from datetime import datetime, time, timedelta

from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.utils import timezone

from accounts.models import User
from facilities.presentation import equipment_name
from facilities.models import Asset, Facility
from facilities.permissions import assets_visible_to, facilities_visible_to, visible_location_paths

from .evidence import validate_evidence_image
from .models import (
    MaintenanceCategory,
    MaintenanceRequest,
    PreventiveMaintenancePlan,
    WorkOrder,
    WorkOrderVerification,
)
from .permissions import (
    maintenance_requests_visible_to,
    overdue_work_orders,
    technicians_eligible_for_facility,
    technicians_eligible_for_work_order,
)


class BootstrapFormMixin:
    def apply_bootstrap_classes(self):
        for field in self.fields.values():
            if isinstance(field.widget, (forms.CheckboxInput, forms.RadioSelect)):
                field.widget.attrs["class"] = "form-check-input"
            elif isinstance(field.widget, forms.Select):
                field.widget.attrs["class"] = "form-select"
            else:
                field.widget.attrs["class"] = "form-control"


class FacilityAssetSelect(forms.Select):
    def create_option(self, name, value, *args, **kwargs):
        option = super().create_option(name, value, *args, **kwargs)
        if value:
            option["attrs"]["data-facility"] = value.instance.facility_id
        return option


class MaintenanceRequestForm(BootstrapFormMixin, forms.ModelForm):
    submission_key = forms.UUIDField(initial=uuid.uuid4, widget=forms.HiddenInput)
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
        label="This is a separate issue with the same equipment",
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
        widgets = {"description": forms.Textarea(attrs={"rows": 5}), "asset": FacilityAssetSelect}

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
        location = self.fields["facility"]
        paths = visible_location_paths(location.queryset)
        location.label_from_instance = lambda facility: paths.get(facility.pk, facility.name)
        location.label = "Location"
        location.empty_label = "Choose a location"
        location.help_text = "Choose the closest listed room, lab or building."
        self.fields["category"].label = "Issue category"
        self.fields["category"].empty_label = "Choose the kind of problem"
        self.fields["category"].label_from_instance = lambda category: category.name
        self.fields["category"].help_text = ""
        self.fields["asset"].label = "Equipment (optional)"
        self.fields["asset"].help_text = "Choose an item only if it is listed here."
        self.fields["asset"].widget.attrs["aria-describedby"] = "asset-guidance"
        self.fields["asset"].required = False
        self.fields["asset"].empty_label = "General location issue or unlisted item"
        self.fields["asset"].label_from_instance = lambda item: equipment_name(item.name)
        self.fields["requester_urgency"].label = "Suggested urgency"
        self.fields["requester_urgency"].help_text = "The coordinator sets the repair priority."
        self.fields["title"].label = "Short title"
        self.fields["title"].widget.attrs["placeholder"] = "For example, water leaking under the sink"
        self.fields["description"].widget.attrs["placeholder"] = "What happened, and where did you notice it?"
        self.fields["evidence"].label = "Photo (optional)"
        self.order_fields(("facility", "asset", "category", "title", "description", "requester_urgency", "evidence", "confirm_duplicate"))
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
                "Choose equipment at the selected location.",
            )
        if asset and facility and asset.facility_id == facility.pk:
            duplicates = MaintenanceRequest.objects.filter(
                asset=asset,
                status__in=MaintenanceRequest.ACTIVE_ASSET_REQUEST_STATUSES,
            ).exclude(work_order__status=WorkOrder.Status.CLOSED)
            self.has_duplicate = duplicates.exists()
            if self.has_duplicate and not cleaned_data.get("confirm_duplicate"):
                self.visible_duplicate = maintenance_requests_visible_to(self.user).filter(
                    pk__in=duplicates.values("pk")
                ).first()
                raise ValidationError(
                    "An active issue already exists for this equipment. "
                    "If this is a separate issue, select the confirmation checkbox and submit again."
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


class ApproveAndAssignWorkOrderForm(BootstrapFormMixin, forms.Form):
    priority = forms.ChoiceField(
        choices=WorkOrder.Priority.choices,
        help_text="Official operational priority.",
    )
    due_at = forms.DateTimeField(
        widget=forms.DateTimeInput(
            attrs={"type": "datetime-local"},
            format="%Y-%m-%dT%H:%M",
        ),
        input_formats=("%Y-%m-%dT%H:%M",),
        help_text="Expected completion deadline (must be in the future).",
    )
    assigned_technician = forms.ModelChoiceField(
        queryset=User.objects.none(),
        label="Assigned Technician",
        help_text="Active technician with responsibility authorization for this facility.",
    )

    def __init__(self, *args, maintenance_request, **kwargs):
        self.maintenance_request = maintenance_request
        super().__init__(*args, **kwargs)
        self.fields["assigned_technician"].queryset = (
            technicians_eligible_for_facility(maintenance_request.facility).order_by(
                "username"
            )
        )
        self.apply_bootstrap_classes()

    def clean_due_at(self):
        due_at = self.cleaned_data.get("due_at")
        if due_at and due_at <= timezone.now():
            raise ValidationError("Due date and time must be in the future.")
        return due_at

    def clean_assigned_technician(self):
        technician = self.cleaned_data.get("assigned_technician")
        if technician:
            from .permissions import technicians_eligible_for_facility

            if not technicians_eligible_for_facility(
                self.maintenance_request.facility
            ).filter(pk=technician.pk).exists():
                raise ValidationError(
                    "The selected user is not an eligible Technician for this Facility."
                )
        return technician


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
    attempt_id = forms.IntegerField(min_value=1, widget=forms.HiddenInput)
    outcome = forms.ChoiceField(choices=((WorkOrderVerification.Outcome.FIXED, "Confirm Fixed"), (WorkOrderVerification.Outcome.NOT_FIXED, "Still Not Fixed")), widget=forms.RadioSelect)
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


class WorkOrderReportFilterForm(BootstrapFormMixin, forms.Form):
    """Controlled filters whose options derive from an authorized WorkOrder queryset."""

    STATUS_CHOICES = (("", "All statuses"),) + tuple(WorkOrder.Status.choices)
    PRIORITY_CHOICES = (("", "All priorities"),) + tuple(WorkOrder.Priority.choices)
    OVERDUE_CHOICES = (
        ("", "Any due condition"),
        ("yes", "Overdue unresolved work"),
        ("no", "Not overdue"),
    )
    SORT_CHOICES = (
        ("newest", "Newest created"),
        ("oldest", "Oldest created"),
        ("due_soonest", "Due soonest"),
        ("due_latest", "Due latest"),
        ("reference", "Reference"),
    )

    start_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    end_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    facility = forms.ModelChoiceField(
        queryset=Facility.objects.none(), required=False, empty_label="All facilities"
    )
    asset = forms.ModelChoiceField(
        queryset=Asset.objects.none(), required=False, empty_label="All assets"
    )
    category = forms.ModelChoiceField(
        queryset=MaintenanceCategory.objects.none(),
        required=False,
        empty_label="All categories",
    )
    status = forms.ChoiceField(choices=STATUS_CHOICES, required=False)
    priority = forms.ChoiceField(choices=PRIORITY_CHOICES, required=False)
    technician = forms.ModelChoiceField(
        queryset=User.objects.none(), required=False, empty_label="All technicians"
    )
    overdue = forms.ChoiceField(choices=OVERDUE_CHOICES, required=False)
    sort = forms.ChoiceField(choices=SORT_CHOICES, required=False, initial="newest")

    def __init__(self, *args, authorized_queryset, user, **kwargs):
        self.authorized_queryset = authorized_queryset
        self.user = user
        super().__init__(*args, **kwargs)
        self.fields["facility"].queryset = Facility.objects.filter(
            pk__in=authorized_queryset.values("maintenance_request__facility_id")
        ).order_by("name", "code")
        self.fields["asset"].queryset = Asset.objects.filter(
            pk__in=authorized_queryset.exclude(
                maintenance_request__asset_id__isnull=True
            ).values("maintenance_request__asset_id")
        ).order_by("asset_code")
        self.fields["category"].queryset = MaintenanceCategory.objects.filter(
            pk__in=authorized_queryset.values("maintenance_request__category_id")
        ).order_by("name", "code")
        self.fields["technician"].queryset = User.objects.filter(
            pk__in=authorized_queryset.exclude(assigned_technician_id__isnull=True).values(
                "assigned_technician_id"
            )
        ).order_by("username")
        if user.software_role == User.SoftwareRole.MAINTENANCE_TECHNICIAN:
            self.fields.pop("technician")
        self.apply_bootstrap_classes()

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get("start_date")
        end_date = cleaned_data.get("end_date")
        if start_date and end_date and start_date > end_date:
            raise ValidationError("Start date must be on or before end date.")
        return cleaned_data

    @staticmethod
    def aware_day_start(value):
        return timezone.make_aware(
            datetime.combine(value, time.min), timezone.get_current_timezone()
        )

    def apply(self, queryset):
        data = self.cleaned_data
        if data.get("start_date"):
            queryset = queryset.filter(
                created_at__gte=self.aware_day_start(data["start_date"])
            )
        if data.get("end_date"):
            queryset = queryset.filter(
                created_at__lt=self.aware_day_start(
                    data["end_date"] + timedelta(days=1)
                )
            )
        if data.get("facility"):
            queryset = queryset.filter(
                maintenance_request__facility=data["facility"]
            )
        if data.get("asset"):
            queryset = queryset.filter(maintenance_request__asset=data["asset"])
        if data.get("category"):
            queryset = queryset.filter(
                maintenance_request__category=data["category"]
            )
        if data.get("status"):
            queryset = queryset.filter(status=data["status"])
        if data.get("priority"):
            queryset = queryset.filter(priority=data["priority"])
        if data.get("technician"):
            queryset = queryset.filter(assigned_technician=data["technician"])
        if data.get("overdue") == "yes":
            queryset = overdue_work_orders(queryset)
        elif data.get("overdue") == "no":
            overdue_ids = overdue_work_orders(queryset).values("pk")
            queryset = queryset.exclude(pk__in=overdue_ids)

        ordering = {
            "newest": ("-created_at", "-pk"),
            "oldest": ("created_at", "pk"),
            "due_soonest": ("due_at", "pk"),
            "due_latest": ("-due_at", "-pk"),
            "reference": ("reference",),
        }
        return queryset.order_by(*ordering.get(data.get("sort"), ordering["newest"]))
