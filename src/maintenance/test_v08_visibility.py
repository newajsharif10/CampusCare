"""v0.8 role-aware dashboard, search, and report regression tests."""

from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from accounts.models import ResponsibilityAssignment, User
from facilities.models import FacilityScopeBinding

from .models import PreventiveMaintenancePlan, WorkOrder, WorkOrderVerification
from .test_technician_workflow import TechnicianWorkflowTestBase


class VisibilityTestBase(TechnicianWorkflowTestBase):
    def make_plan(self, **overrides):
        values = {
            "title": "Visibility cooling inspection",
            "facility": self.facility,
            "asset": self.asset,
            "category": self.category,
            "instructions": "Inspect filters and cooling output.",
            "interval_days": 30,
            "next_due_at": timezone.now() - timedelta(hours=1),
            "assigned_technician": self.technician,
            "is_active": True,
            "created_by": self.coordinator,
        }
        values.update(overrides)
        return PreventiveMaintenancePlan.objects.create(**values)

    @staticmethod
    def sections(response):
        return {section["kind"]: section for section in response.context["sections"]}


class DashboardVisibilityTests(VisibilityTestBase):
    def test_review_badge_and_destination_include_full_backlog(self):
        self.make_request().start_review(self.coordinator)
        for _ in range(10):
            self.make_request()
        for actor, label in ((self.coordinator, "Awaiting review"), (self.requester, "Active issues")):
            self.client.force_login(actor)
            dashboard = self.client.get(reverse("dashboard"))
            card = next(c for c in dashboard.context["cards"] if c["label"] == label)
            self.assertEqual(card["count"], 11)
            self.assertEqual(self.client.get(card["url"]).context["paginator"].count, 11)
            if actor == self.coordinator:
                self.assertContains(dashboard, "11 pending")
                self.assertEqual(len(dashboard.context["pending_requests"]), 10)

    def test_active_card_excludes_closed_work(self):
        closed = self.started_work_order()
        self.record_required_work_details(closed)
        attempt = self.submit_valid_resolution(closed)
        closed.verify_resolution(self.requester, "fixed", attempt_id=attempt.pk)
        self.assigned_work_order()
        for actor in (self.administrator, self.coordinator):
            self.client.force_login(actor)
            dashboard = self.client.get(reverse("dashboard"))
            card = next(c for c in dashboard.context["cards"] if c["label"] == "Active repairs")
            self.assertEqual(card["count"], 1)
            listed = self.client.get(card["url"]).context["maintenance_requests"]
            self.assertEqual([issue.work_order.status for issue in listed], [WorkOrder.Status.ASSIGNED])

    def test_rejected_and_closed_issues_are_excluded_from_active_cards(self):
        declined = self.make_request(title="Declined issue")
        declined.reject(self.coordinator, "Duplicate report.")
        open_issue = self.make_request(title="Still pending")
        closed = self.started_work_order(asset_marker=None)
        self.record_required_work_details(closed)
        attempt = self.submit_valid_resolution(closed)
        closed.verify_resolution(self.requester, "fixed", attempt_id=attempt.pk)
        self.client.force_login(self.requester)
        cards = {c["label"]: c for c in self.client.get(reverse("dashboard")).context["cards"]}
        for label, expected in (("Total issues", 3), ("Active issues", 1), ("Completed", 1), ("Needs your action", 0)):
            self.assertEqual(cards[label]["count"], expected)
            self.assertEqual(self.client.get(cards[label]["url"]).context["paginator"].count, expected)
        self.assertEqual(list(self.client.get(cards["Active issues"]["url"]).context["maintenance_requests"]), [open_issue])

    def test_dashboard_requires_authentication(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)

    def test_requester_dashboard_counts_only_owned_records(self):
        own = self.create_work_order(
            self.approve_request(title="Requester-owned visibility issue")
        )
        other = self.create_work_order(
            self.approve_request(
                requester=self.other_requester,
                facility=self.other_facility,
                asset=self.other_asset,
                title="Other requester visibility issue",
            )
        )
        self.client.force_login(self.requester)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["metrics"]["work_order_total"], 1)
        visible_ids = {
            row.pk for row in response.context["recent_completed"]
        } | {row.pk for row in response.context["action_work_orders"]}
        self.assertNotIn(other.pk, visible_ids)
        self.assertContains(response, "My issues")
        self.assertNotContains(response, str(other.reference))
        self.assertEqual(own.maintenance_request.requester, self.requester)

    def test_coordinator_dashboard_is_exact_scope_and_fails_closed_after_revocation(self):
        self.create_work_order(
            self.approve_request(title="In-scope coordinator issue")
        )
        self.create_work_order(
            self.approve_request(
                requester=self.other_requester,
                facility=self.other_facility,
                asset=self.other_asset,
                title="Out-of-scope coordinator issue",
            )
        )
        self.client.force_login(self.coordinator)

        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.context["metrics"]["work_order_total"], 1)

        FacilityScopeBinding.objects.filter(
            responsibility_scope=self.scope,
            facility=self.facility,
        ).update(is_active=False)
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.context["metrics"]["work_order_total"], 0)
        self.assertEqual(response.context["metrics"]["request_total"], 0)

    def test_coordinator_dashboard_supports_multiple_explicit_bindings_and_expiry(self):
        self.create_work_order(self.approve_request(title="First bound issue"))
        self.create_work_order(
            self.approve_request(
                requester=self.other_requester,
                facility=self.other_facility,
                asset=self.other_asset,
                title="Second explicitly bound issue",
            )
        )
        FacilityScopeBinding.objects.create(
            responsibility_scope=self.scope,
            facility=self.other_facility,
        )
        self.client.force_login(self.coordinator)

        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.context["metrics"]["work_order_total"], 2)

        now = timezone.now()
        ResponsibilityAssignment.objects.filter(
            user=self.coordinator,
            scope=self.scope,
            is_active=True,
        ).update(
            starts_at=now - timedelta(days=2),
            ends_at=now - timedelta(days=1),
        )
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.context["metrics"]["work_order_total"], 0)

    def test_technician_dashboard_counts_only_currently_assigned_work_and_pm(self):
        own = self.create_work_order(
            self.approve_request(title="Technician-owned visibility issue")
        )
        own.assign(self.technician, self.coordinator)
        other = self.create_work_order(
            self.approve_request(title="Second technician visibility issue")
        )
        other.assign(self.second_technician, self.coordinator)
        self.make_plan()
        self.make_plan(
            title="Second technician PM",
            assigned_technician=self.second_technician,
        )
        self.client.force_login(self.technician)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.context["metrics"]["work_order_total"], 1)
        self.assertEqual(response.context["metrics"]["pm_due"], 1)
        self.assertNotContains(response, str(other.reference))

    def test_requester_dashboard_surfaces_only_own_pending_verification_action(self):
        work_order = self.started_work_order(asset_marker=None)
        self.record_required_work_details(work_order)
        self.submit_valid_resolution(work_order)
        self.client.force_login(self.requester)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.context["metrics"]["needs_verification"], 1)
        self.assertEqual(list(response.context["action_work_orders"]), [work_order])
        self.assertContains(
            response,
            reverse("maintenance:work-order-verify", args=[work_order.reference]),
        )

    def test_expired_technician_scope_removes_dashboard_workload(self):
        work_order = self.create_work_order(self.approve_request())
        work_order.assign(self.technician, self.coordinator)
        self.client.force_login(self.technician)
        self.assertEqual(
            self.client.get(reverse("dashboard")).context["metrics"]["work_order_total"],
            1,
        )

        now = timezone.now()
        ResponsibilityAssignment.objects.filter(
            user=self.technician,
            scope=self.technician_scope,
            is_active=True,
        ).update(
            starts_at=now - timedelta(days=2),
            ends_at=now - timedelta(days=1),
        )
        self.assertEqual(
            self.client.get(reverse("dashboard")).context["metrics"]["work_order_total"],
            0,
        )

    def test_administrator_dashboard_is_global(self):
        self.create_work_order(self.approve_request(title="First global issue"))
        self.create_work_order(
            self.approve_request(
                requester=self.other_requester,
                facility=self.other_facility,
                asset=self.other_asset,
                title="Second global issue",
            )
        )
        self.client.force_login(self.administrator)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.context["metrics"]["work_order_total"], 2)
        self.assertEqual(response.context["metrics"]["active_facilities"], 2)
        self.assertEqual(response.context["metrics"]["active_assets"], 2)

    def test_overdue_metric_counts_only_unresolved_past_due_work(self):
        overdue = self.create_work_order(
            self.approve_request(title="Still unresolved overdue issue")
        )
        now = timezone.now()
        WorkOrder.objects.filter(pk=overdue.pk).update(
            created_at=now - timedelta(days=3),
            due_at=now - timedelta(days=2),
        )
        overdue.refresh_from_db()
        closed = self.started_work_order(asset_marker=None)
        WorkOrder.objects.filter(pk=closed.pk).update(
            created_at=now - timedelta(days=2),
            due_at=now - timedelta(days=1),
        )
        closed.refresh_from_db()
        self.record_required_work_details(closed)
        self.submit_valid_resolution(closed)
        closed.verify_resolution(
            self.requester,
            WorkOrderVerification.Outcome.FIXED,
            "Confirmed repaired.",
            attempt_id=closed.resolution_attempts.latest("attempt_number").pk,
        )
        self.client.force_login(self.administrator)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.context["metrics"]["overdue_work_orders"], 1)
        self.assertTrue(overdue.is_overdue)
        closed.refresh_from_db()
        self.assertEqual(closed.status, WorkOrder.Status.CLOSED)
        self.assertFalse(closed.is_overdue)

    def test_role_dashboard_metrics_and_queues_all_four_roles(self):
        # 1. Requester
        self.client.force_login(self.requester)
        resp_req = self.client.get(reverse("dashboard"))
        card_labels_req = [c["label"] for c in resp_req.context["cards"]]
        self.assertEqual(
            card_labels_req,
            ["Total issues", "Active issues", "Needs your action", "Completed"],
        )
        self.assertIn("action_work_orders", resp_req.context)
        self.assertContains(resp_req, "Needs your attention")

        # 2. Coordinator
        self.client.force_login(self.coordinator)
        resp_coord = self.client.get(reverse("dashboard"))
        card_labels_coord = [c["label"] for c in resp_coord.context["cards"]]
        self.assertEqual(
            card_labels_coord,
            ["Awaiting review", "Active repairs", "Reopened", "Overdue"],
        )
        self.assertIn("pending_requests", resp_coord.context)
        self.assertContains(resp_coord, "Review &amp; assignment")

        # 3. Technician
        self.client.force_login(self.technician)
        resp_tech = self.client.get(reverse("dashboard"))
        card_labels_tech = [c["label"] for c in resp_tech.context["cards"]]
        self.assertEqual(
            card_labels_tech,
            ["Assigned", "In Progress", "On Hold", "Reopened / Needs Attention"],
        )
        self.assertIn("technician_work_queue", resp_tech.context)
        self.assertContains(resp_tech, "Jobs to work on")

        # 4. Administrator
        self.client.force_login(self.administrator)
        resp_admin = self.client.get(reverse("dashboard"))
        card_labels_admin = [c["label"] for c in resp_admin.context["cards"]]
        self.assertEqual(
            card_labels_admin,
            ["Total issues", "Active repairs", "Locations", "Equipment"],
        )
        self.assertIn("recent_activity", resp_admin.context)
        self.assertContains(resp_admin, "Recent campus repairs")

    def test_peripheral_features_deactivated_from_ui(self):
        self.client.force_login(self.administrator)
        # Dashboard does not have management watch or PM card
        resp_dash = self.client.get(reverse("dashboard"))
        self.assertNotContains(resp_dash, "Management watch")
        self.assertNotContains(resp_dash, "Recurring-fault review")
        card_labels = [c["label"] for c in resp_dash.context["cards"]]
        self.assertNotIn("PM due", card_labels)

        # Asset detail does not have QR or recurring fault banner
        resp_asset = self.client.get(self.asset.get_absolute_url())
        self.assertEqual(resp_asset.status_code, 200)
        self.assertNotContains(resp_asset, "QR identification")
        self.assertNotContains(resp_asset, "Recurring-fault review")
        self.assertContains(resp_asset, "Current maintenance")

        # Work order detail does not have escalation level badge
        wo = self.create_work_order()
        resp_wo = self.client.get(wo.get_absolute_url())
        self.assertEqual(resp_wo.status_code, 200)
        self.assertNotContains(resp_wo, "Escalation Level")


class AuthorizedSearchTests(VisibilityTestBase):
    def test_search_requires_authentication_and_empty_query_returns_no_records(self):
        url = reverse("search")
        self.assertEqual(self.client.get(url).status_code, 302)
        self.make_request(title="Should never appear for blank search")
        self.client.force_login(self.administrator)

        response = self.client.get(url, {"q": "   "})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["query"], "")
        self.assertTrue(
            all(section["page"].paginator.count == 0 for section in response.context["sections"])
        )

    def test_requester_search_never_leaks_another_requester_work(self):
        own = self.create_work_order(
            self.approve_request(title="Shared visibility phrase")
        )
        other = self.create_work_order(
            self.approve_request(
                requester=self.other_requester,
                facility=self.other_facility,
                asset=self.other_asset,
                title="Shared visibility phrase",
            )
        )
        self.client.force_login(self.requester)

        response = self.client.get(reverse("search"), {"q": "Shared visibility"})
        sections = self.sections(response)

        self.assertEqual(sections["request"]["page"].paginator.count, 1)
        self.assertEqual(sections["work_order"]["page"].paginator.count, 1)
        self.assertEqual(list(sections["work_order"]["page"].object_list), [own])
        self.assertNotContains(response, str(other.reference))
        self.assertContains(response, reverse("maintenance:work-order-history", args=[own.reference]))

    def test_coordinator_and_technician_search_apply_scope_before_matching(self):
        assigned = self.create_work_order(
            self.approve_request(title="Scoped cooling search")
        )
        assigned.assign(self.technician, self.coordinator)
        second = self.create_work_order(
            self.approve_request(title="Scoped cooling search second")
        )
        second.assign(self.second_technician, self.coordinator)
        out_of_scope = self.create_work_order(
            self.approve_request(
                requester=self.other_requester,
                facility=self.other_facility,
                asset=self.other_asset,
                title="Scoped cooling search elsewhere",
            )
        )
        out_of_scope.assign(self.other_technician, self.other_coordinator)

        self.client.force_login(self.coordinator)
        coordinator_response = self.client.get(reverse("search"), {"q": "Scoped cooling"})
        coordinator_rows = list(
            self.sections(coordinator_response)["work_order"]["page"].object_list
        )
        self.assertCountEqual(coordinator_rows, [assigned, second])

        self.client.force_login(self.technician)
        technician_response = self.client.get(reverse("search"), {"q": "Scoped cooling"})
        technician_rows = list(
            self.sections(technician_response)["work_order"]["page"].object_list
        )
        self.assertEqual(technician_rows, [assigned])
        self.assertNotContains(technician_response, str(second.reference))
        self.assertNotContains(technician_response, str(out_of_scope.reference))

    def test_search_is_paginated_per_result_type_with_authorized_total(self):
        for index in range(11):
            self.make_request(title=f"Pagination visibility result {index:02d}")
        self.make_request(
            requester=self.other_requester,
            title="Pagination visibility hidden",
        )
        self.client.force_login(self.requester)

        response = self.client.get(
            reverse("search"),
            {"q": "Pagination visibility", "requests_page": 2},
        )
        request_page = self.sections(response)["request"]["page"]

        self.assertEqual(request_page.paginator.count, 11)
        self.assertEqual(request_page.number, 2)
        self.assertEqual(len(request_page.object_list), 1)

    def test_search_does_not_match_hidden_assignment_identity(self):
        self.make_plan(title="Routine cooling inspection")
        self.client.force_login(self.coordinator)

        response = self.client.get(
            reverse("search"), {"q": self.technician.username}
        )

        self.assertEqual(
            self.sections(response)["pm"]["page"].paginator.count,
            0,
        )

    def test_search_matches_controlled_reference_and_code_and_links_remain_protected(self):
        own = self.create_work_order(self.approve_request(title="Reference lookup"))
        hidden = self.create_work_order(
            self.approve_request(
                requester=self.other_requester,
                title="Hidden direct result",
            )
        )
        self.client.force_login(self.requester)

        reference_response = self.client.get(
            reverse("search"), {"q": str(own.reference)}
        )
        self.assertEqual(
            self.sections(reference_response)["work_order"]["page"].paginator.count,
            1,
        )
        hidden_history = reverse(
            "maintenance:work-order-history", args=[hidden.reference]
        )
        self.assertEqual(self.client.get(hidden_history).status_code, 404)

        self.client.force_login(self.administrator)
        code_response = self.client.get(
            reverse("search"), {"q": self.facility.code}
        )
        self.assertGreaterEqual(
            self.sections(code_response)["facility"]["page"].paginator.count,
            1,
        )


class WorkOrderReportTests(VisibilityTestBase):
    def test_report_requires_login_and_denies_requesters(self):
        url = reverse("work-order-report")
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.requester)
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_report_role_scopes_and_filter_options_are_authorized(self):
        own = self.create_work_order(
            self.approve_request(title="In-scope report issue")
        )
        other = self.create_work_order(
            self.approve_request(
                requester=self.other_requester,
                facility=self.other_facility,
                asset=self.other_asset,
                title="Out-of-scope report issue",
            )
        )
        self.client.force_login(self.coordinator)

        response = self.client.get(reverse("work-order-report"))

        self.assertEqual(response.context["total"], 1)
        self.assertEqual(list(response.context["work_orders"]), [own])
        facility_options = response.context["form"].fields["facility"].queryset
        self.assertTrue(facility_options.filter(pk=self.facility.pk).exists())
        self.assertFalse(facility_options.filter(pk=self.other_facility.pk).exists())
        self.assertNotContains(response, str(other.reference))

        forged = self.client.get(
            reverse("work-order-report"), {"facility": self.other_facility.pk}
        )
        self.assertFalse(forged.context["form"].is_valid())
        self.assertEqual(forged.context["total"], 0)

    def test_technician_report_contains_only_own_assignments_and_no_technician_filter(self):
        own = self.create_work_order(self.approve_request(title="Own technician report"))
        own.assign(self.technician, self.coordinator)
        other = self.create_work_order(
            self.approve_request(title="Other technician report")
        )
        other.assign(self.second_technician, self.coordinator)
        self.client.force_login(self.technician)

        response = self.client.get(reverse("work-order-report"))

        self.assertEqual(response.context["total"], 1)
        self.assertEqual(list(response.context["work_orders"]), [own])
        self.assertNotIn("technician", response.context["form"].fields)
        self.assertNotContains(response, str(other.reference))

    def test_administrator_report_filters_sorts_summarizes_and_is_read_only(self):
        first = self.create_work_order(
            self.approve_request(title="Urgent report issue"),
            priority=WorkOrder.Priority.URGENT,
        )
        now = timezone.now()
        WorkOrder.objects.filter(pk=first.pk).update(
            created_at=now - timedelta(days=2),
            due_at=now - timedelta(days=1),
        )
        first.refresh_from_db()
        self.create_work_order(
            self.approve_request(
                requester=self.other_requester,
                facility=self.other_facility,
                asset=self.other_asset,
                title="Low report issue",
            ),
            priority=WorkOrder.Priority.LOW,
        )
        before = WorkOrder.objects.count()
        self.client.force_login(self.administrator)

        response = self.client.get(
            reverse("work-order-report"),
            {"priority": WorkOrder.Priority.URGENT, "overdue": "yes", "sort": "due_soonest"},
        )

        self.assertEqual(response.context["total"], 1)
        self.assertEqual(response.context["overdue_count"], 1)
        self.assertEqual(list(response.context["work_orders"]), [first])
        self.assertEqual(
            response.context["facility_summary"],
            [
                {
                    "maintenance_request__facility__code": self.facility.code,
                    "maintenance_request__facility__name": self.facility.name,
                    "total": 1,
                }
            ],
        )
        self.assertEqual(WorkOrder.objects.count(), before)

    def test_invalid_date_range_fails_closed(self):
        self.create_work_order()
        self.client.force_login(self.administrator)

        response = self.client.get(
            reverse("work-order-report"),
            {"start_date": "2026-08-27", "end_date": "2026-08-26"},
        )

        self.assertFalse(response.context["form"].is_valid())
        self.assertEqual(response.context["total"], 0)
        self.assertContains(response, "Start date must be on or before end date")

    def test_report_paginates_authorized_rows_and_preserves_filters(self):
        for index in range(26):
            self.create_work_order(
                self.approve_request(title=f"Report pagination {index:02d}"),
                priority=WorkOrder.Priority.HIGH,
            )
        self.client.force_login(self.administrator)

        response = self.client.get(
            reverse("work-order-report"),
            {"priority": WorkOrder.Priority.HIGH, "page": 2},
        )

        self.assertEqual(response.context["total"], 26)
        self.assertEqual(response.context["page_obj"].number, 2)
        self.assertEqual(len(response.context["work_orders"]), 1)
        self.assertIn("priority=high", response.context["querystring"])


class VisibilityNavigationTests(VisibilityTestBase):
    def test_report_navigation_is_removed_from_primary_navigation(self):
        report_url = reverse("work-order-report")
        for user in (self.requester, self.coordinator, self.technician, self.administrator):
            self.client.force_login(user)
            with self.subTest(role=user.software_role):
                self.assertNotContains(self.client.get(reverse("dashboard")), report_url)
