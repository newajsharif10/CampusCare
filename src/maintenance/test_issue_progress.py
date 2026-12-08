from django.test import SimpleTestCase

from .models import MaintenanceRequest, WorkOrder
from .status_guide import STAGES, STATES, issue_progress


class IssueProgressTests(SimpleTestCase):
    def test_all_model_states_have_explicit_presentation(self):
        self.assertEqual(set(STATES), set(MaintenanceRequest.Status.values + WorkOrder.Status.values))
        self.assertEqual(STAGES, ("Pending", "Assigned", "In Progress", "Needs Verification", "Closed"))
        for status, exception in (("submitted", ""), ("under_review", "Under Review"),
                                  ("approved", "Awaiting assignment"), ("rejected", "Rejected")):
            issue = MaintenanceRequest(status=status)
            state, order = issue_progress(issue)
            self.assertIsNone(order)
            self.assertEqual((state.index, state.exception), (0, exception))

    def test_linked_repair_drives_both_detail_pages(self):
        for status, index, exception in (("open", 0, "Awaiting assignment"), ("assigned", 1, ""),
                ("in_progress", 2, ""), ("on_hold", 2, "On Hold"), ("reopened", 2, "Reopened"),
                ("verification_pending", 3, ""), ("closed", 4, "")):
            issue = MaintenanceRequest(status="approved")
            job = WorkOrder(maintenance_request=issue, status=status)
            state, linked = issue_progress(issue)
            self.assertIs(linked, job)
            self.assertEqual(issue_progress(job), (state, job))
            self.assertEqual((state.index, state.exception), (index, exception))
