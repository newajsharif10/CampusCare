"""End-to-end integration and role release verification tests for CampusCare v0.11.0."""

import uuid
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from facilities.models import Asset
from maintenance.models import (
    MaintenanceRequest,
    WorkOrder,
    WorkOrderResolutionAttempt,
    WorkOrderVerification,
)
from maintenance.test_work_orders import WorkOrderTestBase

SAMPLE_PNG_BYTES = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de000000"
    "0c49444154789c6360587d160002270179a47e94680000000049454e44ae426082"
)


class CampusCareV011ReleaseIntegrationTests(WorkOrderTestBase):
    """Verifies end-to-end lifecycle workflows, single WorkOrder idempotency,

    and strict role boundaries for v0.11.0.
    """

    def setUp(self):
        super().setUp()
        self.client = Client()

    def test_end_to_end_workflow_fixed_closes_work_order(self):
        """End-to-End Workflow:

        Requester submits issue -> Coordinator approves & assigns ->
        Technician starts & submits resolution evidence ->
        Requester verifies Fixed -> Work Order closes.
        """
        # 1. Requester submits issue
        self.client.force_login(self.requester)
        create_resp = self.client.post(
            reverse("maintenance:request-create"),
            data={
                "submission_key": uuid.uuid4(),
                "title": "Air Conditioner emitting unusual buzzing sound",
                "description": "The unit in Room 101 makes high-pitched noise after 10 minutes of running.",
                "facility": self.facility.pk,
                "asset": self.asset.pk,
                "category": self.category.pk,
                "requester_urgency": MaintenanceRequest.UrgencySuggestion.HIGH,
            },
            follow=True,
        )
        self.assertEqual(create_resp.status_code, 200)
        req = MaintenanceRequest.objects.get(facility=self.facility, requester=self.requester)
        self.assertEqual(req.status, MaintenanceRequest.Status.SUBMITTED)
        self.assertFalse(WorkOrder.objects.filter(maintenance_request=req).exists())

        # 2. Coordinator approves and assigns technician
        self.client.force_login(self.coordinator)
        coord_resp = self.client.post(
            reverse("maintenance:request-approve-and-assign", args=[req.reference]),
            data={
                "priority": WorkOrder.Priority.HIGH,
                "due_at": (timezone.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M"),
                "assigned_technician": self.technician.pk,
            },
            follow=True,
        )
        self.assertEqual(coord_resp.status_code, 200)
        req.refresh_from_db()
        self.assertEqual(req.status, MaintenanceRequest.Status.APPROVED)
        self.assertEqual(WorkOrder.objects.filter(maintenance_request=req).count(), 1)
        wo = req.work_order
        self.assertEqual(wo.status, WorkOrder.Status.ASSIGNED)
        self.assertEqual(wo.assigned_technician, self.technician)

        # 3. Technician starts repair
        self.client.force_login(self.technician)
        start_resp = self.client.post(
            reverse("maintenance:work-order-start", args=[wo.reference]),
            follow=True,
        )
        self.assertEqual(start_resp.status_code, 200)
        wo.refresh_from_db()
        self.assertEqual(wo.status, WorkOrder.Status.IN_PROGRESS)
        self.assertIsNotNone(wo.started_at)

        # Technician records work details (diagnosis & repair action)
        details_resp = self.client.post(
            reverse("maintenance:work-order-details", args=[wo.reference]),
            data={
                "diagnosis": "Loose mounting screws caused fan motor vibration.",
                "repair_action": "Tightened motor bracket fasteners and calibrated fan blade alignment.",
                "materials_used_note": "M6 hex bolts, threadlocker compound.",
            },
            follow=True,
        )
        self.assertEqual(details_resp.status_code, 200)

        # Technician records repair notes
        self.client.post(
            reverse("maintenance:work-order-note-add", args=[wo.reference]),
            data={"note": "Inspected condenser fan motor; found loose mounting screw."},
            follow=True,
        )

        # Technician submits resolution with required details and evidence
        evidence_file = SimpleUploadedFile("repair_done.png", SAMPLE_PNG_BYTES, content_type="image/png")
        resolve_resp = self.client.post(
            reverse("maintenance:work-order-resolution", args=[wo.reference]),
            data={
                "resolution_summary": "Fan operates smoothly with zero acoustic resonance.",
                "evidence": evidence_file,
                "caption": "Tightened motor bracket mounting",
            },
            follow=True,
        )
        self.assertEqual(resolve_resp.status_code, 200)
        wo.refresh_from_db()
        self.assertEqual(wo.status, WorkOrder.Status.VERIFICATION_PENDING)
        self.assertEqual(wo.resolution_attempts.count(), 1)

        # 4. Requester verifies Fixed
        self.client.force_login(self.requester)
        verify_resp = self.client.post(
            reverse("maintenance:work-order-verify", args=[wo.reference]),
            data={
                "attempt_id": wo.resolution_attempts.latest("attempt_number").pk,
                "outcome": WorkOrderVerification.Outcome.FIXED,
                "comment": "Confirmed in Room 101: AC is quiet and cooling effectively.",
            },
            follow=True,
        )
        self.assertEqual(verify_resp.status_code, 200)
        wo.refresh_from_db()
        self.assertEqual(wo.status, WorkOrder.Status.CLOSED)
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.status, Asset.Status.OPERATIONAL)

        # Exactly 1 work order exists for the entire lifecycle
        self.assertEqual(WorkOrder.objects.filter(maintenance_request=req).count(), 1)

    def test_end_to_end_workflow_reopen_and_subsequent_close(self):
        """End-to-End Workflow with Reopen:

        Requester submits issue -> Coordinator assigns technician ->
        Technician submits repair -> Requester reports Not Fixed ->
        Same Work Order reopens -> Technician repairs again ->
        Requester verifies Fixed -> Same Work Order closes.
        Verify no duplicate work orders are created.
        """
        # 1. Requester submits request
        self.client.force_login(self.requester)
        self.client.post(
            reverse("maintenance:request-create"),
            data={
                "submission_key": uuid.uuid4(),
                "title": "Room 101 AC blowing warm air during afternoon",
                "description": "Temperature remains high even when set to 18 degrees Celsius.",
                "facility": self.facility.pk,
                "asset": self.asset.pk,
                "category": self.category.pk,
                "requester_urgency": MaintenanceRequest.UrgencySuggestion.HIGH,
            },
            follow=True,
        )
        req = MaintenanceRequest.objects.get(title="Room 101 AC blowing warm air during afternoon")

        # 2. Coordinator approves and assigns
        self.client.force_login(self.coordinator)
        self.client.post(
            reverse("maintenance:request-approve-and-assign", args=[req.reference]),
            data={
                "priority": WorkOrder.Priority.URGENT,
                "due_at": (timezone.now() + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M"),
                "assigned_technician": self.technician.pk,
            },
            follow=True,
        )
        req.refresh_from_db()
        wo = req.work_order
        original_wo_id = wo.pk
        original_wo_ref = wo.reference

        # 3. Technician starts work and submits attempt #1
        self.client.force_login(self.technician)
        self.client.post(reverse("maintenance:work-order-start", args=[wo.reference]), follow=True)

        self.client.post(
            reverse("maintenance:work-order-details", args=[wo.reference]),
            data={
                "diagnosis": "Air filter clogged with dust particles.",
                "repair_action": "Cleaned foam mesh filter with pressurized water.",
                "materials_used_note": "Detergent spray.",
            },
            follow=True,
        )

        evidence_1 = SimpleUploadedFile("attempt1.png", SAMPLE_PNG_BYTES, content_type="image/png")
        self.client.post(
            reverse("maintenance:work-order-resolution", args=[wo.reference]),
            data={
                "resolution_summary": "Cleaned air filter and reinstalled.",
                "evidence": evidence_1,
                "caption": "Cleaned air filter",
            },
            follow=True,
        )
        wo.refresh_from_db()
        self.assertEqual(wo.status, WorkOrder.Status.VERIFICATION_PENDING)

        # 4. Requester verifies Not Fixed
        self.client.force_login(self.requester)
        self.client.post(
            reverse("maintenance:work-order-verify", args=[wo.reference]),
            data={
                "attempt_id": wo.resolution_attempts.latest("attempt_number").pk,
                "outcome": WorkOrderVerification.Outcome.NOT_FIXED,
                "comment": "Room is still warm; compressor is not kicking on.",
            },
            follow=True,
        )
        wo.refresh_from_db()
        self.assertEqual(wo.status, WorkOrder.Status.REOPENED)
        self.assertEqual(wo.reopen_count, 1)
        self.assertEqual(wo.pk, original_wo_id)
        self.assertEqual(wo.reference, original_wo_ref)
        # Verify no duplicate work order was created
        self.assertEqual(WorkOrder.objects.filter(maintenance_request=req).count(), 1)

        # 5. Technician sees reopened work order in queue, performs second repair attempt
        self.client.force_login(self.technician)
        # Resume repair from reopened state
        self.client.post(reverse("maintenance:work-order-resume-reopened", args=[wo.reference]), follow=True)
        wo.refresh_from_db()
        self.assertEqual(wo.status, WorkOrder.Status.IN_PROGRESS)

        self.client.post(
            reverse("maintenance:work-order-details", args=[wo.reference]),
            data={
                "diagnosis": "Run capacitor failed, preventing compressor start.",
                "repair_action": "Replaced 35uF dual-run capacitor and verified 220V supply.",
                "materials_used_note": "35uF 450VAC capacitor.",
            },
            follow=True,
        )

        evidence_2 = SimpleUploadedFile("attempt2.png", SAMPLE_PNG_BYTES, content_type="image/png")
        self.client.post(
            reverse("maintenance:work-order-resolution", args=[wo.reference]),
            data={
                "resolution_summary": "Replaced run capacitor; compressor running normally and air output is 16C.",
                "evidence": evidence_2,
                "caption": "Replaced run capacitor",
            },
            follow=True,
        )
        wo.refresh_from_db()
        self.assertEqual(wo.status, WorkOrder.Status.VERIFICATION_PENDING)
        self.assertEqual(wo.resolution_attempts.count(), 2)

        # 6. Requester verifies Fixed
        self.client.force_login(self.requester)
        self.client.post(
            reverse("maintenance:work-order-verify", args=[wo.reference]),
            data={
                "attempt_id": wo.resolution_attempts.latest("attempt_number").pk,
                "outcome": WorkOrderVerification.Outcome.FIXED,
                "comment": "Compressor is working perfectly now; room is chilled.",
            },
            follow=True,
        )
        wo.refresh_from_db()
        self.assertEqual(wo.status, WorkOrder.Status.CLOSED)
        self.assertEqual(wo.reopen_count, 1)

        # Verifies strictly that only one work order ever existed
        self.assertEqual(WorkOrder.objects.filter(maintenance_request=req).count(), 1)
        self.assertEqual(wo.pk, original_wo_id)
        self.assertEqual(wo.reference, original_wo_ref)

    def test_role_dashboards_navigation_and_boundaries(self):
        """Verifies complete experience for all four roles:

        Requester, Facility Coordinator, Maintenance Technician, Administrator.
        """
        roles_to_test = [
            (self.requester, "My Total Requests", "Needs Verification"),
            (self.coordinator, "Pending Review", "Active Work Orders"),
            (self.technician, "Assigned", "In Progress"),
            (self.administrator, "Total Requests", "Registered Facilities"),
        ]

        for user, metric_snippet1, metric_snippet2 in roles_to_test:
            self.client.force_login(user)
            resp = self.client.get(reverse("dashboard"))
            self.assertEqual(resp.status_code, 200, f"Dashboard failed for {user.username}")
            content = resp.content.decode("utf-8")
            self.assertIn(f"<p>{user.get_software_role_display()}</p>", content)
            self.assertIn(metric_snippet1, content)
            self.assertIn(metric_snippet2, content)

            # Ensure peripheral links do NOT appear in navigation
            self.assertNotIn("Preventive Maintenance", content)
            self.assertNotIn("Reports", content)
            self.assertNotIn("Global Search", content)

        # Cross-role boundary tests
        # 1. Requester cannot access coordinator approve-and-assign
        req = MaintenanceRequest.objects.create(
            title="Boundary check issue report",
            description="Testing authorization boundary enforcement.",
            facility=self.facility,
            category=self.category,
            requester=self.requester,
            status=MaintenanceRequest.Status.SUBMITTED,
        )
        self.client.force_login(self.requester)
        post_resp = self.client.post(
            reverse("maintenance:request-approve-and-assign", args=[req.reference]),
            data={"priority": "high", "due_at": "2026-12-01T10:00", "assigned_technician": self.technician.pk},
        )
        self.assertEqual(post_resp.status_code, 403)

        # 2. Technician cannot approve and assign
        self.client.force_login(self.technician)
        post_resp2 = self.client.post(
            reverse("maintenance:request-approve-and-assign", args=[req.reference]),
            data={"priority": "high", "due_at": "2026-12-01T10:00", "assigned_technician": self.technician.pk},
        )
        self.assertEqual(post_resp2.status_code, 403)
