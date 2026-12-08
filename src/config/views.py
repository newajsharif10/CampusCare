"""Public, protected, Help Center, and production-oriented error views."""

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import TemplateView


def home(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    return render(request, "home.html")


@login_required
def protected_foundation(request):
    return render(request, "protected.html")


def permission_denied(request, exception):
    return render(request, "403.html", status=403)


def page_not_found(request, exception):
    return render(request, "404.html", status=404)


def server_error(request):
    return render(request, "500.html", status=500)


class HelpCenterView(LoginRequiredMixin, TemplateView):
    template_name = "help.html"

    def get_context_data(self, **kwargs):
        from maintenance.status_guide import STATES

        context = super().get_context_data(**kwargs)
        context["main_stages"] = [state for state in STATES.values() if not state.exception]
        context["exceptions"] = {state.exception: state.hint for state in STATES.values() if state.exception}
        return context
