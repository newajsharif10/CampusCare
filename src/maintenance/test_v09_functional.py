"""Confirmed v0.9 notification, audit, QR, escalation, and recurrence tests."""

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import ResponsibilityAssignment, User
from facilities.models import FacilityScopeBinding

from .insights import escalated_work_orders, escalation_level, recurring_fault_summary
from .models import Notification, WorkOrder, WorkOrderEvent, WorkOrderVerification
from .test_technician_workflow import TechnicianWorkflowTestBase


class NotificationAndAuditTests(TechnicianWorkflowTestBase):
    def test_request_decisions_notify_only_originating_requester(self):
        maintenance_request = self.make_request(title="Notification approval")
        maintenance_request.start_review(self.coordinator)
        maintenance_request.approve(self.coordinator)

        notification = Notification.objects.get()
        self.assertEqual(notification.recipient, self.requester)
        self.assertEqual(notification.event_type, Notification.EventType.REQUEST_APPROVED)
        self.assertEqual(notification.target_path, maintenance_request.get_absolute_url())
        self.assertFalse(notification.is_read)

    def test_assignment_records_event_and_server_owned_technician_notification(self):
        work_order = self.create_work_order()

        work_order.assign(self.technician, self.coordinator)

        event = work_order.events.get()
        self.assertEqual(event.event_type, WorkOrderEvent.EventType.ASSIGNED)
        self.assertEqual(event.actor, self.coordinator)
        notification = Notification.objects.get(event_type=Notification.EventType.WORK_ASSIGNED)
        self.assertEqual(notification.recipient, self.technician)
        self.assertNotEqual(notification.recipient, self.second_technician)

    def test_resolution_and_verification_notify_the_correct_safe_recipient(self):
        work_order = self.started_work_order(asset_marker=None)
        self.record_required_work_details(work_order)
        self.submit_valid_resolution(work_order)

        ready = Notification.objects.get(
            event_type=Notification.EventType.RESOLUTION_SUBMITTED
        )
        self.assertEqual(ready.recipient, self.requester)
        self.assertEqual(
            ready.target_path,
            reverse("maintenance:work-order-verify", args=[work_order.reference]),
        )

        work_order.verify_resolution(
            self.requester,
            WorkOrderVerification.Outcome.FIXED,
            "Repair confirmed.",
            attempt_id=work_order.resolution_attempts.latest("attempt_number").pk,
        )
        closed = Notification.objects.get(event_type=Notification.EventType.WORK_CLOSED)
        self.assertEqual(closed.recipient, self.technician)

    def test_work_order_status_events_are_append_only_and_preserve_first_start(self):
        work_order = self.assigned_work_order(asset_marker=None)
        work_order.start_work(self.technician)
        first_started_at = work_order.started_at
        work_order.place_on_hold(self.technician, "Awaiting safe electrical isolation.")
        work_order.resume_work(self.technician)

        self.assertEqual(
            list(work_order.events.values_list("event_type", flat=True)),
            [
                WorkOrderEvent.EventType.ASSIGNED,
                WorkOrderEvent.EventType.STARTED,
                WorkOrderEvent.EventType.HELD,
                WorkOrderEvent.EventType.RESUMED,
            ],
        )
        work_order.refresh_from_db()
        self.assertEqual(work_order.started_at, first_started_at)
        event = work_order.events.first()
        event.note = "rewritten"
        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()

    def test_notification_list_and_mark_read_are_owner_only_and_post_only(self):
        own = Notification.objects.create(
            recipient=self.requester,
            event_type=Notification.EventType.REQUEST_APPROVED,
            title="Own notice",
            message="Visible only to the intended account.",
            target_path=reverse("dashboard"),
        )
        other = Notification.objects.create(
            recipient=self.other_requester,
            event_type=Notification.EventType.REQUEST_REJECTED,
            title="Other notice",
            message="Must remain hidden.",
            target_path=reverse("dashboard"),
        )
        self.client.force_login(self.requester)
        response = self.client.get(reverse("notifications"))
        self.assertContains(response, "Own notice")
        self.assertNotContains(response, "Other notice")
        self.assertEqual(
            self.client.get(reverse("notification-mark-read", args=[own.pk])).status_code,
            405,
        )
        self.assertEqual(
            self.client.post(reverse("notification-mark-read", args=[other.pk])).status_code,
            404,
        )
        self.client.post(reverse("notification-mark-read", args=[own.pk]))
        own.refresh_from_db()
        self.assertTrue(own.is_read)

    def test_notification_rejects_external_or_protocol_relative_target(self):
        for target in ("https://example.com/escape", "//example.com/escape", "dashboard"):
            with self.subTest(target=target), self.assertRaises(ValidationError):
                Notification.objects.create(
                    recipient=self.requester,
                    event_type=Notification.EventType.REQUEST_APPROVED,
                    title="Unsafe",
                    message="Unsafe target test.",
                    target_path=target,
                )

    def test_notification_target_does_not_bypass_later_scope_revocation(self):
        work_order = self.assigned_work_order(asset_marker=None)
        target = work_order.get_absolute_url()
        self.client.force_login(self.technician)
        self.assertEqual(self.client.get(target).status_code, 200)
        ResponsibilityAssignment.objects.filter(user=self.technician).update(is_active=False)
        self.assertEqual(self.client.get(target).status_code, 404)

    def test_notification_write_is_csrf_protected(self):
        notification = Notification.objects.create(
            recipient=self.requester,
            event_type=Notification.EventType.REQUEST_APPROVED,
            title="CSRF notice",
            message="Read state requires a protected POST.",
            target_path=reverse("dashboard"),
        )
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.requester)
        response = client.post(reverse("notification-mark-read", args=[notification.pk]))
        self.assertEqual(response.status_code, 403)


class QRAndManagementIndicatorTests(TechnicianWorkflowTestBase):
    def test_asset_detail_surfaces_authorized_current_work_order(self):
        work_order = self.create_work_order(
            self.approve_request(asset=self.asset, title="Current Asset maintenance")
        )
        self.client.force_login(self.requester)

        response = self.client.get(self.asset.get_absolute_url())

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Current maintenance")
        self.assertContains(response, str(work_order.reference))

    def test_asset_qr_is_generated_from_authorized_stable_route(self):
        self.client.force_login(self.administrator)
        url = reverse("facilities:asset-qr", args=[self.asset.asset_code])

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertTrue(response["Content-Type"].startswith("image/svg+xml"))
        self.assertIn("<svg", response.content.decode("utf-8"))
        download = self.client.get(url, {"download": "1"})
        self.assertTrue(download["Content-Disposition"].startswith("attachment"))

    def test_asset_qr_preserves_exact_scope_authorization(self):
        url = reverse("facilities:asset-qr", args=[self.asset.asset_code])
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.other_coordinator)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.coordinator)
        self.assertEqual(self.client.get(url).status_code, 200)

    @override_settings(ESCALATION_LEVEL_1_DAYS=3, ESCALATION_LEVEL_2_DAYS=7)
    def test_two_level_escalation_is_derived_and_never_a_status(self):
        now = timezone.now()
        level_one = self.create_work_order(self.approve_request(title="Level one"))
        level_two = self.create_work_order(self.approve_request(title="Level two"))
        recent_overdue = self.create_work_order(self.approve_request(title="Recent overdue"))
        WorkOrder.objects.filter(pk=level_one.pk).update(
            created_at=now - timedelta(days=6), due_at=now - timedelta(days=4)
        )
        WorkOrder.objects.filter(pk=level_two.pk).update(
            created_at=now - timedelta(days=10), due_at=now - timedelta(days=8)
        )
        WorkOrder.objects.filter(pk=recent_overdue.pk).update(
            created_at=now - timedelta(days=2), due_at=now - timedelta(days=1)
        )
        for row in (level_one, level_two, recent_overdue):
            row.refresh_from_db()

        self.assertEqual(escalation_level(level_one, at=now), 1)
        self.assertEqual(escalation_level(level_two, at=now), 2)
        self.assertEqual(escalation_level(recent_overdue, at=now), 0)
        self.assertEqual(
            list(escalated_work_orders(WorkOrder.objects.all(), 1, at=now)),
            [level_one],
        )
        self.assertEqual(
            list(escalated_work_orders(WorkOrder.objects.all(), 2, at=now)),
            [level_two],
        )
        self.assertTrue(all(row.status == WorkOrder.Status.OPEN for row in (level_one, level_two)))

    @override_settings(RECURRING_FAULT_THRESHOLD=3, RECURRING_FAULT_WINDOW_DAYS=90)
    def test_recurring_fault_candidate_is_deterministic_advisory_and_authorized(self):
        work_orders = []
        for index in range(3):
            work_orders.append(
                self.create_work_order(
                    self.approve_request(
                        asset=self.asset,
                        title=f"Recurring cooling fault {index}",
                    )
                )
            )
        summary = recurring_fault_summary(
            self.asset,
            WorkOrder.objects.filter(pk__in=[row.pk for row in work_orders]),
        )
        self.assertEqual(summary["incident_count"], 3)
        self.assertTrue(summary["candidate"])
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.status, self.asset.Status.OPERATIONAL)

        restricted = recurring_fault_summary(
            self.asset,
            WorkOrder.objects.filter(pk=work_orders[0].pk),
        )
        self.assertFalse(restricted["candidate"])

    def test_administrator_dashboard_surfaces_escalation_without_workflow_power(self):
        work_order = self.create_work_order()
        now = timezone.now()
        WorkOrder.objects.filter(pk=work_order.pk).update(
            created_at=now - timedelta(days=10), due_at=now - timedelta(days=8)
        )
        self.client.force_login(self.administrator)
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.context["metrics"]["escalation_level_2"], 1)
        self.assertFalse(response.context.get("can_start", False))

    def test_retired_asset_remains_unavailable_for_forged_corrective_request(self):
        self.client.force_login(self.requester)
        data = self.valid_submission_data(asset=self.retired_asset.pk)
        response = self.client.post(reverse("maintenance:request-create"), data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Select a valid choice")
