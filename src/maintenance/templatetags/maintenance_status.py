from django import template
from facilities.presentation import equipment_name

from maintenance.status_guide import STAGES, issue_progress

register = template.Library()


@register.inclusion_tag("maintenance/status_summary.html")
def status_summary(record):
    state, order = issue_progress(record)
    return {"state": state, "order": order}


@register.inclusion_tag("maintenance/workflow.html")
def workflow(record=None):
    state, order = issue_progress(record) if record else (None, None)
    return {"stages": STAGES, "state": state, "order": order}


register.filter("equipment_name", equipment_name)
