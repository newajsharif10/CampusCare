"""Account URLs for CampusCare."""

from django.urls import path

from . import views


app_name = "accounts"

urlpatterns = [
    path("profile/", views.ProfileView.as_view(), name="profile"),
    path(
        "responsibilities/",
        views.ResponsibilityAssignmentListView.as_view(),
        name="responsibility-list",
    ),
    path(
        "responsibilities/new/",
        views.ResponsibilityAssignmentCreateView.as_view(),
        name="responsibility-create",
    ),
    path(
        "responsibilities/<int:pk>/edit/",
        views.ResponsibilityAssignmentUpdateView.as_view(),
        name="responsibility-update",
    ),
    path(
        "responsibilities/<int:pk>/deactivate/",
        views.ResponsibilityAssignmentDeactivateView.as_view(),
        name="responsibility-deactivate",
    ),
]
