"""Migration-level preservation checks for the v0.6 to v0.7 resolution model."""

from datetime import timedelta

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils import timezone


class ResolutionAttemptDataMigrationTests(TransactionTestCase):
    migrate_from = [("maintenance", "0004_workordermaintenancenote_workorderresolutionevidence_and_more")]
    migrate_to = [("maintenance", "0007_remove_workorderresolutionevidence_work_order_and_more")]

    def setUp(self):
        super().setUp()
        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        old_apps = executor.loader.project_state(self.migrate_from).apps
        self.legacy = self.create_legacy_resolution(old_apps)

        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_to)
        self.apps = executor.loader.project_state(self.migrate_to).apps

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        connection.close()
        super().tearDown()

    def create_legacy_resolution(self, apps):
        User = apps.get_model("accounts", "User")
        Facility = apps.get_model("facilities", "Facility")
        MaintenanceCategory = apps.get_model("maintenance", "MaintenanceCategory")
        MaintenanceRequest = apps.get_model("maintenance", "MaintenanceRequest")
        WorkOrder = apps.get_model("maintenance", "WorkOrder")
        Evidence = apps.get_model("maintenance", "WorkOrderResolutionEvidence")

        requester = User.objects.create(
            username="migration-requester", password="!", software_role="requester"
        )
        coordinator = User.objects.create(
            username="migration-coordinator",
            password="!",
            software_role="facility_coordinator",
        )
        technician = User.objects.create(
            username="migration-technician",
            password="!",
            software_role="maintenance_technician",
        )
        facility = Facility.objects.create(
            code="MIG-ROOM",
            name="Migration Room",
            facility_type="classroom",
        )
        category = MaintenanceCategory.objects.create(
            code="MIGRATION", name="Migration Maintenance"
        )
        reviewed_at = timezone.now() - timedelta(hours=4)
        maintenance_request = MaintenanceRequest.objects.create(
            requester=requester,
            facility=facility,
            category=category,
            requester_urgency="normal",
            title="Legacy cooling issue",
            description="Legacy issue prepared for the migration preservation test.",
            status="approved",
            reviewed_by=coordinator,
            review_started_at=reviewed_at - timedelta(minutes=5),
            reviewed_at=reviewed_at,
        )
        assigned_at = timezone.now() - timedelta(hours=3)
        started_at = assigned_at + timedelta(minutes=10)
        submitted_at = started_at + timedelta(hours=1)
        work_order = WorkOrder.objects.create(
            maintenance_request=maintenance_request,
            priority="high",
            due_at=timezone.now() + timedelta(days=1),
            status="verification_pending",
            created_by=coordinator,
            assigned_technician=technician,
            assigned_by=coordinator,
            assigned_at=assigned_at,
            started_at=started_at,
            diagnosis="Legacy diagnosis snapshot",
            repair_action="Legacy repair action snapshot",
            materials_used_note="Legacy materials snapshot",
            resolution_summary="Legacy resolution summary",
            resolution_submitted_by=technician,
            resolution_submitted_at=submitted_at,
        )
        evidence = Evidence.objects.create(
            work_order=work_order,
            uploaded_by=technician,
            file="maintenance/work-order-evidence/legacy.png",
            caption="Legacy evidence caption",
        )
        return {
            "work_order_id": work_order.pk,
            "evidence_id": evidence.pk,
            "technician_id": technician.pk,
            "started_at": started_at,
            "submitted_at": submitted_at,
        }

    def test_legacy_resolution_and_evidence_become_attempt_one_without_loss(self):
        WorkOrder = self.apps.get_model("maintenance", "WorkOrder")
        Attempt = self.apps.get_model("maintenance", "WorkOrderResolutionAttempt")
        Evidence = self.apps.get_model("maintenance", "WorkOrderResolutionEvidence")

        work_order = WorkOrder.objects.get(pk=self.legacy["work_order_id"])
        attempt = Attempt.objects.get(work_order_id=work_order.pk)
        evidence = Evidence.objects.get(pk=self.legacy["evidence_id"])

        self.assertEqual(work_order.status, "verification_pending")
        self.assertEqual(work_order.started_at, self.legacy["started_at"])
        self.assertEqual(work_order.resolution_submitted_at, self.legacy["submitted_at"])
        self.assertEqual(attempt.attempt_number, 1)
        self.assertEqual(attempt.diagnosis_snapshot, "Legacy diagnosis snapshot")
        self.assertEqual(attempt.repair_action_snapshot, "Legacy repair action snapshot")
        self.assertEqual(attempt.materials_used_snapshot, "Legacy materials snapshot")
        self.assertEqual(attempt.resolution_summary, "Legacy resolution summary")
        self.assertEqual(attempt.submitted_by_id, self.legacy["technician_id"])
        self.assertEqual(attempt.submitted_at, self.legacy["submitted_at"])
        self.assertEqual(evidence.resolution_attempt_id, attempt.pk)
        self.assertEqual(evidence.caption, "Legacy evidence caption")
        self.assertNotIn("work_order", {field.name for field in Evidence._meta.fields})
