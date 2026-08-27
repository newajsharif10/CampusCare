"""Developer-level tests for the account and responsibility foundation."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from .forms import ResponsibilityAssignmentCreateForm
from .models import ResponsibilityAssignment, ResponsibilityScope, User
from .permissions import can_manage_responsibility_assignments


class FoundationSmokeTests(SimpleTestCase):
    def test_custom_user_setting_resolves(self):
        user_model = get_user_model()
        self.assertEqual(settings.AUTH_USER_MODEL, "accounts.User")
        self.assertEqual(user_model.__name__, "User")
        self.assertTrue(issubclass(user_model, AbstractUser))

    def test_home_route_renders_base_template(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "home.html")
        self.assertTemplateUsed(response, "base.html")

    def test_login_page_resolves(self):
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "registration/login.html")

    def test_protected_page_redirects_anonymous_user(self):
        response = self.client.get(reverse("protected"))
        expected = f"{reverse('login')}?next={reverse('protected')}"
        self.assertRedirects(response, expected, fetch_redirect_response=False)


class CustomUserDatabaseTests(TestCase):
    def test_custom_user_creation_and_authentication(self):
        user = User.objects.create_user(
            username="foundation-user",
            password="foundation-test-password",
        )
        self.assertEqual(User._meta.label, "accounts.User")
        self.assertTrue(user.check_password("foundation-test-password"))
        self.assertTrue(
            self.client.login(
                username="foundation-user",
                password="foundation-test-password",
            )
        )
        self.assertEqual(self.client.get(reverse("protected")).status_code, 200)


class SoftwareRoleTests(TestCase):
    def test_exact_four_software_roles(self):
        self.assertEqual(
            list(User.SoftwareRole.choices),
            [
                ("requester", "Requester"),
                ("facility_coordinator", "Facility Coordinator"),
                ("maintenance_technician", "Maintenance Technician"),
                ("administrator", "Administrator / Facility Manager"),
            ],
        )

    def test_database_rejects_invalid_software_role(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create(username="invalid-role", software_role="supervisor")


class ResponsibilityModelTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_user(
            username="manager",
            software_role=User.SoftwareRole.ADMINISTRATOR,
        )
        self.coordinator = User.objects.create_user(
            username="coordinator",
            software_role=User.SoftwareRole.FACILITY_COORDINATOR,
        )
        self.technician = User.objects.create_user(
            username="technician",
            software_role=User.SoftwareRole.MAINTENANCE_TECHNICIAN,
        )
        self.requester = User.objects.create_user(username="requester")
        self.scope = ResponsibilityScope.objects.create(
            name="Campus electrical coordination",
            scope_type=ResponsibilityScope.ScopeType.SERVICE_CATEGORY,
        )

    def test_current_assignment_creation(self):
        assignment = ResponsibilityAssignment.objects.create(
            user=self.coordinator,
            capacity=ResponsibilityAssignment.Capacity.FACILITY_COORDINATOR,
            scope=self.scope,
            created_by=self.admin_user,
        )
        self.assertTrue(assignment.is_current)
        self.assertEqual(
            list(self.coordinator.active_responsibility_assignments()),
            [assignment],
        )

    def test_assignment_capacity_must_match_user_role(self):
        assignment = ResponsibilityAssignment(
            user=self.technician,
            capacity=ResponsibilityAssignment.Capacity.FACILITY_COORDINATOR,
            scope=self.scope,
            created_by=self.admin_user,
        )
        with self.assertRaises(ValidationError):
            assignment.full_clean()

    def test_active_assignment_blocks_conflicting_role_change(self):
        ResponsibilityAssignment.objects.create(
            user=self.coordinator,
            capacity=ResponsibilityAssignment.Capacity.FACILITY_COORDINATOR,
            scope=self.scope,
            created_by=self.admin_user,
        )
        self.coordinator.software_role = User.SoftwareRole.REQUESTER
        with self.assertRaises(ValidationError):
            self.coordinator.full_clean()

    def test_requester_cannot_receive_responsibility_assignment(self):
        with self.assertRaises(ValidationError):
            ResponsibilityAssignment.objects.create(
                user=self.requester,
                capacity=ResponsibilityAssignment.Capacity.FACILITY_COORDINATOR,
                scope=self.scope,
                created_by=self.admin_user,
            )

    def test_duplicate_active_assignment_is_rejected(self):
        ResponsibilityAssignment.objects.create(
            user=self.coordinator,
            capacity=ResponsibilityAssignment.Capacity.FACILITY_COORDINATOR,
            scope=self.scope,
            created_by=self.admin_user,
        )
        form = ResponsibilityAssignmentCreateForm(
            data={
                "user": self.coordinator.pk,
                "scope": self.scope.pk,
                "starts_at": timezone.localtime().strftime("%Y-%m-%dT%H:%M"),
                "ends_at": "",
                "is_active": "on",
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn("already has an active assignment", str(form.non_field_errors()))


class ResponsibilityAccessTests(TestCase):
    password = "responsibility-test-password"

    def setUp(self):
        self.admin_user = User.objects.create_user(
            username="app-admin",
            password=self.password,
            software_role=User.SoftwareRole.ADMINISTRATOR,
        )
        self.coordinator = User.objects.create_user(
            username="coordinator-access",
            password=self.password,
            software_role=User.SoftwareRole.FACILITY_COORDINATOR,
        )
        self.technician = User.objects.create_user(
            username="technician-access",
            password=self.password,
            software_role=User.SoftwareRole.MAINTENANCE_TECHNICIAN,
        )
        self.requester = User.objects.create_user(
            username="requester-access",
            password=self.password,
        )
        self.scope = ResponsibilityScope.objects.create(
            name="Academic zone coordination",
            scope_type=ResponsibilityScope.ScopeType.FACILITY,
        )

    def test_profile_requires_authentication(self):
        response = self.client.get(reverse("accounts:profile"))
        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('accounts:profile')}",
            fetch_redirect_response=False,
        )

    def test_profile_renders_role_and_current_scope(self):
        ResponsibilityAssignment.objects.create(
            user=self.coordinator,
            capacity=ResponsibilityAssignment.Capacity.FACILITY_COORDINATOR,
            scope=self.scope,
            created_by=self.admin_user,
        )
        self.client.force_login(self.coordinator)
        response = self.client.get(reverse("accounts:profile"))
        self.assertContains(response, "Facility Coordinator")
        self.assertContains(response, self.scope.name)

    def test_requester_and_technician_cannot_manage_assignments(self):
        url = reverse("accounts:responsibility-list")
        for user in (self.requester, self.technician):
            self.client.force_login(user)
            self.assertEqual(self.client.get(url).status_code, 403)
            self.client.logout()
        self.assertFalse(self.technician.is_staff)

    def test_software_role_is_not_exposed_by_assignment_form(self):
        self.assertNotIn("software_role", ResponsibilityAssignmentCreateForm().fields)
        self.assertFalse(can_manage_responsibility_assignments(self.requester))
        self.assertTrue(can_manage_responsibility_assignments(self.admin_user))

    def test_administrator_can_create_and_deactivate_assignment(self):
        self.client.force_login(self.admin_user)
        create_response = self.client.post(
            reverse("accounts:responsibility-create"),
            {
                "user": self.coordinator.pk,
                "scope": self.scope.pk,
                "starts_at": timezone.localtime().strftime("%Y-%m-%dT%H:%M"),
                "ends_at": "",
                "is_active": "on",
            },
        )
        self.assertRedirects(create_response, reverse("accounts:responsibility-list"))
        assignment = ResponsibilityAssignment.objects.get()
        self.assertEqual(assignment.created_by, self.admin_user)
        self.assertEqual(
            assignment.capacity,
            ResponsibilityAssignment.Capacity.FACILITY_COORDINATOR,
        )

        deactivate_response = self.client.post(
            reverse("accounts:responsibility-deactivate", args=[assignment.pk])
        )
        self.assertRedirects(
            deactivate_response,
            reverse("accounts:responsibility-list"),
        )
        assignment.refresh_from_db()
        self.assertFalse(assignment.is_active)
        self.assertIsNotNone(assignment.ends_at)
