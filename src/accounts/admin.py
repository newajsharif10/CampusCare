"""Django admin support for CampusCare accounts and responsibilities."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import (
    ResponsibilityAssignment,
    ResponsibilityAssignmentEvent,
    ResponsibilityScope,
    User,
)


@admin.register(User)
class CampusCareUserAdmin(UserAdmin):
    list_display = (
        "username",
        "email",
        "software_role",
        "is_staff",
        "is_active",
    )
    list_filter = ("software_role", "is_staff", "is_superuser", "is_active")
    fieldsets = UserAdmin.fieldsets + (
        ("CampusCare", {"fields": ("software_role",)}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("CampusCare", {"fields": ("software_role",)}),
    )


@admin.register(ResponsibilityScope)
class ResponsibilityScopeAdmin(admin.ModelAdmin):
    list_display = ("name", "scope_type", "is_active", "updated_at")
    list_filter = ("scope_type", "is_active")
    search_fields = ("name", "description")
    readonly_fields = ("created_at", "updated_at")


@admin.register(ResponsibilityAssignment)
class ResponsibilityAssignmentAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "capacity",
        "scope",
        "is_active",
        "starts_at",
        "ends_at",
        "created_by",
    )
    list_filter = ("capacity", "is_active", "scope__scope_type")
    search_fields = ("user__username", "user__email", "scope__name")
    readonly_fields = ("created_by", "created_at", "updated_at")
    autocomplete_fields = ("user", "scope")

    def save_model(self, request, obj, form, change):
        if obj.created_by_id is None:
            obj.created_by = request.user
        obj.full_clean()
        super().save_model(request, obj, form, change)


@admin.register(ResponsibilityAssignmentEvent)
class ResponsibilityAssignmentEventAdmin(admin.ModelAdmin):
    list_display = ("assignment", "event_type", "actor", "occurred_at")
    list_filter = ("event_type",)
    search_fields = ("assignment__user__username", "actor__username", "summary")
    list_select_related = ("assignment", "assignment__user", "actor")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
