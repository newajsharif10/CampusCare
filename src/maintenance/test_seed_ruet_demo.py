"""Automated tests for RUET demonstration environment seed command.

Verifies idempotency, authorization guards, account creation, facility scoping,
password preservation, and scenario integrity in an isolated test database.
"""

from io import StringIO
import os
import tempfile
import subprocess
from config.database_routing import use_database
from PIL import Image
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from accounts.models import ResponsibilityAssignment, ResponsibilityScope, User
from facilities.models import Asset, Facility, FacilityScopeBinding
from maintenance.models import (
    MaintenanceCategory,
    MaintenanceRequest,
    WorkOrder,
    WorkOrderEvent,
    WorkOrderVerification,
)


class SeedRuetDemoCommandTests(TestCase):
    databases = {"default", "demo"}

    def setUp(self):
        super().setUp()
        self.temp_dir = tempfile.TemporaryDirectory()
        root = Path(self.temp_dir.name)
        subprocess.run(["git", "init", "--quiet", str(root)], check=True,
                       env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")})
        (root / ".gitignore").write_text("*.local.txt\n!public.local.txt\n", encoding="utf-8")
        self.enterContext(override_settings(REPOSITORY_ROOT=root, MEDIA_ROOT=root / "media"))
        self.enterContext(use_database("demo"))
        self.credentials_path = str(Path(self.temp_dir.name) / "test_demo_creds.local.txt")

    def tearDown(self):
        self.temp_dir.cleanup()
        super().tearDown()

    def test_refuses_execution_without_confirm_flag(self):
        """Command must reject execution if --confirm is omitted."""
        with self.assertRaises(CommandError) as ctx:
            call_command("seed_ruet_demo")
        self.assertIn("--confirm", str(ctx.exception))

    def test_refuses_execution_in_production_environment(self):
        """Command must reject execution if environment is production."""
        with mock.patch.dict(os.environ, {"CAMPUSCARE_ENV": "production"}):
            with self.assertRaises(CommandError) as ctx:
                call_command("seed_ruet_demo", confirm=True)
            self.assertIn("production environment", str(ctx.exception))

    def test_default_missing_alias_and_mismatched_names_fail_closed(self):
        for alias in (None, "default", "missing"):
            with self.subTest(alias=alias), self.assertRaises(CommandError):
                call_command("seed_ruet_demo", confirm=True, database=alias)
        from django.db import connections
        with mock.patch.dict(connections["default"].settings_dict, NAME=settings.CAMPUSCARE_DEMO_DB_NAME):
            with self.assertRaisesMessage(CommandError, "differ from default"):
                call_command("seed_ruet_demo", confirm=True, database="demo")
        with override_settings(CAMPUSCARE_DEMO_DB_NAME="incorrect"), self.assertRaises(CommandError):
            call_command("seed_ruet_demo", confirm=True, database="demo")
        self.assertFalse(User.objects.using("default").exists())
        self.assertFalse(User.objects.using("demo").exists())

    def test_rejects_unrelated_user_and_unsafe_credential_paths(self):
        root = Path(self.temp_dir.name)
        existing = root / "keep.local.txt"
        existing.write_text("preserve", encoding="utf-8")
        for path in (existing, root.parent / "outside.local.txt", root / "public.txt", root / "public.local.txt"):
            with self.subTest(path=path.name), self.assertRaises(CommandError):
                call_command("seed_ruet_demo", confirm=True, database="demo", output_credentials=str(path))
            self.assertFalse(User.objects.exists())
        self.assertEqual(existing.read_text(), "preserve")
        User.objects.create_user(username="ruet_student")
        with self.assertRaisesMessage(CommandError, "Unrelated"):
            call_command("seed_ruet_demo", confirm=True, database="demo", output_credentials=self.credentials_path)
        self.assertFalse(Facility.objects.exists())

    def test_symlink_destination_is_refused_before_writes(self):
        # Windows installations can disable symlink creation for ordinary users.
        with mock.patch.object(Path, "is_symlink", return_value=True), self.assertRaises(CommandError):
            call_command("seed_ruet_demo", confirm=True, database="demo", output_credentials=self.credentials_path)
        self.assertFalse(Facility.objects.exists())

    def test_progress_and_credentials_survive_rerun(self):
        kwargs = dict(confirm=True, database="demo", output_credentials=self.credentials_path)
        call_command("seed_ruet_demo", **kwargs)
        credentials = Path(self.credentials_path).read_bytes()
        order = WorkOrder.objects.get(status=WorkOrder.Status.ASSIGNED)
        order.start_work(order.assigned_technician)
        counts = (order.events.count(), WorkOrder.objects.count())
        call_command("seed_ruet_demo", **kwargs)
        order.refresh_from_db()
        self.assertEqual(order.status, WorkOrder.Status.IN_PROGRESS)
        self.assertEqual(counts, (order.events.count(), WorkOrder.objects.count()))
        self.assertEqual(Path(self.credentials_path).read_bytes(), credentials)

    def test_prior_demo_location_upgrade_preserves_ids_notes_and_history(self):
        kwargs = dict(confirm=True, database="demo", output_credentials=self.credentials_path)
        call_command("seed_ruet_demo", **kwargs)
        facility = Facility.objects.get(code="RUET-ECE")
        asset = Asset.objects.get(asset_code="RUET-PROJ-ECE-01")
        order = WorkOrder.objects.get(maintenance_request__asset=asset)
        Facility.objects.filter(pk=facility.pk).update(
            name="ECE Building", parent=None, facility_type=Facility.FacilityType.ACADEMIC_BUILDING,
            location_notes="Local access instructions",
        )
        call_command("seed_ruet_demo", **kwargs)
        facility.refresh_from_db()
        asset.refresh_from_db()
        self.assertEqual(facility.parent.code, "RUET-CSE")
        self.assertEqual(facility.location_notes, "Local access instructions")
        self.assertEqual(asset.facility_id, facility.pk)
        self.assertEqual(WorkOrder.objects.get(pk=order.pk).maintenance_request.asset_id, asset.pk)

    def test_scenario_identifier_collision_aborts_rerun(self):
        kwargs = dict(confirm=True, database="demo", output_credentials=self.credentials_path)
        call_command("seed_ruet_demo", **kwargs)
        req = MaintenanceRequest.objects.get(asset__asset_code="RUET-AC-CSE-01")
        MaintenanceRequest.objects.filter(pk=req.pk).update(title="Unrelated record")
        with self.assertRaisesMessage(CommandError, "unexpected identity"):
            call_command("seed_ruet_demo", **kwargs)
        req.refresh_from_db()
        self.assertEqual(req.title, "Unrelated record")
        self.assertFalse(WorkOrder.objects.filter(maintenance_request=req).exists())

    def test_output_failure_rolls_back_all_seed_rows(self):
        with mock.patch("os.fsync", side_effect=OSError("disk unavailable")), self.assertRaises(CommandError):
            call_command("seed_ruet_demo", confirm=True, database="demo", output_credentials=self.credentials_path)
        self.assertFalse(User.objects.exists())
        self.assertFalse(WorkOrder.objects.exists())
        self.assertFalse(Facility.objects.exists())

    def test_seed_has_no_default_database_queries(self):
        from django.db import connections
        def forbid(execute, sql, params, many, context):
            self.fail("Seed accessed the default database")
        with use_database(None), connections["default"].execute_wrapper(forbid):
            call_command("seed_ruet_demo", confirm=True, database="demo", output_credentials=self.credentials_path)
        self.assertFalse(User.objects.using("default").exists())

    def test_initial_execution_creates_complete_ruet_environment(self):
        """Initial execution successfully populates all facilities, assets, accounts, and scenarios."""
        out = StringIO()
        call_command(
            "seed_ruet_demo",
            confirm=True, database="demo",
            output_credentials=self.credentials_path,
            stdout=out,
        )

        # 1. Facilities
        expected_facilities = [
            "RUET-HALL-SEL", "RUET-HALL-ZIA", "RUET-HALL-FAZ", "RUET-HALL-TIN",
            "RUET-AUD", "RUET-CAFE", "RUET-MOSQUE",
            "RUET-CSE",
            "RUET-CSE-LAB-SE",
            "RUET-CSE-LAB-NET",
            "RUET-CSE-LAB-HPCL", "RUET-CSE-LAB-PG", "RUET-CSE-LAB-OS",
            "RUET-CSE-LAB-HW", "RUET-CSE-LAB-ACL", "RUET-CSE-LAB-MOBILE",
            "RUET-ECE",
            "RUET-HALL-SI",
            "RUET-HALL-AH",
            "RUET-LIB",
            "RUET-ADMIN",
            "RUET-MED",
            "RUET-SUBSTATION",
        ]
        for code in expected_facilities:
            self.assertTrue(
                Facility.objects.filter(code=code, is_active=True).exists(),
                f"Expected facility {code} was not created.",
            )

        self.assertTrue(WorkOrder.objects.filter(status=WorkOrder.Status.CLOSED, maintenance_request__asset=None).exists())
        self.assertTrue(WorkOrder.objects.filter(status=WorkOrder.Status.ON_HOLD).exists())

        self.assertEqual(MaintenanceCategory.objects.filter(code__in=["BUILDING", "FURNITURE", "CLEANING", "OTHER"], is_active=True).exclude(description="").count(), 4)
        # Parent-child hierarchy
        se_lab = Facility.objects.get(code="RUET-CSE-LAB-SE")
        cse_bhaban = Facility.objects.get(code="RUET-CSE")
        self.assertEqual(se_lab.parent, cse_bhaban)
        self.assertEqual(se_lab.name, "Software Lab (SW Lab)")
        self.assertEqual(Facility.objects.get(code="RUET-ECE").parent_id, cse_bhaban.pk)
        self.assertEqual(Facility.objects.filter(parent=cse_bhaban, facility_type="laboratory").count(), 8)
        self.assertEqual(Asset.objects.filter(name__startswith="Demo — ").count(), 10)

        # 2. Assets
        expected_assets = [
            "RUET-AC-CSE-01",
            "RUET-PROJ-ECE-01",
            "RUET-SW-NET-01",
            "RUET-PUMP-SI-01",
            "RUET-GEN-SUB-01",
        ]
        for asset_code in expected_assets:
            self.assertTrue(
                Asset.objects.filter(asset_code=asset_code, is_active=True).exists(),
                f"Expected asset {asset_code} was not created.",
            )

        # 3. Demonstration Accounts
        admin = User.objects.get(username="ruet_admin")
        self.assertEqual(admin.software_role, User.SoftwareRole.ADMINISTRATOR)
        self.assertFalse(admin.is_superuser)
        self.assertFalse(admin.is_staff)

        coord = User.objects.get(username="ruet_coordinator")
        self.assertEqual(coord.software_role, User.SoftwareRole.FACILITY_COORDINATOR)

        tech = User.objects.get(username="ruet_technician")
        self.assertEqual(tech.software_role, User.SoftwareRole.MAINTENANCE_TECHNICIAN)

        student = User.objects.get(username="ruet_student")
        self.assertEqual(student.software_role, User.SoftwareRole.REQUESTER)

        # 4. Scope & Bindings
        scope = ResponsibilityScope.objects.get(name="RUET Campus Facilities Scope")
        self.assertEqual(
            FacilityScopeBinding.objects.filter(responsibility_scope=scope, is_active=True).count(),
            len(expected_facilities),
        )
        self.assertTrue(
            ResponsibilityAssignment.objects.filter(
                user=coord,
                capacity=ResponsibilityAssignment.Capacity.FACILITY_COORDINATOR,
                scope=scope,
                is_active=True,
            ).exists()
        )
        self.assertTrue(
            ResponsibilityAssignment.objects.filter(
                user=tech,
                capacity=ResponsibilityAssignment.Capacity.MAINTENANCE_TECHNICIAN,
                scope=scope,
                is_active=True,
            ).exists()
        )

        # 5. Maintenance Scenarios
        # Scenario 1: Submitted
        req1 = MaintenanceRequest.objects.get(title="Air conditioner stops cooling during a lab session")
        self.assertEqual(req1.status, MaintenanceRequest.Status.SUBMITTED)
        self.assertFalse(WorkOrder.objects.filter(maintenance_request=req1).exists())

        # Scenario 2: Assigned
        req2 = MaintenanceRequest.objects.get(title="Projector lamp fails during a seminar")
        self.assertEqual(req2.status, MaintenanceRequest.Status.APPROVED)
        wo2 = WorkOrder.objects.get(maintenance_request=req2)
        self.assertEqual(wo2.status, WorkOrder.Status.ASSIGNED)
        self.assertEqual(wo2.assigned_technician, tech)

        # Scenario 3: In Progress
        req3 = MaintenanceRequest.objects.get(title="Core switch loses its network connection")
        wo3 = WorkOrder.objects.get(maintenance_request=req3)
        self.assertEqual(wo3.status, WorkOrder.Status.IN_PROGRESS)
        self.assertIsNotNone(wo3.started_at)
        self.assertTrue(wo3.maintenance_notes.exists())

        # Scenario 4: Verification Pending
        req4 = MaintenanceRequest.objects.get(title="Hall water pump vibrates during use")
        wo4 = WorkOrder.objects.get(maintenance_request=req4)
        self.assertEqual(wo4.status, WorkOrder.Status.VERIFICATION_PENDING)
        self.assertEqual(wo4.resolution_attempts.count(), 1)
        self.assertTrue(wo4.resolution_attempts.first().evidence.exists())

        # Scenario 5: Reopened
        req5 = MaintenanceRequest.objects.get(title="Standby generator fails to start")
        wo5 = WorkOrder.objects.get(maintenance_request=req5)
        self.assertEqual(wo5.status, WorkOrder.Status.REOPENED)
        self.assertEqual(wo5.reopen_count, 1)
        self.assertTrue(
            WorkOrderVerification.objects.filter(
                work_order=wo5, outcome=WorkOrderVerification.Outcome.NOT_FIXED
            ).exists()
        )

        for order in (wo4, wo5):
            with Image.open(order.resolution_attempts.get().evidence.get().file.open("rb")) as image:
                image.load()
        self.assertFalse(User.objects.using("default").filter(username="ruet_admin").exists())
        self.assertFalse(MaintenanceRequest.objects.using("default").exists())

        # 6. Credentials file check
        cred_content = Path(self.credentials_path).read_text(encoding="utf-8")
        self.assertIn("ruet_admin", cred_content)
        self.assertIn("ruet_coordinator", cred_content)
        self.assertIn("ruet_technician", cred_content)
        self.assertIn("ruet_student", cred_content)

    def test_idempotent_repeated_execution_preserves_records_and_counts(self):
        """Repeated command execution creates no duplicates and maintains exact record counts."""
        # First execution
        call_command(
            "seed_ruet_demo",
            confirm=True, database="demo",
            output_credentials=self.credentials_path,
        )

        fac_count_1 = Facility.objects.count()
        asset_count_1 = Asset.objects.count()
        user_count_1 = User.objects.count()
        req_count_1 = MaintenanceRequest.objects.count()
        wo_count_1 = WorkOrder.objects.count()

        # Second execution
        out2 = StringIO()
        call_command(
            "seed_ruet_demo",
            confirm=True, database="demo",
            output_credentials=self.credentials_path,
            stdout=out2,
        )

        self.assertEqual(Facility.objects.count(), fac_count_1)
        self.assertEqual(Asset.objects.count(), asset_count_1)
        self.assertEqual(User.objects.count(), user_count_1)
        self.assertEqual(MaintenanceRequest.objects.count(), req_count_1)
        self.assertEqual(WorkOrder.objects.count(), wo_count_1)
        self.assertIn("already exist", out2.getvalue())

    def test_preserves_existing_account_passwords_on_subsequent_runs(self):
        """Existing user passwords must never be overwritten on repeated runs."""
        # Initial run
        call_command(
            "seed_ruet_demo",
            confirm=True, database="demo",
            output_credentials=self.credentials_path,
        )

        student = User.objects.get(username="ruet_student")
        custom_password = "MyCustomSecurePassword2026!"
        student.set_password(custom_password)
        student.save()

        # Re-run seed command
        call_command(
            "seed_ruet_demo",
            confirm=True, database="demo",
            output_credentials=self.credentials_path,
        )

        student.refresh_from_db()
        self.assertTrue(
            student.check_password(custom_password),
            "Existing account password was unexpectedly reset or changed by seed_ruet_demo.",
        )
