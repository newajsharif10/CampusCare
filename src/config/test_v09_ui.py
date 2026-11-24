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
        self.assertContains(response, "My requests")
        self.assertContains(response, "Getting started as a Requester")
        self.assertNotContains(response, ">Reports</a>")
        self.assertNotContains(response, ">Users</a>")
        self.assertNotContains(response, ">PM</a>")
        self.assertNotContains(response, ">Search</a>")

    def test_coordinator_navigation_and_guidance(self):
        response = self.render_help_as(User.SoftwareRole.FACILITY_COORDINATOR)
        self.assertContains(response, ">Requests</a>", html=False)
        self.assertContains(response, ">Work orders</a>", html=False)
        self.assertContains(response, ">Facilities</a>", html=False)
        self.assertContains(response, ">Assets</a>", html=False)
        self.assertNotContains(response, ">Reports</a>")
        self.assertNotContains(response, ">PM</a>")
        self.assertNotContains(response, ">Search</a>")
        self.assertContains(response, "Getting started as a Facility Coordinator")
        self.assertNotContains(response, ">Users</a>")

    def test_technician_navigation_and_guidance(self):
        response = self.render_help_as(User.SoftwareRole.MAINTENANCE_TECHNICIAN)
        self.assertContains(response, ">My work</a>", html=False)
        self.assertNotContains(response, ">PM</a>")
        self.assertNotContains(response, ">Reports</a>")
        self.assertNotContains(response, ">Search</a>")
        self.assertContains(response, "Getting started as a Maintenance Technician")
        self.assertNotContains(response, ">Responsibilities</a>")

    def test_administrator_navigation_identity_and_guidance(self):
        response = self.render_help_as(User.SoftwareRole.ADMINISTRATOR)
        self.assertContains(response, ">Requests</a>", html=False)
        self.assertContains(response, ">Work orders</a>", html=False)
        self.assertContains(response, ">Facilities</a>", html=False)
        self.assertContains(response, ">Assets</a>", html=False)
        self.assertContains(response, ">Users</a>", html=False)
        self.assertNotContains(response, ">Reports</a>")
        self.assertNotContains(response, ">PM</a>")
        self.assertNotContains(response, ">Search</a>")
        self.assertContains(response, ">Responsibilities</a>", html=False)
        self.assertContains(response, "Administrator / Facility Manager")
        self.assertContains(response, "Keep Software Roles separate")

    def test_shared_shell_accessibility_landmarks(self):
        response = self.render_help_as(User.SoftwareRole.REQUESTER)
        self.assertContains(response, 'href="#main-content"')
        self.assertContains(response, 'aria-label="CampusCare primary navigation"')
        self.assertContains(response, 'aria-label="Toggle navigation"')
        self.assertContains(response, 'id="main-content"')
