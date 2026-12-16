import secrets

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


def tracking_token():
    return secrets.token_urlsafe(24)


class Campaign(models.Model):
    class Template(models.TextChoices):
        INVOICE = "invoice", _("Invoice")
        PASSWORD_RESET = "password_reset", _("Password reset")
        PARCEL = "parcel", _("Parcel")
        CEO_REQUEST = "ceo_request", _("CEO request")

    class Language(models.TextChoices):
        ARABIC = "ar", _("Arabic")
        ENGLISH = "en", _("English")

    class Difficulty(models.TextChoices):
        EASY = "easy", _("Easy")
        MEDIUM = "medium", _("Medium")
        HARD = "hard", _("Hard")

    class Status(models.TextChoices):
        DRAFT = "draft", _("Draft")
        SCHEDULED = "scheduled", _("Scheduled")
        SENDING = "sending", _("Sending")
        DONE = "done", _("Done")
        CANCELLED = "cancelled", _("Cancelled")

    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE, related_name="awareness_campaigns",
    )
    name = models.CharField(_("Campaign name"), max_length=150)
    template_code = models.CharField(_("Email template"), max_length=14, choices=Template.choices)
    language = models.CharField(_("Language"), max_length=2, choices=Language.choices)
    difficulty = models.CharField(_("Difficulty"), max_length=6, choices=Difficulty.choices)
    scheduled_at = models.DateTimeField(_("Scheduled send time"), null=True, blank=True)
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.DRAFT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    acknowledged = models.BooleanField(_("Employees have been informed according to company policy"), default=False)
    acknowledged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-pk"]

    def __str__(self):
        return self.name


class Target(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="targets")
    email = models.EmailField()
    name = models.CharField(max_length=150, blank=True)
    department = models.CharField(max_length=150, blank=True)
    token = models.CharField(max_length=32, unique=True, editable=False, default=tracking_token)
    delivered_at = models.DateTimeField(null=True, blank=True)
    opened_at = models.DateTimeField(null=True, blank=True)
    clicked_at = models.DateTimeField(null=True, blank=True)
    reported_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["email"]
        constraints = [
            models.UniqueConstraint(fields=["campaign", "email"], name="awareness_unique_target_email"),
        ]
