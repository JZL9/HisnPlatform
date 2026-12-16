import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("consultants", "0001_initial"),
        ("findings", "0001_initial"),
        ("organizations", "0002_organization_ai_monthly_budget"),
        ("staff", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Ticket",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=160, verbose_name="Title")),
                ("status", models.CharField(
                    choices=[
                        ("requested", "Requested"), ("in_progress", "In progress"),
                        ("resolved", "Awaiting workspace confirmation"), ("closed", "Closed"), ("declined", "Declined"),
                    ],
                    default="requested", max_length=12, verbose_name="Status",
                )),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("waiting_since", models.DateTimeField(default=django.utils.timezone.now)),
                ("waiting_for_consultant", models.BooleanField(default=True)),
                ("stuck_reason", models.CharField(
                    blank=True, choices=[
                        ("consultant", "The consultant reply deadline passed."),
                        ("company", "The workspace reply deadline passed."),
                        ("confirmation", "The workspace confirmation deadline passed."),
                    ], max_length=12,
                )),
                ("consultant", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="consultants.consultantprofile")),
                ("finding", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to="findings.finding")),
                ("opened_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to="organizations.organization")),
                ("support_item", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to="staff.queueitem")),
            ],
            options={
                "ordering": ["-updated_at", "-pk"],
                "indexes": [models.Index(fields=["status", "waiting_since"], name="ticket_stalled_idx")],
            },
        ),
        migrations.CreateModel(
            name="TicketMessage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("by_consultant", models.BooleanField()),
                ("body", models.TextField(max_length=5000, verbose_name="Message")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("author", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
                ("ticket", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="messages", to="tickets.ticket")),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
    ]
