import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

import awareness.models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("organizations", "0002_organization_ai_monthly_budget"),
    ]

    operations = [
        migrations.CreateModel(
            name="Campaign",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=150, verbose_name="Campaign name")),
                ("template_code", models.CharField(
                    choices=[
                        ("invoice", "Invoice"), ("password_reset", "Password reset"),
                        ("parcel", "Parcel"), ("ceo_request", "CEO request"),
                    ],
                    max_length=14, verbose_name="Email template",
                )),
                ("language", models.CharField(choices=[("ar", "Arabic"), ("en", "English")],
                                              max_length=2, verbose_name="Language")),
                ("difficulty", models.CharField(choices=[("easy", "Easy"), ("medium", "Medium"), ("hard", "Hard")],
                                                max_length=6, verbose_name="Difficulty")),
                ("scheduled_at", models.DateTimeField(blank=True, null=True, verbose_name="Scheduled send time")),
                ("status", models.CharField(
                    choices=[
                        ("draft", "Draft"), ("scheduled", "Scheduled"), ("sending", "Sending"),
                        ("done", "Done"), ("cancelled", "Cancelled"),
                    ],
                    default="draft", max_length=9,
                )),
                ("acknowledged", models.BooleanField(
                    default=False, verbose_name="Employees have been informed according to company policy",
                )),
                ("acknowledged_at", models.DateTimeField(blank=True, null=True)),
                ("created_by", models.ForeignKey(
                    null=True, on_delete=django.db.models.deletion.SET_NULL,
                    related_name="+", to=settings.AUTH_USER_MODEL,
                )),
                ("organization", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="awareness_campaigns", to="organizations.organization",
                )),
            ],
            options={"ordering": ["-pk"]},
        ),
        migrations.CreateModel(
            name="Target",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("email", models.EmailField(max_length=254)),
                ("name", models.CharField(blank=True, max_length=150)),
                ("department", models.CharField(blank=True, max_length=150)),
                ("token", models.CharField(default=awareness.models.tracking_token, editable=False,
                                           max_length=32, unique=True)),
                ("delivered_at", models.DateTimeField(blank=True, null=True)),
                ("opened_at", models.DateTimeField(blank=True, null=True)),
                ("clicked_at", models.DateTimeField(blank=True, null=True)),
                ("reported_at", models.DateTimeField(blank=True, null=True)),
                ("campaign", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE, related_name="targets", to="awareness.campaign",
                )),
            ],
            options={
                "ordering": ["email"],
                "constraints": [
                    models.UniqueConstraint(fields=("campaign", "email"), name="awareness_unique_target_email"),
                ],
            },
        ),
    ]
