"""Technician workflow, authorization, upload, and state regression tests."""

from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
import tempfile

from maintenance.test_images import VALID_PNG
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, close_old_connections, transaction
from django.test import Client, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import ResponsibilityAssignment, ResponsibilityScope, User
from facilities.models import (
    Asset,
    AssetCategory,
    Facility,
    FacilityScopeBinding,
)

from .models import (
    MaintenanceCategory,
    MaintenanceRequest,
    PreventiveMaintenancePlan,
    WorkOrder,
    WorkOrderMaintenanceNote,
    WorkOrderResolutionEvidence,
    WorkOrderVerification,
)
from .permissions import can_execute_work_order
from .test_work_orders import WorkOrderTestBase


class TechnicianWorkflowTestBase(WorkOrderTestBase):
    def assigned_work_order(self, *, asset_marker=True):
        asset = self.asset if asset_marker is True else asset_marker
        maintenance_request = self.approve_request(asset=asset)
        work_order = self.create_work_order(maintenance_request)
        work_order.assign(self.technician, self.coordinator)
        return work_order

    def started_work_order(self, *, asset_marker=True):
        work_order = self.assigned_work_order(asset_marker=asset_marker)
        work_order.start_work(self.technician)
        return work_order

    def record_required_work_details(self, work_order):
        work_order.update_work_details(
            self.technician,
            diagnosis="Failed compressor capacitor caused intermittent cooling.",
            repair_action="Replaced the failed capacitor and tested the cooling cycle.",
            materials_used_note="One compatible capacitor.",
        )

    @staticmethod
    def valid_image(name="resolution.png"):
        return SimpleUploadedFile(
            name,
            VALID_PNG,
            content_type="image/png",
        )

    def submit_valid_resolution(self, work_order, summary="Cooling restored and tested."):
        return work_order.submit_resolution(
            self.technician,
            summary,
            evidence_file=self.valid_image(),
            caption="Cooling test after repair",
        )


class TechnicianWorkflowArchitectureTests(TechnicianWorkflowTestBase):
    def test_v07_status_contract_adds_only_closed_and_reopened(self):
        self.assertEqual(
            list(WorkOrder.Status.values),
            [
                "open",
                "assigned",
                "in_progress",
                "on_hold",
                "verification_pending",
                "closed",
                "reopened",
            ],
        )
        for forbidden in (
            "overdue",
            "completed",
            "fixed",
            "not_fixed",
        ):
            self.assertNotIn(forbidden, WorkOrder.Status.values)

    def test_direct_workflow_and_accountability_edits_are_rejected(self):
        work_order = self.assigned_work_order()
        forged_time = timezone.now() - timedelta(days=2)
        for field, value in (
            ("status", WorkOrder.Status.IN_PROGRESS),
            ("started_at", forged_time),
            ("priority", WorkOrder.Priority.URGENT),
            ("due_at", timezone.now() + timedelta(days=9)),
            ("assigned_technician", self.second_technician),
        ):
            work_order.refresh_from_db()
            setattr(work_order, field, value)
            with self.subTest(field=field), self.assertRaises(ValidationError):
                work_order.save()

    def test_database_rejects_invalid_status_and_inconsistent_start_data(self):
        work_order = self.assigned_work_order()
        with self.assertRaises(IntegrityError), transaction.atomic():
            WorkOrder.objects.filter(pk=work_order.pk).update(status="closed")
        with self.assertRaises(IntegrityError), transaction.atomic():
            WorkOrder.objects.filter(pk=work_order.pk).update(
                status=WorkOrder.Status.IN_PROGRESS
            )

    def test_overdue_remains_derived_through_all_v06_active_states(self):
        work_order = self.started_work_order(asset_marker=None)
        now = timezone.now()
        WorkOrder.objects.filter(pk=work_order.pk).update(
            created_at=now - timedelta(days=2),
            due_at=now - timedelta(days=1),
        )
        work_order.refresh_from_db()
        self.assertTrue(work_order.is_overdue)
        work_order.place_on_hold(self.technician, "Waiting for an electrical isolation.")
        self.assertTrue(work_order.is_overdue)
        work_order.resume_work(self.technician)
        self.record_required_work_details(work_order)
        self.submit_valid_resolution(work_order)
        self.assertTrue(work_order.is_overdue)


class StartWorkAndAssetTests(TechnicianWorkflowTestBase):
    def test_assigned_technician_starts_once_with_server_time_and_asset_transition(self):
        work_order = self.assigned_work_order()
        before = timezone.now()
        work_order.start_work(self.technician)
        work_order.refresh_from_db()
        self.asset.refresh_from_db()
        self.assertEqual(work_order.status, WorkOrder.Status.IN_PROGRESS)
        self.assertGreaterEqual(work_order.started_at, before)
        self.assertEqual(self.asset.status, Asset.Status.UNDER_MAINTENANCE)
        first_started_at = work_order.started_at
        with self.assertRaises(ValidationError):
            work_order.start_work(self.technician)
        work_order.refresh_from_db()
        self.assertEqual(work_order.started_at, first_started_at)

    def test_start_post_ignores_forged_server_fields_and_get_cannot_mutate(self):
        work_order = self.assigned_work_order()
        original_due_at = work_order.due_at
        self.client.force_login(self.technician)
        url = reverse("maintenance:work-order-start", args=[work_order.reference])
        self.assertEqual(self.client.get(url).status_code, 405)
        response = self.client.post(
            url,
            {
                "started_at": "2000-01-01T00:00:00Z",
                "priority": WorkOrder.Priority.URGENT,
                "due_at": "2099-01-01T00:00:00Z",
                "assigned_technician": self.second_technician.pk,
            },
        )
        self.assertEqual(response.status_code, 302)
        work_order.refresh_from_db()
        self.assertNotEqual(work_order.started_at.year, 2000)
        self.assertEqual(work_order.priority, WorkOrder.Priority.MEDIUM)
        self.assertEqual(work_order.due_at, original_due_at)
        self.assertEqual(work_order.assigned_technician, self.technician)

    def test_open_unassigned_and_nonassigned_actors_cannot_start(self):
        open_work_order = self.create_work_order()
        with self.assertRaises(ValidationError):
            open_work_order.start_work(self.technician)
        work_order = self.assigned_work_order()
        for actor in (
            self.second_technician,
            self.requester,
            self.coordinator,
            self.administrator,
        ):
            with self.subTest(actor=actor.software_role), self.assertRaises(
                ValidationError
            ):
                work_order.start_work(actor)
        work_order.refresh_from_db()
        self.assertEqual(work_order.status, WorkOrder.Status.ASSIGNED)

    def test_facility_only_work_starts_without_asset_side_effect(self):
        work_order = self.assigned_work_order(asset_marker=None)
        work_order.start_work(self.technician)
        self.assertEqual(work_order.status, WorkOrder.Status.IN_PROGRESS)

    def test_invalid_retired_asset_rolls_back_work_order_start(self):
        work_order = self.assigned_work_order()
        self.asset.status = Asset.Status.RETIRED
        self.asset.save()
        with self.assertRaises(ValidationError):
            work_order.start_work(self.technician)
        work_order.refresh_from_db()
        self.asset.refresh_from_db()
        self.assertEqual(work_order.status, WorkOrder.Status.ASSIGNED)
        self.assertIsNone(work_order.started_at)
        self.assertEqual(self.asset.status, Asset.Status.RETIRED)

    def test_csrf_and_anonymous_access_protect_start(self):
        work_order = self.assigned_work_order()
        url = reverse("maintenance:work-order-start", args=[work_order.reference])
        self.assertEqual(self.client.post(url).status_code, 302)
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.technician)
        self.assertEqual(csrf_client.post(url).status_code, 403)
        work_order.refresh_from_db()
        self.assertEqual(work_order.status, WorkOrder.Status.ASSIGNED)


class CurrentResponsibilitySecurityTests(TechnicianWorkflowTestBase):
    def setUp(self):
        super().setUp()
        self.work_order = self.assigned_work_order()
        self.assignment = ResponsibilityAssignment.objects.get(
            user=self.technician,
            scope=self.technician_scope,
            is_active=True,
        )
        self.binding = FacilityScopeBinding.objects.get(
            responsibility_scope=self.technician_scope,
            facility=self.facility,
            is_active=True,
        )

    def assert_execution_denied(self):
        self.assertFalse(can_execute_work_order(self.technician, self.work_order))
        with self.assertRaises(ValidationError):
            self.work_order.start_work(self.technician)

    def test_expired_future_and_inactive_assignment_deny_execution(self):
        now = timezone.now()
        cases = (
            {"starts_at": now - timedelta(days=2), "ends_at": now - timedelta(days=1)},
            {"starts_at": now + timedelta(days=1), "ends_at": None},
            {"is_active": False},
        )
        for updates in cases:
            with self.subTest(updates=updates):
                ResponsibilityAssignment.objects.filter(pk=self.assignment.pk).update(
                    **updates
                )
                self.assert_execution_denied()
                ResponsibilityAssignment.objects.filter(pk=self.assignment.pk).update(
                    is_active=True,
                    starts_at=now - timedelta(days=1),
                    ends_at=None,
                )

    def test_inactive_scope_binding_wrong_facility_and_unbound_scope_deny(self):
        self.technician_scope.is_active = False
        self.technician_scope.save()
        self.assert_execution_denied()
        self.technician_scope.is_active = True
        self.technician_scope.save()

        self.binding.is_active = False
        self.binding.save()
        self.assert_execution_denied()
        self.binding.is_active = True
        self.binding.save()

        FacilityScopeBinding.objects.filter(pk=self.binding.pk).update(
            facility=self.other_facility
        )
        self.assert_execution_denied()
        FacilityScopeBinding.objects.filter(pk=self.binding.pk).delete()
        self.assert_execution_denied()

    def test_inactive_user_and_wrong_role_deny_execution(self):
        User.objects.filter(pk=self.technician.pk).update(is_active=False)
        self.technician.refresh_from_db()
        self.assert_execution_denied()
        User.objects.filter(pk=self.technician.pk).update(
            is_active=True,
            software_role=User.SoftwareRole.REQUESTER,
        )
        self.technician.refresh_from_db()
        self.assert_execution_denied()


class HoldResumeAndWorkRecordTests(TechnicianWorkflowTestBase):
    def test_hold_requires_meaningful_reason_and_preserves_first_start(self):
        work_order = self.started_work_order()
        started_at = work_order.started_at
        with self.assertRaises(ValidationError):
            work_order.place_on_hold(self.technician, "   ")
        work_order.place_on_hold(self.technician, "Waiting for safe power isolation.")
        self.assertEqual(work_order.status, WorkOrder.Status.ON_HOLD)
        self.assertEqual(work_order.started_at, started_at)
        self.assertIsNotNone(work_order.held_at)
        self.assertEqual(work_order.hold_reason, "Waiting for safe power isolation.")
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.status, Asset.Status.UNDER_MAINTENANCE)
        with self.assertRaises(ValidationError):
            work_order.place_on_hold(self.technician, "Duplicate hold")

    def test_resume_only_from_on_hold_preserves_start_and_hold_context(self):
        work_order = self.started_work_order()
        started_at = work_order.started_at
        with self.assertRaises(ValidationError):
            work_order.resume_work(self.technician)
        work_order.place_on_hold(self.technician, "Waiting for replacement component.")
        held_at = work_order.held_at
        work_order.resume_work(self.technician)
        self.assertEqual(work_order.status, WorkOrder.Status.IN_PROGRESS)
        self.assertEqual(work_order.started_at, started_at)
        self.assertEqual(work_order.held_at, held_at)
        self.assertEqual(work_order.hold_reason, "Waiting for replacement component.")
        with self.assertRaises(ValidationError):
            work_order.resume_work(self.technician)

    def test_only_assigned_technician_can_update_details_and_notes(self):
        work_order = self.started_work_order()
        for actor in (self.second_technician, self.requester, self.coordinator):
            with self.subTest(actor=actor.username), self.assertRaises(ValidationError):
                work_order.update_work_details(
                    actor, diagnosis="Diagnosis", repair_action="Repair"
                )
            with self.subTest(note_actor=actor.username), self.assertRaises(
                ValidationError
            ):
                WorkOrderMaintenanceNote.objects.create(
                    work_order=work_order,
                    technician=actor,
                    note="Forged note author",
                )

    def test_progress_notes_are_server_authored_append_only_and_retained(self):
        work_order = self.started_work_order()
        self.client.force_login(self.technician)
        response = self.client.post(
            reverse("maintenance:work-order-note-add", args=[work_order.reference]),
            {"note": "Tested the supply voltage.", "technician": self.administrator.pk},
        )
        self.assertEqual(response.status_code, 302)
        note = WorkOrderMaintenanceNote.objects.get()
        self.assertEqual(note.technician, self.technician)
        note.note = "Rewritten note"
        with self.assertRaises(ValidationError):
            note.save()
        with self.assertRaises(ValidationError):
            note.delete()

    def test_hold_resume_views_reject_wrong_actor_and_stale_posts(self):
        work_order = self.started_work_order()
        hold_url = reverse("maintenance:work-order-hold", args=[work_order.reference])
        for actor in (self.requester, self.coordinator, self.administrator):
            self.client.force_login(actor)
            self.assertEqual(
                self.client.post(hold_url, {"hold_reason": "Forged hold"}).status_code,
                403,
            )
        self.client.force_login(self.technician)
        self.assertEqual(
            self.client.post(hold_url, {"hold_reason": "Waiting for access"}).status_code,
            302,
        )
        self.assertEqual(
            self.client.post(hold_url, {"hold_reason": "Duplicate"}).status_code,
            200,
        )
        resume_url = reverse("maintenance:work-order-resume", args=[work_order.reference])
        self.assertEqual(self.client.get(resume_url).status_code, 405)
        self.assertEqual(self.client.post(resume_url).status_code, 302)
        self.assertEqual(self.client.post(resume_url).status_code, 302)
        work_order.refresh_from_db()
        self.assertEqual(work_order.status, WorkOrder.Status.IN_PROGRESS)


class ResolutionAndEvidenceTests(TechnicianWorkflowTestBase):
    def test_evidence_rolls_back_with_outer_transaction(self):
        from pathlib import Path
        order = self.started_work_order()
        self.record_required_work_details(order)
        with self.assertRaises(RuntimeError), transaction.atomic():
            self.submit_valid_resolution(order)
            raise RuntimeError("rollback outer transaction")
        order.refresh_from_db()
        self.assertEqual(order.status, WorkOrder.Status.IN_PROGRESS)
        self.assertFalse(order.resolution_attempts.exists())
        self.assertFalse(WorkOrderResolutionEvidence.objects.exists())
        self.assertEqual(list(Path(settings.MEDIA_ROOT).rglob("*")), [])

    def test_direct_resolution_rejects_damaged_image(self):
        order = self.started_work_order()
        self.record_required_work_details(order)
        with self.assertRaises(ValidationError):
            order.submit_resolution(self.technician, "Done", evidence_file=SimpleUploadedFile(
                "invalid.png", VALID_PNG[:30], content_type="image/png"))
        self.assertFalse(order.resolution_attempts.exists())

    def test_valid_resolution_requires_details_and_evidence_then_stops_pending(self):
        work_order = self.started_work_order()
        started_at = work_order.started_at
        self.record_required_work_details(work_order)
        attempt = self.submit_valid_resolution(
            work_order,
            "Cooling output is stable after replacement and testing.",
        )
        evidence = attempt.evidence.get()
        work_order.refresh_from_db()
        self.asset.refresh_from_db()
        self.assertEqual(work_order.status, WorkOrder.Status.VERIFICATION_PENDING)
        self.assertEqual(work_order.started_at, started_at)
        self.assertEqual(work_order.resolution_submitted_by, self.technician)
        self.assertIsNotNone(work_order.resolution_submitted_at)
        self.assertEqual(evidence.uploaded_by, self.technician)
        self.assertEqual(self.asset.status, Asset.Status.UNDER_MAINTENANCE)
        self.assertIn("closed", WorkOrder.Status.values)
        with self.assertRaises(ValidationError):
            work_order.submit_resolution(
                self.technician,
                "Duplicate resolution",
                evidence_file=self.valid_image("duplicate.png"),
            )
        with self.assertRaises(ValidationError):
            work_order.place_on_hold(self.technician, "Invalid pending hold")
        with self.assertRaises(ValidationError):
            work_order.update_work_details(
                self.technician,
                diagnosis="Rewritten diagnosis",
                repair_action="Rewritten repair",
            )
        with self.assertRaises(ValidationError):
            WorkOrderMaintenanceNote.objects.create(
                work_order=work_order,
                technician=self.technician,
                note="Late progress note",
            )

    def test_resolution_without_required_details_or_evidence_fails(self):
        work_order = self.started_work_order()
        with self.assertRaises(ValidationError):
            work_order.submit_resolution(
                self.technician,
                "Attempt without details",
                evidence_file=self.valid_image(),
            )
        self.record_required_work_details(work_order)
        with self.assertRaises(ValidationError):
            work_order.submit_resolution(
                self.technician,
                "Attempt without evidence",
                evidence_file=None,
            )
        work_order.refresh_from_db()
        self.assertEqual(work_order.status, WorkOrder.Status.IN_PROGRESS)

    def test_resolution_form_requires_meaningful_summary_and_valid_image(self):
        work_order = self.started_work_order()
        self.record_required_work_details(work_order)
        self.client.force_login(self.technician)
        url = reverse("maintenance:work-order-resolution", args=[work_order.reference])
        for data in (
            {"resolution_summary": "   "},
            {"resolution_summary": "Work completed", "evidence": ""},
        ):
            with self.subTest(data=data):
                response = self.client.post(url, data)
                self.assertEqual(response.status_code, 200)
        invalid = SimpleUploadedFile(
            "fake.png", b"not-an-image", content_type="image/png"
        )
        oversized = SimpleUploadedFile(
            "oversized.png",
            b"\x89PNG\r\n\x1a\n" + b"x" * settings.MAINTENANCE_EVIDENCE_MAX_BYTES,
            content_type="image/png",
        )
        for evidence in (invalid, oversized):
            response = self.client.post(
                url,
                {"resolution_summary": "Work completed", "evidence": evidence},
            )
            self.assertEqual(response.status_code, 200)
        work_order.refresh_from_db()
        self.assertEqual(work_order.status, WorkOrder.Status.IN_PROGRESS)
        self.assertFalse(WorkOrderResolutionEvidence.objects.exists())

    def test_resolution_post_uses_request_user_and_rejects_forged_actor(self):
        work_order = self.started_work_order()
        self.record_required_work_details(work_order)
        self.client.force_login(self.technician)
        response = self.client.post(
            reverse("maintenance:work-order-resolution", args=[work_order.reference]),
            {
                "resolution_summary": "Repair completed and cooling verified locally.",
                "evidence": self.valid_image(),
                "uploaded_by": self.administrator.pk,
                "resolution_submitted_by": self.administrator.pk,
                "status": "closed",
            },
        )
        self.assertEqual(response.status_code, 302)
        work_order.refresh_from_db()
        evidence = WorkOrderResolutionEvidence.objects.get()
        self.assertEqual(evidence.uploaded_by, self.technician)
        self.assertEqual(work_order.resolution_submitted_by, self.technician)
        self.assertEqual(work_order.status, WorkOrder.Status.VERIFICATION_PENDING)

    def test_assigned_on_hold_other_roles_and_other_technician_cannot_resolve(self):
        assigned = self.assigned_work_order()
        on_hold = self.started_work_order()
        on_hold.place_on_hold(self.technician, "Waiting for a part")
        for work_order in (assigned, on_hold):
            with self.assertRaises(ValidationError):
                work_order.submit_resolution(
                    self.technician,
                    "Invalid state",
                    evidence_file=self.valid_image(),
                )
        active = self.started_work_order()
        self.record_required_work_details(active)
        for actor in (
            self.second_technician,
            self.requester,
            self.coordinator,
            self.administrator,
        ):
            with self.subTest(actor=actor.username), self.assertRaises(ValidationError):
                active.submit_resolution(
                    actor,
                    "Forged resolution",
                    evidence_file=self.valid_image(f"forged-{actor.pk}.png"),
                )

    def test_resolution_evidence_download_inherits_parent_authorization(self):
        work_order = self.started_work_order()
        self.record_required_work_details(work_order)
        attempt = self.submit_valid_resolution(
            work_order, "Repair ready for verification."
        )
        evidence = attempt.evidence.get()
        url = reverse("maintenance:work-order-evidence-view", args=[evidence.pk])
        for actor in (
            self.technician,
            self.coordinator,
            self.administrator,
            self.requester,
        ):
            self.client.force_login(actor)
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response["X-Content-Type-Options"], "nosniff")
            self.assertTrue(b"".join(response.streaming_content))
            for resource_closer in response._resource_closers:
                resource_closer()
            response._resource_closers.clear()
        for actor, expected in ((self.other_technician, 404),):
            self.client.force_login(actor)
            self.assertEqual(self.client.get(url).status_code, expected)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_verification_pending_is_read_only_in_technician_detail(self):
        work_order = self.started_work_order()
        self.record_required_work_details(work_order)
        self.submit_valid_resolution(work_order, "Ready for verification.")
        self.client.force_login(self.technician)
        response = self.client.get(work_order.get_absolute_url())
        self.assertContains(response, "Check the repair and record your decision.")
        self.assertNotContains(response, ">Start Work<")
        self.assertNotContains(response, ">Put On Hold<")
        self.assertNotContains(response, reverse("maintenance:work-order-resolution", args=[work_order.reference]))
        self.assertNotContains(response, "Fixed")
        self.assertNotContains(response, "Not Fixed")
        self.assertNotContains(response, ">Close<")
        self.assertNotContains(response, ">Reopen<")


class TechnicianWorkflowConcurrencyTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.media_directory = tempfile.TemporaryDirectory()
        self.settings_override = override_settings(MEDIA_ROOT=self.media_directory.name)
        self.settings_override.enable()
        self.requester = User.objects.create_user(
            username="concurrent-requester",
            password="test-password",
            software_role=User.SoftwareRole.REQUESTER,
        )
        self.coordinator = User.objects.create_user(
            username="concurrent-coordinator",
            password="test-password",
            software_role=User.SoftwareRole.FACILITY_COORDINATOR,
        )
        self.technician = User.objects.create_user(
            username="concurrent-technician",
            password="test-password",
            software_role=User.SoftwareRole.MAINTENANCE_TECHNICIAN,
        )
        category = AssetCategory.objects.create(code="CON-ASSET", name="Concurrent Asset")
        self.facility = Facility.objects.create(
            code="CON-ROOM",
            name="Concurrent Test Room",
            facility_type=Facility.FacilityType.CLASSROOM,
        )
        self.asset = Asset.objects.create(
            asset_code="CON-ASSET-01",
            name="Concurrent Test Asset",
            category=category,
            facility=self.facility,
        )
        self.maintenance_category = MaintenanceCategory.objects.create(
            code="CON-MAINT", name="Concurrent Maintenance"
        )
        coordinator_scope = ResponsibilityScope.objects.create(
            name="Concurrent coordination scope",
            scope_type=ResponsibilityScope.ScopeType.FACILITY,
        )
        technician_scope = ResponsibilityScope.objects.create(
            name="Concurrent technician scope",
            scope_type=ResponsibilityScope.ScopeType.FACILITY,
        )
        ResponsibilityAssignment.objects.create(
            user=self.coordinator,
            capacity=ResponsibilityAssignment.Capacity.FACILITY_COORDINATOR,
            scope=coordinator_scope,
        )
        ResponsibilityAssignment.objects.create(
            user=self.technician,
            capacity=ResponsibilityAssignment.Capacity.MAINTENANCE_TECHNICIAN,
            scope=technician_scope,
        )
        FacilityScopeBinding.objects.create(
            responsibility_scope=coordinator_scope,
            facility=self.facility,
        )
        FacilityScopeBinding.objects.create(
            responsibility_scope=technician_scope,
            facility=self.facility,
        )
        maintenance_request = MaintenanceRequest.objects.create(
            requester=self.requester,
            facility=self.facility,
            asset=self.asset,
            category=self.maintenance_category,
            title="Concurrent start transition test",
            description="Two simultaneous start submissions must produce one transition.",
        )
        maintenance_request.start_review(self.coordinator)
        maintenance_request.approve(self.coordinator)
        self.work_order = WorkOrder.objects.create(
            maintenance_request=maintenance_request,
            priority=WorkOrder.Priority.MEDIUM,
            due_at=timezone.now() + timedelta(days=1),
            created_by=self.coordinator,
        )
        self.work_order.assign(self.technician, self.coordinator)
        self.url = reverse(
            "maintenance:work-order-start", args=[self.work_order.reference]
        )

    def tearDown(self):
        close_old_connections()
        self.settings_override.disable()
        self.media_directory.cleanup()
        super().tearDown()

    def post_start(self):
        close_old_connections()
        client = Client()
        client.force_login(User.objects.get(pk=self.technician.pk))
        try:
            return client.post(self.url).status_code
        finally:
            close_old_connections()

    def test_two_concurrent_start_posts_produce_one_atomic_transition(self):
        with ThreadPoolExecutor(max_workers=2) as executor:
            statuses = list(executor.map(lambda _: self.post_start(), range(2)))
        self.work_order.refresh_from_db()
        self.asset.refresh_from_db()
        self.assertEqual(statuses, [302, 302])
        self.assertEqual(self.work_order.status, WorkOrder.Status.IN_PROGRESS)
        self.assertIsNotNone(self.work_order.started_at)
        self.assertEqual(self.asset.status, Asset.Status.UNDER_MAINTENANCE)

    def prepare_pending_resolution(self):
        self.work_order.start_work(self.technician)
        self.work_order.update_work_details(
            self.technician,
            diagnosis="Concurrent diagnosis",
            repair_action="Concurrent repair action",
        )

    def submit_resolution_concurrently(self, marker):
        close_old_connections()
        try:
            work_order = WorkOrder.objects.get(pk=self.work_order.pk)
            technician = User.objects.get(pk=self.technician.pk)
            work_order.submit_resolution(
                technician,
                f"Concurrent resolution {marker}",
                evidence_file=SimpleUploadedFile(
                    f"concurrent-{marker}.png",
                    VALID_PNG,
                    content_type="image/png",
                ),
            )
            return "accepted"
        except (IntegrityError, ValidationError):
            return "rejected"
        finally:
            close_old_connections()

    def test_concurrent_resolution_submissions_create_one_numbered_attempt(self):
        self.prepare_pending_resolution()
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(self.submit_resolution_concurrently, ("a", "b")))
        self.work_order.refresh_from_db()
        self.assertCountEqual(results, ["accepted", "rejected"])
        self.assertEqual(self.work_order.status, WorkOrder.Status.VERIFICATION_PENDING)
        self.assertEqual(
            list(self.work_order.resolution_attempts.values_list("attempt_number", flat=True)),
            [1],
        )

    def verify_concurrently(self, marker):
        close_old_connections()
        try:
            work_order = WorkOrder.objects.get(pk=self.work_order.pk)
            requester = User.objects.get(pk=self.requester.pk)
            work_order.verify_resolution(
                requester,
                WorkOrderVerification.Outcome.FIXED,
                f"Concurrent verification {marker}",
                attempt_id=work_order.resolution_attempts.latest("attempt_number").pk,
            )
            return "accepted"
        except (IntegrityError, ValidationError):
            return "rejected"
        finally:
            close_old_connections()

    def test_concurrent_verification_accepts_exactly_one_decision(self):
        self.prepare_pending_resolution()
        self.work_order.submit_resolution(
            self.technician,
            "Ready for concurrent verification",
            evidence_file=SimpleUploadedFile(
                "concurrent-verification.png",
                VALID_PNG,
                content_type="image/png",
            ),
        )
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(self.verify_concurrently, ("a", "b")))
        self.work_order.refresh_from_db()
        self.assertCountEqual(results, ["accepted", "rejected"])
        self.assertEqual(self.work_order.status, WorkOrder.Status.CLOSED)
        self.assertEqual(self.work_order.verifications.count(), 1)

    def test_concurrent_closures_reconcile_one_asset(self):
        from threading import Barrier
        self.prepare_pending_resolution()
        other_request = MaintenanceRequest.objects.create(
            requester=self.requester, facility=self.facility, asset=self.asset,
            category=self.maintenance_category, title="Another repair",
            description="Independent repair on the same asset.",
        )
        other_request.approve(self.coordinator)
        other = WorkOrder.objects.create(
            maintenance_request=other_request, priority=WorkOrder.Priority.HIGH,
            due_at=timezone.now() + timedelta(days=1), created_by=self.coordinator,
        )
        other.assign(self.technician, self.coordinator)
        other.start_work(self.technician)
        other.update_work_details(self.technician, diagnosis="Second fault", repair_action="Repaired second fault")
        decisions = []
        for order in (self.work_order, other):
            attempt = order.submit_resolution(self.technician, "Completed repair",
                evidence_file=SimpleUploadedFile("repair.png", VALID_PNG, content_type="image/png"))
            decisions.append((order.pk, attempt.pk))
        barrier = Barrier(2)
        def close(decision):
            try:
                order = WorkOrder.objects.get(pk=decision[0])
                actor = User.objects.get(pk=self.requester.pk)
                barrier.wait(timeout=10)
                order.verify_resolution(actor, "fixed", attempt_id=decision[1])
            finally:
                close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as executor:
            list(executor.map(close, decisions))
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.status, Asset.Status.OPERATIONAL)
        self.assertEqual(WorkOrder.objects.filter(status=WorkOrder.Status.CLOSED).count(), 2)

    def test_concurrent_approval_creates_one_assignment(self):
        from threading import Barrier
        req = MaintenanceRequest.objects.create(
            requester=self.requester, facility=self.facility, category=self.maintenance_category,
            title="Concurrent approval", description="One assignment for two approvals.",
        )
        barrier = Barrier(2)
        data = {"priority": WorkOrder.Priority.HIGH, "assigned_technician": self.technician.pk,
                "due_at": timezone.localtime(timezone.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")}
        def approve(_):
            try:
                client = Client()
                client.force_login(User.objects.get(pk=self.coordinator.pk))
                barrier.wait(timeout=10)
                return client.post(reverse("maintenance:request-approve-and-assign", args=[req.reference]), data).status_code
            finally:
                close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as executor:
            self.assertEqual(list(executor.map(approve, range(2))), [302, 302])
        order = WorkOrder.objects.get(maintenance_request=req)
        self.assertEqual(order.events.filter(event_type="assigned").count(), 1)

    def test_simultaneous_assetless_request_retry_creates_one_row(self):
        from threading import Barrier
        from uuid import uuid4
        barrier = Barrier(2)
        data = {"facility": self.facility.pk, "category": self.maintenance_category.pk,
                "requester_urgency": "normal", "title": "Room repair",
                "description": "Please repair the room.", "submission_key": str(uuid4())}
        def submit(_):
            try:
                client = Client()
                client.force_login(User.objects.get(pk=self.requester.pk))
                barrier.wait(timeout=10)
                return client.post(reverse("maintenance:request-create"), data).url
            finally:
                close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as executor:
            redirects = list(executor.map(submit, range(2)))
        self.assertEqual(redirects[0], redirects[1])
        self.assertEqual(MaintenanceRequest.objects.filter(submission_key=data["submission_key"]).count(), 1)

    def complete_pm_concurrently(self, marker):
        close_old_connections()
        try:
            plan = PreventiveMaintenancePlan.objects.get(pk=self.pm_plan.pk)
            technician = User.objects.get(pk=self.technician.pk)
            plan.complete(technician, f"Concurrent PM completion {marker}")
            return "accepted"
        except (IntegrityError, ValidationError):
            return "rejected"
        finally:
            close_old_connections()

    def test_concurrent_pm_completion_records_one_occurrence(self):
        self.pm_plan = PreventiveMaintenancePlan.objects.create(
            title="Concurrent preventive inspection",
            facility=self.facility,
            asset=self.asset,
            category=self.maintenance_category,
            instructions="Inspect the concurrent test asset.",
            interval_days=30,
            next_due_at=timezone.now() - timedelta(minutes=1),
            assigned_technician=self.technician,
            created_by=self.coordinator,
        )
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(self.complete_pm_concurrently, ("a", "b")))
        self.pm_plan.refresh_from_db()
        self.assertCountEqual(results, ["accepted", "rejected"])
        self.assertEqual(self.pm_plan.completions.count(), 1)
        self.assertGreater(self.pm_plan.next_due_at, timezone.now())
