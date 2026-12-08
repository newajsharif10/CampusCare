"""Focused developer tests for Facilities, Assets, and scoped access."""

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import ResponsibilityAssignment, ResponsibilityScope, User

from .models import Asset, AssetCategory, Facility, FacilityScopeBinding
from .permissions import assets_visible_to, facilities_visible_to


class FacilityModelTests(TestCase):
    def test_facility_creation_normalizes_unique_code(self):
        facility = Facility.objects.create(
            code="eng-01",
            name="Engineering Building",
            facility_type=Facility.FacilityType.ACADEMIC_BUILDING,
        )
        self.assertEqual(facility.code, "ENG-01")
        with self.assertRaises(ValidationError):
            Facility.objects.create(
                code="eng-01",
                name="Duplicate",
                facility_type=Facility.FacilityType.OTHER,
            )

    def test_direct_self_parent_is_rejected(self):
        facility = Facility.objects.create(
            code="SELF",
            name="Self Parent Test",
            facility_type=Facility.FacilityType.OTHER,
        )
        facility.parent = facility
        with self.assertRaises(ValidationError):
            facility.save()

    def test_indirect_hierarchy_cycle_is_rejected(self):
        first = Facility.objects.create(
            code="TREE-A",
            name="Tree A",
            facility_type=Facility.FacilityType.OTHER,
        )
        second = Facility.objects.create(
            code="TREE-B",
            name="Tree B",
            facility_type=Facility.FacilityType.OTHER,
            parent=first,
        )
        third = Facility.objects.create(
            code="TREE-C",
            name="Tree C",
            facility_type=Facility.FacilityType.OTHER,
            parent=second,
        )
        first.parent = third
        with self.assertRaises(ValidationError):
            first.save()

    def test_active_child_requires_active_parent(self):
        parent = Facility.objects.create(
            code="INACTIVE-PARENT",
            name="Inactive Parent",
            facility_type=Facility.FacilityType.OTHER,
            is_active=False,
        )
        with self.assertRaises(ValidationError):
            Facility.objects.create(
                code="ACTIVE-CHILD",
                name="Active Child",
                facility_type=Facility.FacilityType.OTHER,
                parent=parent,
            )

    def test_parent_cannot_be_deactivated_with_active_child(self):
        parent = Facility.objects.create(
            code="ACTIVE-PARENT",
            name="Active Parent",
            facility_type=Facility.FacilityType.OTHER,
        )
        Facility.objects.create(
            code="RETAINED-CHILD",
            name="Retained Child",
            facility_type=Facility.FacilityType.OTHER,
            parent=parent,
        )
        parent.is_active = False
        with self.assertRaises(ValidationError):
            parent.save()

    def test_facility_deactivation_preserves_record(self):
        facility = Facility.objects.create(
            code="RETAIN-FAC",
            name="Retained Facility",
            facility_type=Facility.FacilityType.OTHER,
        )
        facility.deactivate()
        facility.refresh_from_db()
        self.assertFalse(facility.is_active)
        self.assertTrue(Facility.objects.filter(pk=facility.pk).exists())
        self.assertNotIn(facility, Facility.objects.active())


class AssetCategoryAndAssetTests(TestCase):
    def setUp(self):
        self.facility = Facility.objects.create(
            code="ASSET-LOC",
            name="Asset Location",
            facility_type=Facility.FacilityType.LABORATORY,
        )
        self.category = AssetCategory.objects.create(
            code="ELEC",
            name="Electrical",
        )

    def create_asset(self, code="ASSET-001", **kwargs):
        values = {
            "asset_code": code,
            "name": "Distribution Board",
            "facility": self.facility,
            "category": self.category,
        }
        values.update(kwargs)
        return Asset.objects.create(**values)

    def test_category_creation_and_case_insensitive_name_uniqueness(self):
        self.assertEqual(self.category.code, "ELEC")
        with self.assertRaises(ValidationError):
            AssetCategory.objects.create(code="ELEC-2", name="electrical")

    def test_active_category_cannot_be_deactivated_while_used(self):
        self.create_asset()
        self.category.is_active = False
        with self.assertRaises(ValidationError):
            self.category.save()

    def test_asset_creation_relations_and_status(self):
        asset = self.create_asset(code="asset-100")
        self.assertEqual(asset.asset_code, "ASSET-100")
        self.assertEqual(asset.facility, self.facility)
        self.assertEqual(asset.category, self.category)
        self.assertEqual(asset.status, Asset.Status.OPERATIONAL)

    def test_unique_asset_identifier(self):
        self.create_asset()
        with self.assertRaises(ValidationError):
            self.create_asset(code="asset-001")

    def test_invalid_asset_status_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.create_asset(status="lost")

    def test_inactive_facility_or_category_rejects_active_asset(self):
        inactive_facility = Facility.objects.create(
            code="INACTIVE-LOC",
            name="Inactive Location",
            facility_type=Facility.FacilityType.OTHER,
            is_active=False,
        )
        with self.assertRaises(ValidationError):
            self.create_asset(code="BAD-FAC", facility=inactive_facility)

        inactive_category = AssetCategory.objects.create(
            code="OLD-CAT",
            name="Old Category",
            is_active=False,
        )
        with self.assertRaises(ValidationError):
            self.create_asset(code="BAD-CAT", category=inactive_category)

    def test_future_installation_date_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.create_asset(
                installed_on=timezone.localdate() + timedelta(days=1)
            )

    def test_retirement_retains_identity_and_deactivates_asset(self):
        asset = self.create_asset(status=Asset.Status.RETIRED)
        asset.refresh_from_db()
        self.assertFalse(asset.is_active)
        self.assertEqual(asset.status, Asset.Status.RETIRED)
        self.assertTrue(Asset.objects.filter(asset_code=asset.asset_code).exists())
        self.assertNotIn(asset, Asset.objects.active())


class FacilityScopeResolutionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="scope-coordinator",
            software_role=User.SoftwareRole.FACILITY_COORDINATOR,
        )
        self.facility = Facility.objects.create(
            code="SCOPE-FAC",
            name="Scoped Facility",
            facility_type=Facility.FacilityType.ACADEMIC_BUILDING,
        )
        self.scope = ResponsibilityScope.objects.create(
            name="Scope Resolution",
            scope_type=ResponsibilityScope.ScopeType.FACILITY,
        )

    def assignment(self, **kwargs):
        values = {
            "user": self.user,
            "capacity": ResponsibilityAssignment.Capacity.FACILITY_COORDINATOR,
            "scope": self.scope,
        }
        values.update(kwargs)
        return ResponsibilityAssignment.objects.create(**values)

    def binding(self, **kwargs):
        values = {
            "responsibility_scope": self.scope,
            "facility": self.facility,
        }
        values.update(kwargs)
        return FacilityScopeBinding.objects.create(**values)

    def test_active_binding_and_current_assignment_grant_exact_facility(self):
        self.assignment()
        self.binding()
        self.assertEqual(list(facilities_visible_to(self.user)), [self.facility])

    def test_duplicate_equivalent_active_binding_is_rejected(self):
        self.binding()
        with self.assertRaises(ValidationError):
            self.binding()

    def test_inactive_binding_grants_no_access(self):
        self.assignment()
        self.binding(is_active=False)
        self.assertFalse(facilities_visible_to(self.user).exists())

    def test_inactive_scope_grants_no_access(self):
        self.assignment()
        self.binding()
        self.scope.is_active = False
        self.scope.save()
        self.assertFalse(facilities_visible_to(self.user).exists())

    def test_inactive_facility_and_binding_grant_no_access(self):
        self.assignment()
        binding = self.binding()
        self.facility.deactivate()
        binding.refresh_from_db()
        self.assertFalse(binding.is_active)
        self.assertFalse(facilities_visible_to(self.user).exists())

    def test_unbound_scope_is_not_campus_wide(self):
        self.assignment()
        Facility.objects.create(
            code="UNBOUND-FAC",
            name="Unbound Facility",
            facility_type=Facility.FacilityType.OTHER,
        )
        self.assertFalse(facilities_visible_to(self.user).exists())

    def test_future_inactive_and_expired_assignments_grant_no_access(self):
        self.binding()
        future = self.assignment(starts_at=timezone.now() + timedelta(days=1))
        self.assertFalse(facilities_visible_to(self.user).exists())

        future.is_active = False
        future.save()
        self.assertFalse(facilities_visible_to(self.user).exists())

        current = self.assignment(
            starts_at=timezone.now() - timedelta(days=2),
            ends_at=timezone.now() + timedelta(days=1),
        )
        ResponsibilityAssignment.objects.filter(pk=current.pk).update(
            ends_at=timezone.now() - timedelta(minutes=1)
        )
        self.assertFalse(facilities_visible_to(self.user).exists())


class FacilityAuthorizationTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_user(
            username="facility-admin",
            software_role=User.SoftwareRole.ADMINISTRATOR,
        )
        self.coordinator = User.objects.create_user(
            username="facility-coordinator",
            software_role=User.SoftwareRole.FACILITY_COORDINATOR,
        )
        self.technician = User.objects.create_user(
            username="facility-technician",
            software_role=User.SoftwareRole.MAINTENANCE_TECHNICIAN,
        )
        self.requester = User.objects.create_user(username="facility-requester")

        self.visible_facility = Facility.objects.create(
            code="VISIBLE",
            name="Visible Facility",
            facility_type=Facility.FacilityType.ACADEMIC_BUILDING,
        )
        self.hidden_facility = Facility.objects.create(
            code="HIDDEN",
            name="Hidden Facility",
            facility_type=Facility.FacilityType.ADMINISTRATIVE_BUILDING,
        )
        self.category = AssetCategory.objects.create(code="TEST-CAT", name="Test Category")
        self.visible_asset = Asset.objects.create(
            asset_code="VISIBLE-ASSET",
            name="Visible Asset",
            category=self.category,
            facility=self.visible_facility,
            serial_number="INTERNAL-SERIAL",
        )
        self.hidden_asset = Asset.objects.create(
            asset_code="HIDDEN-ASSET",
            name="Hidden Asset",
            category=self.category,
            facility=self.hidden_facility,
        )

        coordinator_scope = ResponsibilityScope.objects.create(
            name="Coordinator Facility Scope",
            scope_type=ResponsibilityScope.ScopeType.FACILITY,
        )
        technician_scope = ResponsibilityScope.objects.create(
            name="Technician Facility Scope",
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
            facility=self.visible_facility,
        )
        FacilityScopeBinding.objects.create(
            responsibility_scope=technician_scope,
            facility=self.visible_facility,
        )

    def test_equipment_filters_keep_hidden_locations_out_of_results_and_choices(self):
        self.client.force_login(self.coordinator)
        response = self.client.get(reverse("facilities:asset-list"), {"facility": self.hidden_facility.code})
        self.assertEqual(list(response.context["assets"]), [])
        self.assertNotContains(response, self.hidden_facility.name)
        self.assertContains(response, "No equipment matches these filters.")

    def test_registry_paths_stop_at_inaccessible_parent(self):
        self.visible_facility.parent = self.hidden_facility
        self.visible_facility.save()
        self.client.force_login(self.coordinator)
        for url in (reverse("facilities:facility-list"), self.visible_asset.get_absolute_url()):
            response = self.client.get(url)
            self.assertContains(response, self.visible_facility.name)
            self.assertNotContains(response, self.hidden_facility.name)
        self.client.force_login(self.admin_user)
        self.assertContains(self.client.get(self.visible_asset.get_absolute_url()), "Hidden Facility › Visible Facility")

    def test_facility_form_rejects_duplicate_name_within_parent(self):
        from .forms import FacilityForm

        data = {"name": self.visible_facility.name.lower(), "code": "ANOTHER",
                "facility_type": Facility.FacilityType.LABORATORY}
        self.assertIn("name", FacilityForm(data).errors)
        self.assertTrue(FacilityForm({**data, "parent": self.hidden_facility.pk}).is_valid())

    def test_anonymous_users_are_redirected(self):
        for url in (
            reverse("facilities:facility-list"),
            reverse("facilities:asset-list"),
        ):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302)
            self.assertIn(reverse("login"), response.url)

    def test_coordinator_sees_only_bound_facilities_and_assets(self):
        self.client.force_login(self.coordinator)
        facility_response = self.client.get(reverse("facilities:facility-list"))
        self.assertContains(facility_response, self.visible_facility.name)
        self.assertNotContains(facility_response, self.hidden_facility.name)
        self.assertEqual(
            self.client.get(self.hidden_facility.get_absolute_url()).status_code,
            404,
        )
        self.assertEqual(
            list(assets_visible_to(self.coordinator)),
            [self.visible_asset],
        )
        self.assertEqual(
            self.client.get(self.hidden_asset.get_absolute_url()).status_code,
            404,
        )

    def test_technician_has_scoped_read_only_access(self):
        self.client.force_login(self.technician)
        self.assertEqual(
            self.client.get(self.visible_facility.get_absolute_url()).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(reverse("facilities:facility-create")).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse("facilities:asset-create")).status_code,
            403,
        )

    def test_requester_sees_active_identity_but_not_internal_or_admin_pages(self):
        self.client.force_login(self.requester)
        response = self.client.get(self.visible_asset.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.visible_asset.asset_code)
        self.assertNotContains(response, "INTERNAL-SERIAL")
        self.assertEqual(
            self.client.get(reverse("facilities:category-list")).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse("facilities:binding-list")).status_code,
            403,
        )

    def test_unauthorized_post_cannot_toggle_facility_or_asset(self):
        self.client.force_login(self.technician)
        self.assertEqual(
            self.client.post(
                reverse(
                    "facilities:facility-toggle-active",
                    args=[self.visible_facility.code],
                )
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                reverse(
                    "facilities:asset-toggle-active",
                    args=[self.visible_asset.asset_code],
                )
            ).status_code,
            403,
        )
        self.visible_facility.refresh_from_db()
        self.visible_asset.refresh_from_db()
        self.assertTrue(self.visible_facility.is_active)
        self.assertTrue(self.visible_asset.is_active)

    def test_administrator_can_manage_registry_and_bindings(self):
        self.client.force_login(self.admin_user)
        facility_response = self.client.post(
            reverse("facilities:facility-create"),
            {
                "code": "ADMIN-NEW",
                "name": "Administrator Created",
                "facility_type": Facility.FacilityType.OTHER,
                "parent": "",
                "description": "",
                "location_notes": "",
            },
        )
        self.assertEqual(facility_response.status_code, 302)
        new_facility = Facility.objects.get(code="ADMIN-NEW")

        asset_response = self.client.post(
            reverse("facilities:asset-create"),
            {
                "asset_code": "ADMIN-ASSET",
                "name": "Administrator Asset",
                "category": self.category.pk,
                "facility": new_facility.pk,
                "description": "",
                "manufacturer": "",
                "model_number": "",
                "serial_number": "",
                "installed_on": "",
                "status": Asset.Status.OPERATIONAL,
            },
        )
        self.assertEqual(asset_response.status_code, 302)
        self.assertTrue(Asset.objects.filter(asset_code="ADMIN-ASSET").exists())

        new_scope = ResponsibilityScope.objects.create(
            name="Administrator Binding Scope",
            scope_type=ResponsibilityScope.ScopeType.FACILITY,
        )
        binding_response = self.client.post(
            reverse("facilities:binding-create"),
            {
                "responsibility_scope": new_scope.pk,
                "facility": new_facility.pk,
            },
        )
        self.assertEqual(binding_response.status_code, 302)
        self.assertTrue(
            FacilityScopeBinding.objects.filter(
                responsibility_scope=new_scope,
                facility=new_facility,
                is_active=True,
            ).exists()
        )

    def test_asset_code_is_stable_qr_ready_route(self):
        self.assertEqual(
            self.visible_asset.get_absolute_url(),
            "/facilities/assets/VISIBLE-ASSET/",
        )
        self.assertNotIn(str(self.visible_asset.pk), self.visible_asset.get_absolute_url())

    def test_exact_existing_four_role_contract_is_unchanged(self):
        self.assertEqual(
            list(User.SoftwareRole.values),
            [
                "requester",
                "facility_coordinator",
                "maintenance_technician",
                "administrator",
            ],
        )
