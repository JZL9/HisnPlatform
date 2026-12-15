import hashlib
import re
import time

from django.conf import settings
from django.contrib.auth.models import Group
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ImproperlyConfigured
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django_otp.models import Device, ThrottlingMixin
from django_otp.oath import TOTP

from integrations import crypto


class StaffGroup(models.TextChoices):
    PLATFORM_ADMIN = "platform_admin", _("Platform Admin")
    CONSULTANT_VERIFICATION = "consultant_verification", _("Consultant verification")
    CUSTOMER_SERVICE = "customer_service", _("Customer service")
    MODERATION = "moderation", _("Moderation")


QUEUE_GROUPS = (StaffGroup.CONSULTANT_VERIFICATION, StaffGroup.CUSTOMER_SERVICE, StaffGroup.MODERATION)


class Level(models.TextChoices):
    LEAD = "lead", _("Team Lead")
    AGENT = "agent", _("Agent")


def hash_token(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


class StaffProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="staff_profile")
    display_name = models.CharField(_("name"), max_length=120)
    invited_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    activated_at = models.DateTimeField(default=timezone.now)
    deactivated_at = models.DateTimeField(null=True, blank=True)
    deactivated_reason = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["display_name"]
        permissions = [
            ("manage_staff", "Can invite, change and deactivate staff"),
            ("change_platform_settings", "Can change platform settings"),
            ("view_staff_audit", "Can view the staff audit log"),
            ("work_consultant_verification", "Can work the consultant verification queue"),
            ("work_customer_service", "Can work the customer service queue"),
            ("work_moderation", "Can work the moderation queue"),
        ]

    def __str__(self):
        return self.display_name

    @property
    def is_active(self):
        return self.deactivated_at is None and self.user.is_active


class StaffMembership(models.Model):
    profile = models.ForeignKey(StaffProfile, on_delete=models.CASCADE, related_name="memberships")
    group = models.ForeignKey(Group, on_delete=models.PROTECT, related_name="+")
    level = models.CharField(max_length=10, choices=Level.choices, default=Level.AGENT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["profile", "group"], name="unique_staff_group")]

    @property
    def group_label(self):
        return dict(StaffGroup.choices).get(self.group.name, self.group.name)

    def __str__(self):
        return f"{self.profile} · {self.group.name} · {self.level}"


class StaffInvitation(models.Model):
    email = models.EmailField(_("email address"))
    group = models.ForeignKey(Group, on_delete=models.PROTECT, related_name="+")
    level = models.CharField(max_length=10, choices=Level.choices, default=Level.AGENT)
    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    invited_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    accepted_user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                      related_name="+")

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["email"], condition=Q(accepted_at__isnull=True, revoked_at__isnull=True),
                name="unique_open_staff_invitation",
            ),
        ]

    @property
    def is_open(self):
        return self.accepted_at is None and self.revoked_at is None and self.expires_at > timezone.now()

    @property
    def group_label(self):
        return dict(StaffGroup.choices).get(self.group.name, self.group.name)


TOKEN_PATTERN = re.compile(r"^[0-9]{6}$")


class StaffTOTPDevice(ThrottlingMixin, Device):
    """TOTP device whose secret is stored encrypted (ASVS V6), unlike django-otp's TOTPDevice."""

    encrypted_key = models.TextField(editable=False)
    step = models.PositiveSmallIntegerField(default=30)
    digits = models.PositiveSmallIntegerField(default=6)
    tolerance = models.PositiveSmallIntegerField(default=1)
    drift = models.SmallIntegerField(default=0)
    last_t = models.BigIntegerField(default=-1)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta(Device.Meta):
        verbose_name = "staff TOTP device"

    @staticmethod
    def seal(key_hex):
        if not crypto.is_configured():
            raise ImproperlyConfigured("CREDENTIALS_ENCRYPTION_KEY is required for staff two-factor authentication")
        return crypto.encrypt({"totp": key_hex})

    @property
    def bin_key(self):
        return bytes.fromhex(crypto.decrypt(self.encrypted_key)["totp"])

    def get_throttle_factor(self):
        return getattr(settings, "OTP_TOTP_THROTTLE_FACTOR", 1)

    def verify_token(self, token):
        token = (token or "").strip()
        if not TOKEN_PATTERN.match(token):
            self.throttle_increment(commit=True)
            return False
        with transaction.atomic():
            device = type(self).objects.select_for_update().get(pk=self.pk)
            allowed, _ = device.verify_is_allowed()
            if not allowed:
                return False
            totp = TOTP(device.bin_key, device.step, 0, device.digits, device.drift)
            totp.time = time.time()
            # Accept only time steps after the last one used: a code works once (RFC 6238 §5.2).
            verified = totp.verify(int(token), device.tolerance, device.last_t + 1)
            if verified:
                device.last_t = totp.t()
                device.drift = totp.drift
                device.throttle_reset(commit=False)
                device.save()
            else:
                device.throttle_increment(commit=True)
        self.refresh_from_db()
        return verified


class RecoveryCode(models.Model):
    """Single-use recovery code. Codes carry ≥112 bits of entropy, so a SHA-256 hash is enough (ASVS 6.5.2)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="recovery_codes")
    code_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    used_at = models.DateTimeField(null=True, blank=True)


class StaffAuditEvent(models.Model):
    """Append-only record of every staff action that matters."""

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+")
    action = models.CharField(max_length=60)
    target_type = models.CharField(max_length=60, blank=True)
    target_id = models.CharField(max_length=40, blank=True)
    organization = models.ForeignKey("organizations.Organization", null=True, blank=True,
                                     on_delete=models.SET_NULL, related_name="+")
    before = models.JSONField(default=dict, blank=True)
    after = models.JSONField(default=dict, blank=True)
    reason = models.CharField(max_length=500, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["actor", "-created_at"]), models.Index(fields=["target_type", "target_id"])]

    def __str__(self):
        return f"{self.action} {self.target_type}:{self.target_id}"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise PermissionError("Staff audit events cannot be changed")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("Staff audit events cannot be deleted")


class QueueItem(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", _("Open")
        CLAIMED = "claimed", _("In progress")
        WAITING = "waiting", _("Waiting")
        DONE = "done", _("Done")

    ACTIVE = (Status.OPEN, Status.CLAIMED, Status.WAITING)

    queue = models.CharField(max_length=30, choices=[(g.value, g.label) for g in QUEUE_GROUPS])
    kind = models.CharField(max_length=40)
    content_type = models.ForeignKey(ContentType, null=True, blank=True, on_delete=models.SET_NULL)
    object_id = models.CharField(max_length=40, blank=True)
    subject = GenericForeignKey("content_type", "object_id")
    organization = models.ForeignKey("organizations.Organization", null=True, blank=True,
                                     on_delete=models.CASCADE, related_name="+")
    title = models.CharField(max_length=200)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    assignee = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="+")
    priority = models.PositiveSmallIntegerField(default=1)
    due_at = models.DateTimeField(null=True, blank=True)
    outcome = models.CharField(max_length=60, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at", "pk"]
        indexes = [models.Index(fields=["queue", "status", "created_at"])]

    def __str__(self):
        return self.title

    @property
    def sla_breached(self):
        return self.status in self.ACTIVE and self.due_at is not None and self.due_at < timezone.now()


class QueueNote(models.Model):
    item = models.ForeignKey(QueueItem, on_delete=models.CASCADE, related_name="notes")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    body = models.CharField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]


class PlatformSetting(models.Model):
    key = models.CharField(max_length=60, unique=True)
    value = models.JSONField()
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.key
