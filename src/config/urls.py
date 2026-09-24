"""URL routes for the CampusCare project foundation."""

from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from . import views
from accounts.views import CampusCareLoginView
from maintenance.visibility import (
    DashboardView,
    NotificationListView,
    NotificationMarkAllReadView,
    NotificationMarkReadView,
    SearchView,
    WorkOrderReportView,
)


handler403 = views.permission_denied
handler404 = views.page_not_found
handler500 = views.server_error


urlpatterns = [
    path("", views.home, name="home"),
    path("dashboard/", DashboardView.as_view(), name="dashboard"),
    path("search/", SearchView.as_view(), name="search"),
    path("help/", views.HelpCenterView.as_view(), name="help"),
    path("reports/work-orders/", WorkOrderReportView.as_view(), name="work-order-report"),
    path("notifications/", NotificationListView.as_view(), name="notifications"),
    path(
        "notifications/<int:pk>/read/",
        NotificationMarkReadView.as_view(),
        name="notification-mark-read",
    ),
    path(
        "notifications/read-all/",
        NotificationMarkAllReadView.as_view(),
        name="notification-mark-all-read",
    ),
    path("foundation/", views.protected_foundation, name="protected"),
    path("accounts/", include("accounts.urls")),
    path("facilities/", include("facilities.urls")),
    path("maintenance/", include("maintenance.urls")),
    path("accounts/login/", CampusCareLoginView.as_view(), name="login"),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("admin/", admin.site.urls),
]
