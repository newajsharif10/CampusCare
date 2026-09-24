"""Routes for the Facilities and Assets increment."""

from django.urls import path

from . import views


app_name = "facilities"

urlpatterns = [
    path("", views.FacilityListView.as_view(), name="facility-list"),
    path("new/", views.FacilityCreateView.as_view(), name="facility-create"),
    path("assets/", views.AssetListView.as_view(), name="asset-list"),
    path("assets/new/", views.AssetCreateView.as_view(), name="asset-create"),
    path(
        "assets/<str:asset_code>/",
        views.AssetDetailView.as_view(),
        name="asset-detail",
    ),
    path(
        "assets/<str:asset_code>/qr/",
        views.AssetQRCodeView.as_view(),
        name="asset-qr",
    ),
    path(
        "assets/<str:asset_code>/edit/",
        views.AssetUpdateView.as_view(),
        name="asset-update",
    ),
    path(
        "assets/<str:asset_code>/toggle-active/",
        views.AssetToggleActiveView.as_view(),
        name="asset-toggle-active",
    ),
    path("categories/", views.AssetCategoryListView.as_view(), name="category-list"),
    path(
        "categories/new/",
        views.AssetCategoryCreateView.as_view(),
        name="category-create",
    ),
    path(
        "categories/<int:pk>/edit/",
        views.AssetCategoryUpdateView.as_view(),
        name="category-update",
    ),
    path(
        "categories/<int:pk>/toggle-active/",
        views.AssetCategoryToggleActiveView.as_view(),
        name="category-toggle-active",
    ),
    path(
        "scope-bindings/",
        views.FacilityScopeBindingListView.as_view(),
        name="binding-list",
    ),
    path(
        "scope-bindings/new/",
        views.FacilityScopeBindingCreateView.as_view(),
        name="binding-create",
    ),
    path(
        "scope-bindings/<int:pk>/deactivate/",
        views.FacilityScopeBindingDeactivateView.as_view(),
        name="binding-deactivate",
    ),
    path("<str:code>/", views.FacilityDetailView.as_view(), name="facility-detail"),
    path(
        "<str:code>/edit/",
        views.FacilityUpdateView.as_view(),
        name="facility-update",
    ),
    path(
        "<str:code>/toggle-active/",
        views.FacilityToggleActiveView.as_view(),
        name="facility-toggle-active",
    ),
]
