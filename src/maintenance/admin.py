"""Read-safe Django admin configuration for maintenance records."""

from django.contrib import admin

from .models import (
    MaintenanceCategory,
    MaintenanceRequest,
    MaintenanceRequestAttachment,
    Notification,
    PreventiveMaintenanceCompletion,
    PreventiveMaintenancePlan,
    WorkOrder,
    WorkOrderEvent,
    WorkOrderMaintenanceNote,
    WorkOrderResolutionAttempt,
    WorkOrderResolutionEvidence,
    WorkOrderVerification,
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


@admin.register(WorkOrderEvent)
class WorkOrderEventAdmin(RetainedRecordAdmin):
    list_display = ("work_order", "event_type", "actor", "to_status", "occurred_at")
    list_filter = ("event_type", "to_status")
    search_fields = ("work_order__reference", "actor__username", "note")
    list_select_related = ("work_order", "actor")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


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
    list_display = ("resolution_attempt", "uploaded_by", "uploaded_at")
    search_fields = (
        "resolution_attempt__work_order__reference",
        "uploaded_by__username",
        "caption",
    )
    list_select_related = (
        "resolution_attempt",
        "resolution_attempt__work_order",
        "uploaded_by",
    )

    def has_add_permission(self, request):
        return False

    def get_readonly_fields(self, request, obj=None):
        return tuple(field.name for field in self.model._meta.fields)


@admin.register(WorkOrderResolutionAttempt)
class WorkOrderResolutionAttemptAdmin(RetainedRecordAdmin):
    list_display = ("work_order", "attempt_number", "submitted_by", "submitted_at")
    search_fields = ("work_order__reference", "submitted_by__username")
    list_select_related = ("work_order", "submitted_by")

    def has_add_permission(self, request):
        return False

    def get_readonly_fields(self, request, obj=None):
        return tuple(field.name for field in self.model._meta.fields)


@admin.register(WorkOrderVerification)
class WorkOrderVerificationAdmin(RetainedRecordAdmin):
    list_display = (
        "work_order",
        "resolution_attempt",
        "outcome",
        "verifier",
        "verified_at",
    )
    list_filter = ("outcome", "verification_method")
    search_fields = ("work_order__reference", "verifier__username")
    list_select_related = ("work_order", "resolution_attempt", "verifier")

    def has_add_permission(self, request):
        return False

    def get_readonly_fields(self, request, obj=None):
        return tuple(field.name for field in self.model._meta.fields)


@admin.register(PreventiveMaintenancePlan)
class PreventiveMaintenancePlanAdmin(RetainedRecordAdmin):
    list_display = (
        "title",
        "facility",
        "asset",
        "assigned_technician",
        "next_due_at",
        "is_active",
    )
    list_filter = ("is_active", "facility", "category")
    search_fields = ("title", "facility__code", "asset__asset_code")
    list_select_related = (
        "facility",
        "asset",
        "category",
        "assigned_technician",
        "created_by",
    )

    def has_add_permission(self, request):
        return False

    def get_readonly_fields(self, request, obj=None):
        return tuple(field.name for field in self.model._meta.fields)


@admin.register(PreventiveMaintenanceCompletion)
class PreventiveMaintenanceCompletionAdmin(RetainedRecordAdmin):
    list_display = (
        "preventive_maintenance_plan",
        "completed_by",
        "completed_at",
        "resulting_next_due_at",
    )
    search_fields = (
        "preventive_maintenance_plan__title",
        "completed_by__username",
    )
    list_select_related = ("preventive_maintenance_plan", "completed_by")

    def has_add_permission(self, request):
        return False

    def get_readonly_fields(self, request, obj=None):
        return tuple(field.name for field in self.model._meta.fields)


@admin.register(Notification)
class NotificationAdmin(RetainedRecordAdmin):
    list_display = ("recipient", "event_type", "title", "created_at", "read_at")
    list_filter = ("event_type", "read_at")
    search_fields = ("recipient__username", "title", "message")
    list_select_related = ("recipient",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
