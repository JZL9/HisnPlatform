from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _


class Mode(models.TextChoices):
    MONITOR = "monitor", _("Monitor")
    FLAG = "flag", _("Flag")
    QUARANTINE = "quarantine", _("Quarantine")
    BLOCK = "block", _("Block")


# Access level each mode needs. Monitor only reads; every other mode changes the mailbox.
READ = "read"
WRITE = "write"
ACCESS_FOR_MODE = {Mode.MONITOR: READ, Mode.FLAG: WRITE, Mode.QUARANTINE: WRITE, Mode.BLOCK: WRITE}

DEFAULT_THRESHOLDS = {"flag": 50, "quarantine": 80, "block": 95}


class MailConnection(models.Model):
    class Provider(models.TextChoices):
        MICROSOFT365 = "microsoft365", _("Microsoft 365")
        GOOGLE = "google", _("Google Workspace")
        FIXTURE = "fixture", _("Sample mailbox")

    class Status(models.TextChoices):
        PENDING = "pending", _("Waiting for consent")
        CONNECTED = "connected", _("Connected")
        UNAVAILABLE = "unavailable", _("Unavailable")
        REVOKED = "revoked", _("Disconnected")

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE,
                                     related_name="mail_connections")
    provider = models.CharField(max_length=20, choices=Provider.choices)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    mode = models.CharField(max_length=12, choices=Mode.choices, default=Mode.MONITOR)
    granted_access = models.CharField(max_length=10, blank=True)
    pending_mode = models.CharField(max_length=12, choices=Mode.choices, blank=True)
    tenant = models.CharField(max_length=255, blank=True)
    encrypted_credentials = models.TextField(blank=True)
    thresholds = models.JSONField(default=dict, blank=True)
    covered_mailboxes = models.JSONField(default=list, blank=True)
    alert_emails = models.JSONField(default=list, blank=True)
    deep_ai = models.BooleanField(_("deep AI analysis"), default=False)
    cursor = models.CharField(max_length=255, blank=True)
    last_polled_at = models.DateTimeField(null=True, blank=True)
    last_error_code = models.CharField(max_length=40, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization"], condition=~Q(status="revoked"),
                                               name="one_active_mail_connection")]

    def __str__(self):
        return f"{self.get_provider_display()} for {self.organization}"

    def threshold(self, action):
        return int((self.thresholds or {}).get(action, DEFAULT_THRESHOLDS[action]))

    @property
    def can_write(self):
        return self.granted_access == WRITE

    @property
    def effective_mode(self):
        """A mode that needs more access than was granted falls back to Monitor."""
        return self.mode if ACCESS_FOR_MODE[self.mode] == READ or self.can_write else Mode.MONITOR


class SenderRule(models.Model):
    class Kind(models.TextChoices):
        ALLOW = "allow", _("Allowed")
        BLOCK = "block", _("Blocked")
        LEARNED = "learned", _("Learned from a release")

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE,
                                     related_name="sender_rules")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    value = models.CharField(_("address or domain"), max_length=254)
    added_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "kind", "value"], name="unique_sender_rule")]

    def __str__(self):
        return f"{self.kind}: {self.value}"


class SeenSender(models.Model):
    """Addresses already seen per workspace, for the first-time sender signal."""

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="+")
    address = models.CharField(max_length=254)
    first_seen_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "address"], name="unique_seen_sender")]


class Detection(models.Model):
    """One scored message. Never holds the message body."""

    class Verdict(models.TextChoices):
        CLEAN = "clean", _("Clean")
        SUSPICIOUS = "suspicious", _("Suspicious")
        PHISHING = "phishing", _("Phishing")
        BEC = "bec", _("Business email compromise")

    class Action(models.TextChoices):
        NONE = "none", _("No action")
        FLAGGED = "flagged", _("Flagged")
        QUARANTINED = "quarantined", _("Quarantined")
        BLOCKED = "blocked", _("Moved to deleted items")
        RELEASED = "released", _("Released")

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE,
                                     related_name="mail_detections")
    connection = models.ForeignKey(MailConnection, on_delete=models.CASCADE, related_name="detections")
    message_id = models.CharField(max_length=255)
    internet_message_id = models.CharField(max_length=255, blank=True)
    mailbox = models.CharField(max_length=254)
    sender = models.CharField(max_length=254)
    sender_domain = models.CharField(max_length=253, blank=True)
    subject = models.CharField(max_length=200, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)
    verdict = models.CharField(max_length=12, choices=Verdict.choices)
    confidence = models.PositiveSmallIntegerField(default=0)
    reasons = models.JSONField(default=list)
    ai_used = models.BooleanField(default=False)
    action = models.CharField(max_length=12, choices=Action.choices, default=Action.NONE)
    action_error = models.CharField(max_length=40, blank=True)
    released_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    released_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["connection", "message_id"], name="unique_detection_message")]
        indexes = [models.Index(fields=["organization", "-created_at"])]

    def __str__(self):
        return f"{self.verdict} {self.sender}"


class ReportAddress(models.Model):
    """Each workspace's private forwarding address for reporting suspicious mail (F2c)."""

    organization = models.OneToOneField("organizations.Organization", on_delete=models.CASCADE,
                                        related_name="phish_report_address")
    token = models.CharField(max_length=40, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def address(self):
        return f"report+{self.token}@{settings.MAILGUARD_REPORT_DOMAIN}"


class PhishReport(models.Model):
    """A message an employee forwarded. Analyzed in memory; only metadata is kept."""

    class Status(models.TextChoices):
        RECEIVED = "received", _("Waiting for review")
        CONFIRMED = "confirmed", _("Confirmed phishing")
        DISMISSED = "dismissed", _("Not phishing")

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE,
                                     related_name="phish_reports")
    review_case = models.OneToOneField("reviews.ReviewCase", null=True, blank=True, on_delete=models.SET_NULL,
                                       related_name="phish_report")
    reporter = models.EmailField(max_length=254)
    sender = models.CharField(max_length=254, blank=True)
    sender_domain = models.CharField(max_length=253, blank=True)
    subject = models.CharField(max_length=200, blank=True)
    internet_message_id = models.CharField(max_length=255, blank=True)
    verdict = models.CharField(max_length=12, choices=Detection.Verdict.choices)
    confidence = models.PositiveSmallIntegerField(default=0)
    reasons = models.JSONField(default=list)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.RECEIVED)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)
    copies_found = models.PositiveIntegerField(default=0)
    copies_quarantined = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["organization", "-created_at"])]
