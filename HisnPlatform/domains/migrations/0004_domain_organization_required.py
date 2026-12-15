import django.db.models.deletion
from django.db import migrations, models


def assign_workspaces(apps, schema_editor):
    Domain = apps.get_model("domains", "Domain")
    Organization = apps.get_model("organizations", "Organization")
    Membership = apps.get_model("organizations", "Membership")
    for domain in Domain.objects.filter(organization__isnull=True):
        owner = domain.owner
        if owner is None:
            domain.delete()
            continue
        membership = Membership.objects.filter(user=owner, role="owner").order_by("pk").first()
        if membership is None:
            organization = Organization.objects.create(
                name=(owner.get_full_name() if hasattr(owner, "get_full_name") else "") or owner.username,
                created_by=owner,
            )
            Membership.objects.create(organization=organization, user=owner, role="owner")
        else:
            organization = membership.organization
        if Domain.objects.filter(organization=organization, name=domain.name).exists():
            domain.delete()
            continue
        domain.organization = organization
        domain.verification_checked_at = domain.verified_at
        domain.save(update_fields=["organization", "verification_checked_at"])


class Migration(migrations.Migration):

    dependencies = [
        ("domains", "0003_observation_connection_observation_domain_and_more"),
        ("organizations", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(assign_workspaces, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="domain",
            name="organization",
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="domains", to="organizations.organization"),
        ),
    ]
