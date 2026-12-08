"""v0.9 registration, workspace-login, user administration, and audit tests."""

from django.test import Client, TestCase
from django.urls import reverse

from .models import (
    ResponsibilityAssignment,
    ResponsibilityAssignmentEvent,
    ResponsibilityScope,
    User,
)


class AuthenticationExperienceTests(TestCase):
    def valid_registration(self, **overrides):
        data = {
            "first_name": "New",
            "last_name": "Requester",
            "username": "new-requester",
            "email": "new-requester@example.edu",
            "password1": "Strong-CampusCare-Password-928!",
            "password2": "Strong-CampusCare-Password-928!",
        }
        data.update(overrides)
        return data

    def test_self_registration_creates_only_requester_with_hashed_password(self):
        data = self.valid_registration(software_role=User.SoftwareRole.ADMINISTRATOR)

        response = self.client.post(reverse("accounts:register"), data)

        self.assertRedirects(response, reverse("dashboard"))
        user = User.objects.get(username="new-requester")
        self.assertEqual(user.software_role, User.SoftwareRole.REQUESTER)
        self.assertTrue(user.check_password(data["password1"]))
        self.assertNotEqual(user.password, data["password1"])
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_registration_rejects_duplicate_username_email_and_bad_confirmation(self):
        User.objects.create_user(
            username="existing",
            email="existing@example.edu",
            password="Existing-Password-882!",
        )
        cases = (
            self.valid_registration(username="existing"),
            self.valid_registration(email="EXISTING@example.edu"),
            self.valid_registration(password2="different-password"),
        )
        for index, data in enumerate(cases):
            with self.subTest(case=index):
                response = self.client.post(reverse("accounts:register"), data)
                self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.count(), 1)

    def test_login_page_renders_without_workspace_selector(self):
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "username")
        self.assertContains(response, "password")
        self.assertNotContains(response, "selected_workspace")
        self.assertNotContains(response, "Workspace guide")
        self.assertNotContains(response, "workspace-card")

    def test_all_four_roles_can_log_in_with_standard_credentials(self):
        roles = (
            ("req-user", User.SoftwareRole.REQUESTER),
            ("coord-user", User.SoftwareRole.FACILITY_COORDINATOR),
            ("tech-user", User.SoftwareRole.MAINTENANCE_TECHNICIAN),
            ("admin-user", User.SoftwareRole.ADMINISTRATOR),
        )
        for username, role in roles:
            with self.subTest(role=role):
                user = User.objects.create_user(
                    username=username,
                    password="Valid-Password-123!",
                    software_role=role,
                )
                client = Client()
                response = client.post(
                    reverse("login"),
                    {"username": username, "password": "Valid-Password-123!"},
                )
                self.assertRedirects(response, reverse("dashboard"))
                self.assertEqual(int(client.session["_auth_user_id"]), user.pk)

    def test_invalid_credentials_do_not_reveal_account_role(self):
        User.objects.create_user(
            username="coordinator-account",
            password="Correct-Coordinator-Password-117!",
            software_role=User.SoftwareRole.FACILITY_COORDINATOR,
        )
        response = self.client.post(
            reverse("login"),
            {
                "username": "coordinator-account",
                "password": "wrong-password",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "username or password was not accepted")
        self.assertNotContains(response, "Facility Coordinator")


class AdministratorAccountAndResponsibilityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            username="operations-admin",
            password="Admin-Password-828!",
            software_role=User.SoftwareRole.ADMINISTRATOR,
        )
        cls.requester = User.objects.create_user(
            username="ordinary-requester",
            password="Requester-Password-929!",
            software_role=User.SoftwareRole.REQUESTER,
        )
        cls.scope = ResponsibilityScope.objects.create(
            name="v0.9 audited scope",
            scope_type=ResponsibilityScope.ScopeType.FACILITY,
        )

    def test_administrator_can_create_privileged_account_with_hashed_password(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("accounts:user-create"),
            {
                "first_name": "Facility",
                "last_name": "Coordinator",
                "username": "created-coordinator",
                "email": "coordinator@example.edu",
                "software_role": User.SoftwareRole.FACILITY_COORDINATOR,
                "is_active": "on",
                "password1": "Coordinator-Password-881!",
                "password2": "Coordinator-Password-881!",
            },
        )

        self.assertRedirects(response, reverse("accounts:user-list"))
        user = User.objects.get(username="created-coordinator")
        self.assertEqual(user.software_role, User.SoftwareRole.FACILITY_COORDINATOR)
        self.assertTrue(user.check_password("Coordinator-Password-881!"))

    def test_editing_requester_keeps_administrator_navigation(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("accounts:user-update", args=[self.requester.pk]))
        self.assertEqual(response.context["user"], self.admin)
        self.assertEqual(response.context["form"].instance, self.requester)
        self.assertContains(response, reverse("accounts:user-list"))
        self.assertNotContains(response, reverse("maintenance:request-create"))

    def test_non_administrator_cannot_access_operational_user_management(self):
        self.client.force_login(self.requester)
        self.assertEqual(self.client.get(reverse("accounts:user-list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("accounts:user-create")).status_code, 403)

    def test_responsibility_views_record_server_owned_append_only_events(self):
        coordinator = User.objects.create_user(
            username="audited-coordinator",
            password="Coordinator-Password-118!",
            software_role=User.SoftwareRole.FACILITY_COORDINATOR,
        )
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("accounts:responsibility-create"),
            {
                "user": coordinator.pk,
                "scope": self.scope.pk,
                "starts_at": "2026-08-27T08:00",
                "ends_at": "",
                "is_active": "on",
                "actor": self.requester.pk,
            },
        )
        self.assertRedirects(response, reverse("accounts:responsibility-list"))
        assignment = ResponsibilityAssignment.objects.get(user=coordinator)
        event = assignment.events.get()
        self.assertEqual(event.event_type, ResponsibilityAssignmentEvent.EventType.CREATED)
        self.assertEqual(event.actor, self.admin)

        self.client.post(
            reverse("accounts:responsibility-deactivate", args=[assignment.pk])
        )
        self.assertEqual(
            list(assignment.events.values_list("event_type", flat=True)),
            [
                ResponsibilityAssignmentEvent.EventType.CREATED,
                ResponsibilityAssignmentEvent.EventType.DEACTIVATED,
            ],
        )
        event.refresh_from_db()
        event.summary = "forged rewrite"
        with self.assertRaisesMessage(Exception, "immutable"):
            event.save()

    def test_registration_and_user_mutations_remain_csrf_protected(self):
        csrf_client = Client(enforce_csrf_checks=True)
        self.assertEqual(
            csrf_client.post(reverse("accounts:register"), {}).status_code,
            403,
        )
        csrf_client.force_login(self.admin)
        self.assertEqual(
            csrf_client.post(reverse("accounts:user-create"), {}).status_code,
            403,
        )
