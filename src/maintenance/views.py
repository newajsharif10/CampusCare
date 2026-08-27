"""Server-rendered Maintenance Request submission and review views."""

import mimetypes
from pathlib import Path

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils.dateparse import parse_date
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from accounts.models import User
from accounts.permissions import AdministratorRequiredMixin
from facilities.models import Facility

from .forms import (
    MaintenanceCategoryForm,
    MaintenanceRequestForm,
    RejectMaintenanceRequestForm,
)
from .models import (
    MaintenanceCategory,
    MaintenanceRequest,
    MaintenanceRequestAttachment,
)
from .permissions import (
    CoordinatorRequiredMixin,
    MaintenanceRequestAccessMixin,
    RequesterRequiredMixin,
    can_review_maintenance_request,
    maintenance_requests_visible_to,
)


def validation_message(error):
    return " ".join(error.messages)


class MaintenanceRequestListView(MaintenanceRequestAccessMixin, ListView):
    model = MaintenanceRequest
    template_name = "maintenance/request_list.html"
    context_object_name = "maintenance_requests"
    paginate_by = 25

    def authorized_queryset(self):
        return maintenance_requests_visible_to(self.request.user)

    def get_queryset(self):
        queryset = self.authorized_queryset().select_related(
            "requester", "facility", "asset", "category", "reviewed_by"
        )
        query = self.request.GET.get("q", "").strip()
        status = self.request.GET.get("status", "").strip()
        facility = self.request.GET.get("facility", "").strip()
        category = self.request.GET.get("category", "").strip()
        submitted_on = parse_date(self.request.GET.get("submitted_on", "").strip())

        if query:
            queryset = queryset.filter(
                Q(reference__icontains=query)
                | Q(title__icontains=query)
                | Q(requester__username__icontains=query)
            )
        if status in MaintenanceRequest.Status.values:
            queryset = queryset.filter(status=status)
        if facility:
            queryset = queryset.filter(facility__code=facility)
        if category.isdigit():
            queryset = queryset.filter(category_id=category)
        if submitted_on:
            queryset = queryset.filter(submitted_at__date=submitted_on)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        authorized = self.authorized_queryset()
        context["request_statuses"] = MaintenanceRequest.Status.choices
        context["facility_options"] = Facility.objects.filter(
            maintenance_requests__in=authorized
        ).distinct()
        context["category_options"] = MaintenanceCategory.objects.filter(
            maintenance_requests__in=authorized
        ).distinct()
        context["can_submit"] = (
            self.request.user.software_role == User.SoftwareRole.REQUESTER
        )
        context["show_requester"] = (
            self.request.user.software_role != User.SoftwareRole.REQUESTER
        )
        return context


class MaintenanceRequestDetailView(MaintenanceRequestAccessMixin, DetailView):
    model = MaintenanceRequest
    slug_field = "reference"
    slug_url_kwarg = "reference"
    template_name = "maintenance/request_detail.html"
    context_object_name = "maintenance_request"

    def get_queryset(self):
        return maintenance_requests_visible_to(self.request.user).select_related(
            "requester", "facility", "asset", "category", "reviewed_by"
        ).prefetch_related("attachments")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["can_review"] = can_review_maintenance_request(
            self.request.user, self.object
        )
        context["show_requester"] = (
            self.request.user.software_role != User.SoftwareRole.REQUESTER
        )
        context["reject_form"] = RejectMaintenanceRequestForm()
        return context


class MaintenanceRequestCreateView(RequesterRequiredMixin, CreateView):
    model = MaintenanceRequest
    form_class = MaintenanceRequestForm
    template_name = "maintenance/request_form.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def form_valid(self, form):
        evidence = form.cleaned_data.get("evidence")
        duplicate_confirmed = bool(
            form.cleaned_data.get("asset") and form.cleaned_data.get("confirm_duplicate")
        )
        try:
            with transaction.atomic():
                self.object = form.save(commit=False)
                self.object.requester = self.request.user
                self.object.status = MaintenanceRequest.Status.SUBMITTED
                self.object.save()
                if evidence:
                    MaintenanceRequestAttachment.objects.create(
                        maintenance_request=self.object,
                        file=evidence,
                        uploader=self.request.user,
                    )
        except OSError:
            form.add_error(
                "evidence",
                "The evidence image could not be stored. The request was not submitted.",
            )
            return self.form_invalid(form)

        if duplicate_confirmed:
            messages.warning(
                self.request,
                "An active request already exists for this Asset; this additional request was recorded.",
            )
        messages.success(self.request, "Maintenance Request submitted for review.")
        return redirect(self.object)


class ReviewActionView(CoordinatorRequiredMixin, View):
    action = None
    success_message = "Request updated."

    def post(self, request, reference):
        try:
            with transaction.atomic():
                maintenance_request = get_object_or_404(
                    maintenance_requests_visible_to(request.user)
                    .select_for_update()
                    .select_related("facility"),
                    reference=reference,
                )
                getattr(maintenance_request, self.action)(request.user)
        except ValidationError as error:
            messages.error(request, validation_message(error))
        else:
            messages.success(request, self.success_message)
        return redirect("maintenance:request-detail", reference=reference)


class StartReviewView(ReviewActionView):
    action = "start_review"
    success_message = "Review started."


class ApproveRequestView(ReviewActionView):
    action = "approve"
    success_message = (
        "Request approved as eligible for future Work Order creation; no Work Order was created."
    )


class RejectRequestView(CoordinatorRequiredMixin, View):
    def post(self, request, reference):
        form = RejectMaintenanceRequestForm(request.POST)
        if not form.is_valid():
            messages.error(request, "A non-empty rejection reason is required.")
            return redirect("maintenance:request-detail", reference=reference)

        try:
            with transaction.atomic():
                maintenance_request = get_object_or_404(
                    maintenance_requests_visible_to(request.user)
                    .select_for_update()
                    .select_related("facility"),
                    reference=reference,
                )
                maintenance_request.reject(
                    request.user, form.cleaned_data["rejection_reason"]
                )
        except ValidationError as error:
            messages.error(request, validation_message(error))
        else:
            messages.success(request, "Request rejected with a recorded reason.")
        return redirect("maintenance:request-detail", reference=reference)


class MaintenanceRequestAttachmentView(MaintenanceRequestAccessMixin, View):
    def get(self, request, pk):
        attachment = get_object_or_404(
            MaintenanceRequestAttachment.objects.select_related(
                "maintenance_request"
            ).filter(
                maintenance_request__in=maintenance_requests_visible_to(request.user)
            ),
            pk=pk,
        )
        try:
            file_handle = attachment.file.open("rb")
        except (FileNotFoundError, OSError):
            raise Http404("Evidence file is unavailable.")
        content_type = mimetypes.guess_type(Path(attachment.file.name).name)[0]
        response = FileResponse(file_handle, content_type=content_type or "application/octet-stream")
        response["X-Content-Type-Options"] = "nosniff"
        return response


class MaintenanceCategoryListView(AdministratorRequiredMixin, ListView):
    model = MaintenanceCategory
    template_name = "maintenance/category_list.html"
    context_object_name = "categories"


class MaintenanceCategoryCreateView(AdministratorRequiredMixin, CreateView):
    model = MaintenanceCategory
    form_class = MaintenanceCategoryForm
    template_name = "maintenance/category_form.html"
    success_url = reverse_lazy("maintenance:category-list")

    def form_valid(self, form):
        messages.success(self.request, "Maintenance category created.")
        return super().form_valid(form)


class MaintenanceCategoryUpdateView(AdministratorRequiredMixin, UpdateView):
    model = MaintenanceCategory
    form_class = MaintenanceCategoryForm
    template_name = "maintenance/category_form.html"
    success_url = reverse_lazy("maintenance:category-list")

    def form_valid(self, form):
        messages.success(self.request, "Maintenance category updated.")
        return super().form_valid(form)


class MaintenanceCategoryToggleActiveView(AdministratorRequiredMixin, View):
    def post(self, request, pk):
        category = get_object_or_404(MaintenanceCategory, pk=pk)
        if category.is_active:
            category.deactivate()
            messages.success(request, "Maintenance category deactivated.")
        else:
            category.activate()
            messages.success(request, "Maintenance category activated.")
        return redirect("maintenance:category-list")
