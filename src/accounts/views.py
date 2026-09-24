"""Profile and responsibility-management views for v0.2."""

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.views import LoginView
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, ListView, TemplateView, UpdateView

from .forms import (
    CampusCareAuthenticationForm,
    RequesterRegistrationForm,
    ResponsibilityAssignmentCreateForm,
    ResponsibilityAssignmentUpdateForm,
    UserAdministrationCreateForm,
    UserAdministrationUpdateForm,
)
from .models import ResponsibilityAssignment, ResponsibilityAssignmentEvent, User
from .permissions import AdministratorRequiredMixin


class CampusCareLoginView(LoginView):
    authentication_form = CampusCareAuthenticationForm
    template_name = "registration/login.html"

    def form_valid(self, form):
        selected_workspace = form.cleaned_data.get("selected_workspace")
        response = super().form_valid(form)
        if selected_workspace and selected_workspace != form.get_user().software_role:
            messages.info(
                self.request,
                "This account belongs to the "
                f"{form.get_user().get_software_role_display()} workspace. "
                "Continue using your assigned CampusCare profile.",
            )
        return response


class RequesterRegistrationView(View):
    template_name = "registration/login.html"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("dashboard")
        return super().dispatch(request, *args, **kwargs)

    def render_form(self, form):
        return self.render_auth_page(form)

    def render_auth_page(self, form):
        from django.shortcuts import render

        return render(
            self.request,
            self.template_name,
            {"registration_form": form, "active_tab": "register"},
        )

    def get(self, request):
        return self.render_form(RequesterRegistrationForm())

    def post(self, request):
        form = RequesterRegistrationForm(request.POST)
        if not form.is_valid():
            return self.render_form(form)
        user = form.save()
        login(request, user)
        messages.success(
            request,
            "Requester account created. Welcome to CampusCare.",
        )
        return redirect("dashboard")


class ProfileView(LoginRequiredMixin, TemplateView):
    template_name = "accounts/profile.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["assignments"] = self.request.user.active_responsibility_assignments().prefetch_related(
            "scope__facility_bindings__facility"
        )
        return context


class UserListView(AdministratorRequiredMixin, ListView):
    model = User
    template_name = "accounts/user_list.html"
    context_object_name = "users"
    paginate_by = 25

    def get_queryset(self):
        queryset = User.objects.order_by("username")
        query = self.request.GET.get("q", "").strip()
        role = self.request.GET.get("role", "").strip()
        if query:
            from django.db.models import Q

            queryset = queryset.filter(
                Q(username__icontains=query)
                | Q(first_name__icontains=query)
                | Q(last_name__icontains=query)
                | Q(email__icontains=query)
            )
        if role in User.SoftwareRole.values:
            queryset = queryset.filter(software_role=role)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["software_roles"] = User.SoftwareRole.choices
        return context


class UserCreateView(AdministratorRequiredMixin, CreateView):
    model = User
    form_class = UserAdministrationCreateForm
    template_name = "accounts/user_form.html"
    success_url = reverse_lazy("accounts:user-list")

    def form_valid(self, form):
        messages.success(self.request, "CampusCare account created securely.")
        return super().form_valid(form)


class UserUpdateView(AdministratorRequiredMixin, UpdateView):
    model = User
    form_class = UserAdministrationUpdateForm
    template_name = "accounts/user_form.html"
    success_url = reverse_lazy("accounts:user-list")

    def form_valid(self, form):
        messages.success(self.request, "CampusCare account updated.")
        return super().form_valid(form)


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
        response = super().form_valid(form)
        ResponsibilityAssignmentEvent.objects.create(
            assignment=self.object,
            event_type=ResponsibilityAssignmentEvent.EventType.CREATED,
            actor=self.request.user,
            summary="Responsibility assignment created.",
        )
        messages.success(self.request, "Responsibility assignment created.")
        return response


class ResponsibilityAssignmentUpdateView(AdministratorRequiredMixin, UpdateView):
    model = ResponsibilityAssignment
    form_class = ResponsibilityAssignmentUpdateForm
    template_name = "accounts/responsibility_assignment_form.html"
    success_url = reverse_lazy("accounts:responsibility-list")

    def form_valid(self, form):
        response = super().form_valid(form)
        ResponsibilityAssignmentEvent.objects.create(
            assignment=self.object,
            event_type=ResponsibilityAssignmentEvent.EventType.UPDATED,
            actor=self.request.user,
            summary="Responsibility assignment dates or active state updated.",
        )
        messages.success(self.request, "Responsibility assignment updated.")
        return response


class ResponsibilityAssignmentDeactivateView(AdministratorRequiredMixin, View):
    def post(self, request, pk):
        assignment = get_object_or_404(ResponsibilityAssignment, pk=pk)
        if assignment.is_active:
            assignment.deactivate()
            ResponsibilityAssignmentEvent.objects.create(
                assignment=assignment,
                event_type=ResponsibilityAssignmentEvent.EventType.DEACTIVATED,
                actor=request.user,
                summary="Responsibility assignment deactivated.",
            )
            messages.success(request, "Responsibility assignment deactivated.")
        return redirect("accounts:responsibility-list")
