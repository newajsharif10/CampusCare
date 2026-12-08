"""Scoped Facility and Asset pages for CampusCare v0.3."""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from .forms import (
    AssetCategoryForm,
    AssetForm,
    FacilityForm,
    FacilityScopeBindingForm,
)
from .models import Asset, AssetCategory, Facility, FacilityScopeBinding
from .permissions import (
    FacilityAdministratorRequiredMixin,
    assets_visible_to,
    can_manage_facility_registry,
    facilities_visible_to,
    visible_location_paths,
)


def validation_message(error):
    return " ".join(error.messages)


class PageTitleMixin:
    page_title = ""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = self.page_title
        return context


class FacilityListView(LoginRequiredMixin, ListView):
    model = Facility
    template_name = "facilities/facility_list.html"
    context_object_name = "facilities"

    def get_queryset(self):
        queryset = facilities_visible_to(self.request.user).select_related("parent")
        if self.request.GET.get("active") == "yes":
            queryset = queryset.filter(is_active=True)
        query = self.request.GET.get("q", "").strip()
        facility_type = self.request.GET.get("type", "").strip()
        if query:
            queryset = queryset.filter(
                Q(name__icontains=query) | Q(code__icontains=query)
            )
        if facility_type in Facility.FacilityType.values:
            queryset = queryset.filter(facility_type=facility_type)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        paths = visible_location_paths(facilities_visible_to(self.request.user))
        for facility in context["facilities"]:
            facility.parent_path = paths.get(facility.parent_id, "")
        context["facilities"] = sorted(context["facilities"], key=lambda row: (row.parent_path.casefold(), row.name.casefold()))
        context["facility_types"] = Facility.FacilityType.choices
        context["can_manage"] = can_manage_facility_registry(self.request.user)
        return context


class FacilityDetailView(LoginRequiredMixin, DetailView):
    model = Facility
    slug_field = "code"
    slug_url_kwarg = "code"
    template_name = "facilities/facility_detail.html"

    def get_queryset(self):
        return facilities_visible_to(self.request.user).select_related("parent")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        visible_facilities = facilities_visible_to(self.request.user)
        context["location_path"] = visible_location_paths(visible_facilities).get(self.object.pk)
        context["visible_parent"] = (
            self.object.parent
            if self.object.parent_id
            and visible_facilities.filter(pk=self.object.parent_id).exists()
            else None
        )
        context["children"] = visible_facilities.filter(parent=self.object)
        context["assets"] = assets_visible_to(self.request.user).filter(
            facility=self.object
        )
        context["can_manage"] = can_manage_facility_registry(self.request.user)
        context["show_internal"] = (
            self.request.user.software_role != self.request.user.SoftwareRole.REQUESTER
        )
        return context


class FacilityCreateView(
    FacilityAdministratorRequiredMixin,
    PageTitleMixin,
    CreateView,
):
    model = Facility
    form_class = FacilityForm
    template_name = "facilities/model_form.html"
    page_title = "Add location"

    def form_valid(self, form):
        messages.success(self.request, "Location created.")
        return super().form_valid(form)


class FacilityUpdateView(
    FacilityAdministratorRequiredMixin,
    PageTitleMixin,
    UpdateView,
):
    model = Facility
    form_class = FacilityForm
    slug_field = "code"
    slug_url_kwarg = "code"
    template_name = "facilities/model_form.html"
    page_title = "Edit location"

    def form_valid(self, form):
        messages.success(self.request, "Location updated.")
        return super().form_valid(form)


class FacilityToggleActiveView(FacilityAdministratorRequiredMixin, View):
    def post(self, request, code):
        facility = get_object_or_404(Facility, code=code)
        try:
            if facility.is_active:
                facility.deactivate()
                messages.success(request, "Location deactivated.")
            else:
                facility.activate()
                messages.success(request, "Location activated.")
        except ValidationError as error:
            messages.error(request, validation_message(error))
        return redirect(facility)


class AssetListView(LoginRequiredMixin, ListView):
    model = Asset
    template_name = "facilities/asset_list.html"
    context_object_name = "assets"

    def get_queryset(self):
        queryset = assets_visible_to(self.request.user).select_related(
            "category", "facility"
        )
        if self.request.GET.get("active") == "yes":
            queryset = queryset.filter(is_active=True).exclude(status=Asset.Status.RETIRED)
        query = self.request.GET.get("q", "").strip()
        category = self.request.GET.get("category", "").strip()
        facility = self.request.GET.get("facility", "").strip()
        status = self.request.GET.get("status", "").strip()
        if query:
            queryset = queryset.filter(
                Q(asset_code__icontains=query)
                | Q(name__icontains=query)
                | Q(serial_number__icontains=query)
            )
        if category.isdigit():
            queryset = queryset.filter(category_id=category)
        if facility:
            queryset = queryset.filter(facility__code=facility)
        if status in Asset.Status.values:
            queryset = queryset.filter(status=status)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        visible_assets = assets_visible_to(self.request.user)
        context["categories"] = AssetCategory.objects.filter(
            assets__in=visible_assets
        ).distinct()
        context["facility_options"] = facilities_visible_to(self.request.user)
        paths = visible_location_paths(context["facility_options"])
        for asset in context["assets"]:
            asset.location_path = paths.get(asset.facility_id, asset.facility.name)
        context["asset_statuses"] = Asset.Status.choices
        context["can_manage"] = can_manage_facility_registry(self.request.user)
        return context


class AssetDetailView(LoginRequiredMixin, DetailView):
    model = Asset
    slug_field = "asset_code"
    slug_url_kwarg = "asset_code"
    template_name = "facilities/asset_detail.html"

    def get_queryset(self):
        return assets_visible_to(self.request.user).select_related(
            "category", "facility"
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from maintenance.permissions import (
            WORK_ORDER_UNRESOLVED_STATUSES,
            work_order_history_visible_to,
        )

        context["can_manage"] = can_manage_facility_registry(self.request.user)
        context["show_internal"] = (
            self.request.user.software_role != self.request.user.SoftwareRole.REQUESTER
        )
        context["location_path"] = visible_location_paths(facilities_visible_to(self.request.user)).get(self.object.facility_id)
        context["qr_target"] = self.request.build_absolute_uri(
            self.object.get_absolute_url()
        )
        context["qr_image_url"] = reverse_lazy(
            "facilities:asset-qr", kwargs={"asset_code": self.object.asset_code}
        )
        context["current_work_orders"] = (
            work_order_history_visible_to(self.request.user)
            .filter(
                maintenance_request__asset=self.object,
                status__in=WORK_ORDER_UNRESOLVED_STATUSES,
            )
            .select_related("maintenance_request", "assigned_technician")
            .order_by("due_at", "created_at")
        )
        context["recurring_fault"] = None
        if self.request.user.software_role in {
            self.request.user.SoftwareRole.FACILITY_COORDINATOR,
            self.request.user.SoftwareRole.ADMINISTRATOR,
        }:
            from maintenance.insights import recurring_fault_summary
            context["recurring_fault"] = recurring_fault_summary(
                self.object,
                work_order_history_visible_to(self.request.user),
            )
        return context


class AssetQRCodeView(LoginRequiredMixin, View):
    """Generate an authorization-protected SVG QR for the stable Asset URL."""

    def get(self, request, asset_code):
        import qrcode
        from qrcode.image.svg import SvgPathFillImage

        asset = get_object_or_404(
            assets_visible_to(request.user),
            asset_code=asset_code,
        )
        target = request.build_absolute_uri(asset.get_absolute_url())
        image = qrcode.make(target, image_factory=SvgPathFillImage)
        response = HttpResponse(
            image.to_string(encoding="unicode"),
            content_type="image/svg+xml; charset=utf-8",
        )
        disposition = "attachment" if request.GET.get("download") == "1" else "inline"
        response["Content-Disposition"] = (
            f'{disposition}; filename="campuscare-{asset.asset_code}-qr.svg"'
        )
        response["X-Content-Type-Options"] = "nosniff"
        return response


class AssetCreateView(
    FacilityAdministratorRequiredMixin,
    PageTitleMixin,
    CreateView,
):
    model = Asset
    form_class = AssetForm
    template_name = "facilities/model_form.html"
    page_title = "Add equipment"

    def form_valid(self, form):
        messages.success(self.request, "Equipment registered.")
        return super().form_valid(form)


class AssetUpdateView(
    FacilityAdministratorRequiredMixin,
    PageTitleMixin,
    UpdateView,
):
    model = Asset
    form_class = AssetForm
    slug_field = "asset_code"
    slug_url_kwarg = "asset_code"
    template_name = "facilities/model_form.html"
    page_title = "Edit equipment"

    def form_valid(self, form):
        messages.success(self.request, "Equipment updated.")
        return super().form_valid(form)


class AssetToggleActiveView(FacilityAdministratorRequiredMixin, View):
    def post(self, request, asset_code):
        asset = get_object_or_404(Asset, asset_code=asset_code)
        try:
            if asset.is_active:
                asset.deactivate()
                messages.success(request, "Equipment deactivated.")
            else:
                asset.activate()
                messages.success(request, "Equipment activated.")
        except ValidationError as error:
            messages.error(request, validation_message(error))
        return redirect(asset)


class AssetCategoryListView(FacilityAdministratorRequiredMixin, ListView):
    model = AssetCategory
    template_name = "facilities/asset_category_list.html"
    context_object_name = "categories"


class AssetCategoryCreateView(
    FacilityAdministratorRequiredMixin,
    PageTitleMixin,
    CreateView,
):
    model = AssetCategory
    form_class = AssetCategoryForm
    template_name = "facilities/model_form.html"
    page_title = "Add equipment category"
    success_url = reverse_lazy("facilities:category-list")

    def form_valid(self, form):
        messages.success(self.request, "Equipment category created.")
        return super().form_valid(form)


class AssetCategoryUpdateView(
    FacilityAdministratorRequiredMixin,
    PageTitleMixin,
    UpdateView,
):
    model = AssetCategory
    form_class = AssetCategoryForm
    template_name = "facilities/model_form.html"
    page_title = "Edit equipment category"
    success_url = reverse_lazy("facilities:category-list")

    def form_valid(self, form):
        messages.success(self.request, "Equipment category updated.")
        return super().form_valid(form)


class AssetCategoryToggleActiveView(FacilityAdministratorRequiredMixin, View):
    def post(self, request, pk):
        category = get_object_or_404(AssetCategory, pk=pk)
        category.is_active = not category.is_active
        try:
            category.save()
            messages.success(request, "Equipment category status updated.")
        except ValidationError as error:
            messages.error(request, validation_message(error))
        return redirect("facilities:category-list")


class FacilityScopeBindingListView(FacilityAdministratorRequiredMixin, ListView):
    model = FacilityScopeBinding
    template_name = "facilities/facility_scope_binding_list.html"
    context_object_name = "bindings"

    def get_queryset(self):
        return super().get_queryset().select_related(
            "responsibility_scope", "facility"
        )


class FacilityScopeBindingCreateView(
    FacilityAdministratorRequiredMixin,
    PageTitleMixin,
    CreateView,
):
    model = FacilityScopeBinding
    form_class = FacilityScopeBindingForm
    template_name = "facilities/model_form.html"
    page_title = "Add location coverage"
    success_url = reverse_lazy("facilities:binding-list")

    def form_valid(self, form):
        messages.success(self.request, "Location coverage added.")
        return super().form_valid(form)


class FacilityScopeBindingDeactivateView(
    FacilityAdministratorRequiredMixin,
    View,
):
    def post(self, request, pk):
        binding = get_object_or_404(FacilityScopeBinding, pk=pk)
        if binding.is_active:
            binding.deactivate()
            messages.success(request, "Location coverage deactivated.")
        return redirect("facilities:binding-list")
