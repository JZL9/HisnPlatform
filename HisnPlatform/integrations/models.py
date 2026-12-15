from datetime import timedelta

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class ProviderConnection(models.Model):
    class Provider(models.TextChoices):
        MICROSOFT365 = "microsoft365", _("Microsoft 365")
        CLOUDFLARE = "cloudflare", _("Cloudflare")

    class Mode(models.TextChoices):
        LIVE = "live", _("Live")
        FIXTURE = "fixture", _("Sample data")

    class Status(models.TextChoices):
        PENDING = "pending", _("Waiting for consent")
        CONNECTED = "connected", _("Connected")
        CONSENT_DENIED = "consent_denied", _("Consent denied")
        UNAVAILABLE = "unavailable", _("Unavailable")
        REVOKED = "revoked", _("Disconnected")

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="connections")
    provider = models.CharField(max_length=20, choices=Provider.choices)
    mode = models.CharField(max_length=10, choices=Mode.choices, default=Mode.LIVE)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    domain = models.ForeignKey("domains.Domain", null=True, blank=True, on_delete=models.SET_NULL, related_name="connections")
    external_id = models.CharField(max_length=64, blank=True)
    external_name = models.CharField(max_length=253, blank=True)
    encrypted_credentials = models.TextField(blank=True)
    fixture_state = models.CharField(max_length=20, blank=True)
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    last_success_at = models.DateTimeField(null=True, blank=True)
    last_error_code = models.CharField(max_length=40, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["provider"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "provider"],
                condition=~Q(status="revoked"),
                name="one_active_connection_per_provider",
            ),
        ]

    def __str__(self):
        return f"{self.get_provider_display()} for {self.organization}"

    @property
    def is_active(self):
        return self.status == self.Status.CONNECTED

    @property
    def is_stale(self):
        if self.status != self.Status.CONNECTED:
            return False
        if self.last_success_at is None:
            return True
        return self.last_success_at < timezone.now() - timedelta(hours=settings.PROVIDER_STALE_HOURS)

    @property
    def asset_label(self):
        label = self.get_provider_display()
        return f"{label}: {self.external_name}" if self.external_name else str(label)

    @property
    def latest_snapshot(self):
        return self.snapshots.first()


class ProviderSnapshot(models.Model):
    connection = models.ForeignKey(ProviderConnection, on_delete=models.CASCADE, related_name="snapshots")
    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="+")
    source = models.CharField(max_length=10)
    settings_data = models.JSONField(default=dict)
    score = models.JSONField(default=dict, blank=True)
    fetched_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-fetched_at"]
