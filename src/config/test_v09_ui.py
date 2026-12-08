"""Focused v0.9 tests for the role-aware application shell and Help Center."""

from django.test import TestCase
from django.urls import reverse

from accounts.models import User


class RoleNavigationAndHelpTests(TestCase):
    def make_user(self, role):
        return User.objects.create_user(
            username=f"{role}-ui",
            password="UiTest-Pass-936!",
            software_role=role,
        )

    def render_help_as(self, role):
        self.client.force_login(self.make_user(role))
        return self.client.get(reverse("help"))

    def test_help_requires_authentication(self):
        response = self.client.get(reverse("help"))
        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('help')}",
        )

    def test_requester_navigation_and_guidance(self):
        response = self.render_help_as(User.SoftwareRole.REQUESTER)
        self.assertContains(response, "Report issue")
        self.assertContains(response, "My issues")
        self.assertContains(response, "Getting started as a Requester")
        self.assertNotContains(response, ">Reports</a>")
        self.assertNotContains(response, ">Users</a>")
        self.assertNotContains(response, ">PM</a>")
        self.assertNotContains(response, ">Search</a>")

    def test_coordinator_navigation_and_guidance(self):
        response = self.render_help_as(User.SoftwareRole.FACILITY_COORDINATOR)
        self.assertContains(response, ">Issues</a>", html=False)
        self.assertNotContains(response, ">Work orders</a>", html=False)
        self.assertNotContains(response, ">Locations</a>", html=False)
        self.assertNotContains(response, ">Equipment</a>", html=False)
        self.assertNotContains(response, ">Reports</a>")
        self.assertNotContains(response, ">PM</a>")
        self.assertNotContains(response, ">Search</a>")
        self.assertContains(response, "Getting started as a Coordinator")
        self.assertNotContains(response, ">Users</a>")

    def test_technician_navigation_and_guidance(self):
        response = self.render_help_as(User.SoftwareRole.MAINTENANCE_TECHNICIAN)
        self.assertContains(response, ">My jobs</a>", html=False)
        self.assertNotContains(response, ">PM</a>")
        self.assertNotContains(response, ">Reports</a>")
        self.assertNotContains(response, ">Search</a>")
        self.assertContains(response, "Getting started as a Technician")
        self.assertNotContains(response, ">Staff Assignments</a>")

    def test_administrator_navigation_identity_and_guidance(self):
        response = self.render_help_as(User.SoftwareRole.ADMINISTRATOR)
        self.assertContains(response, ">Issues</a>", html=False)
        self.assertNotContains(response, ">Work orders</a>", html=False)
        self.assertContains(response, ">Locations</a>", html=False)
        self.assertContains(response, ">Equipment</a>", html=False)
        self.assertContains(response, ">Users</a>", html=False)
        self.assertNotContains(response, ">Reports</a>")
        self.assertNotContains(response, ">PM</a>")
        self.assertNotContains(response, ">Search</a>")
        self.assertContains(response, ">Location Coverage</a>", html=False)
        self.assertContains(response, ">Staff Assignments</a>", html=False)
        self.assertContains(response, "Getting started as an Administrator")
        self.assertContains(response, "Keep software roles separate")

    def test_help_explains_every_model_stage_and_opens_the_signed_in_role(self):
        from maintenance.status_guide import STAGES, STATES

        response = self.render_help_as(User.SoftwareRole.MAINTENANCE_TECHNICIAN)
        self.assertContains(response, '<details class="guide-panel" open><summary>Technician')
        for label in STAGES:
            self.assertContains(response, f">{label}</span>")
        for exception in {state.exception for state in STATES.values() if state.exception}:
            self.assertContains(response, f"<dt>{exception}</dt>")

    def test_shared_shell_accessibility_landmarks(self):
        response = self.render_help_as(User.SoftwareRole.REQUESTER)
        self.assertContains(response, 'href="#main-content"')
        self.assertContains(response, 'aria-label="CampusCare primary navigation"')
        self.assertContains(response, 'aria-label="Toggle navigation"')
        self.assertContains(response, 'id="main-content"')
