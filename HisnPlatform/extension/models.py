import hashlib
import secrets

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

KEY_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def hash_secret(value):
    return hashlib.sha256(value.strip().upper().encode()).hexdigest()


def new_key():
    body = "".join(secrets.choice(KEY_ALPHABET) for _ in range(20))
    return "HISN-" + "-".join(body[i:i + 5] for i in range(0, 20, 5))


class ExtensionKey(models.Model):
    """One activation key per workspace. Stored hashed for lookup and encrypted so owners can see it again."""

    organization = models.OneToOneField("organizations.Organization", on_delete=models.CASCADE,
                                        related_name="extension_key")
    key_hash = models.CharField(max_length=64, unique=True)
    encrypted_key = models.TextField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    def plain(self):
        from integrations.crypto import decrypt

        return decrypt(self.encrypted_key)["key"]


class WarningSettings(models.Model):
    """How Site Guard's warning looks and behaves for one workspace. Used only on the Business plan."""

    organization = models.OneToOneField("organizations.Organization", on_delete=models.CASCADE,
                                        related_name="extension_warning")
    accent_color = models.CharField(_("Accent colour"), max_length=7, blank=True)
    message = models.CharField(_("Message on the warning"), max_length=280, blank=True)
    report_contact = models.CharField(_("Report to IT"), max_length=254, blank=True)
    block_dangerous = models.BooleanField(_("Block dangerous sites"), default=False)
    trusted_sites = models.TextField(_("Trusted sites"), blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    def trusted_hosts(self):
        return self.trusted_sites.split()


class ExtensionDevice(models.Model):
    """A browser where the extension was activated. Holds a token (hashed) that expires with the subscription."""

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE,
                                     related_name="extension_devices")
    device_id = models.CharField(max_length=64)
    label = models.CharField(_("Device name"), max_length=120, blank=True)
    token_hash = models.CharField(max_length=64, unique=True)
    activated_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    checks_today = models.PositiveIntegerField(default=0)
    checks_day = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["activated_at", "pk"]
        constraints = [models.UniqueConstraint(fields=["organization", "device_id"], condition=models.Q(revoked_at=None),
                                               name="one_active_extension_device")]
