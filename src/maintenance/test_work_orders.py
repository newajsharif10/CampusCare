"""Focused v0.5 Work Order, assignment, access, and launcher tests."""

from datetime import datetime, timedelta
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import ResponsibilityAssignment, ResponsibilityScope, User
from facilities.models import Facility, FacilityScopeBinding

from .models import MaintenanceRequest, WorkOrder, WorkOrderEvent
from .permissions import (
    technicians_eligible_for_work_order,
    work_orders_visible_to,
)
from .tests import MaintenanceTestBase


class WorkOrderTestBase(MaintenanceTestBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.technician_scope = ResponsibilityScope.objects.create(
            name="Room 101 technician responsibility",
            scope_type=ResponsibilityScope.ScopeType.FACILITY,
        )
        ResponsibilityAssignment.objects.create(
            user=cls.technician,
            capacity=ResponsibilityAssignment.Capacity.MAINTENANCE_TECHNICIAN,
            scope=cls.technician_scope,
            created_by=cls.administrator,
        )
        FacilityScopeBinding.objects.create(
            responsibility_scope=cls.technician_scope,
            facility=cls.facility,
        )

        cls.second_technician = User.objects.create_user(
            username="second-eligible-technician",
            password="test-password",
            software_role=User.SoftwareRole.MAINTENANCE_TECHNICIAN,
        )
        cls.second_technician_scope = ResponsibilityScope.objects.create(
            name="Second Room 101 technician responsibility",
            scope_type=ResponsibilityScope.ScopeType.FACILITY,
        )
        ResponsibilityAssignment.objects.create(
            user=cls.second_technician,
            capacity=ResponsibilityAssignment.Capacity.MAINTENANCE_TECHNICIAN,
            scope=cls.second_technician_scope,
            created_by=cls.administrator,
        )
        FacilityScopeBinding.objects.create(
            responsibility_scope=cls.second_technician_scope,
            facility=cls.facility,
        )

        cls.other_coordinator = User.objects.create_user(
            username="other-facility-coordinator",
            password="test-password",
            software_role=User.SoftwareRole.FACILITY_COORDINATOR,
        )
        cls.other_coordinator_scope = ResponsibilityScope.objects.create(
            name="Room 202 coordination",
            scope_type=ResponsibilityScope.ScopeType.FACILITY,
        )
        ResponsibilityAssignment.objects.create(
            user=cls.other_coordinator,
            capacity=ResponsibilityAssignment.Capacity.FACILITY_COORDINATOR,
            scope=cls.other_coordinator_scope,
            created_by=cls.administrator,
        )
        FacilityScopeBinding.objects.create(
            responsibility_scope=cls.other_coordinator_scope,
            facility=cls.other_facility,
        )

        cls.other_technician = User.objects.create_user(
            username="other-facility-technician",
            password="test-password",
            software_role=User.SoftwareRole.MAINTENANCE_TECHNICIAN,
        )
        cls.other_technician_scope = ResponsibilityScope.objects.create(
            name="Room 202 technician responsibility",
            scope_type=ResponsibilityScope.ScopeType.FACILITY,
        )
        ResponsibilityAssignment.objects.create(
            user=cls.other_technician,
            capacity=ResponsibilityAssignment.Capacity.MAINTENANCE_TECHNICIAN,
            scope=cls.other_technician_scope,
            created_by=cls.administrator,
        )
        FacilityScopeBinding.objects.create(
            responsibility_scope=cls.other_technician_scope,
            facility=cls.other_facility,
        )

    def approve_request(self, **overrides):
        maintenance_request = self.make_request(**overrides)
        actor = (
            self.coordinator
            if maintenance_request.facility_id == self.facility.pk
            else self.other_coordinator
        )
        maintenance_request.start_review(actor)
        maintenance_request.approve(actor)
        return maintenance_request

    def create_work_order(self, maintenance_request=None, **overrides):
        maintenance_request = maintenance_request or self.approve_request()
        creator = (
            self.coordinator
            if maintenance_request.facility_id == self.facility.pk
            else self.other_coordinator
        )
        values = {
            "maintenance_request": maintenance_request,
            "priority": WorkOrder.Priority.MEDIUM,
            "due_at": timezone.now() + timedelta(days=1),
            "created_by": creator,
        }
        values.update(overrides)
        return WorkOrder.objects.create(**values)

    def valid_create_data(self, **overrides):
        due_at = timezone.localtime(timezone.now() + timedelta(days=1))
        data = {
            "priority": WorkOrder.Priority.HIGH,
            "due_at": due_at.strftime("%Y-%m-%dT%H:%M"),
        }
        data.update(overrides)
        return data


class WorkOrderArchitectureTests(WorkOrderTestBase):
    def test_approval_and_work_order_creation_are_separate_actions(self):
        maintenance_request = self.approve_request()
        self.assertFalse(WorkOrder.objects.exists())
        work_order = self.create_work_order(maintenance_request)
        self.assertEqual(work_order.maintenance_request, maintenance_request)

    def test_one_approved_request_has_at_most_one_work_order(self):
        maintenance_request = self.approve_request()
        first = self.create_work_order(maintenance_request)
        with self.assertRaises(ValidationError):
            self.create_work_order(maintenance_request)
        self.assertEqual(WorkOrder.objects.count(), 1)
        self.assertEqual(
            WorkOrder.objects.get(maintenance_request=maintenance_request), first
        )

    def test_database_one_to_one_constraint_prevents_bypassed_duplicate(self):
        maintenance_request = self.approve_request()
        self.create_work_order(maintenance_request)
        duplicate = WorkOrder(
            maintenance_request=maintenance_request,
            priority=WorkOrder.Priority.LOW,
            due_at=timezone.now() + timedelta(days=2),
            created_by=self.coordinator,
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            WorkOrder.objects.bulk_create([duplicate])
        self.assertEqual(WorkOrder.objects.count(), 1)

    def test_reference_status_and_priority_contracts_are_small_and_stable(self):
        first = self.create_work_order()
        second = self.create_work_order(
            self.approve_request(title="Second approved maintenance issue")
        )
        self.assertNotEqual(first.reference, second.reference)
        self.assertIn(str(first.reference), first.get_absolute_url())
        self.assertEqual(first.status, WorkOrder.Status.OPEN)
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
        self.assertEqual(
            list(WorkOrder.Priority.values), ["low", "medium", "high", "urgent"]
        )
        self.assertNotIn("overdue", WorkOrder.Status.values)

    def test_only_approved_requests_can_create_work_orders(self):
        submitted = self.make_request(title="Submitted work is not authorized")
        under_review = self.make_request(title="Reviewing work is not authorized")
        under_review.start_review(self.coordinator)
        rejected = self.make_request(title="Rejected work is not authorized")
        rejected.start_review(self.coordinator)
        rejected.reject(self.coordinator, "This issue does not require authorized work.")
        for maintenance_request in (submitted, under_review, rejected):
            with self.subTest(status=maintenance_request.status), self.assertRaises(
                ValidationError
            ):
                self.create_work_order(maintenance_request)
        self.assertFalse(WorkOrder.objects.exists())

    def test_priority_is_required_controlled_and_not_copied_from_urgency(self):
        urgent_request = self.approve_request(
            requester_urgency=MaintenanceRequest.UrgencySuggestion.URGENT
        )
        work_order = self.create_work_order(
            urgent_request, priority=WorkOrder.Priority.LOW
        )
        self.assertEqual(urgent_request.requester_urgency, "urgent")
        self.assertEqual(work_order.priority, "low")
        with self.assertRaises(ValidationError):
            self.create_work_order(
                self.approve_request(title="Missing priority test"), priority=""
            )
        with self.assertRaises(ValidationError):
            self.create_work_order(
                self.approve_request(title="Invalid priority test"), priority="critical"
            )

    def test_due_date_is_required_future_and_timezone_aware(self):
        with self.assertRaises(ValidationError):
            self.create_work_order(
                self.approve_request(title="Missing due date test"), due_at=None
            )
        with self.assertRaises(ValidationError):
            self.create_work_order(
                self.approve_request(title="Past due date test"),
                due_at=timezone.now() - timedelta(minutes=1),
            )
        with self.assertRaises(ValidationError):
            self.create_work_order(
                self.approve_request(title="Naive due date test"),
                due_at=datetime.now(),
            )
        work_order = self.create_work_order()
        self.assertTrue(timezone.is_aware(work_order.due_at))

    def test_database_rejects_due_date_before_creation(self):
        work_order = self.create_work_order()
        with self.assertRaises(IntegrityError), transaction.atomic():
            WorkOrder.objects.filter(pk=work_order.pk).update(
                due_at=work_order.created_at - timedelta(seconds=1)
            )

    def test_overdue_is_derived_without_state_or_notification(self):
        work_order = self.create_work_order()
        self.assertFalse(work_order.is_overdue)
        now = timezone.now()
        WorkOrder.objects.filter(pk=work_order.pk).update(
            created_at=now - timedelta(minutes=2),
            due_at=now - timedelta(minutes=1),
        )
        work_order.refresh_from_db()
        self.assertTrue(work_order.is_overdue)
        self.assertEqual(work_order.status, WorkOrder.Status.OPEN)

    def test_direct_operational_field_edits_are_rejected(self):
        work_order = self.create_work_order()
        work_order.status = WorkOrder.Status.ASSIGNED
        with self.assertRaises(ValidationError):
            work_order.save()
        work_order.refresh_from_db()
        work_order.priority = WorkOrder.Priority.URGENT
        with self.assertRaises(ValidationError):
            work_order.save()

    def test_work_order_relationships_protect_accountability_history(self):
        work_order = self.create_work_order()
        with self.assertRaises(ProtectedError):
            work_order.maintenance_request.delete()
        with self.assertRaises(ProtectedError):
            self.coordinator.delete()


class WorkOrderCreationViewTests(WorkOrderTestBase):
    def test_in_scope_coordinator_creates_open_work_order_with_server_identity(self):
        maintenance_request = self.approve_request()
        self.client.force_login(self.coordinator)
        response = self.client.post(
            reverse("maintenance:work-order-create", args=[maintenance_request.reference]),
            self.valid_create_data(
                created_by=self.administrator.pk,
                maintenance_request=self.other_requester.pk,
                status=WorkOrder.Status.ASSIGNED,
            ),
        )
        self.assertEqual(response.status_code, 302)
        work_order = WorkOrder.objects.get()
        self.assertEqual(work_order.created_by, self.coordinator)
        self.assertEqual(work_order.maintenance_request, maintenance_request)
        self.assertEqual(work_order.status, WorkOrder.Status.OPEN)
        self.assertIsNone(work_order.assigned_technician)

    def test_creation_form_requires_priority_and_valid_due_date(self):
        maintenance_request = self.approve_request()
        self.client.force_login(self.coordinator)
        url = reverse("maintenance:work-order-create", args=[maintenance_request.reference])
        response = self.client.post(url, self.valid_create_data(priority=""))
        self.assertEqual(response.status_code, 200)
        response = self.client.post(
            url,
            self.valid_create_data(
                due_at=timezone.localtime(timezone.now() - timedelta(days=1)).strftime(
                    "%Y-%m-%dT%H:%M"
                )
            ),
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(WorkOrder.objects.exists())

    def test_nonapproved_and_out_of_scope_request_routes_fail_closed(self):
        submitted = self.make_request(title="Submitted request direct route")
        hidden = self.approve_request(
            facility=self.other_facility,
            title="Out of scope approved request",
        )
        self.client.force_login(self.coordinator)
        for maintenance_request in (submitted, hidden):
            response = self.client.post(
                reverse(
                    "maintenance:work-order-create",
                    args=[maintenance_request.reference],
                ),
                self.valid_create_data(),
            )
            self.assertEqual(response.status_code, 404)
        self.assertFalse(WorkOrder.objects.exists())

    def test_unbound_inactive_and_noncurrent_coordinator_responsibility_denies_creation(self):
        maintenance_request = self.approve_request()
        url = reverse(
            "maintenance:work-order-create", args=[maintenance_request.reference]
        )
        now = timezone.now()
        cases = (
            ("unbound-service", "unbound", {}),
            ("inactive-scope", "inactive-scope", {}),
            ("inactive-binding", "inactive-binding", {}),
            ("future", "bound", {"starts_at": now + timedelta(days=1)}),
            ("inactive-assignment", "bound", {"is_active": False}),
            ("expired", "expired", {}),
        )
        for suffix, configuration, assignment_values in cases:
            coordinator = User.objects.create_user(
                username=f"creation-{suffix}",
                software_role=User.SoftwareRole.FACILITY_COORDINATOR,
            )
            scope = ResponsibilityScope.objects.create(
                name=f"Creation scope {suffix}",
                scope_type=(
                    ResponsibilityScope.ScopeType.SERVICE_CATEGORY
                    if configuration == "unbound"
                    else ResponsibilityScope.ScopeType.FACILITY
                ),
            )
            assignment = ResponsibilityAssignment.objects.create(
                user=coordinator,
                capacity=ResponsibilityAssignment.Capacity.FACILITY_COORDINATOR,
                scope=scope,
                created_by=self.administrator,
                **assignment_values,
            )
            if configuration not in {"unbound"}:
                binding = FacilityScopeBinding.objects.create(
                    responsibility_scope=scope, facility=self.facility
                )
                if configuration == "inactive-scope":
                    ResponsibilityScope.objects.filter(pk=scope.pk).update(
                        is_active=False
                    )
                elif configuration == "inactive-binding":
                    binding.deactivate()
                elif configuration == "expired":
                    ResponsibilityAssignment.objects.filter(pk=assignment.pk).update(
                        starts_at=now - timedelta(days=2),
                        ends_at=now - timedelta(days=1),
                    )
            self.client.force_login(coordinator)
            with self.subTest(case=suffix):
                self.assertEqual(
                    self.client.post(url, self.valid_create_data()).status_code,
                    404,
                )
            self.client.logout()
        self.assertFalse(WorkOrder.objects.exists())

    def test_anonymous_requester_technician_and_administrator_cannot_create(self):
        maintenance_request = self.approve_request()
        url = reverse("maintenance:work-order-create", args=[maintenance_request.reference])
        self.assertEqual(self.client.post(url, self.valid_create_data()).status_code, 302)
        for user in (self.requester, self.technician, self.administrator):
            self.client.force_login(user)
            self.assertEqual(
                self.client.post(url, self.valid_create_data()).status_code, 403
            )
            self.client.logout()
        self.assertFalse(WorkOrder.objects.exists())

    def test_get_does_not_create_and_stale_duplicate_post_returns_existing(self):
        maintenance_request = self.approve_request()
        self.client.force_login(self.coordinator)
        url = reverse("maintenance:work-order-create", args=[maintenance_request.reference])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertFalse(WorkOrder.objects.exists())
        first_response = self.client.post(url, self.valid_create_data())
        self.assertEqual(first_response.status_code, 302)
        second_response = self.client.post(url, self.valid_create_data())
        self.assertEqual(second_response.status_code, 302)
        self.assertEqual(WorkOrder.objects.count(), 1)

    def test_csrf_protects_creation_post(self):
        maintenance_request = self.approve_request()
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.coordinator)
        response = csrf_client.post(
            reverse("maintenance:work-order-create", args=[maintenance_request.reference]),
            self.valid_create_data(),
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(WorkOrder.objects.exists())

    def test_approved_request_page_distinguishes_missing_and_existing_work_order(self):
        maintenance_request = self.approve_request()
        self.client.force_login(self.coordinator)
        response = self.client.get(maintenance_request.get_absolute_url())
        self.assertContains(response, reverse("maintenance:work-order-create", args=[maintenance_request.reference]))
        work_order = self.create_work_order(maintenance_request)
        response = self.client.get(maintenance_request.get_absolute_url())
        self.assertContains(response, work_order.get_absolute_url())
        self.assertNotContains(response, reverse("maintenance:work-order-create", args=[maintenance_request.reference]))


class TechnicianEligibilityAndAssignmentTests(WorkOrderTestBase):
    def create_candidate(self, suffix, *, facility=None, user_active=True, assignment=None):
        facility = facility or self.facility
        technician = User.objects.create_user(
            username=f"candidate-{suffix}",
            software_role=User.SoftwareRole.MAINTENANCE_TECHNICIAN,
            is_active=user_active,
        )
        scope = ResponsibilityScope.objects.create(
            name=f"Candidate scope {suffix}",
            scope_type=ResponsibilityScope.ScopeType.FACILITY,
        )
        values = assignment or {}
        responsibility = ResponsibilityAssignment.objects.create(
            user=technician,
            capacity=ResponsibilityAssignment.Capacity.MAINTENANCE_TECHNICIAN,
            scope=scope,
            created_by=self.administrator,
            **values,
        )
        return technician, scope, responsibility, facility

    def test_only_exact_scope_current_technicians_are_listed(self):
        work_order = self.create_work_order()
        eligible = technicians_eligible_for_work_order(work_order)
        self.assertIn(self.technician, eligible)
        self.assertIn(self.second_technician, eligible)
        self.assertNotIn(self.other_technician, eligible)
        self.assertNotIn(self.requester, eligible)

    def test_valid_assignment_records_accountability_and_assigned_status(self):
        work_order = self.create_work_order()
        work_order.assign(self.technician, self.coordinator)
        self.assertEqual(work_order.status, WorkOrder.Status.ASSIGNED)
        self.assertEqual(work_order.assigned_technician, self.technician)
        self.assertEqual(work_order.assigned_by, self.coordinator)
        self.assertIsNotNone(work_order.assigned_at)

    def test_non_technician_roles_and_inactive_user_cannot_be_assigned(self):
        for user in (
            self.requester,
            self.coordinator,
            self.administrator,
        ):
            with self.subTest(user=user.username):
                work_order = self.create_work_order(
                    self.approve_request(title=f"Assignment role check {user.username}")
                )
                with self.assertRaises(ValidationError):
                    work_order.assign(user, self.coordinator)
        inactive, scope, _, _ = self.create_candidate(
            "inactive-user", user_active=False
        )
        FacilityScopeBinding.objects.create(
            responsibility_scope=scope, facility=self.facility
        )
        work_order = self.create_work_order(
            self.approve_request(title="Inactive technician assignment check")
        )
        with self.assertRaises(ValidationError):
            work_order.assign(inactive, self.coordinator)

    def test_unbound_inactive_scope_and_inactive_binding_grant_no_eligibility(self):
        work_order = self.create_work_order()
        for suffix in ("unbound", "inactive-scope", "inactive-binding"):
            technician, scope, _, _ = self.create_candidate(suffix)
            if suffix != "unbound":
                binding = FacilityScopeBinding.objects.create(
                    responsibility_scope=scope, facility=self.facility
                )
                if suffix == "inactive-scope":
                    ResponsibilityScope.objects.filter(pk=scope.pk).update(
                        is_active=False
                    )
                else:
                    binding.deactivate()
            with self.subTest(case=suffix):
                self.assertNotIn(
                    technician, technicians_eligible_for_work_order(work_order)
                )

    def test_future_expired_and_inactive_assignments_grant_no_eligibility(self):
        work_order = self.create_work_order()
        now = timezone.now()
        cases = (
            ("future", {"starts_at": now + timedelta(days=1)}),
            ("inactive", {"is_active": False}),
            ("expired", {}),
        )
        for suffix, assignment_values in cases:
            technician, scope, responsibility, _ = self.create_candidate(
                suffix, assignment=assignment_values
            )
            FacilityScopeBinding.objects.create(
                responsibility_scope=scope, facility=self.facility
            )
            if suffix == "expired":
                ResponsibilityAssignment.objects.filter(pk=responsibility.pk).update(
                    starts_at=now - timedelta(days=2),
                    ends_at=now - timedelta(days=1),
                )
            with self.subTest(case=suffix):
                self.assertNotIn(
                    technician, technicians_eligible_for_work_order(work_order)
                )

    def test_assignment_form_lists_only_eligible_and_rejects_forged_id(self):
        work_order = self.create_work_order()
        self.client.force_login(self.coordinator)
        url = reverse("maintenance:work-order-assign", args=[work_order.reference])
        response = self.client.get(url)
        self.assertContains(response, self.technician.username)
        self.assertNotContains(response, self.other_technician.username)
        response = self.client.post(url, {"technician": self.other_technician.pk})
        self.assertEqual(response.status_code, 200)
        work_order.refresh_from_db()
        self.assertEqual(work_order.status, WorkOrder.Status.OPEN)

    def test_assignment_post_uses_server_actor_and_stale_post_cannot_reassign(self):
        work_order = self.create_work_order()
        self.client.force_login(self.coordinator)
        url = reverse("maintenance:work-order-assign", args=[work_order.reference])
        response = self.client.post(
            url,
            {
                "technician": self.technician.pk,
                "assigned_by": self.administrator.pk,
                "status": "in_progress",
            },
        )
        self.assertEqual(response.status_code, 302)
        work_order.refresh_from_db()
        self.assertEqual(work_order.assigned_by, self.coordinator)
        self.assertEqual(work_order.assigned_technician, self.technician)
        second_response = self.client.post(
            url, {"technician": self.second_technician.pk}
        )
        self.assertEqual(second_response.status_code, 302)
        work_order.refresh_from_db()
        self.assertEqual(work_order.assigned_technician, self.technician)

    def test_unauthorized_roles_out_of_scope_and_csrf_cannot_assign(self):
        work_order = self.create_work_order()
        url = reverse("maintenance:work-order-assign", args=[work_order.reference])
        self.assertEqual(self.client.post(url, {"technician": self.technician.pk}).status_code, 302)
        for user in (self.requester, self.technician, self.administrator):
            self.client.force_login(user)
            self.assertEqual(
                self.client.post(url, {"technician": self.technician.pk}).status_code,
                403,
            )
            self.client.logout()
        self.client.force_login(self.other_coordinator)
        self.assertEqual(
            self.client.post(url, {"technician": self.technician.pk}).status_code,
            404,
        )
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.coordinator)
        self.assertEqual(
            csrf_client.post(url, {"technician": self.technician.pk}).status_code,
            403,
        )
        work_order.refresh_from_db()
        self.assertEqual(work_order.status, WorkOrder.Status.OPEN)

    def test_get_assignment_does_not_mutate(self):
        work_order = self.create_work_order()
        self.client.force_login(self.coordinator)
        response = self.client.get(
            reverse("maintenance:work-order-assign", args=[work_order.reference])
        )
        self.assertEqual(response.status_code, 200)
        work_order.refresh_from_db()
        self.assertEqual(work_order.status, WorkOrder.Status.OPEN)


class WorkOrderRoleVisibilityAndRegressionTests(WorkOrderTestBase):
    def test_displayed_references_find_the_correct_authorized_record(self):
        order = self.create_work_order()
        other = self.create_work_order()
        self.client.force_login(self.coordinator)
        report = order.maintenance_request
        for route, query, expected, excluded in (
            ("maintenance:request-list", f"MR-{str(report.reference)[:8]}", report, other.maintenance_request),
            ("maintenance:work-order-list", f"WO-{str(order.reference)[:8]}", order, other),
            ("maintenance:work-order-list", f"mr-{report.reference}", order, other),
        ):
            with self.subTest(route=route, query=query):
                response = self.client.get(reverse(route), {"q": query})
                self.assertContains(response, expected.get_absolute_url())
                self.assertNotContains(response, excluded.get_absolute_url())

    def test_technician_sees_only_own_current_scope_assigned_work(self):
        own = self.create_work_order()
        own.assign(self.technician, self.coordinator)
        other_request = self.approve_request(
            facility=self.other_facility,
            title="Other technician private assignment",
        )
        other = self.create_work_order(other_request)
        other.assign(self.other_technician, self.other_coordinator)
        self.client.force_login(self.technician)
        response = self.client.get(reverse("maintenance:work-order-list"))
        self.assertContains(response, own.maintenance_request.title)
        self.assertNotContains(response, other.maintenance_request.title)
        self.assertEqual(self.client.get(other.get_absolute_url()).status_code, 404)

    def test_technician_cannot_see_unassigned_and_v07_states_are_controlled(self):
        open_work_order = self.create_work_order()
        self.client.force_login(self.technician)
        self.assertEqual(self.client.get(open_work_order.get_absolute_url()).status_code, 404)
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
        for forbidden in ("fixed", "not_fixed"):
            self.assertNotIn(forbidden, WorkOrder.Status.values)

    def test_requester_has_no_work_order_visibility_or_controls(self):
        work_order = self.create_work_order()
        self.client.force_login(self.requester)
        self.assertEqual(self.client.get(reverse("maintenance:work-order-list")).status_code, 403)
        self.assertEqual(self.client.get(work_order.get_absolute_url()).status_code, 403)
        self.assertEqual(
            self.client.post(
                reverse("maintenance:work-order-assign", args=[work_order.reference]),
                {"technician": self.technician.pk},
            ).status_code,
            403,
        )

    def test_administrator_has_oversight_but_no_operational_actions(self):
        work_order = self.create_work_order()
        self.client.force_login(self.administrator)
        self.assertContains(
            self.client.get(reverse("maintenance:work-order-list")),
            work_order.maintenance_request.title,
        )
        self.assertEqual(self.client.get(work_order.get_absolute_url()).status_code, 200)
        self.assertEqual(
            self.client.post(
                reverse("maintenance:work-order-assign", args=[work_order.reference]),
                {"technician": self.technician.pk},
            ).status_code,
            403,
        )

    def test_coordinator_visibility_remains_exact_facility_without_descendants(self):
        visible = self.create_work_order()
        child = Facility.objects.create(
            code="WO-CHILD",
            name="Work Order Child Facility",
            facility_type=Facility.FacilityType.OTHER,
            parent=self.facility,
        )
        FacilityScopeBinding.objects.create(
            responsibility_scope=self.other_coordinator_scope,
            facility=child,
        )
        child_request = self.approve_request(
            facility=child,
            title="Child facility does not inherit authorization",
        )
        self.create_work_order(child_request)
        self.assertEqual(
            list(work_orders_visible_to(self.coordinator)), [visible]
        )

    def test_logout_removes_work_order_access_and_session_identity_is_server_owned(self):
        work_order = self.create_work_order()
        work_order.assign(self.technician, self.coordinator)
        self.assertTrue(
            self.client.login(
                username=self.technician.username, password="test-password"
            )
        )
        self.assertEqual(self.client.get(work_order.get_absolute_url()).status_code, 200)
        self.client.logout()
        self.assertEqual(self.client.get(work_order.get_absolute_url()).status_code, 302)

    def test_exact_four_roles_and_django_password_hashing_remain_intact(self):
        self.assertEqual(
            list(User.SoftwareRole.values),
            [
                "requester",
                "facility_coordinator",
                "maintenance_technician",
                "administrator",
            ],
        )
        self.assertNotEqual(self.technician.password, "test-password")
        self.assertTrue(self.technician.check_password("test-password"))


class UnifiedApproveAndAssignTests(WorkOrderTestBase):
    def test_direct_review_rechecks_facility_and_active_account(self):
        request = self.make_request()
        with self.assertRaises(ValidationError):
            request.approve(self.other_coordinator)
        User.objects.filter(pk=self.coordinator.pk).update(is_active=False)
        with self.assertRaises(ValidationError):
            request.start_review(self.coordinator)
        request.refresh_from_db()
        self.assertEqual(request.status, MaintenanceRequest.Status.SUBMITTED)

    def setUp(self):
        super().setUp()
        self.coordinator_client = Client()
        self.coordinator_client.login(
            username=self.coordinator.username, password="test-password"
        )
        self.technician_client = Client()
        self.technician_client.login(
            username=self.technician.username, password="test-password"
        )
        self.requester_client = Client()
        self.requester_client.login(
            username=self.requester.username, password="test-password"
        )

    def test_approve_and_assign_success(self):
        mr = self.make_request(title="Faulty switch in Room 101")
        due_at = (timezone.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
        url = reverse("maintenance:request-approve-and-assign", kwargs={"reference": mr.reference})
        response = self.coordinator_client.post(
            url,
            {
                "priority": "high",
                "due_at": due_at,
                "assigned_technician": self.technician.pk,
            },
        )
        mr.refresh_from_db()
        work_order = WorkOrder.objects.filter(maintenance_request=mr).first()
        self.assertIsNotNone(work_order)
        self.assertRedirects(response, work_order.get_absolute_url())
        self.assertEqual(mr.status, MaintenanceRequest.Status.APPROVED)
        self.assertEqual(mr.reviewed_by, self.coordinator)
        self.assertEqual(work_order.status, WorkOrder.Status.ASSIGNED)
        self.assertEqual(work_order.priority, "high")
        self.assertEqual(work_order.assigned_technician, self.technician)
        self.assertEqual(work_order.assigned_by, self.coordinator)
        self.assertIsNotNone(work_order.assigned_at)
        self.assertTrue(
            work_order.events.filter(event_type=WorkOrderEvent.EventType.ASSIGNED).exists()
        )

    def test_approve_and_assign_past_due_date_rejected(self):
        mr = self.make_request(title="Faulty wiring")
        due_at = (timezone.now() - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
        url = reverse("maintenance:request-approve-and-assign", kwargs={"reference": mr.reference})
        response = self.coordinator_client.post(
            url,
            {
                "priority": "medium",
                "due_at": due_at,
                "assigned_technician": self.technician.pk,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFormError(
            response.context["approve_assign_form"],
            "due_at",
            "Due date and time must be in the future.",
        )
        mr.refresh_from_db()
        self.assertEqual(mr.status, MaintenanceRequest.Status.SUBMITTED)
        self.assertFalse(WorkOrder.objects.filter(maintenance_request=mr).exists())

    def test_approve_and_assign_ineligible_technician_rejected(self):
        mr = self.make_request(title="Broken door lock")
        due_at = (timezone.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
        url = reverse("maintenance:request-approve-and-assign", kwargs={"reference": mr.reference})
        response = self.coordinator_client.post(
            url,
            {
                "priority": "low",
                "due_at": due_at,
                "assigned_technician": self.other_technician.pk,
            },
        )
        self.assertEqual(response.status_code, 200)
        mr.refresh_from_db()
        self.assertEqual(mr.status, MaintenanceRequest.Status.SUBMITTED)
        self.assertFalse(WorkOrder.objects.filter(maintenance_request=mr).exists())

    def test_approve_and_assign_duplicate_prevented(self):
        mr = self.make_request(title="Flickering lights")
        due_at = (timezone.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
        url = reverse("maintenance:request-approve-and-assign", kwargs={"reference": mr.reference})
        self.coordinator_client.post(
            url,
            {
                "priority": "low",
                "due_at": due_at,
                "assigned_technician": self.technician.pk,
            },
        )
        self.assertEqual(WorkOrder.objects.filter(maintenance_request=mr).count(), 1)
        response = self.coordinator_client.post(
            url,
            {
                "priority": "high",
                "due_at": due_at,
                "assigned_technician": self.second_technician.pk,
            },
        )
        self.assertEqual(WorkOrder.objects.filter(maintenance_request=mr).count(), 1)

    def test_approve_and_assign_unauthorized_roles_forbidden(self):
        mr = self.make_request(title="Water leakage")
        due_at = (timezone.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
        url = reverse("maintenance:request-approve-and-assign", kwargs={"reference": mr.reference})
        resp = self.technician_client.post(
            url,
            {
                "priority": "low",
                "due_at": due_at,
                "assigned_technician": self.technician.pk,
            },
        )
        self.assertEqual(resp.status_code, 403)
        resp = self.requester_client.post(
            url,
            {
                "priority": "low",
                "due_at": due_at,
                "assigned_technician": self.technician.pk,
            },
        )
        self.assertEqual(resp.status_code, 403)

    def test_request_detail_shows_approve_and_assign_form_for_coordinator(self):
        mr = self.make_request(title="Window handle broken")
        detail_url = reverse("maintenance:request-detail", kwargs={"reference": mr.reference})
        resp = self.coordinator_client.get(detail_url)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("approve_assign_form", resp.context)
        self.assertContains(resp, "Approve & Assign Technician")
        t_resp = self.technician_client.get(detail_url)
        self.assertEqual(t_resp.status_code, 403)
        r_resp = self.requester_client.get(detail_url)
        self.assertEqual(r_resp.status_code, 200)
        self.assertNotIn("approve_assign_form", r_resp.context)


class WindowsLauncherTests(TestCase):
    def test_launcher_has_required_safe_src_based_commands(self):
        launcher = Path(settings.REPOSITORY_ROOT) / "run_campuscare.bat"
        self.assertTrue(launcher.exists())
        content = launcher.read_text(encoding="utf-8")
        self.assertIn('cd /d "%~dp0"', content)
        self.assertIn('if not exist ".venv\\Scripts\\python.exe"', content)
        self.assertIn('if not exist ".env"', content)
        self.assertIn('cd /d "%~dp0src"', content)
        self.assertIn('"..\\.venv\\Scripts\\python.exe" manage.py check', content)
        self.assertIn(
            '"..\\.venv\\Scripts\\python.exe" manage.py migrate --noinput',
            content,
        )
        self.assertIn(
            '"..\\.venv\\Scripts\\python.exe" manage.py runserver 127.0.0.1:8000',
            content,
        )
        self.assertIn('start "" "http://127.0.0.1:8000/"', content)
        self.assertNotIn("makemigrations", content.lower())

    def test_launcher_contains_no_secret_values_or_sqlite_fallback(self):
        launcher = Path(settings.REPOSITORY_ROOT) / "run_campuscare.bat"
        content = launcher.read_text(encoding="utf-8").lower()
        self.assertNotIn("secret_key=", content)
        self.assertNotIn("database_password=", content)
        self.assertNotIn("sqlite", content)

    def test_demo_launcher_has_required_safe_commands(self):
        launcher = Path(settings.REPOSITORY_ROOT) / "run_campuscare_demo.bat"
        self.assertTrue(launcher.exists())
        content = launcher.read_text(encoding="utf-8")
        self.assertIn('cd /d "%PROJECT_ROOT%"', content)
        self.assertIn('if not exist "%PYTHON_EXE%"', content)
        self.assertIn('if not exist "%MANAGE_PY%"', content)
        self.assertIn('check --settings=config.demo_settings', content)
        self.assertIn('runserver 127.0.0.1:8000 --settings=config.demo_settings', content)
        self.assertIn('start "" "http://127.0.0.1:%CAMPUSCARE_PORT%/"', content)
        self.assertNotIn("migrate", content.lower())
        self.assertNotIn("makemigrations", content.lower())
        self.assertNotIn("flush", content.lower())
        self.assertNotIn("reset", content.lower())
        self.assertNotIn("seed", content.lower())

    def test_demo_launcher_contains_no_secret_values_or_sqlite_fallback(self):
        launcher = Path(settings.REPOSITORY_ROOT) / "run_campuscare_demo.bat"
        content = launcher.read_text(encoding="utf-8").lower()
        self.assertNotIn("secret_key=", content)
        self.assertNotIn("database_password=", content)
        self.assertNotIn("sqlite", content)
