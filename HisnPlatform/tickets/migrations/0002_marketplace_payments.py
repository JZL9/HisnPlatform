import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("tickets", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterField(
            model_name="ticket",
            name="status",
            field=models.CharField(
                choices=[
                    ("requested", "Requested"), ("quoted", "Quoted"), ("paid", "Paid"),
                    ("in_progress", "In progress"), ("resolved", "Awaiting workspace confirmation"),
                    ("closed", "Closed"), ("declined", "Declined"), ("cancelled", "Cancelled"),
                    ("disputed", "Disputed"), ("escalated", "Escalated"), ("refunded", "Refunded"),
                ], default="requested", max_length=12, verbose_name="Status",
            ),
        ),
        migrations.AddField(
            model_name="ticket",
            name="quote_halalas",
            field=models.PositiveIntegerField(
                blank=True, null=True, verbose_name="Quote (halalas)",
                validators=[django.core.validators.MinValueValidator(100), django.core.validators.MaxValueValidator(10000000)],
            ),
        ),
        migrations.AddField(
            model_name="ticket",
            name="dispute_reason",
            field=models.TextField(blank=True, max_length=500, verbose_name="Dispute reason"),
        ),
        migrations.CreateModel(
            name="TicketPayment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("checkout_id", models.UUIDField(unique=True)),
                ("checkout_url", models.URLField(max_length=500)),
                ("provider_payment_id", models.UUIDField(blank=True, null=True, unique=True)),
                ("paid_at", models.DateTimeField(blank=True, null=True)),
                ("ticket", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="payment", to="tickets.ticket")),
            ],
        ),
        migrations.CreateModel(
            name="Payout",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("gross_halalas", models.PositiveIntegerField()),
                ("commission_halalas", models.PositiveIntegerField()),
                ("net_halalas", models.PositiveIntegerField()),
                ("status", models.CharField(default="recorded", editable=False, max_length=12)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("ticket", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="payout", to="tickets.ticket")),
            ],
        ),
        migrations.CreateModel(
            name="Refund",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("amount_halalas", models.PositiveIntegerField()),
                ("reason", models.TextField(max_length=500)),
                ("status", models.CharField(
                    choices=[("pending", "Awaiting platform admin approval"), ("mocked", "Mock refund recorded")],
                    default="pending", max_length=12,
                )),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("requested_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL, related_name="+")),
                ("approved_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL, related_name="+", blank=True)),
                ("ticket", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="refund", to="tickets.ticket")),
            ],
        ),
        migrations.CreateModel(
            name="Rating",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("visibility", models.CharField(choices=[("pending", "Pending"), ("public", "Public"), ("hidden", "Hidden")], default="pending", max_length=7)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("stars", models.PositiveSmallIntegerField(
                    validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(5)],
                    verbose_name="Stars",
                )),
                ("expertise", models.PositiveSmallIntegerField(
                    validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(5)],
                    verbose_name="Expertise",
                )),
                ("communication", models.PositiveSmallIntegerField(
                    validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(5)],
                    verbose_name="Communication",
                )),
                ("timeliness", models.PositiveSmallIntegerField(
                    validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(5)],
                    verbose_name="Timeliness",
                )),
                ("comment", models.TextField(max_length=2000, verbose_name="Comment")),
                ("author", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
                ("ticket", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="rating", to="tickets.ticket")),
            ],
        ),
        migrations.CreateModel(
            name="RatingReply",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("visibility", models.CharField(choices=[("pending", "Pending"), ("public", "Public"), ("hidden", "Hidden")], default="pending", max_length=7)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("body", models.TextField(max_length=2000, verbose_name="Public reply")),
                ("rating", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="reply", to="tickets.rating")),
            ],
        ),
    ]
