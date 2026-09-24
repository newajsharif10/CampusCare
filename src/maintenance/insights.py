"""Deterministic, authorization-compatible v0.9 maintenance indicators."""

from datetime import timedelta

from django.conf import settings
from django.db.models import Count, Q
from django.utils import timezone

from .models import WorkOrder
from .permissions import WORK_ORDER_UNRESOLVED_STATUSES


def escalation_level(work_order, *, at=None):
    """Return 0, 1, or 2 without persisting overdue/escalation as workflow state."""
    at = at or timezone.now()
    if (
        work_order.status not in WORK_ORDER_UNRESOLVED_STATUSES
        or work_order.due_at >= at
    ):
        return 0
    overdue_for = at - work_order.due_at
    if overdue_for >= timedelta(days=settings.ESCALATION_LEVEL_2_DAYS):
        return 2
    if overdue_for >= timedelta(days=settings.ESCALATION_LEVEL_1_DAYS):
        return 1
    return 0


def escalated_work_orders(queryset, level, *, at=None):
    """Filter an already-authorized queryset to one exact derived escalation level."""
    at = at or timezone.now()
    level_one_cutoff = at - timedelta(days=settings.ESCALATION_LEVEL_1_DAYS)
    level_two_cutoff = at - timedelta(days=settings.ESCALATION_LEVEL_2_DAYS)
    base = queryset.filter(status__in=WORK_ORDER_UNRESOLVED_STATUSES)
    if level == 2:
        return base.filter(due_at__lte=level_two_cutoff)
    if level == 1:
        return base.filter(
            due_at__lte=level_one_cutoff,
            due_at__gt=level_two_cutoff,
        )
    return base.none()


def recurring_fault_assets(asset_queryset, work_order_queryset, *, at=None):
    """Annotate authorized Assets meeting the configured corrective-incident rule."""
    at = at or timezone.now()
    cutoff = at - timedelta(days=settings.RECURRING_FAULT_WINDOW_DAYS)
    qualifying = work_order_queryset.filter(created_at__gte=cutoff)
    return (
        asset_queryset.annotate(
            recurring_incident_count=Count(
                "maintenance_requests__work_order",
                filter=Q(maintenance_requests__work_order__in=qualifying),
                distinct=True,
            )
        )
        .filter(recurring_incident_count__gte=settings.RECURRING_FAULT_THRESHOLD)
        .distinct()
    )


def recurring_fault_summary(asset, work_order_queryset, *, at=None):
    """Return the authorized incident count and candidate result for one Asset."""
    at = at or timezone.now()
    cutoff = at - timedelta(days=settings.RECURRING_FAULT_WINDOW_DAYS)
    count = work_order_queryset.filter(
        maintenance_request__asset=asset,
        created_at__gte=cutoff,
    ).count()
    return {
        "candidate": count >= settings.RECURRING_FAULT_THRESHOLD,
        "incident_count": count,
        "threshold": settings.RECURRING_FAULT_THRESHOLD,
        "window_days": settings.RECURRING_FAULT_WINDOW_DAYS,
    }
