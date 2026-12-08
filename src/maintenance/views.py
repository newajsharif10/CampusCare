"""Server-rendered Maintenance Request submission and review views."""

import mimetypes
from pathlib import Path

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.dateparse import parse_date
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from accounts.models import User
from accounts.permissions import AdministratorRequiredMixin
from facilities.models import Asset, Facility
from facilities.permissions import assets_visible_to, facilities_visible_to

from .forms import (
    ApproveAndAssignWorkOrderForm,
    MaintenanceCategoryForm,
    MaintenanceRequestForm,
    PreventiveMaintenanceCompletionForm,
    PreventiveMaintenancePlanForm,
    RejectMaintenanceRequestForm,
    WorkOrderAssignmentForm,
    WorkOrderCreateForm,
    WorkOrderDetailsForm,
    WorkOrderHoldForm,
    WorkOrderMaintenanceNoteForm,
    WorkOrderResolutionForm,
    WorkOrderVerificationForm,
)
from .models import (
    MaintenanceCategory,
    MaintenanceRequest,
    MaintenanceRequestAttachment,
    Notification,
    PreventiveMaintenancePlan,
    WorkOrder,
    WorkOrderEvent,
    WorkOrderMaintenanceNote,
    WorkOrderResolutionAttempt,
    WorkOrderResolutionEvidence,
)
from .status_guide import ISSUE_FILTERS, issue_filter
from .permissions import (
    CoordinatorRequiredMixin,
    MaintenanceRequestAccessMixin,
    PreventiveMaintenanceAccessMixin,
    RequesterRequiredMixin,
    WorkOrderAccessMixin,
    can_assign_work_order,
    can_create_work_order,
    can_execute_work_order,
    can_complete_preventive_maintenance,
    can_manage_preventive_maintenance,
    can_review_maintenance_request,
    can_verify_as_requester,
    maintenance_requests_visible_to,
    overdue_work_orders,
    preventive_maintenance_plans_visible_to,
    work_order_history_visible_to,
    work_orders_visible_to,
)


def reference_query(query, prefix):
    identifier = query[len(prefix):] if query.upper().startswith(prefix) else query
    return identifier or query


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
            "requester", "facility", "asset", "category", "reviewed_by", "work_order"
        )
        query = self.request.GET.get("q", "").strip()
        status = self.request.GET.get("status", "").strip()
        facility = self.request.GET.get("facility", "").strip()
        category = self.request.GET.get("category", "").strip()
        submitted_on = parse_date(self.request.GET.get("submitted_on", "").strip())

        if query:
            queryset = queryset.filter(
                Q(reference__icontains=reference_query(query, "MR-"))
                | Q(title__icontains=query)
                | Q(requester__username__icontains=query)
            )
        queryset = issue_filter(queryset, status)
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
        context["request_statuses"] = ISSUE_FILTERS
        if self.request.user.software_role == User.SoftwareRole.REQUESTER:
            context["request_statuses"] = (("your_action", "Needs your action"), *ISSUE_FILTERS)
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
            "requester",
            "facility",
            "asset",
            "category",
            "reviewed_by",
            "work_order",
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
        context["work_order"] = None
        if self.request.user.software_role in {
            User.SoftwareRole.REQUESTER,
            User.SoftwareRole.FACILITY_COORDINATOR,
            User.SoftwareRole.ADMINISTRATOR,
        }:
            context["work_order"] = getattr(self.object, "work_order", None)
        if context["work_order"]:
            order = context["work_order"]
            context["can_verify"] = can_verify_as_requester(self.request.user, order)
            context["can_assign_existing"] = can_assign_work_order(self.request.user, order)
            context["timeline"] = repair_timeline(order)
        context["can_create_work_order"] = can_create_work_order(
            self.request.user, self.object
        )
        if (
            context["can_review"]
            and self.object.status
            in {
                MaintenanceRequest.Status.SUBMITTED,
                MaintenanceRequest.Status.UNDER_REVIEW,
            }
            and not context["work_order"]
        ):
            context["approve_assign_form"] = ApproveAndAssignWorkOrderForm(
                maintenance_request=self.object
            )
        return context


class MaintenanceRequestCreateView(RequesterRequiredMixin, CreateView):
    model = MaintenanceRequest
    form_class = MaintenanceRequestForm
    template_name = "maintenance/request_form.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def post(self, request, *args, **kwargs):
        # Serializing retries per requester also covers reports without an asset.
        self.object = None
        with transaction.atomic():
            User.objects.select_for_update().get(pk=request.user.pk)
            form = self.get_form()
            try:
                key = form.fields["submission_key"].clean(form.data.get("submission_key"))
            except ValidationError:
                return self.form_invalid(form)
            existing = MaintenanceRequest.objects.filter(requester=request.user, submission_key=key).first()
            if existing:
                return redirect(existing)
            asset_pk = form.data.get("asset", "")
            if asset_pk.isascii() and asset_pk.isdigit() and len(asset_pk) <= 18:
                Asset.objects.select_for_update().filter(pk=int(asset_pk)).first()
            return self.form_valid(form) if form.is_valid() else self.form_invalid(form)

    def form_valid(self, form):
        evidence = form.cleaned_data.get("evidence")
        duplicate_confirmed = getattr(form, "has_duplicate", False) and form.cleaned_data.get("confirm_duplicate")
        try:
            with transaction.atomic():
                self.object = form.save(commit=False)
                self.object.submission_key = form.cleaned_data["submission_key"]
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
        messages.success(self.request, "Issue submitted for review.")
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
        "Issue approved. Set up the repair and choose a technician."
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
            messages.success(request, "Issue rejected. The requester can read your reason.")
        return redirect("maintenance:request-detail", reference=reference)


class ApproveAndAssignView(CoordinatorRequiredMixin, View):
    def get(self, request, reference):
        return redirect("maintenance:request-detail", reference=reference)

    def post(self, request, reference):
        maintenance_request = get_object_or_404(
            maintenance_requests_visible_to(request.user).select_related(
                "facility", "asset", "requester"
            ),
            reference=reference,
        )
        if not can_review_maintenance_request(request.user, maintenance_request):
            messages.error(request, "You are not authorized to review this request.")
            return redirect("maintenance:request-detail", reference=reference)

        form = ApproveAndAssignWorkOrderForm(
            request.POST, maintenance_request=maintenance_request
        )
        if not form.is_valid():
            detail_view = MaintenanceRequestDetailView()
            detail_view.request = request
            detail_view.args = ()
            detail_view.kwargs = {"reference": reference}
            detail_view.object = maintenance_request
            context = detail_view.get_context_data(object=maintenance_request)
            context["approve_assign_form"] = form
            for error in form.non_field_errors():
                messages.error(request, error)
            for field, errors in form.errors.items():
                if field != "__all__":
                    for err in errors:
                        messages.error(
                            request, f"{field.replace('_', ' ').capitalize()}: {err}"
                        )
            return render(request, "maintenance/request_detail.html", context)

        try:
            with transaction.atomic():
                locked_request = get_object_or_404(
                    maintenance_requests_visible_to(request.user)
                    .select_for_update(of=("self",))
                    .select_related("facility"),
                    reference=reference,
                )
                if locked_request.status not in {
                    MaintenanceRequest.Status.SUBMITTED,
                    MaintenanceRequest.Status.UNDER_REVIEW,
                }:
                    messages.error(
                        request,
                        f"Request cannot be approved in its current state ({locked_request.get_status_display()}).",
                    )
                    return redirect("maintenance:request-detail", reference=reference)

                if (
                    hasattr(locked_request, "work_order")
                    or WorkOrder.objects.filter(maintenance_request=locked_request).exists()
                ):
                    messages.error(
                        request, "This request already has an associated Work Order."
                    )
                    return redirect("maintenance:request-detail", reference=reference)

                technician = form.cleaned_data["assigned_technician"]
                priority = form.cleaned_data["priority"]
                due_at = form.cleaned_data["due_at"]

                locked_request.approve(request.user)

                now = timezone.now()
                work_order = WorkOrder(
                    maintenance_request=locked_request,
                    priority=priority,
                    due_at=due_at,
                    status=WorkOrder.Status.ASSIGNED,
                    created_by=request.user,
                    assigned_technician=technician,
                    assigned_by=request.user,
                    assigned_at=now,
                )
                work_order.save()

                WorkOrderEvent.objects.create(
                    work_order=work_order,
                    event_type=WorkOrderEvent.EventType.ASSIGNED,
                    from_status="",
                    to_status=WorkOrder.Status.ASSIGNED,
                    actor=request.user,
                    note=f"Approved and directly assigned to {technician.get_full_name() or technician.username}.",
                    occurred_at=now,
                )

                Notification.objects.create(
                    recipient=technician,
                    event_type=Notification.EventType.WORK_ASSIGNED,
                    title="New Work Order assigned",
                    message=f"Work Order for '{locked_request.title}' has been assigned to you.",
                    target_path=work_order.get_absolute_url(),
                )
        except IntegrityError:
            messages.error(
                request,
                "A database conflict occurred or a Work Order already exists for this request.",
            )
            return redirect("maintenance:request-detail", reference=reference)
        except ValidationError as error:
            messages.error(request, validation_message(error))
            return redirect("maintenance:request-detail", reference=reference)

        messages.success(
            request,
            f"Issue approved and assigned to {technician.get_full_name() or technician.username}.",
        )
        return redirect(work_order)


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
        messages.success(self.request, "Issue category created.")
        return super().form_valid(form)


class MaintenanceCategoryUpdateView(AdministratorRequiredMixin, UpdateView):
    model = MaintenanceCategory
    form_class = MaintenanceCategoryForm
    template_name = "maintenance/category_form.html"
    success_url = reverse_lazy("maintenance:category-list")

    def form_valid(self, form):
        messages.success(self.request, "Issue category updated.")
        return super().form_valid(form)


class MaintenanceCategoryToggleActiveView(AdministratorRequiredMixin, View):
    def post(self, request, pk):
        category = get_object_or_404(MaintenanceCategory, pk=pk)
        if category.is_active:
            category.deactivate()
            messages.success(request, "Issue category deactivated.")
        else:
            category.activate()
            messages.success(request, "Issue category activated.")
        return redirect("maintenance:category-list")


class WorkOrderListView(WorkOrderAccessMixin, ListView):
    model = WorkOrder
    template_name = "maintenance/work_order_list.html"
    context_object_name = "work_orders"
    paginate_by = 25

    def authorized_queryset(self):
        return work_orders_visible_to(self.request.user)

    def get_queryset(self):
        queryset = self.authorized_queryset().select_related(
            "maintenance_request",
            "maintenance_request__facility",
            "maintenance_request__asset",
            "maintenance_request__category",
            "created_by",
            "assigned_technician",
            "assigned_by",
        )
        query = self.request.GET.get("q", "").strip()
        status = self.request.GET.get("status", "").strip()
        priority = self.request.GET.get("priority", "").strip()
        facility = self.request.GET.get("facility", "").strip()
        technician = self.request.GET.get("technician", "").strip()
        due_on = parse_date(self.request.GET.get("due_on", "").strip())
        overdue = self.request.GET.get("overdue", "").strip()

        if query:
            queryset = queryset.filter(
                Q(reference__icontains=reference_query(query, "WO-"))
                | Q(maintenance_request__reference__icontains=reference_query(query, "MR-"))
                | Q(maintenance_request__title__icontains=query)
            )
        if status == "active":
            queryset = queryset.exclude(status__in=(WorkOrder.Status.CLOSED, WorkOrder.Status.OPEN))
        elif status in WorkOrder.Status.values:
            queryset = queryset.filter(status=status)
        if priority in WorkOrder.Priority.values:
            queryset = queryset.filter(priority=priority)
        if facility:
            queryset = queryset.filter(maintenance_request__facility__code=facility)
        if technician.isdigit():
            queryset = queryset.filter(assigned_technician_id=technician)
        if due_on:
            queryset = queryset.filter(due_at__date=due_on)
        if overdue == "yes":
            queryset = overdue_work_orders(queryset)
        elif overdue == "no":
            queryset = queryset.exclude(
                pk__in=overdue_work_orders(queryset).values("pk")
            )
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        authorized = self.authorized_queryset()
        context["work_order_statuses"] = [("active", "Active repairs"), *[
            (value, {"open": "Awaiting assignment", "verification_pending": "Needs Verification"}.get(value, label))
            for value, label in WorkOrder.Status.choices
        ]]
        context["work_order_priorities"] = WorkOrder.Priority.choices
        context["facility_options"] = Facility.objects.filter(
            maintenance_requests__work_order__in=authorized
        ).distinct()
        context["technician_options"] = User.objects.filter(
            work_orders_assigned__in=authorized
        ).distinct().order_by("username")
        context["show_management"] = self.request.user.software_role in {
            User.SoftwareRole.FACILITY_COORDINATOR,
            User.SoftwareRole.ADMINISTRATOR,
        }
        context["is_technician"] = (
            self.request.user.software_role
            == User.SoftwareRole.MAINTENANCE_TECHNICIAN
        )
        return context


def repair_timeline(order):
    """Merge recorded transitions with retained milestones from older orders."""
    entries = []
    recorded = set()
    for event in order.events.select_related("actor"):
        recorded.add((event.event_type, event.occurred_at))
        entries.append((event.occurred_at, event.get_event_type_display(), event.actor, event.note))

    def milestone(kind, when, actor, note=""):
        if when and (kind, when) not in recorded:
            entries.append((when, kind.label, actor, note))

    kind = WorkOrderEvent.EventType
    milestone(kind.CREATED, order.created_at, order.created_by)
    milestone(kind.ASSIGNED, order.assigned_at, order.assigned_by)
    milestone(kind.STARTED, order.started_at, order.assigned_technician)
    milestone(kind.HELD, order.held_at, order.assigned_technician, order.hold_reason)
    for note in order.maintenance_notes.all():
        entries.append((note.created_at, "Progress note", note.technician, note.note))
    for attempt in order.resolution_attempts.all():
        milestone(kind.RESOLUTION_SUBMITTED, attempt.submitted_at, attempt.submitted_by, attempt.resolution_summary)
        decision = getattr(attempt, "verification", None)
        if decision:
            outcome = kind.CLOSED if decision.outcome == "fixed" else kind.REOPENED
            milestone(outcome, decision.verified_at, decision.verifier, decision.comment)
    return sorted(entries, key=lambda entry: entry[0])


class WorkOrderDetailView(WorkOrderAccessMixin, DetailView):
    model = WorkOrder
    slug_field = "reference"
    slug_url_kwarg = "reference"
    template_name = "maintenance/work_order_detail.html"
    context_object_name = "work_order"

    def get_queryset(self):
        return work_orders_visible_to(self.request.user).select_related(
            "maintenance_request",
            "maintenance_request__requester",
            "maintenance_request__facility",
            "maintenance_request__asset",
            "maintenance_request__category",
            "created_by",
            "assigned_technician",
            "assigned_by",
            "resolution_submitted_by",
        ).prefetch_related(
            "maintenance_notes__technician",
            "resolution_attempts__evidence",
            "resolution_attempts__verification__verifier",
            "resolution_attempts__submitted_by",
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["timeline"] = repair_timeline(self.object)
        context["can_assign"] = can_assign_work_order(
            self.request.user, self.object
        )
        context["show_management"] = self.request.user.software_role in {
            User.SoftwareRole.FACILITY_COORDINATOR,
            User.SoftwareRole.ADMINISTRATOR,
        }
        context["can_start"] = can_execute_work_order(
            self.request.user, self.object
        ) and self.object.status == WorkOrder.Status.ASSIGNED
        context["can_update_work"] = can_execute_work_order(
            self.request.user, self.object
        ) and self.object.status == WorkOrder.Status.IN_PROGRESS
        context["can_resume"] = can_execute_work_order(
            self.request.user, self.object
        ) and self.object.status == WorkOrder.Status.ON_HOLD
        context["can_resume_reopened"] = can_execute_work_order(
            self.request.user, self.object
        ) and self.object.status == WorkOrder.Status.REOPENED
        return context


class WorkOrderCreateView(CoordinatorRequiredMixin, View):
    template_name = "maintenance/work_order_form.html"

    def get_maintenance_request(self, reference, lock=False):
        queryset = maintenance_requests_visible_to(self.request.user).filter(
            status=MaintenanceRequest.Status.APPROVED
        ).select_related("requester", "facility", "asset", "category")
        if lock:
            queryset = queryset.select_for_update(of=("self",))
        return get_object_or_404(queryset, reference=reference)

    def render_form(self, maintenance_request, form):
        return render(
            self.request,
            self.template_name,
            {"maintenance_request": maintenance_request, "form": form},
        )

    def get(self, request, reference):
        maintenance_request = self.get_maintenance_request(reference)
        existing = WorkOrder.objects.filter(
            maintenance_request=maintenance_request
        ).first()
        if existing:
            messages.info(request, "This issue already has a repair.")
            return redirect(existing)
        return self.render_form(maintenance_request, WorkOrderCreateForm())

    def post(self, request, reference):
        maintenance_request = self.get_maintenance_request(reference)
        form = WorkOrderCreateForm(request.POST)
        if not form.is_valid():
            return self.render_form(maintenance_request, form)

        try:
            with transaction.atomic():
                maintenance_request = self.get_maintenance_request(
                    reference, lock=True
                )
                existing = WorkOrder.objects.filter(
                    maintenance_request=maintenance_request
                ).first()
                if existing:
                    messages.info(request, "This issue already has a repair.")
                    return redirect(existing)
                work_order = WorkOrder(
                    maintenance_request=maintenance_request,
                    priority=form.cleaned_data["priority"],
                    due_at=form.cleaned_data["due_at"],
                    created_by=request.user,
                )
                work_order.save()
                WorkOrderEvent.objects.create(
                    work_order=work_order,
                    event_type=WorkOrderEvent.EventType.CREATED,
                    from_status="",
                    to_status=WorkOrder.Status.OPEN,
                    actor=request.user,
                    note="Work Order created from an approved Maintenance Request.",
                    occurred_at=work_order.created_at,
                )
        except IntegrityError:
            existing = WorkOrder.objects.filter(
                maintenance_request=maintenance_request
            ).first()
            if existing:
                messages.info(request, "This issue already has a repair.")
                return redirect(existing)
            raise
        except ValidationError as error:
            form.add_error(None, validation_message(error))
            return self.render_form(maintenance_request, form)

        messages.success(
            request,
            "Work Order created Open. Technician assignment remains a separate action.",
        )
        return redirect(work_order)


class WorkOrderAssignView(CoordinatorRequiredMixin, View):
    template_name = "maintenance/work_order_assign_form.html"

    def get_work_order(self, reference, lock=False):
        queryset = work_orders_visible_to(self.request.user).select_related(
            "maintenance_request",
            "maintenance_request__facility",
            "assigned_technician",
        )
        if lock:
            queryset = queryset.select_for_update(of=("self",))
        return get_object_or_404(queryset, reference=reference)

    def render_form(self, work_order, form):
        return render(
            self.request,
            self.template_name,
            {"work_order": work_order, "form": form},
        )

    def get(self, request, reference):
        work_order = self.get_work_order(reference)
        if not can_assign_work_order(request.user, work_order):
            messages.info(request, "This repair is no longer available for assignment.")
            return redirect(work_order)
        return self.render_form(
            work_order, WorkOrderAssignmentForm(work_order=work_order)
        )

    def post(self, request, reference):
        with transaction.atomic():
            work_order = self.get_work_order(reference, lock=True)
            if not can_assign_work_order(request.user, work_order):
                messages.error(request, "This repair is no longer available for assignment.")
                return redirect(work_order)
            form = WorkOrderAssignmentForm(
                request.POST, work_order=work_order
            )
            if not form.is_valid():
                return self.render_form(work_order, form)
            try:
                work_order.assign(form.cleaned_data["technician"], request.user)
            except ValidationError as error:
                form.add_error(None, validation_message(error))
                return self.render_form(work_order, form)

        messages.success(request, "Technician assigned.")
        return redirect(work_order)


class TechnicianWorkOrderMixin(WorkOrderAccessMixin):
    """Resolve only visible assigned work and recheck execution authorization."""

    def get_work_order(self, reference, lock=False):
        queryset = work_orders_visible_to(self.request.user).select_related(
            "maintenance_request",
            "maintenance_request__facility",
            "maintenance_request__asset",
            "assigned_technician",
        )
        if lock:
            queryset = queryset.select_for_update(of=("self",))
        work_order = get_object_or_404(queryset, reference=reference)
        if not can_execute_work_order(self.request.user, work_order):
            raise PermissionDenied
        return work_order


class WorkOrderStartView(TechnicianWorkOrderMixin, View):
    def post(self, request, reference):
        try:
            with transaction.atomic():
                work_order = self.get_work_order(reference, lock=True)
                work_order.start_work(request.user)
        except ValidationError as error:
            messages.error(request, validation_message(error))
        else:
            messages.success(request, "Work started and accountability recorded.")
        return redirect("maintenance:work-order-detail", reference=reference)


class WorkOrderDetailsView(TechnicianWorkOrderMixin, View):
    template_name = "maintenance/work_order_details_form.html"

    def render_form(self, work_order, form):
        return render(
            self.request,
            self.template_name,
            {"work_order": work_order, "form": form},
        )

    def get(self, request, reference):
        work_order = self.get_work_order(reference)
        if work_order.status != WorkOrder.Status.IN_PROGRESS:
            messages.error(request, "Work details require In Progress status.")
            return redirect(work_order)
        return self.render_form(
            work_order,
            WorkOrderDetailsForm(
                initial={
                    "diagnosis": work_order.diagnosis,
                    "repair_action": work_order.repair_action,
                    "materials_used_note": work_order.materials_used_note,
                }
            ),
        )

    def post(self, request, reference):
        form = WorkOrderDetailsForm(request.POST)
        work_order = self.get_work_order(reference)
        if not form.is_valid():
            return self.render_form(work_order, form)
        try:
            with transaction.atomic():
                work_order = self.get_work_order(reference, lock=True)
                work_order.update_work_details(
                    request.user,
                    diagnosis=form.cleaned_data["diagnosis"],
                    repair_action=form.cleaned_data["repair_action"],
                    materials_used_note=form.cleaned_data["materials_used_note"],
                )
        except ValidationError as error:
            form.add_error(None, validation_message(error))
            return self.render_form(work_order, form)
        messages.success(request, "Diagnosis and work details updated.")
        return redirect(work_order)


class WorkOrderMaintenanceNoteAddView(TechnicianWorkOrderMixin, View):
    def post(self, request, reference):
        form = WorkOrderMaintenanceNoteForm(request.POST)
        work_order = self.get_work_order(reference)
        if not form.is_valid():
            messages.error(request, "A meaningful progress note is required.")
            return redirect(work_order)
        try:
            with transaction.atomic():
                work_order = self.get_work_order(reference, lock=True)
                WorkOrderMaintenanceNote.objects.create(
                    work_order=work_order,
                    technician=request.user,
                    note=form.cleaned_data["note"],
                )
        except ValidationError as error:
            messages.error(request, validation_message(error))
        else:
            messages.success(request, "Progress note added.")
        return redirect(work_order)


class WorkOrderHoldView(TechnicianWorkOrderMixin, View):
    template_name = "maintenance/work_order_hold_form.html"

    def render_form(self, work_order, form):
        return render(
            self.request,
            self.template_name,
            {"work_order": work_order, "form": form},
        )

    def get(self, request, reference):
        work_order = self.get_work_order(reference)
        if work_order.status != WorkOrder.Status.IN_PROGRESS:
            messages.error(request, "Only In Progress work can be placed On Hold.")
            return redirect(work_order)
        return self.render_form(work_order, WorkOrderHoldForm())

    def post(self, request, reference):
        form = WorkOrderHoldForm(request.POST)
        work_order = self.get_work_order(reference)
        if not form.is_valid():
            return self.render_form(work_order, form)
        try:
            with transaction.atomic():
                work_order = self.get_work_order(reference, lock=True)
                work_order.place_on_hold(
                    request.user, form.cleaned_data["hold_reason"]
                )
        except ValidationError as error:
            form.add_error(None, validation_message(error))
            return self.render_form(work_order, form)
        messages.success(request, "Repair placed on hold.")
        return redirect(work_order)


class WorkOrderResumeView(TechnicianWorkOrderMixin, View):
    def post(self, request, reference):
        try:
            with transaction.atomic():
                work_order = self.get_work_order(reference, lock=True)
                work_order.resume_work(request.user)
        except ValidationError as error:
            messages.error(request, validation_message(error))
        else:
            messages.success(request, "Work resumed In Progress.")
        return redirect("maintenance:work-order-detail", reference=reference)


class WorkOrderResumeReopenedView(TechnicianWorkOrderMixin, View):
    def post(self, request, reference):
        try:
            with transaction.atomic():
                work_order = self.get_work_order(reference, lock=True)
                work_order.resume_reopened_work(request.user)
        except ValidationError as error:
            messages.error(request, validation_message(error))
        else:
            messages.success(request, "Reopened work resumed In Progress.")
        return redirect("maintenance:work-order-detail", reference=reference)


class WorkOrderResolutionView(TechnicianWorkOrderMixin, View):
    template_name = "maintenance/work_order_resolution_form.html"

    def render_form(self, work_order, form):
        return render(
            self.request,
            self.template_name,
            {"work_order": work_order, "form": form},
        )

    def get(self, request, reference):
        work_order = self.get_work_order(reference)
        if work_order.status != WorkOrder.Status.IN_PROGRESS:
            messages.error(request, "Resolution requires In Progress status.")
            return redirect(work_order)
        return self.render_form(work_order, WorkOrderResolutionForm())

    def post(self, request, reference):
        form = WorkOrderResolutionForm(request.POST, request.FILES)
        work_order = self.get_work_order(reference)
        if not form.is_valid():
            return self.render_form(work_order, form)

        try:
            with transaction.atomic():
                work_order = self.get_work_order(reference, lock=True)
                work_order.submit_resolution(
                    request.user,
                    form.cleaned_data["resolution_summary"],
                    evidence_file=form.cleaned_data["evidence"],
                    caption=form.cleaned_data["caption"],
                )
        except (OSError, ValidationError) as error:
            message = (
                validation_message(error)
                if isinstance(error, ValidationError)
                else "The resolution evidence could not be stored."
            )
            form.add_error(None, message)
            return self.render_form(work_order, form)

        messages.success(
            request,
            "Repair submitted for requester verification.",
        )
        return redirect(work_order)


class WorkOrderResolutionEvidenceView(LoginRequiredMixin, View):
    def get(self, request, pk):
        evidence = get_object_or_404(
            WorkOrderResolutionEvidence.objects.select_related(
                "resolution_attempt",
                "resolution_attempt__work_order",
            ).filter(
                resolution_attempt__work_order__in=work_order_history_visible_to(
                    request.user
                )
            ),
            pk=pk,
        )
        try:
            file_handle = evidence.file.open("rb")
        except (FileNotFoundError, OSError):
            raise Http404("Resolution evidence file is unavailable.")
        content_type = mimetypes.guess_type(Path(evidence.file.name).name)[0]
        response = FileResponse(
            file_handle,
            content_type=content_type or "application/octet-stream",
        )
        response["X-Content-Type-Options"] = "nosniff"
        return response


class WorkOrderVerificationView(RequesterRequiredMixin, View):
    template_name = "maintenance/work_order_verification_form.html"

    def get_work_order(self, reference, lock=False):
        queryset = WorkOrder.objects.filter(
            maintenance_request__requester=self.request.user
        ).select_related(
            "maintenance_request",
            "maintenance_request__requester",
            "maintenance_request__facility",
            "maintenance_request__asset",
            "assigned_technician",
            "resolution_submitted_by",
        ).prefetch_related("resolution_attempts__evidence")
        if lock:
            queryset = queryset.select_for_update(of=("self",))
        return get_object_or_404(queryset, reference=reference)

    def pending_attempt(self, work_order):
        return work_order.resolution_attempts.filter(
            verification__isnull=True
        ).order_by("-attempt_number").first()

    def render_form(self, work_order, form=None):
        attempt = self.pending_attempt(work_order)
        if form is None:
            form = WorkOrderVerificationForm(initial={"attempt_id": attempt.pk if attempt else None})
        return render(
            self.request,
            self.template_name,
            {
                "work_order": work_order,
                "resolution_attempt": attempt,
                "form": form,
            },
        )

    def get(self, request, reference):
        work_order = self.get_work_order(reference)
        if not can_verify_as_requester(request.user, work_order):
            messages.error(request, "This repair is not awaiting your verification.")
            return redirect(work_order.maintenance_request)
        return self.render_form(work_order)

    def post(self, request, reference):
        work_order = self.get_work_order(reference)
        form = WorkOrderVerificationForm(request.POST)
        if not form.is_valid():
            return self.render_form(work_order, form)
        try:
            with transaction.atomic():
                work_order = self.get_work_order(reference, lock=True)
                work_order.verify_resolution(
                    request.user,
                    form.cleaned_data["outcome"],
                    form.cleaned_data["comment"],
                    attempt_id=form.cleaned_data["attempt_id"],
                )
        except (IntegrityError, ValidationError) as error:
            form.add_error(
                None,
                validation_message(error)
                if isinstance(error, ValidationError)
                else "This resolution has already been verified.",
            )
            return self.render_form(work_order, form)
        messages.success(request, "Your verification decision has been recorded.")
        return redirect(work_order.maintenance_request)


class WorkOrderHistoryView(LoginRequiredMixin, View):
    def get(self, request, reference):
        work_order = get_object_or_404(
            work_order_history_visible_to(request.user)
            .select_related(
                "maintenance_request",
                "maintenance_request__requester",
                "maintenance_request__facility",
                "maintenance_request__asset",
                "maintenance_request__category",
                "created_by",
                "assigned_technician",
                "assigned_by",
            )
            .prefetch_related(
                "events__actor",
                "maintenance_notes",
                "resolution_attempts__submitted_by",
                "resolution_attempts__evidence",
                "resolution_attempts__verification__verifier",
            ),
            reference=reference,
        )
        return render(
            request,
            "maintenance/work_order_history.html",
            {"work_order": work_order},
        )


class AssetMaintenanceHistoryView(LoginRequiredMixin, View):
    def get(self, request, asset_code):
        asset = get_object_or_404(
            assets_visible_to(request.user).select_related("facility", "category"),
            asset_code=asset_code,
        )
        work_orders = (
            work_order_history_visible_to(request.user)
            .filter(maintenance_request__asset=asset)
            .select_related(
                "maintenance_request",
                "maintenance_request__category",
                "assigned_technician",
            )
            .prefetch_related("resolution_attempts__verification")
        )
        recurring_fault = None
        if request.user.software_role in {
            User.SoftwareRole.FACILITY_COORDINATOR,
            User.SoftwareRole.ADMINISTRATOR,
        }:
            from .insights import recurring_fault_summary

            recurring_fault = recurring_fault_summary(
                asset,
                work_order_history_visible_to(request.user),
            )
        return render(
            request,
            "maintenance/asset_maintenance_history.html",
            {
                "asset": asset,
                "work_orders": work_orders,
                "recurring_fault": recurring_fault,
            },
        )


class FacilityMaintenanceHistoryView(LoginRequiredMixin, View):
    def get(self, request, code):
        facility = get_object_or_404(facilities_visible_to(request.user), code=code)
        work_orders = (
            work_order_history_visible_to(request.user)
            .filter(maintenance_request__facility=facility)
            .select_related(
                "maintenance_request",
                "maintenance_request__asset",
                "maintenance_request__category",
                "assigned_technician",
            )
            .prefetch_related("resolution_attempts__verification")
        )
        return render(
            request,
            "maintenance/facility_maintenance_history.html",
            {"facility": facility, "work_orders": work_orders},
        )


class PreventiveMaintenancePlanListView(PreventiveMaintenanceAccessMixin, ListView):
    model = PreventiveMaintenancePlan
    template_name = "maintenance/preventive_maintenance_list.html"
    context_object_name = "plans"
    paginate_by = 25

    def authorized_queryset(self):
        return preventive_maintenance_plans_visible_to(self.request.user)

    def get_queryset(self):
        queryset = self.authorized_queryset().select_related(
            "facility", "asset", "category", "assigned_technician", "created_by"
        )
        facility = self.request.GET.get("facility", "").strip()
        asset = self.request.GET.get("asset", "").strip()
        active = self.request.GET.get("active", "").strip()
        due = self.request.GET.get("due", "").strip()
        if facility:
            queryset = queryset.filter(facility__code=facility)
        if asset:
            queryset = queryset.filter(asset__asset_code=asset)
        if active in {"yes", "no"}:
            queryset = queryset.filter(is_active=active == "yes")
        if due == "yes":
            queryset = queryset.filter(is_active=True, next_due_at__lte=timezone.now())
        elif due == "no":
            queryset = queryset.filter(
                Q(is_active=False) | Q(next_due_at__gt=timezone.now())
            )
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        authorized = self.authorized_queryset()
        context["facility_options"] = Facility.objects.filter(
            preventive_maintenance_plans__in=authorized
        ).distinct()
        context["asset_options"] = Asset.objects.filter(
            preventive_maintenance_plans__in=authorized
        ).distinct()
        context["can_create"] = self.request.user.software_role in {
            User.SoftwareRole.FACILITY_COORDINATOR,
            User.SoftwareRole.ADMINISTRATOR,
        }
        return context


class PreventiveMaintenancePlanDetailView(PreventiveMaintenanceAccessMixin, DetailView):
    model = PreventiveMaintenancePlan
    template_name = "maintenance/preventive_maintenance_detail.html"
    context_object_name = "plan"

    def get_queryset(self):
        return preventive_maintenance_plans_visible_to(self.request.user).select_related(
            "facility", "asset", "category", "assigned_technician", "created_by"
        ).prefetch_related("completions__completed_by")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["can_manage"] = can_manage_preventive_maintenance(
            self.request.user, self.object.facility
        )
        context["can_complete"] = can_complete_preventive_maintenance(
            self.request.user, self.object
        ) and self.object.is_due
        return context


class PreventiveMaintenancePlanCreateView(LoginRequiredMixin, View):
    template_name = "maintenance/preventive_maintenance_form.html"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.software_role not in {
            User.SoftwareRole.FACILITY_COORDINATOR,
            User.SoftwareRole.ADMINISTRATOR,
        }:
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def render_form(self, form):
        return render(request=self.request, template_name=self.template_name, context={"form": form})

    def get(self, request):
        return self.render_form(PreventiveMaintenancePlanForm(user=request.user))

    def post(self, request):
        form = PreventiveMaintenancePlanForm(request.POST, user=request.user)
        if not form.is_valid():
            return self.render_form(form)
        plan = form.save(commit=False)
        plan.created_by = request.user
        try:
            plan.save()
        except ValidationError as error:
            form.add_error(None, validation_message(error))
            return self.render_form(form)
        messages.success(request, "Preventive Maintenance plan created.")
        return redirect(plan)


class PreventiveMaintenancePlanUpdateView(PreventiveMaintenanceAccessMixin, View):
    template_name = "maintenance/preventive_maintenance_form.html"

    def get_plan(self, pk):
        plan = get_object_or_404(
            preventive_maintenance_plans_visible_to(self.request.user), pk=pk
        )
        if not can_manage_preventive_maintenance(self.request.user, plan.facility):
            raise PermissionDenied
        return plan

    def render_form(self, plan, form):
        return render(
            self.request,
            self.template_name,
            {"plan": plan, "form": form},
        )

    def get(self, request, pk):
        plan = self.get_plan(pk)
        return self.render_form(
            plan, PreventiveMaintenancePlanForm(instance=plan, user=request.user)
        )

    def post(self, request, pk):
        plan = self.get_plan(pk)
        form = PreventiveMaintenancePlanForm(
            request.POST, instance=plan, user=request.user
        )
        if not form.is_valid():
            return self.render_form(plan, form)
        try:
            form.save()
        except ValidationError as error:
            form.add_error(None, validation_message(error))
            return self.render_form(plan, form)
        messages.success(request, "Preventive Maintenance plan updated.")
        return redirect(plan)


class PreventiveMaintenanceCompletionView(PreventiveMaintenanceAccessMixin, View):
    template_name = "maintenance/preventive_maintenance_completion_form.html"

    def get_plan(self, pk):
        plan = get_object_or_404(
            preventive_maintenance_plans_visible_to(self.request.user).select_related(
                "facility", "assigned_technician"
            ),
            pk=pk,
        )
        if not can_complete_preventive_maintenance(self.request.user, plan):
            raise PermissionDenied
        return plan

    def render_form(self, plan, form):
        return render(
            self.request,
            self.template_name,
            {"plan": plan, "form": form},
        )

    def get(self, request, pk):
        plan = self.get_plan(pk)
        if not plan.is_due:
            messages.error(request, "This PM occurrence is not due yet.")
            return redirect(plan)
        return self.render_form(plan, PreventiveMaintenanceCompletionForm())

    def post(self, request, pk):
        plan = self.get_plan(pk)
        form = PreventiveMaintenanceCompletionForm(request.POST)
        if not form.is_valid():
            return self.render_form(plan, form)
        try:
            plan.complete(request.user, form.cleaned_data["note"])
        except (IntegrityError, ValidationError) as error:
            form.add_error(
                None,
                validation_message(error)
                if isinstance(error, ValidationError)
                else "This PM occurrence was already completed.",
            )
            return self.render_form(plan, form)
        messages.success(request, "PM completion recorded and next due date advanced.")
        return redirect(plan)
