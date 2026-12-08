"""Administrator forms for Facility and Asset master data."""

from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q

from accounts.models import ResponsibilityScope

from .models import Asset, AssetCategory, Facility, FacilityScopeBinding


class BootstrapModelForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        labels = {"asset_code": "Equipment ID", "facility": "Location", "facility_type": "Location type",
                  "parent": "Parent location", "category": "Equipment category", "status": "Condition"}
        for name, field in self.fields.items():
            if name in labels:
                field.label = labels[name]
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            elif isinstance(field.widget, forms.Select):
                field.widget.attrs["class"] = "form-select"
            else:
                field.widget.attrs["class"] = "form-control"


class FacilityForm(BootstrapModelForm):
    class Meta:
        model = Facility
        fields = (
            "code",
            "name",
            "facility_type",
            "parent",
            "description",
            "location_notes",
        )
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        parents = Facility.objects.active()
        if self.instance.pk:
            parents = parents.exclude(pk=self.instance.pk)
            if self.instance.parent_id:
                parents = Facility.objects.filter(
                    Q(is_active=True) | Q(pk=self.instance.parent_id)
                ).exclude(pk=self.instance.pk)
        self.fields["parent"].queryset = parents.order_by("name")

    def clean(self):
        data = super().clean()
        name = data.get("name")
        # Locations in different buildings can legitimately share a room name.
        if name and Facility.objects.filter(name__iexact=name, parent=data.get("parent")).exclude(pk=self.instance.pk).exists():
            self.add_error("name", "A location with this name already exists under the same parent.")
        return data


class AssetCategoryForm(BootstrapModelForm):
    class Meta:
        model = AssetCategory
        fields = ("code", "name", "description")
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}


class AssetForm(BootstrapModelForm):
    class Meta:
        model = Asset
        fields = (
            "asset_code",
            "name",
            "category",
            "facility",
            "description",
            "manufacturer",
            "model_number",
            "serial_number",
            "installed_on",
            "status",
        )
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "installed_on": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        category_filter = Q(is_active=True)
        facility_filter = Q(is_active=True)
        if self.instance.pk:
            category_filter |= Q(pk=self.instance.category_id)
            facility_filter |= Q(pk=self.instance.facility_id)
        self.fields["category"].queryset = AssetCategory.objects.filter(
            category_filter
        ).order_by("name")
        self.fields["facility"].queryset = Facility.objects.filter(
            facility_filter
        ).order_by("name")

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get("status") == Asset.Status.RETIRED:
            self.instance.is_active = False
        return cleaned_data


class FacilityScopeBindingForm(BootstrapModelForm):
    class Meta:
        model = FacilityScopeBinding
        fields = ("responsibility_scope", "facility")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["responsibility_scope"].queryset = (
            ResponsibilityScope.objects.filter(
                is_active=True,
                scope_type__in=[
                    ResponsibilityScope.ScopeType.CAMPUS,
                    ResponsibilityScope.ScopeType.FACILITY,
                ],
            ).order_by("name")
        )
        self.fields["facility"].queryset = Facility.objects.active().order_by("name")

    def clean(self):
        cleaned_data = super().clean()
        scope = cleaned_data.get("responsibility_scope")
        facility = cleaned_data.get("facility")
        if scope and facility and FacilityScopeBinding.objects.filter(
            responsibility_scope=scope,
            facility=facility,
            is_active=True,
        ).exists():
            raise ValidationError("This active scope/facility binding already exists.")
        return cleaned_data
