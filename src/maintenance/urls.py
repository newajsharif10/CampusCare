"""Routes for CampusCare Maintenance Requests and v0.5 Work Orders."""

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
