"""Authoritative facility, asset, and facility-scope records."""

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.urls import reverse
from django.utils import timezone


code_validator = RegexValidator(
    regex=r"^[A-Za-z0-9][A-Za-z0-9._-]*$",
    message="Use letters, numbers, dots, hyphens, or underscores only.",
)


class ActiveQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)


class Facility(models.Model):
    """Authoritative location in the CampusCare facility hierarchy."""

    class FacilityType(models.TextChoices):
        CAMPUS = "campus", "Campus"
        ZONE = "zone", "Zone"
        ACADEMIC_BUILDING = "academic_building", "Academic Building"
        ADMINISTRATIVE_BUILDING = (
            "administrative_building",
            "Administrative Building",
        )
        RESIDENTIAL_HALL = "residential_hall", "Residential Hall"
        FLOOR_BLOCK = "floor_block", "Floor / Block"
        LABORATORY = "laboratory", "Laboratory"
        CLASSROOM = "classroom", "Classroom"
        OFFICE = "office", "Office"
        COMMON_AREA = "common_area", "Common Area"
        SERVICE_AREA = "service_area", "Service Area"
        OTHER = "other", "Other"

    code = models.CharField(max_length=32, unique=True, validators=[code_validator])
    name = models.CharField(max_length=150)
    facility_type = models.CharField(max_length=32, choices=FacilityType.choices)
    parent = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        blank=True,
        null=True,
        related_name="children",
    )
    description = models.TextField(blank=True)
    location_notes = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ActiveQuerySet.as_manager()

    class Meta:
        ordering = ["name", "code"]
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    facility_type__in=(
                        "campus",
                        "zone",
                        "academic_building",
                        "administrative_building",
                        "residential_hall",
                        "floor_block",
                        "laboratory",
                        "classroom",
                        "office",
                        "common_area",
                        "service_area",
                        "other",
                    )
                ),
                name="facilities_facility_valid_type",
            ),
        ]

    def __str__(self):
        return f"{self.code} — {self.name}"

    def get_absolute_url(self):
        return reverse("facilities:facility-detail", kwargs={"code": self.code})

    def clean(self):
        super().clean()
        errors = {}
        self.code = self.code.strip().upper()
        self.name = self.name.strip()

        if not self.name:
            errors["name"] = "Facility name cannot be blank."

        if self.facility_type == self.FacilityType.CAMPUS and self.parent_id:
            errors["parent"] = "A campus-level facility cannot have a parent."

        if self.pk and self.parent_id == self.pk:
            errors["parent"] = "A facility cannot be its own parent."

        if self.parent_id:
            if self.is_active and not self.parent.is_active:
                errors["parent"] = "An active facility requires an active parent."

            visited = {self.pk} if self.pk else set()
            ancestor = self.parent
            while ancestor is not None:
                if ancestor.pk in visited:
                    errors["parent"] = "This parent would create a facility hierarchy cycle."
                    break
                visited.add(ancestor.pk)
                ancestor = ancestor.parent

        if self.pk and not self.is_active:
            if self.children.active().exists():
                errors["is_active"] = "Deactivate active child facilities first."
            elif self.assets.active().exists():
                errors["is_active"] = "Deactivate active assets at this facility first."

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def deactivate(self):
        self.is_active = False
        self.save()
        for binding in self.scope_bindings.filter(is_active=True):
            binding.deactivate()

    def activate(self):
        self.is_active = True
        self.save()


class AssetCategory(models.Model):
    """Normalized classification for maintainable campus assets."""

    code = models.CharField(max_length=32, unique=True, validators=[code_validator])
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ActiveQuerySet.as_manager()

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "asset categories"
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                name="facilities_asset_category_name_ci_unique",
            ),
        ]

    def __str__(self):
        return f"{self.code} — {self.name}"

    def clean(self):
        super().clean()
        self.code = self.code.strip().upper()
        self.name = self.name.strip()
        if not self.name:
            raise ValidationError({"name": "Category name cannot be blank."})
        if self.pk and not self.is_active and self.assets.active().exists():
            raise ValidationError(
                {"is_active": "Deactivate assets in this category first."}
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class Asset(models.Model):
    """Stable identity and lifecycle state for a maintainable campus asset."""

    class Status(models.TextChoices):
        OPERATIONAL = "operational", "Operational"
        NEEDS_ATTENTION = "needs_attention", "Needs Attention"
        UNDER_MAINTENANCE = "under_maintenance", "Under Maintenance"
        OUT_OF_SERVICE = "out_of_service", "Out of Service"
        RETIRED = "retired", "Retired"

    asset_code = models.CharField(
        max_length=48,
        unique=True,
        validators=[code_validator],
    )
    name = models.CharField(max_length=150)
    category = models.ForeignKey(
        AssetCategory,
        on_delete=models.PROTECT,
        related_name="assets",
    )
    facility = models.ForeignKey(
        Facility,
        on_delete=models.PROTECT,
        related_name="assets",
    )
    description = models.TextField(blank=True)
    manufacturer = models.CharField(max_length=100, blank=True)
    model_number = models.CharField(max_length=100, blank=True)
    serial_number = models.CharField(max_length=100, blank=True)
    installed_on = models.DateField(blank=True, null=True)
    status = models.CharField(
        max_length=24,
        choices=Status.choices,
        default=Status.OPERATIONAL,
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ActiveQuerySet.as_manager()

    class Meta:
        ordering = ["asset_code"]
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    status__in=(
                        "operational",
                        "needs_attention",
                        "under_maintenance",
                        "out_of_service",
                        "retired",
                    )
                ),
                name="facilities_asset_valid_status",
            ),
        ]

    def __str__(self):
        return f"{self.asset_code} — {self.name}"

    def get_absolute_url(self):
        return reverse(
            "facilities:asset-detail",
            kwargs={"asset_code": self.asset_code},
        )

    def clean(self):
        super().clean()
        errors = {}
        self.asset_code = self.asset_code.strip().upper()
        self.name = self.name.strip()

        if not self.name:
            errors["name"] = "Asset name cannot be blank."
        if self.is_active and self.facility_id and not self.facility.is_active:
            errors["facility"] = "An active asset requires an active facility."
        if self.is_active and self.category_id and not self.category.is_active:
            errors["category"] = "An active asset requires an active category."
        if self.status == self.Status.RETIRED and self.is_active:
            errors["is_active"] = "A retired asset cannot remain active."
        if self.installed_on and self.installed_on > timezone.localdate():
            errors["installed_on"] = "Installation date cannot be in the future."

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.status == self.Status.RETIRED:
            self.is_active = False
        self.full_clean()
        return super().save(*args, **kwargs)

    def deactivate(self):
        self.is_active = False
        self.save()

    def activate(self):
        if self.status == self.Status.RETIRED:
            raise ValidationError("Change the retired status before reactivating this asset.")
        self.is_active = True
        self.save()


class FacilityScopeBinding(models.Model):
    """Revocable normalized link from an authorization scope to a facility."""

    responsibility_scope = models.ForeignKey(
        "accounts.ResponsibilityScope",
        on_delete=models.PROTECT,
        related_name="facility_bindings",
    )
    facility = models.ForeignKey(
        Facility,
        on_delete=models.PROTECT,
        related_name="scope_bindings",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["responsibility_scope__name", "facility__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["responsibility_scope", "facility"],
                condition=Q(is_active=True),
                name="facilities_unique_active_scope_binding",
            ),
        ]

    def __str__(self):
        return f"{self.responsibility_scope.name} — {self.facility.name}"

    def clean(self):
        super().clean()
        errors = {}
        if self.is_active and self.responsibility_scope_id:
            if not self.responsibility_scope.is_active:
                errors["responsibility_scope"] = (
                    "An active binding requires an active responsibility scope."
                )
            allowed_types = {
                self.responsibility_scope.ScopeType.CAMPUS,
                self.responsibility_scope.ScopeType.FACILITY,
            }
            if self.responsibility_scope.scope_type not in allowed_types:
                errors["responsibility_scope"] = (
                    "Only Campus or Facility / Zone scopes may bind to facilities."
                )
        if self.is_active and self.facility_id and not self.facility.is_active:
            errors["facility"] = "An active binding requires an active facility."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def deactivate(self):
        self.is_active = False
        self.save()
