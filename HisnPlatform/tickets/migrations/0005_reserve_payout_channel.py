from django.db import migrations, models


def recover_automatic_payouts(apps, schema_editor):
    Payout = apps.get_model("tickets", "Payout")
    Job = apps.get_model("core", "Job")
    using = schema_editor.connection.alias
    payouts = Payout.objects.using(using).filter(status="recorded", transfer_id__isnull=False)
    for pk, organization_id in payouts.values_list("pk", "ticket__organization_id").iterator():
        # Status and error text left over from an earlier transfer would read as news about this one.
        payouts.filter(pk=pk).update(status="sending", transfer_status="", transfer_error="")
        if not Job.objects.using(using).filter(dedupe_key=f"payout-send:{pk}", status__in=["queued", "running"]).exists():
            Job.objects.using(using).create(
                kind="consultant_payout_check", organization_id=organization_id,
                payload={"payout": pk}, dedupe_key=f"payout-check:{pk}:migration",
            )


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0003_ai_request_platform_purposes"),
        ("tickets", "0004_automatic_payouts"),
    ]
    operations = [
        migrations.AddField(
            model_name="payout",
            name="manual_exported_at",
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
        migrations.RunPython(recover_automatic_payouts, migrations.RunPython.noop),
    ]
