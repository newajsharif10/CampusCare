"""Small global UI context derived from the authenticated user."""

from django.conf import settings

from .models import Notification


def notification_summary(request):
    if not request.user.is_authenticated:
        return {"unread_notification_count": 0, "is_ruet_demo": getattr(settings, "IS_RUET_DEMO", False)}
    return {
        "is_ruet_demo": getattr(settings, "IS_RUET_DEMO", False),
        "unread_notification_count": Notification.objects.filter(
            recipient=request.user,
            read_at__isnull=True,
        ).count()
    }
