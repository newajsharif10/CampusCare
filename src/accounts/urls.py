"""Account URLs for CampusCare."""

from django.urls import path

from . import views


app_name = "accounts"

urlpatterns = [
    path("register/", views.RequesterRegistrationView.as_view(), name="register"),
    path("profile/", views.ProfileView.as_view(), name="profile"),
    path("users/", views.UserListView.as_view(), name="user-list"),
    path("users/new/", views.UserCreateView.as_view(), name="user-create"),
    path("users/<int:pk>/edit/", views.UserUpdateView.as_view(), name="user-update"),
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
