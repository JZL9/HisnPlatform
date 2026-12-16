import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [("organizations", "0001_initial")]

    operations = [
        migrations.CreateModel(
            name="Breach",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=255)),
                ("breach_date", models.DateField()),
                ("first_seen", models.DateTimeField(auto_now_add=True)),
                ("handled_at", models.DateTimeField(blank=True, null=True)),
                ("organization", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="breaches", to="organizations.organization",
                )),
            ],
            options={
                "ordering": ["-breach_date", "name"],
                "constraints": [models.UniqueConstraint(
                    fields=("organization", "name"), name="unique_breach_per_organization",
                )],
            },
        ),
        migrations.CreateModel(
            name="BreachExposure",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("email", models.EmailField(max_length=254)),
                ("data_classes", models.JSONField(blank=True, default=list)),
                ("breach", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE, related_name="exposures", to="breaches.breach",
                )),
            ],
            options={
                "ordering": ["email"],
                "constraints": [models.UniqueConstraint(fields=("breach", "email"), name="unique_email_per_breach")],
            },
        ),
    ]
