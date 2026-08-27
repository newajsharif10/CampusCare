"""Django admin configuration for Facilities and Assets."""

from django.contrib import admin

from .models import Asset, AssetCategory, Facility, FacilityScopeBinding


class RetainedRecordAdmin(admin.ModelAdmin):
    readonly_fields = ("created_at", "updated_at")

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Facility)
class FacilityAdmin(RetainedRecordAdmin):
    list_display = ("code", "name", "facility_type", "parent", "is_active")
    list_filter = ("facility_type", "is_active")
    search_fields = ("code", "name", "location_notes")
    autocomplete_fields = ("parent",)
    readonly_fields = RetainedRecordAdmin.readonly_fields + ("is_active",)


@admin.register(AssetCategory)
class AssetCategoryAdmin(RetainedRecordAdmin):
    list_display = ("code", "name", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("code", "name")
    readonly_fields = RetainedRecordAdmin.readonly_fields + ("is_active",)


@admin.register(Asset)
class AssetAdmin(RetainedRecordAdmin):
    list_display = (
        "asset_code",
        "name",
        "category",
        "facility",
        "status",
        "is_active",
    )
    list_filter = ("status", "is_active", "category", "facility__facility_type")
    search_fields = ("asset_code", "name", "serial_number", "model_number")
    autocomplete_fields = ("category", "facility")
    readonly_fields = RetainedRecordAdmin.readonly_fields + ("is_active",)


@admin.register(FacilityScopeBinding)
class FacilityScopeBindingAdmin(RetainedRecordAdmin):
    list_display = ("responsibility_scope", "facility", "is_active", "updated_at")
    list_filter = ("is_active", "responsibility_scope__scope_type")
    search_fields = ("responsibility_scope__name", "facility__code", "facility__name")
    autocomplete_fields = ("responsibility_scope", "facility")
    readonly_fields = RetainedRecordAdmin.readonly_fields + ("is_active",)
