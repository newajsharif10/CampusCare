"""Small demonstration views for the v0.1 template and auth foundation."""

from django.contrib.auth.decorators import login_required
from django.shortcuts import render


def home(request):
    return render(request, "home.html")


@login_required
def protected_foundation(request):
    return render(request, "protected.html")


def permission_denied(request, exception):
    return render(request, "403.html", status=403)
