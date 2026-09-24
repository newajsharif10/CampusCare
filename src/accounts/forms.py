"""Server-validated forms for responsibility management."""

from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.exceptions import ValidationError

from .models import ResponsibilityAssignment, ResponsibilityScope, User


def apply_bootstrap_fields(form):
    for field in form.fields.values():
        if isinstance(field.widget, forms.CheckboxInput):
            field.widget.attrs["class"] = "form-check-input"
        elif isinstance(field.widget, (forms.Select, forms.RadioSelect)):
            field.widget.attrs["class"] = "form-select"
        else:
            field.widget.attrs["class"] = "form-control"


class DateTimeLocalInput(forms.DateTimeInput):
    input_type = "datetime-local"


class BootstrapModelForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        apply_bootstrap_fields(self)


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


class CampusCareAuthenticationForm(AuthenticationForm):
    """Credentials remain authoritative; workspace selection is visual context only."""

    selected_workspace = forms.ChoiceField(
        choices=User.SoftwareRole.choices,
        required=False,
        widget=forms.RadioSelect,
        label="CampusCare workspace",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        apply_bootstrap_fields(self)


class RequesterRegistrationForm(UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("first_name", "last_name", "username", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        apply_bootstrap_fields(self)
        self.fields["first_name"].required = True
        self.fields["last_name"].required = True

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account already uses this email address.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.software_role = User.SoftwareRole.REQUESTER
        if commit:
            user.save()
        return user


class UserAdministrationCreateForm(UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = (
            "first_name",
            "last_name",
            "username",
            "email",
            "software_role",
            "is_active",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        apply_bootstrap_fields(self)

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account already uses this email address.")
        return email


class UserAdministrationUpdateForm(BootstrapModelForm):
    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = (
            "first_name",
            "last_name",
            "username",
            "email",
            "software_role",
            "is_active",
        )

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        duplicate = User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk)
        if duplicate.exists():
            raise ValidationError("An account already uses this email address.")
        return email
