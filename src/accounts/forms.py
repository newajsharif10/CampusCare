"""Server-validated forms for responsibility management."""

from django import forms
from django.core.exceptions import ValidationError

from .models import ResponsibilityAssignment, ResponsibilityScope, User


class DateTimeLocalInput(forms.DateTimeInput):
    input_type = "datetime-local"


class BootstrapModelForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            else:
                field.widget.attrs["class"] = "form-control"


class ResponsibilityAssignmentCreateForm(BootstrapModelForm):
    class Meta:
        model = ResponsibilityAssignment
        fields = ("user", "scope", "starts_at", "ends_at", "is_active")
        widgets = {
            "starts_at": DateTimeLocalInput(format="%Y-%m-%dT%H:%M"),
            "ends_at": DateTimeLocalInput(format="%Y-%m-%dT%H:%M"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["user"].queryset = User.objects.filter(
            is_active=True,
            software_role__in=[
                User.SoftwareRole.FACILITY_COORDINATOR,
                User.SoftwareRole.MAINTENANCE_TECHNICIAN,
            ],
        ).order_by("username")
        self.fields["scope"].queryset = ResponsibilityScope.objects.filter(
            is_active=True
        )
        self.fields["starts_at"].input_formats = ["%Y-%m-%dT%H:%M"]
        self.fields["ends_at"].input_formats = ["%Y-%m-%dT%H:%M"]

    def clean(self):
        cleaned_data = super().clean()
        user = cleaned_data.get("user")
        scope = cleaned_data.get("scope")
        is_active = cleaned_data.get("is_active")

        if user:
            self.instance.capacity = user.software_role

        if user and scope and is_active:
            duplicate = ResponsibilityAssignment.objects.filter(
                user=user,
                capacity=user.software_role,
                scope=scope,
                is_active=True,
            )
            if self.instance.pk:
                duplicate = duplicate.exclude(pk=self.instance.pk)
            if duplicate.exists():
                raise ValidationError(
                    "This user already has an active assignment for this scope."
                )

        return cleaned_data


class ResponsibilityAssignmentUpdateForm(BootstrapModelForm):
    class Meta:
        model = ResponsibilityAssignment
        fields = ("starts_at", "ends_at", "is_active")
        widgets = {
            "starts_at": DateTimeLocalInput(format="%Y-%m-%dT%H:%M"),
            "ends_at": DateTimeLocalInput(format="%Y-%m-%dT%H:%M"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["starts_at"].input_formats = ["%Y-%m-%dT%H:%M"]
        self.fields["ends_at"].input_formats = ["%Y-%m-%dT%H:%M"]
