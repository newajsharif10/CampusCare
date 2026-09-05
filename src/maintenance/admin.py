"""Read-safe Django admin configuration for maintenance records."""

from django.contrib import admin

from .models import (
    MaintenanceCategory,
    MaintenanceRequest,
    MaintenanceRequestAttachment,
    WorkOrder,
    WorkOrderMaintenanceNote,
    WorkOrderResolutionEvidence,
)


class RetainedRecordAdmin(admin.ModelAdmin):
    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(MaintenanceCategory)
class MaintenanceCategoryAdmin(RetainedRecordAdmin):
    list_display = ("code", "name", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("code", "name")
    readonly_fields = ("is_active", "created_at", "updated_at")


@admin.register(MaintenanceRequest)
class MaintenanceRequestAdmin(RetainedRecordAdmin):
    list_display = (
        "reference",
        "title",
        "facility",
        "requester",
        "status",
        "submitted_at",
    )
    list_filter = ("status", "category", "facility", "requester_urgency")
    search_fields = ("reference", "title", "description", "requester__username")
    list_select_related = ("requester", "facility", "asset", "category", "reviewed_by")

    def has_add_permission(self, request):
        return False

    def get_readonly_fields(self, request, obj=None):
        return tuple(field.name for field in self.model._meta.fields)


@admin.register(MaintenanceRequestAttachment)
class MaintenanceRequestAttachmentAdmin(RetainedRecordAdmin):
    list_display = ("maintenance_request", "uploader", "uploaded_at")
    search_fields = ("maintenance_request__reference", "uploader__username")
    list_select_related = ("maintenance_request", "uploader")
    readonly_fields = ("maintenance_request", "file", "uploader", "uploaded_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return bool(obj and super().has_change_permission(request, obj))


@admin.register(WorkOrder)
class WorkOrderAdmin(RetainedRecordAdmin):
    list_display = (
        "reference",
        "maintenance_request",
        "priority",
        "due_at",
        "status",
        "assigned_technician",
        "started_at",
        "created_at",
    )
    list_filter = (
        "status",
        "priority",
        "maintenance_request__facility",
        "due_at",
    )
    search_fields = (
        "reference",
        "maintenance_request__reference",
        "maintenance_request__title",
        "assigned_technician__username",
    )
    list_select_related = (
        "maintenance_request",
        "maintenance_request__facility",
        "created_by",
        "assigned_technician",
        "assigned_by",
    )

    def has_add_permission(self, request):
        return False

    def get_readonly_fields(self, request, obj=None):
        return tuple(field.name for field in self.model._meta.fields)


@admin.register(WorkOrderMaintenanceNote)
class WorkOrderMaintenanceNoteAdmin(RetainedRecordAdmin):
    list_display = ("work_order", "technician", "created_at")
    search_fields = ("work_order__reference", "technician__username", "note")
    list_select_related = ("work_order", "technician")

    def has_add_permission(self, request):
        return False

    def get_readonly_fields(self, request, obj=None):
        return tuple(field.name for field in self.model._meta.fields)


@admin.register(WorkOrderResolutionEvidence)
class WorkOrderResolutionEvidenceAdmin(RetainedRecordAdmin):
    list_display = ("work_order", "uploaded_by", "uploaded_at")
    search_fields = ("work_order__reference", "uploaded_by__username", "caption")
    list_select_related = ("work_order", "uploaded_by")

    def has_add_permission(self, request):
        return False

    def get_readonly_fields(self, request, obj=None):
        return tuple(field.name for field in self.model._meta.fields)
