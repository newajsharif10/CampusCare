"""Routes for CampusCare Maintenance Requests and Work Order workflows."""

from django.urls import path

from . import views


app_name = "maintenance"

urlpatterns = [
    path("requests/", views.MaintenanceRequestListView.as_view(), name="request-list"),
    path(
        "requests/new/",
        views.MaintenanceRequestCreateView.as_view(),
        name="request-create",
    ),
    path(
        "requests/<uuid:reference>/create-work-order/",
        views.WorkOrderCreateView.as_view(),
        name="work-order-create",
    ),
    path(
        "requests/<uuid:reference>/",
        views.MaintenanceRequestDetailView.as_view(),
        name="request-detail",
    ),
    path(
        "requests/<uuid:reference>/start-review/",
        views.StartReviewView.as_view(),
        name="request-start-review",
    ),
    path(
        "requests/<uuid:reference>/approve/",
        views.ApproveRequestView.as_view(),
        name="request-approve",
    ),
    path(
        "requests/<uuid:reference>/reject/",
        views.RejectRequestView.as_view(),
        name="request-reject",
    ),
    path(
        "attachments/<int:pk>/",
        views.MaintenanceRequestAttachmentView.as_view(),
        name="attachment-view",
    ),
    path(
        "work-orders/",
        views.WorkOrderListView.as_view(),
        name="work-order-list",
    ),
    path(
        "work-orders/<uuid:reference>/",
        views.WorkOrderDetailView.as_view(),
        name="work-order-detail",
    ),
    path(
        "work-orders/<uuid:reference>/assign/",
        views.WorkOrderAssignView.as_view(),
        name="work-order-assign",
    ),
    path(
        "work-orders/<uuid:reference>/start/",
        views.WorkOrderStartView.as_view(),
        name="work-order-start",
    ),
    path(
        "work-orders/<uuid:reference>/work-details/",
        views.WorkOrderDetailsView.as_view(),
        name="work-order-details",
    ),
    path(
        "work-orders/<uuid:reference>/notes/add/",
        views.WorkOrderMaintenanceNoteAddView.as_view(),
        name="work-order-note-add",
    ),
    path(
        "work-orders/<uuid:reference>/hold/",
        views.WorkOrderHoldView.as_view(),
        name="work-order-hold",
    ),
    path(
        "work-orders/<uuid:reference>/resume/",
        views.WorkOrderResumeView.as_view(),
        name="work-order-resume",
    ),
    path(
        "work-orders/<uuid:reference>/resolution/",
        views.WorkOrderResolutionView.as_view(),
        name="work-order-resolution",
    ),
    path(
        "work-order-evidence/<int:pk>/",
        views.WorkOrderResolutionEvidenceView.as_view(),
        name="work-order-evidence-view",
    ),
    path("categories/", views.MaintenanceCategoryListView.as_view(), name="category-list"),
    path(
        "categories/new/",
        views.MaintenanceCategoryCreateView.as_view(),
        name="category-create",
    ),
    path(
        "categories/<int:pk>/edit/",
        views.MaintenanceCategoryUpdateView.as_view(),
        name="category-update",
    ),
    path(
        "categories/<int:pk>/toggle-active/",
        views.MaintenanceCategoryToggleActiveView.as_view(),
        name="category-toggle-active",
    ),
]
