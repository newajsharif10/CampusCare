"""Profile and responsibility-management views for v0.2."""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, ListView, TemplateView, UpdateView

from .forms import (
    ResponsibilityAssignmentCreateForm,
    ResponsibilityAssignmentUpdateForm,
)
from .models import ResponsibilityAssignment
from .permissions import AdministratorRequiredMixin


class ProfileView(LoginRequiredMixin, TemplateView):
    template_name = "accounts/profile.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["assignments"] = self.request.user.active_responsibility_assignments()
        return context


class ResponsibilityAssignmentListView(AdministratorRequiredMixin, ListView):
    model = ResponsibilityAssignment
    template_name = "accounts/responsibility_assignment_list.html"
    context_object_name = "assignments"

    def get_queryset(self):
        return super().get_queryset().select_related("user", "scope", "created_by")


class ResponsibilityAssignmentCreateView(AdministratorRequiredMixin, CreateView):
    model = ResponsibilityAssignment
    form_class = ResponsibilityAssignmentCreateForm
    template_name = "accounts/responsibility_assignment_form.html"
    success_url = reverse_lazy("accounts:responsibility-list")

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        messages.success(self.request, "Responsibility assignment created.")
        return super().form_valid(form)


class ResponsibilityAssignmentUpdateView(AdministratorRequiredMixin, UpdateView):
    model = ResponsibilityAssignment
    form_class = ResponsibilityAssignmentUpdateForm
    template_name = "accounts/responsibility_assignment_form.html"
    success_url = reverse_lazy("accounts:responsibility-list")

    def form_valid(self, form):
        messages.success(self.request, "Responsibility assignment updated.")
        return super().form_valid(form)


class ResponsibilityAssignmentDeactivateView(AdministratorRequiredMixin, View):
    def post(self, request, pk):
        assignment = get_object_or_404(ResponsibilityAssignment, pk=pk)
        if assignment.is_active:
            assignment.deactivate()
            messages.success(request, "Responsibility assignment deactivated.")
        return redirect("accounts:responsibility-list")
