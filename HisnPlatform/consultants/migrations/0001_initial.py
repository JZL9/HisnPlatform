import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ConsultantProfile",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("display_name", models.CharField(max_length=120, verbose_name="Display name")),
                ("bio", models.TextField(max_length=5000, verbose_name="Bio")),
                ("bio_ar", models.TextField(blank=True, max_length=5000, verbose_name="Arabic bio")),
                ("specialties", models.CharField(max_length=400, verbose_name="Specialties")),
                ("languages", models.CharField(max_length=200, verbose_name="Languages")),
                ("years_experience", models.PositiveSmallIntegerField(
                    validators=[django.core.validators.MaxValueValidator(80)], verbose_name="Years of experience",
                )),
                ("certifications", models.TextField(blank=True, max_length=5000, verbose_name="Certifications")),
                ("portfolio", models.TextField(blank=True, max_length=5000, verbose_name="Portfolio")),
                ("portfolio_url", models.URLField(blank=True, verbose_name="Portfolio link")),
                ("website_url", models.URLField(blank=True, verbose_name="Website or GitHub link")),
                ("availability", models.CharField(max_length=200, verbose_name="Availability")),
                ("status", models.CharField(
                    choices=[("draft", "Draft"), ("pending", "In review"), ("verified", "Verified"), ("rejected", "Rejected")],
                    db_index=True, default="draft", max_length=10, verbose_name="Verification status",
                )),
                ("decision_reason", models.CharField(blank=True, max_length=500, verbose_name="Verification reason")),
                ("rating_average", models.DecimalField(
                    decimal_places=2, default=0, max_digits=3,
                    validators=[django.core.validators.MinValueValidator(0), django.core.validators.MaxValueValidator(5)],
                    verbose_name="Average rating",
                )),
                ("rating_count", models.PositiveIntegerField(default=0, verbose_name="Rating count")),
                ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
            ],
        ),
    ]
