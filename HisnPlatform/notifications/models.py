from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class Notification(models.Model):
    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE, related_name="notifications"
    )
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=30)
    severity = models.CharField(max_length=10, default="info")
    params = models.JSONField(default=dict, blank=True)
    url = models.CharField(max_length=200, blank=True)
    dedupe_key = models.CharField(max_length=160)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["recipient", "dedupe_key"], name="unique_notification_per_recipient"),
        ]
        indexes = [models.Index(fields=["recipient", "organization", "read_at"])]

    @property
    def message(self):
        from .messages import render_message

        return render_message(self.kind, self.params)


class Delivery(models.Model):
    class Channel(models.TextChoices):
        EMAIL = "email", _("Email")
        TELEGRAM = "telegram", _("Telegram")

    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        SENT = "sent", _("Sent")
        FAILED = "failed", _("Failed")
        SKIPPED = "skipped", _("Skipped")

    notification = models.ForeignKey(Notification, on_delete=models.CASCADE, related_name="deliveries")
    channel = models.CharField(max_length=10, choices=Channel.choices)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    reason = models.CharField(max_length=60, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["notification", "channel"], name="unique_delivery_per_channel"),
        ]


class NotificationPreference(models.Model):
    membership = models.OneToOneField(
        "organizations.Membership", on_delete=models.CASCADE, related_name="notification_preference"
    )
    email_enabled = models.BooleanField(_("email alerts"), default=True)
    expiry_reminder_days = models.PositiveSmallIntegerField(_("remind me this many days before expiry"), default=30)
    telegram_enabled = models.BooleanField(_("Telegram alerts"), default=False)
    telegram_chat_id = models.CharField(_("Telegram chat ID"), max_length=32, blank=True)
    telegram_code = models.CharField(max_length=8, blank=True)
    telegram_code_expires_at = models.DateTimeField(null=True, blank=True)
    telegram_verified_at = models.DateTimeField(null=True, blank=True)
    weekly_summary = models.BooleanField(_("weekly summary email"), default=True)
    weekly_summary_sent_at = models.DateTimeField(null=True, blank=True)

    @property
    def telegram_ready(self):
        return self.telegram_enabled and bool(self.telegram_chat_id) and self.telegram_verified_at is not None
