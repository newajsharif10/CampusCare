from django.db import migrations


def migrate_v06_resolution_attempts(apps, schema_editor):
    WorkOrder = apps.get_model("maintenance", "WorkOrder")
    ResolutionAttempt = apps.get_model("maintenance", "WorkOrderResolutionAttempt")
    ResolutionEvidence = apps.get_model("maintenance", "WorkOrderResolutionEvidence")

    work_orders = WorkOrder.objects.exclude(resolution_summary="").filter(
        resolution_submitted_by__isnull=False,
        resolution_submitted_at__isnull=False,
    )
    for work_order in work_orders.iterator():
        attempt, _ = ResolutionAttempt.objects.get_or_create(
            work_order_id=work_order.pk,
            attempt_number=1,
            defaults={
                "diagnosis_snapshot": work_order.diagnosis,
                "repair_action_snapshot": work_order.repair_action,
                "materials_used_snapshot": work_order.materials_used_note,
                "resolution_summary": work_order.resolution_summary,
                "submitted_by_id": work_order.resolution_submitted_by_id,
                "submitted_at": work_order.resolution_submitted_at,
            },
        )
        ResolutionEvidence.objects.filter(
            work_order_id=work_order.pk,
            resolution_attempt__isnull=True,
        ).update(resolution_attempt_id=attempt.pk)

    if ResolutionEvidence.objects.filter(resolution_attempt__isnull=True).exists():
        raise RuntimeError(
            "Cannot migrate v0.6 evidence without complete authoritative resolution data."
        )


def reverse_v06_resolution_attempts(apps, schema_editor):
    ResolutionAttempt = apps.get_model("maintenance", "WorkOrderResolutionAttempt")
    ResolutionEvidence = apps.get_model("maintenance", "WorkOrderResolutionEvidence")

    for evidence in ResolutionEvidence.objects.select_related(
        "resolution_attempt"
    ).iterator():
        evidence.work_order_id = evidence.resolution_attempt.work_order_id
        evidence.resolution_attempt_id = None
        evidence.save(update_fields=("work_order", "resolution_attempt"))
    ResolutionAttempt.objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [
        ("maintenance", "0005_preventivemaintenancecompletion_and_more"),
    ]

    operations = [
        migrations.RunPython(
            migrate_v06_resolution_attempts,
            reverse_v06_resolution_attempts,
        ),
    ]
