"""Focused v0.7 verification, reopening, history, and PM tests."""

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from facilities.models import Asset

from .models import (
    PreventiveMaintenanceCompletion,
    PreventiveMaintenancePlan,
    WorkOrder,
    WorkOrderResolutionAttempt,
    WorkOrderVerification,
)
from .test_technician_workflow import TechnicianWorkflowTestBase


class VerificationAndReopeningTests(TechnicianWorkflowTestBase):
    def pending_work_order(self):
        work_order = self.started_work_order()
        self.record_required_work_details(work_order)
        attempt = self.submit_valid_resolution(work_order)
        return work_order, attempt

    def test_fixed_decision_preserves_retired_asset(self):
        order, attempt = self.pending_work_order()
        Asset.objects.filter(pk=self.asset.pk).update(status=Asset.Status.RETIRED, is_active=False)
        order.verify_resolution(self.requester, "fixed", attempt_id=attempt.pk)
        self.asset.refresh_from_db()
        self.assertEqual(order.status, WorkOrder.Status.CLOSED)
        self.assertEqual(self.asset.status, Asset.Status.RETIRED)
        self.assertFalse(self.asset.is_active)

    def test_old_verification_tab_cannot_decide_second_attempt(self):
        work_order, first = self.pending_work_order()
        self.client.force_login(self.requester)
        url = reverse("maintenance:work-order-verify", args=[work_order.reference])
        displayed = self.client.get(url).context["form"].initial["attempt_id"]
        self.client.post(url, {"attempt_id": displayed, "outcome": "not_fixed", "comment": "Still broken"})
        work_order.resume_reopened_work(self.technician)
        second = self.submit_valid_resolution(work_order)
        response = self.client.post(url, {"attempt_id": displayed, "outcome": "fixed"})
        self.assertContains(response, "no longer current")
        work_order.refresh_from_db()
        self.asset.refresh_from_db()
        self.assertEqual(work_order.status, WorkOrder.Status.VERIFICATION_PENDING)
        self.assertEqual(self.asset.status, Asset.Status.UNDER_MAINTENANCE)
        self.assertEqual(work_order.verifications.count(), 1)
        self.assertEqual(first.verification.outcome, WorkOrderVerification.Outcome.NOT_FIXED)
        self.assertFalse(WorkOrderVerification.objects.filter(resolution_attempt=second).exists())

    def test_close_preserves_other_active_repair_and_allows_new_fault_after_last_close(self):
        first, attempt = self.pending_work_order()
        second, another = self.pending_work_order()
        first.verify_resolution(self.requester, "fixed", attempt_id=attempt.pk)
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.status, Asset.Status.UNDER_MAINTENANCE)
        second.verify_resolution(self.requester, "fixed", attempt_id=another.pk)
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.status, Asset.Status.OPERATIONAL)
        self.client.force_login(self.requester)
        response = self.client.post(reverse("maintenance:request-create"), self.valid_submission_data(asset=self.asset.pk))
        self.assertEqual(response.status_code, 302)

    def test_fixed_verification_closes_and_restores_asset(self):
        work_order, attempt = self.pending_work_order()
        started_at = work_order.started_at

        verification = work_order.verify_resolution(
            self.requester, WorkOrderVerification.Outcome.FIXED, "Cooling is restored.",
            attempt_id=work_order.resolution_attempts.latest("attempt_number").pk,
        )

        work_order.refresh_from_db()
        self.asset.refresh_from_db()
        self.assertEqual(work_order.status, WorkOrder.Status.CLOSED)
        self.assertEqual(work_order.started_at, started_at)
        self.assertEqual(self.asset.status, Asset.Status.OPERATIONAL)
        self.assertEqual(verification.resolution_attempt, attempt)
        self.assertEqual(verification.verifier, self.requester)
        self.assertEqual(
            verification.verification_method, WorkOrderVerification.Method.REQUESTER
        )
        self.assertEqual(WorkOrder.objects.count(), 1)

    def test_not_fixed_reopens_same_work_order_with_feedback(self):
        work_order, attempt = self.pending_work_order()
        identity = (
            work_order.pk,
            work_order.reference,
            work_order.maintenance_request_id,
            work_order.started_at,
        )

        verification = work_order.verify_resolution(
            self.requester,
            WorkOrderVerification.Outcome.NOT_FIXED,
            "The room is still not cooling.",
            attempt_id=work_order.resolution_attempts.latest("attempt_number").pk,
        )

        work_order.refresh_from_db()
        self.asset.refresh_from_db()
        self.assertEqual(
            (
                work_order.pk,
                work_order.reference,
                work_order.maintenance_request_id,
                work_order.started_at,
            ),
            identity,
        )
        self.assertEqual(work_order.status, WorkOrder.Status.REOPENED)
        self.assertEqual(work_order.reopen_count, 1)
        self.assertIsNotNone(work_order.reopened_at)
        self.assertEqual(self.asset.status, Asset.Status.UNDER_MAINTENANCE)
        self.assertEqual(verification.resolution_attempt, attempt)
        self.assertEqual(WorkOrder.objects.count(), 1)

    def test_blank_not_fixed_feedback_is_rejected_atomically(self):
        work_order, attempt = self.pending_work_order()
        with self.assertRaises(ValidationError):
            work_order.verify_resolution(
                self.requester, WorkOrderVerification.Outcome.NOT_FIXED, "   ",
                attempt_id=work_order.resolution_attempts.latest("attempt_number").pk,
            )
        work_order.refresh_from_db()
        self.assertEqual(work_order.status, WorkOrder.Status.VERIFICATION_PENDING)
        self.assertFalse(WorkOrderVerification.objects.filter(resolution_attempt=attempt).exists())

    def test_reopened_resume_preserves_started_at_and_second_resolution_is_attempt_two(self):
        work_order, first = self.pending_work_order()
        first_evidence = first.evidence.get()
        started_at = work_order.started_at
        work_order.verify_resolution(
            self.requester,
            WorkOrderVerification.Outcome.NOT_FIXED,
            "The cooling failed again.",
            attempt_id=work_order.resolution_attempts.latest("attempt_number").pk,
        )

        work_order.resume_reopened_work(self.technician)
        work_order.update_work_details(
            self.technician,
            diagnosis="The replacement capacitor was defective.",
            repair_action="Installed and load-tested a second capacitor.",
            materials_used_note="Second compatible capacitor.",
        )
        second = work_order.submit_resolution(
            self.technician,
            "Second repair completed and load-tested.",
            evidence_file=self.valid_image("attempt-two.png"),
        )

        work_order.refresh_from_db()
        self.assertEqual(work_order.started_at, started_at)
        self.assertEqual(second.attempt_number, 2)
        self.assertEqual(
            list(
                work_order.resolution_attempts.order_by("attempt_number").values_list(
                    "attempt_number", flat=True
                )
            ),
            [1, 2],
        )
        self.assertEqual(first_evidence.resolution_attempt, first)
        self.assertEqual(second.evidence.get().resolution_attempt, second)
        self.assertEqual(first.verification.outcome, WorkOrderVerification.Outcome.NOT_FIXED)

        work_order.verify_resolution(
            self.requester, WorkOrderVerification.Outcome.FIXED, "Now fixed.",
            attempt_id=work_order.resolution_attempts.latest("attempt_number").pk,
        )
        work_order.refresh_from_db()
        self.assertEqual(work_order.status, WorkOrder.Status.CLOSED)
        self.assertEqual(work_order.started_at, started_at)
        self.assertEqual(work_order.verifications.count(), 2)

    def test_only_originating_requester_can_verify_and_technician_cannot_self_verify(self):
        work_order, _ = self.pending_work_order()
        other_requester = User.objects.create_user(
            username="other-verifier",
            password="test-password",
            software_role=User.SoftwareRole.REQUESTER,
        )
        for actor in (
            other_requester,
            self.technician,
            self.coordinator,
            self.administrator,
        ):
            with self.subTest(actor=actor.username), self.assertRaises(ValidationError):
                work_order.verify_resolution(
                    actor, WorkOrderVerification.Outcome.FIXED, "Forged decision",
                    attempt_id=work_order.resolution_attempts.latest("attempt_number").pk,
                )
        self.assertFalse(WorkOrderVerification.objects.exists())

    def test_duplicate_verification_for_attempt_is_rejected(self):
        work_order, attempt = self.pending_work_order()
        work_order.verify_resolution(
            self.requester, WorkOrderVerification.Outcome.FIXED, "Confirmed.",
            attempt_id=work_order.resolution_attempts.latest("attempt_number").pk,
        )
        with self.assertRaises(ValidationError):
            work_order.verify_resolution(
                self.requester, WorkOrderVerification.Outcome.FIXED, "Duplicate.",
                attempt_id=work_order.resolution_attempts.latest("attempt_number").pk,
            )
        self.assertEqual(WorkOrderVerification.objects.filter(resolution_attempt=attempt).count(), 1)

    def test_unapproved_fallback_verification_is_rejected(self):
        work_order, attempt = self.pending_work_order()
        with self.assertRaises(ValidationError):
            WorkOrderVerification.objects.create(
                work_order=work_order,
                resolution_attempt=attempt,
                verifier=self.coordinator,
                outcome=WorkOrderVerification.Outcome.FIXED,
                comment="",
                verification_method=WorkOrderVerification.Method.AUTHORIZED_FALLBACK,
                fallback_reason="Requester unavailable.",
                verified_at=timezone.now(),
            )

    def test_attempt_evidence_and_verification_are_immutable_and_retained(self):
        work_order, attempt = self.pending_work_order()
        evidence = attempt.evidence.get()
        verification = work_order.verify_resolution(
            self.requester, WorkOrderVerification.Outcome.FIXED, "Confirmed.",
            attempt_id=work_order.resolution_attempts.latest("attempt_number").pk,
        )
        attempt.resolution_summary = "Rewritten"
        with self.assertRaises(ValidationError):
            attempt.save()
        with self.assertRaises(ValidationError):
            attempt.delete()
        evidence.caption = "Rewritten"
        with self.assertRaises(ValidationError):
            evidence.save()
        with self.assertRaises(ValidationError):
            evidence.delete()
        verification.comment = "Rewritten"
        with self.assertRaises(ValidationError):
            verification.save()
        with self.assertRaises(ValidationError):
            verification.delete()

    def test_verification_endpoint_uses_session_identity_and_post_only_mutation(self):
        work_order, attempt = self.pending_work_order()
        url = reverse("maintenance:work-order-verify", args=[work_order.reference])
        self.client.force_login(self.requester)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertFalse(WorkOrderVerification.objects.exists())
        response = self.client.post(
            url,
            {
                "outcome": WorkOrderVerification.Outcome.FIXED,
                "attempt_id": attempt.pk,
                "comment": "Confirmed by requester.",
                "verifier": self.administrator.pk,
                "status": WorkOrder.Status.REOPENED,
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(attempt.verification.verifier, self.requester)
        work_order.refresh_from_db()
        self.assertEqual(work_order.status, WorkOrder.Status.CLOSED)

    def test_verification_endpoint_denies_anonymous_other_requester_and_csrf_bypass(self):
        work_order, _ = self.pending_work_order()
        url = reverse("maintenance:work-order-verify", args=[work_order.reference])
        self.assertEqual(self.client.post(url, {"outcome": "fixed"}).status_code, 302)
        other_requester = User.objects.create_user(
            username="endpoint-other-requester",
            password="test-password",
            software_role=User.SoftwareRole.REQUESTER,
        )
        self.client.force_login(other_requester)
        self.assertEqual(self.client.post(url, {"outcome": "fixed"}).status_code, 404)

        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.requester)
        self.assertEqual(csrf_client.post(url, {"outcome": "fixed"}).status_code, 403)
        self.assertFalse(WorkOrderVerification.objects.exists())

    def test_history_is_grouped_and_authorization_first(self):
        work_order, attempt = self.pending_work_order()
        work_order.verify_resolution(
            self.requester,
            WorkOrderVerification.Outcome.NOT_FIXED,
            "Still broken.",
            attempt_id=work_order.resolution_attempts.latest("attempt_number").pk,
        )
        history_url = reverse("maintenance:work-order-history", args=[work_order.reference])
        self.client.force_login(self.requester)
        response = self.client.get(history_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Attempt #1")
        self.assertContains(response, "Not Fixed")
        self.assertContains(response, attempt.resolution_summary)
        self.assertContains(response, work_order.maintenance_request.get_absolute_url())

        self.client.force_login(self.technician)
        technician_history = self.client.get(history_url)
        self.assertContains(technician_history, work_order.get_absolute_url())
        self.assertNotContains(technician_history, work_order.maintenance_request.get_absolute_url())

        other_requester = User.objects.create_user(
            username="history-other-requester",
            password="test-password",
            software_role=User.SoftwareRole.REQUESTER,
        )
        self.client.force_login(other_requester)
        self.assertEqual(self.client.get(history_url).status_code, 404)
        self.client.force_login(self.other_coordinator)
        self.assertEqual(self.client.get(history_url).status_code, 404)

    def test_asset_and_facility_history_use_the_same_scoped_work_orders(self):
        work_order, _ = self.pending_work_order()
        work_order.verify_resolution(
            self.requester, WorkOrderVerification.Outcome.FIXED, "Confirmed fixed.",
            attempt_id=work_order.resolution_attempts.latest("attempt_number").pk,
        )
        asset_url = reverse(
            "maintenance:asset-maintenance-history", args=[self.asset.asset_code]
        )
        facility_url = reverse(
            "maintenance:facility-maintenance-history", args=[self.facility.code]
        )

        for actor in (self.requester, self.technician, self.coordinator, self.administrator):
            self.client.force_login(actor)
            self.assertEqual(self.client.get(asset_url).status_code, 200)
            self.assertEqual(self.client.get(facility_url).status_code, 200)

        self.client.force_login(self.other_coordinator)
        self.assertEqual(self.client.get(asset_url).status_code, 404)
        self.assertEqual(self.client.get(facility_url).status_code, 404)


class PreventiveMaintenanceTests(TechnicianWorkflowTestBase):
    def make_plan(self, **overrides):
        values = {
            "title": "Monthly cooling inspection",
            "facility": self.facility,
            "asset": self.asset,
            "category": self.category,
            "instructions": "Inspect filters, wiring, and cooling output.",
            "interval_days": 30,
            "next_due_at": timezone.now() - timedelta(hours=1),
            "assigned_technician": self.technician,
            "is_active": True,
            "created_by": self.coordinator,
        }
        values.update(overrides)
        return PreventiveMaintenancePlan.objects.create(**values)

    def test_assigned_technician_completion_records_history_and_advances_due(self):
        plan = self.make_plan()
        previous_due = plan.next_due_at
        before = timezone.now()
        completion = plan.complete(self.technician, "Inspection completed.")
        after = timezone.now()

        plan.refresh_from_db()
        self.assertEqual(completion.preventive_maintenance_plan, plan)
        self.assertEqual(completion.completed_by, self.technician)
        self.assertEqual(completion.previous_due_at, previous_due)
        self.assertGreaterEqual(completion.completed_at, before)
        self.assertLessEqual(completion.completed_at, after)
        self.assertEqual(
            completion.resulting_next_due_at,
            completion.completed_at + timedelta(days=30),
        )
        self.assertEqual(plan.next_due_at, completion.resulting_next_due_at)
        self.assertEqual(plan.last_completed_at, completion.completed_at)
        self.assertFalse(plan.is_due)

    def test_pm_completion_is_atomic_single_occurrence_and_does_not_create_work_order(self):
        plan = self.make_plan()
        work_order_count = WorkOrder.objects.count()
        completion = plan.complete(self.technician)
        with self.assertRaises(ValidationError):
            plan.complete(self.technician)
        self.assertEqual(plan.completions.count(), 1)
        self.assertEqual(WorkOrder.objects.count(), work_order_count)
        with self.assertRaises(ValidationError):
            completion.save()
        with self.assertRaises(ValidationError):
            completion.delete()

    def test_only_assigned_current_technician_can_complete_due_plan(self):
        plan = self.make_plan()
        for actor in (
            self.second_technician,
            self.other_technician,
            self.requester,
            self.coordinator,
            self.administrator,
        ):
            with self.subTest(actor=actor.username), self.assertRaises(ValidationError):
                plan.complete(actor)
        self.assertFalse(PreventiveMaintenanceCompletion.objects.exists())

    def test_future_inactive_and_invalid_facility_asset_plans_are_rejected(self):
        future = self.make_plan(next_due_at=timezone.now() + timedelta(days=1))
        with self.assertRaises(ValidationError):
            future.complete(self.technician)

        inactive = self.make_plan(title="Inactive plan", is_active=False)
        with self.assertRaises(ValidationError):
            inactive.complete(self.technician)

        with self.assertRaises(ValidationError):
            self.make_plan(title="Mismatched asset", facility=self.other_facility)
        with self.assertRaises(ValidationError):
            self.make_plan(title="Out-of-scope technician", assigned_technician=self.other_technician)

    def test_requester_and_technician_cannot_administer_pm(self):
        plan = self.make_plan()
        create_url = reverse("maintenance:pm-create")
        update_url = reverse("maintenance:pm-update", args=[plan.pk])
        for actor in (self.requester, self.technician):
            self.client.force_login(actor)
            self.assertEqual(self.client.get(create_url).status_code, 403)
            self.assertEqual(self.client.get(update_url).status_code, 403)

    def test_pm_visibility_is_scoped_and_completion_ui_is_assigned(self):
        plan = self.make_plan()
        self.client.force_login(self.technician)
        response = self.client.get(plan.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Record Completion")

        self.client.force_login(self.other_technician)
        self.assertEqual(self.client.get(plan.get_absolute_url()).status_code, 404)
        self.client.force_login(self.other_coordinator)
        self.assertEqual(self.client.get(plan.get_absolute_url()).status_code, 404)
        self.client.force_login(self.requester)
        self.assertEqual(self.client.get(reverse("maintenance:pm-list")).status_code, 403)
