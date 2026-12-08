"""Focused v0.4 model, authorization, workflow, and upload tests."""

import tempfile
import uuid
from datetime import timedelta
from unittest.mock import patch

from django.apps import apps
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from maintenance.test_images import VALID_PNG
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import ResponsibilityAssignment, ResponsibilityScope, User
from facilities.models import Asset, AssetCategory, Facility, FacilityScopeBinding

from .models import (
    MaintenanceCategory,
    MaintenanceRequest,
    MaintenanceRequestAttachment,
    WorkOrder,
)
from .permissions import maintenance_requests_visible_to


class MaintenanceTestBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.requester = User.objects.create_user(
            username="requester-one",
            password="test-password",
            software_role=User.SoftwareRole.REQUESTER,
        )
        cls.other_requester = User.objects.create_user(
            username="requester-two",
            password="test-password",
            software_role=User.SoftwareRole.REQUESTER,
        )
        cls.coordinator = User.objects.create_user(
            username="request-coordinator",
            password="test-password",
            software_role=User.SoftwareRole.FACILITY_COORDINATOR,
        )
        cls.technician = User.objects.create_user(
            username="request-technician",
            password="test-password",
            software_role=User.SoftwareRole.MAINTENANCE_TECHNICIAN,
        )
        cls.administrator = User.objects.create_user(
            username="request-administrator",
            password="test-password",
            software_role=User.SoftwareRole.ADMINISTRATOR,
        )
        cls.asset_category = AssetCategory.objects.create(
            code="HVAC", name="HVAC Assets"
        )
        cls.facility = Facility.objects.create(
            code="ROOM-101",
            name="Room 101",
            facility_type=Facility.FacilityType.CLASSROOM,
        )
        cls.other_facility = Facility.objects.create(
            code="ROOM-202",
            name="Room 202",
            facility_type=Facility.FacilityType.CLASSROOM,
        )
        cls.inactive_facility = Facility.objects.create(
            code="ROOM-OLD",
            name="Old Room",
            facility_type=Facility.FacilityType.CLASSROOM,
            is_active=False,
        )
        cls.asset = Asset.objects.create(
            asset_code="AC-101-01",
            name="Room 101 Air Conditioner",
            category=cls.asset_category,
            facility=cls.facility,
        )
        cls.other_asset = Asset.objects.create(
            asset_code="AC-202-01",
            name="Room 202 Air Conditioner",
            category=cls.asset_category,
            facility=cls.other_facility,
        )
        cls.inactive_asset = Asset.objects.create(
            asset_code="AC-101-OFF",
            name="Inactive Air Conditioner",
            category=cls.asset_category,
            facility=cls.facility,
            is_active=False,
        )
        cls.retired_asset = Asset.objects.create(
            asset_code="AC-101-OLD",
            name="Retired Air Conditioner",
            category=cls.asset_category,
            facility=cls.facility,
            status=Asset.Status.RETIRED,
        )
        cls.category = MaintenanceCategory.objects.create(
            code="COOLING", name="Cooling"
        )
        cls.inactive_category = MaintenanceCategory.objects.create(
            code="OLD-SERVICE", name="Old Service", is_active=False
        )
        cls.scope = ResponsibilityScope.objects.create(
            name="Room 101 coordination",
            scope_type=ResponsibilityScope.ScopeType.FACILITY,
        )
        ResponsibilityAssignment.objects.create(
            user=cls.coordinator,
            capacity=ResponsibilityAssignment.Capacity.FACILITY_COORDINATOR,
            scope=cls.scope,
            created_by=cls.administrator,
        )
        FacilityScopeBinding.objects.create(
            responsibility_scope=cls.scope,
            facility=cls.facility,
        )

    def setUp(self):
        self.media_directory = tempfile.TemporaryDirectory()
        self.settings_override = override_settings(MEDIA_ROOT=self.media_directory.name)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.addCleanup(self.media_directory.cleanup)

    def make_request(self, **overrides):
        values = {
            "requester": self.requester,
            "facility": self.facility,
            "category": self.category,
            "title": "Air conditioner is not cooling",
            "description": "The room remains warm after the unit runs for an hour.",
            "requester_urgency": MaintenanceRequest.UrgencySuggestion.HIGH,
        }
        values.update(overrides)
        return MaintenanceRequest.objects.create(**values)

    def valid_submission_data(self, **overrides):
        data = {
            "submission_key": uuid.uuid4(),
            "facility": self.facility.pk,
            "asset": "",
            "category": self.category.pk,
            "requester_urgency": MaintenanceRequest.UrgencySuggestion.NORMAL,
            "title": "Water leaking from ceiling",
            "description": "Water is dripping from the ceiling beside the classroom door.",
        }
        data.update(overrides)
        return data


class MaintenanceRequestModelTests(MaintenanceTestBase):
    def test_valid_facility_only_request_has_unique_uuid_reference_and_default_status(self):
        first = self.make_request()
        second = self.make_request(title="Another valid reported issue")
        self.assertIsNone(first.asset)
        self.assertNotEqual(first.reference, second.reference)
        self.assertEqual(first.status, MaintenanceRequest.Status.SUBMITTED)
        self.assertIn(str(first.reference), first.get_absolute_url())

    def test_valid_asset_related_request(self):
        maintenance_request = self.make_request(asset=self.asset)
        self.assertEqual(maintenance_request.asset.facility, maintenance_request.facility)

    def test_asset_facility_mismatch_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.make_request(asset=self.other_asset)

    def test_inactive_facility_and_category_are_rejected_for_new_requests(self):
        with self.assertRaises(ValidationError):
            self.make_request(facility=self.inactive_facility)
        with self.assertRaises(ValidationError):
            self.make_request(category=self.inactive_category)

    def test_inactive_and_retired_assets_are_rejected_for_new_requests(self):
        for asset in (self.inactive_asset, self.retired_asset):
            with self.subTest(asset=asset.asset_code), self.assertRaises(ValidationError):
                self.make_request(asset=asset)

    def test_requester_must_have_requester_software_role(self):
        with self.assertRaises(ValidationError):
            self.make_request(requester=self.coordinator)

    def test_direct_status_change_is_rejected(self):
        maintenance_request = self.make_request()
        maintenance_request.status = MaintenanceRequest.Status.APPROVED
        with self.assertRaises(ValidationError):
            maintenance_request.save()
        maintenance_request.refresh_from_db()
        self.assertEqual(maintenance_request.status, MaintenanceRequest.Status.SUBMITTED)

    def test_whitespace_padding_does_not_bypass_meaningful_text_validation(self):
        with self.assertRaises(ValidationError):
            self.make_request(title=" x   ", description=" valid description ")
        with self.assertRaises(ValidationError):
            self.make_request(title="Valid title", description=" x        ")

    def test_direct_review_accountability_change_is_rejected(self):
        maintenance_request = self.make_request()
        maintenance_request.reviewed_by = self.coordinator
        with self.assertRaises(ValidationError):
            maintenance_request.save()

    def test_controlled_approval_records_accountability_and_clears_stale_reason(self):
        maintenance_request = self.make_request()
        maintenance_request.start_review(self.coordinator)
        MaintenanceRequest.objects.filter(pk=maintenance_request.pk).update(
            rejection_reason="stale data"
        )
        maintenance_request.refresh_from_db()
        maintenance_request.approve(self.coordinator)
        self.assertEqual(maintenance_request.status, MaintenanceRequest.Status.APPROVED)
        self.assertEqual(maintenance_request.reviewed_by, self.coordinator)
        self.assertIsNotNone(maintenance_request.review_started_at)
        self.assertIsNotNone(maintenance_request.reviewed_at)
        self.assertEqual(maintenance_request.rejection_reason, "")

    def test_rejection_requires_reason_and_invalid_final_transitions_fail(self):
        maintenance_request = self.make_request()
        maintenance_request.start_review(self.coordinator)
        with self.assertRaises(ValidationError):
            maintenance_request.reject(self.coordinator, "   ")
        maintenance_request.refresh_from_db()
        self.assertEqual(maintenance_request.status, MaintenanceRequest.Status.UNDER_REVIEW)
        maintenance_request.reject(self.coordinator, "Duplicate of a verified report.")
        self.assertEqual(maintenance_request.status, MaintenanceRequest.Status.REJECTED)
        self.assertEqual(
            maintenance_request.rejection_reason, "Duplicate of a verified report."
        )
        self.assertIsNotNone(maintenance_request.reviewed_at)
        with self.assertRaises(ValidationError):
            maintenance_request.approve(self.coordinator)


class RequesterSubmissionAndIsolationTests(MaintenanceTestBase):
    def test_requester_submits_with_server_owned_identity_and_workflow_fields(self):
        self.client.force_login(self.requester)
        data = self.valid_submission_data(
            requester=self.other_requester.pk,
            status=MaintenanceRequest.Status.APPROVED,
            reviewed_by=self.coordinator.pk,
            rejection_reason="forged",
        )
        response = self.client.post(reverse("maintenance:request-create"), data)
        self.assertEqual(response.status_code, 302)
        maintenance_request = MaintenanceRequest.objects.get()
        self.assertEqual(maintenance_request.requester, self.requester)
        self.assertEqual(maintenance_request.status, MaintenanceRequest.Status.SUBMITTED)
        self.assertIsNone(maintenance_request.reviewed_by)
        self.assertEqual(maintenance_request.rejection_reason, "")

    def test_requester_list_and_detail_are_isolated_by_queryset(self):
        own_request = self.make_request()
        other_request = self.make_request(
            requester=self.other_requester, title="Other request is private"
        )
        self.client.force_login(self.requester)
        response = self.client.get(reverse("maintenance:request-list"))
        self.assertContains(response, own_request.title)
        self.assertNotContains(response, other_request.title)
        self.assertEqual(
            self.client.get(other_request.get_absolute_url()).status_code, 404
        )

    def test_anonymous_access_redirects_and_non_requesters_cannot_submit(self):
        create_url = reverse("maintenance:request-create")
        self.assertEqual(self.client.get(create_url).status_code, 302)
        self.assertEqual(self.client.get(reverse("maintenance:request-list")).status_code, 302)
        for user in (self.coordinator, self.technician, self.administrator):
            self.client.force_login(user)
            self.assertEqual(self.client.post(create_url, self.valid_submission_data()).status_code, 403)
            self.client.logout()

    def test_forged_asset_facility_combination_is_rejected(self):
        self.client.force_login(self.requester)
        response = self.client.post(
            reverse("maintenance:request-create"),
            self.valid_submission_data(asset=self.other_asset.pk),
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Choose equipment at the selected location.")
        self.assertFalse(MaintenanceRequest.objects.exists())

    def test_inactive_master_data_is_not_selectable(self):
        self.client.force_login(self.requester)
        for field, value in (
            ("facility", self.inactive_facility.pk),
            ("asset", self.inactive_asset.pk),
            ("category", self.inactive_category.pk),
        ):
            with self.subTest(field=field):
                response = self.client.post(
                    reverse("maintenance:request-create"),
                    self.valid_submission_data(**{field: value}),
                )
                self.assertEqual(response.status_code, 200)
        self.assertFalse(MaintenanceRequest.objects.exists())

    def test_duplicate_asset_warning_requires_explicit_confirmation_but_does_not_block(self):
        existing = self.make_request(asset=self.asset)
        self.client.force_login(self.requester)
        url = reverse("maintenance:request-create")
        response = self.client.post(url, self.valid_submission_data(asset=self.asset.pk))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "An active issue already exists for this equipment.")
        self.assertContains(response, existing.get_absolute_url())
        self.assertEqual(MaintenanceRequest.objects.count(), 1)
        response = self.client.post(
            url,
            self.valid_submission_data(asset=self.asset.pk, confirm_duplicate="on"),
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(MaintenanceRequest.objects.count(), 2)

    def test_duplicate_warning_keeps_other_requester_record_private(self):
        existing = self.make_request(asset=self.asset, requester=self.other_requester)
        self.client.force_login(self.requester)
        response = self.client.post(
            reverse("maintenance:request-create"), self.valid_submission_data(asset=self.asset.pk)
        )
        self.assertContains(response, "An active issue already exists for this equipment.")
        self.assertNotContains(response, existing.get_absolute_url())
        self.assertNotContains(response, "View your existing request")

    def test_valid_evidence_records_uploader_parent_and_safe_storage_name(self):
        self.client.force_login(self.requester)
        evidence = SimpleUploadedFile(
            "student supplied name.png",
            VALID_PNG,
            content_type="image/png",
        )
        response = self.client.post(
            reverse("maintenance:request-create"),
            self.valid_submission_data(evidence=evidence),
        )
        self.assertEqual(response.status_code, 302)
        attachment = MaintenanceRequestAttachment.objects.get()
        self.assertEqual(attachment.uploader, self.requester)
        self.assertEqual(attachment.maintenance_request.requester, self.requester)
        self.assertNotIn("student supplied name", attachment.file.name)
        self.assertTrue(attachment.file.name.endswith(".png"))

    def test_invalid_mime_content_and_oversized_evidence_are_rejected(self):
        self.client.force_login(self.requester)
        url = reverse("maintenance:request-create")
        invalid = SimpleUploadedFile(
            "fake.png", b"not-an-image", content_type="image/png"
        )
        response = self.client.post(url, self.valid_submission_data(evidence=invalid))
        self.assertContains(response, "not a valid supported image")
        with override_settings(MAINTENANCE_EVIDENCE_MAX_BYTES=8):
            oversized = SimpleUploadedFile(
                "large.png",
                b"\x89PNG\r\n\x1a\n" + b"too-large",
                content_type="image/png",
            )
            response = self.client.post(
                url, self.valid_submission_data(evidence=oversized)
            )
        self.assertContains(response, "exceeds the configured upload-size limit")
        self.assertFalse(MaintenanceRequest.objects.exists())

    def test_legacy_file_backed_attachment_remains_readable(self):
        from pathlib import Path
        from django.conf import settings
        report = self.make_request()
        attachment = MaintenanceRequestAttachment.objects.create(
            maintenance_request=report, uploader=self.requester,
            file=SimpleUploadedFile("example.png", VALID_PNG, content_type="image/png"),
        )
        name = "legacy-attachment.png"
        (Path(settings.MEDIA_ROOT) / name).write_bytes(VALID_PNG)
        MaintenanceRequestAttachment.objects.filter(pk=attachment.pk).update(file=name, image_bytes=None)
        attachment.refresh_from_db()
        with attachment.file.open("rb") as stream:
            self.assertEqual(stream.read(), VALID_PNG)

    def test_storage_failure_rolls_back_request_and_attachment(self):
        self.client.force_login(self.requester)
        evidence = SimpleUploadedFile(
            "valid.png", VALID_PNG, content_type="image/png"
        )
        with patch(
            "maintenance.models.retain_upload",
            side_effect=OSError("storage unavailable"),
        ):
            response = self.client.post(
                reverse("maintenance:request-create"),
                self.valid_submission_data(evidence=evidence),
            )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(MaintenanceRequest.objects.exists())
        self.assertFalse(MaintenanceRequestAttachment.objects.exists())


class CoordinatorAuthorizationAndWorkflowTests(MaintenanceTestBase):
    def test_coordinator_list_and_detail_include_only_explicit_facility_scope(self):
        visible = self.make_request()
        hidden = self.make_request(
            facility=self.other_facility,
            title="Out of scope electrical fault",
        )
        self.client.force_login(self.coordinator)
        response = self.client.get(reverse("maintenance:request-list"))
        self.assertContains(response, visible.title)
        self.assertNotContains(response, hidden.title)
        self.assertEqual(self.client.get(hidden.get_absolute_url()).status_code, 404)

    def test_out_of_scope_review_post_is_not_disclosed(self):
        hidden = self.make_request(facility=self.other_facility)
        self.client.force_login(self.coordinator)
        response = self.client.post(
            reverse("maintenance:request-start-review", args=[hidden.reference])
        )
        self.assertEqual(response.status_code, 404)
        hidden.refresh_from_db()
        self.assertEqual(hidden.status, MaintenanceRequest.Status.SUBMITTED)

    def test_authorized_submitted_to_under_review_to_approved_workflow(self):
        maintenance_request = self.make_request()
        self.client.force_login(self.coordinator)
        start_response = self.client.post(
            reverse("maintenance:request-start-review", args=[maintenance_request.reference])
        )
        self.assertEqual(start_response.status_code, 302)
        maintenance_request.refresh_from_db()
        self.assertEqual(maintenance_request.status, MaintenanceRequest.Status.UNDER_REVIEW)
        approve_response = self.client.post(
            reverse("maintenance:request-approve", args=[maintenance_request.reference])
        )
        self.assertEqual(approve_response.status_code, 302)
        maintenance_request.refresh_from_db()
        self.assertEqual(maintenance_request.status, MaintenanceRequest.Status.APPROVED)
        self.assertEqual(maintenance_request.reviewed_by, self.coordinator)
        self.assertIsNotNone(maintenance_request.reviewed_at)

    def test_authorized_rejection_records_nonempty_reason(self):
        maintenance_request = self.make_request()
        maintenance_request.start_review(self.coordinator)
        self.client.force_login(self.coordinator)
        blank_response = self.client.post(
            reverse("maintenance:request-reject", args=[maintenance_request.reference]),
            {"rejection_reason": "   "},
        )
        self.assertEqual(blank_response.status_code, 302)
        maintenance_request.refresh_from_db()
        self.assertEqual(maintenance_request.status, MaintenanceRequest.Status.UNDER_REVIEW)
        self.client.post(
            reverse("maintenance:request-reject", args=[maintenance_request.reference]),
            {"rejection_reason": "The report duplicates an existing active issue."},
        )
        maintenance_request.refresh_from_db()
        self.assertEqual(maintenance_request.status, MaintenanceRequest.Status.REJECTED)
        self.assertEqual(maintenance_request.reviewed_by, self.coordinator)
        self.assertTrue(maintenance_request.rejection_reason)

    def test_stale_double_decisions_and_get_transitions_do_not_mutate(self):
        maintenance_request = self.make_request()
        self.client.force_login(self.coordinator)
        action_url = reverse(
            "maintenance:request-start-review", args=[maintenance_request.reference]
        )
        self.assertEqual(self.client.get(action_url).status_code, 405)
        maintenance_request.refresh_from_db()
        self.assertEqual(maintenance_request.status, MaintenanceRequest.Status.SUBMITTED)
        self.client.post(action_url)
        approve_url = reverse(
            "maintenance:request-approve", args=[maintenance_request.reference]
        )
        self.client.post(approve_url)
        self.client.post(approve_url)
        self.client.post(
            reverse("maintenance:request-reject", args=[maintenance_request.reference]),
            {"rejection_reason": "Conflicting stale action."},
        )
        maintenance_request.refresh_from_db()
        self.assertEqual(maintenance_request.status, MaintenanceRequest.Status.APPROVED)

    def test_requester_technician_and_administrator_cannot_review(self):
        maintenance_request = self.make_request()
        url = reverse(
            "maintenance:request-start-review", args=[maintenance_request.reference]
        )
        for user in (self.requester, self.technician, self.administrator):
            self.client.force_login(user)
            self.assertEqual(self.client.post(url).status_code, 403)
            self.client.logout()
        maintenance_request.refresh_from_db()
        self.assertEqual(maintenance_request.status, MaintenanceRequest.Status.SUBMITTED)

    def test_csrf_protects_state_changing_post(self):
        maintenance_request = self.make_request()
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.coordinator)
        response = csrf_client.post(
            reverse("maintenance:request-start-review", args=[maintenance_request.reference])
        )
        self.assertEqual(response.status_code, 403)
        maintenance_request.refresh_from_db()
        self.assertEqual(maintenance_request.status, MaintenanceRequest.Status.SUBMITTED)

    def test_unbound_inactive_scope_and_inactive_binding_grant_zero(self):
        maintenance_request = self.make_request()
        cases = []
        for suffix in ("unbound", "inactive-scope", "inactive-binding"):
            coordinator = User.objects.create_user(
                username=f"coordinator-{suffix}",
                software_role=User.SoftwareRole.FACILITY_COORDINATOR,
            )
            scope = ResponsibilityScope.objects.create(
                name=f"Scope {suffix}",
                scope_type=ResponsibilityScope.ScopeType.FACILITY,
            )
            ResponsibilityAssignment.objects.create(
                user=coordinator,
                capacity=ResponsibilityAssignment.Capacity.FACILITY_COORDINATOR,
                scope=scope,
                created_by=self.administrator,
            )
            if suffix != "unbound":
                binding = FacilityScopeBinding.objects.create(
                    responsibility_scope=scope, facility=self.facility
                )
                if suffix == "inactive-scope":
                    ResponsibilityScope.objects.filter(pk=scope.pk).update(is_active=False)
                else:
                    binding.deactivate()
            cases.append(coordinator)
        for coordinator in cases:
            with self.subTest(coordinator=coordinator.username):
                self.assertFalse(
                    maintenance_requests_visible_to(coordinator).filter(
                        pk=maintenance_request.pk
                    ).exists()
                )

    def test_future_expired_and_inactive_assignments_grant_zero(self):
        maintenance_request = self.make_request()
        now = timezone.now()
        for suffix, assignment_values in (
            ("future", {"starts_at": now + timedelta(days=1)}),
            ("inactive", {"is_active": False}),
            ("expired", {}),
        ):
            coordinator = User.objects.create_user(
                username=f"noncurrent-{suffix}",
                software_role=User.SoftwareRole.FACILITY_COORDINATOR,
            )
            scope = ResponsibilityScope.objects.create(
                name=f"Noncurrent scope {suffix}",
                scope_type=ResponsibilityScope.ScopeType.FACILITY,
            )
            assignment = ResponsibilityAssignment.objects.create(
                user=coordinator,
                capacity=ResponsibilityAssignment.Capacity.FACILITY_COORDINATOR,
                scope=scope,
                created_by=self.administrator,
                **assignment_values,
            )
            if suffix == "expired":
                ResponsibilityAssignment.objects.filter(pk=assignment.pk).update(
                    starts_at=now - timedelta(days=2),
                    ends_at=now - timedelta(days=1),
                )
            FacilityScopeBinding.objects.create(
                responsibility_scope=scope, facility=self.facility
            )
            self.assertFalse(
                maintenance_requests_visible_to(coordinator).filter(
                    pk=maintenance_request.pk
                ).exists()
            )


class OversightAttachmentAndRegressionTests(MaintenanceTestBase):
    def test_administrator_sees_all_requests_but_has_no_review_authority(self):
        first = self.make_request()
        second = self.make_request(
            requester=self.other_requester,
            facility=self.other_facility,
            title="Administration can inspect this request",
        )
        self.client.force_login(self.administrator)
        response = self.client.get(reverse("maintenance:request-list"))
        self.assertContains(response, first.title)
        self.assertContains(response, second.title)
        self.assertEqual(
            self.client.post(
                reverse("maintenance:request-start-review", args=[first.reference])
            ).status_code,
            403,
        )

    def test_technician_has_no_operational_request_access(self):
        maintenance_request = self.make_request()
        self.client.force_login(self.technician)
        self.assertEqual(self.client.get(reverse("maintenance:request-list")).status_code, 403)
        self.assertEqual(self.client.get(maintenance_request.get_absolute_url()).status_code, 403)

    def test_attachment_access_inherits_parent_request_authorization(self):
        maintenance_request = self.make_request()
        attachment = MaintenanceRequestAttachment.objects.create(
            maintenance_request=maintenance_request,
            uploader=self.requester,
            file=SimpleUploadedFile("evidence.png", VALID_PNG, content_type="image/png"),
        )
        url = reverse("maintenance:attachment-view", args=[attachment.pk])
        for user in (self.requester, self.coordinator, self.administrator):
            self.client.force_login(user)
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            for closer in response._resource_closers:
                closer()
            response._resource_closers.clear()
            self.client.logout()
        self.client.force_login(self.other_requester)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.technician)
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_administrator_can_manage_maintenance_categories(self):
        self.client.force_login(self.administrator)
        response = self.client.post(
            reverse("maintenance:category-create"),
            {"code": "PLUMBING", "name": "Plumbing", "description": ""},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(MaintenanceCategory.objects.filter(code="PLUMBING").exists())

    def test_four_role_contract_and_exact_facility_binding_remain_unchanged(self):
        self.assertEqual(
            list(User.SoftwareRole.values),
            [
                "requester",
                "facility_coordinator",
                "maintenance_technician",
                "administrator",
            ],
        )
        child = Facility.objects.create(
            code="ROOM-101-A",
            name="Room 101 Annex",
            facility_type=Facility.FacilityType.OTHER,
            parent=self.facility,
        )
        child_request = self.make_request(facility=child)
        self.assertFalse(
            maintenance_requests_visible_to(self.coordinator).filter(
                pk=child_request.pk
            ).exists()
        )

    def test_v05_work_order_schema_exists_but_approval_creates_none(self):
        maintenance_request = self.make_request()
        maintenance_request.start_review(self.coordinator)
        maintenance_request.approve(self.coordinator)
        model_names = {model.__name__.lower() for model in apps.get_models()}
        table_names = set(connection.introspection.table_names())
        self.assertIn("workorder", model_names)
        self.assertIn("maintenance_workorder", table_names)
        self.assertEqual(WorkOrder.objects.count(), 0)
        self.assertEqual(MaintenanceRequest.objects.count(), 1)
