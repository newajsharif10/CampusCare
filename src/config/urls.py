"""URL routes for the CampusCare project foundation."""

from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from . import views
from maintenance.visibility import DashboardView, SearchView, WorkOrderReportView


handler403 = views.permission_denied


urlpatterns = [
    path("", views.home, name="home"),
    path("dashboard/", DashboardView.as_view(), name="dashboard"),
    path("search/", SearchView.as_view(), name="search"),
    path("reports/work-orders/", WorkOrderReportView.as_view(), name="work-order-report"),
    path("foundation/", views.protected_foundation, name="protected"),
    path("accounts/", include("accounts.urls")),
    path("facilities/", include("facilities.urls")),
    path("maintenance/", include("maintenance.urls")),
    path("accounts/login/", auth_views.LoginView.as_view(), name="login"),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("admin/", admin.site.urls),
]
