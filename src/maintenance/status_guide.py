"""Issue progress for authorized records, shared by lists, detail pages and filters."""

from dataclasses import dataclass

from django.db.models import F, Q
from django.utils import timezone

from .models import MaintenanceRequest, WorkOrder
from .permissions import WORK_ORDER_UNRESOLVED_STATUSES


STAGES = ("Pending", "Assigned", "In Progress", "Needs Verification", "Closed")


@dataclass(frozen=True)
class Progress:
    index: int
    tone: str
    actor: str
    hint: str
    exception: str = ""

    @property
    def label(self):
        return STAGES[self.index]


R = MaintenanceRequest.Status
W = WorkOrder.Status
STATES = {
    R.SUBMITTED: Progress(0, "warning", "Coordinator", "Review the issue and assign a technician."),
    R.UNDER_REVIEW: Progress(0, "warning", "Coordinator", "Finish the review and record a decision.", "Under Review"),
    R.APPROVED: Progress(0, "warning", "Coordinator", "Set up the repair and assign a technician.", "Awaiting assignment"),
    R.REJECTED: Progress(0, "danger", "Requester", "Read the reason below. Review has ended.", "Rejected"),
    W.OPEN: Progress(0, "warning", "Coordinator", "Choose an eligible technician for this location.", "Awaiting assignment"),
    W.ASSIGNED: Progress(1, "info", "Technician", "Start work at the reported location."),
    W.IN_PROGRESS: Progress(2, "primary", "Technician", "Record the repair and submit evidence."),
    W.ON_HOLD: Progress(2, "warning", "Technician", "Resume when the reason for the hold clears.", "On Hold"),
    W.REOPENED: Progress(2, "danger", "Technician", "Read the feedback and continue the repair.", "Reopened"),
    W.VERIFICATION_PENDING: Progress(3, "warning", "Requester", "Check the repair and record your decision."),
    W.CLOSED: Progress(4, "success", "Complete", "The repair was confirmed. Its history is available."),
}


def issue_progress(record):
    order = record if isinstance(record, WorkOrder) else getattr(record, "work_order", None)
    state = STATES[order.status if order else record.status]
    return state, order


ISSUE_FILTERS = (
    ("active", "Active issues"), ("underway", "Active repairs"), ("pending", "Pending"), ("assigned", "Assigned"),
    ("repairing", "In Progress"), ("verification_pending", "Needs Verification"),
    ("closed", "Closed"), ("on_hold", "On Hold"), ("reopened", "Reopened"),
    ("rejected", "Rejected"), ("overdue", "Overdue"),
)


def issue_filter(queryset, status):
    """Use identical counting and filtering rules for cards and their destinations."""
    if status == "active":
        return queryset.exclude(status=R.REJECTED).exclude(work_order__status=W.CLOSED)
    if status == "your_action":
        return queryset.filter(work_order__status=W.VERIFICATION_PENDING).exclude(
            requester_id=F("work_order__assigned_technician_id")
        ).exclude(requester_id=F("work_order__resolution_submitted_by_id"))
    if status == "pending":
        return queryset.exclude(status=R.REJECTED).filter(Q(work_order__isnull=True) | Q(work_order__status=W.OPEN))
    if status == "repairing":
        return queryset.filter(work_order__status__in=(W.IN_PROGRESS, W.ON_HOLD, W.REOPENED))
    if status == "underway":
        return queryset.filter(work_order__status__in=(W.ASSIGNED, W.IN_PROGRESS, W.ON_HOLD, W.REOPENED, W.VERIFICATION_PENDING))
    if status == "overdue":
        return queryset.filter(work_order__status__in=WORK_ORDER_UNRESOLVED_STATUSES, work_order__due_at__lt=timezone.now())
    if status == "awaiting_review":
        return queryset.filter(status__in=(R.SUBMITTED, R.UNDER_REVIEW))
    if status in W.values:
        return queryset.filter(work_order__status=status)
    if status in R.values:
        return queryset.filter(status=status)
    return queryset
