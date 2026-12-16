from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.utils.translation import gettext_lazy as _

CATEGORIES = (
    ("insult", _("Insult or harassment")),
    ("hate", _("Hate")),
    ("sexual", _("Sexual content")),
    ("spam", _("Spam or ads")),
    ("personal_data", _("Personal data")),
    ("off_platform_payment", _("Payment outside HISN")),
)


class ModerationCase(models.Model):
    """One piece of user content under moderation (F4b)."""

    class Status(models.TextChoices):
        PUBLISHED = "published", _("Published")
        HELD = "held", _("Held for review")
        HIDDEN = "hidden", _("Hidden")
        DELETED = "deleted", _("Deleted")

    class Origin(models.TextChoices):
        SUBMITTED = "submitted", _("Pre-screened before publishing")
        REPORTED = "reported", _("Reported by a user")

    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.CharField(max_length=40)
    subject = GenericForeignKey("content_type", "object_id")
    kind = models.CharField(max_length=30)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    text = models.TextField(blank=True)
    origin = models.CharField(max_length=10, choices=Origin.choices, default=Origin.SUBMITTED)
    report_reason = models.CharField(max_length=500, blank=True)
    reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.HELD)
    ai_action = models.CharField(max_length=10, blank=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    decision = models.CharField(max_length=10, blank=True)
    decision_reason = models.CharField(max_length=500, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["content_type", "object_id"])]

    def __str__(self):
        return f"{self.kind} {self.object_id}"

    @property
    def is_public(self):
        return self.status == self.Status.PUBLISHED

    @property
    def can_appeal(self):
        return self.status in (self.Status.HIDDEN, self.Status.DELETED) and not hasattr(self, "appeal")

    @property
    def ai_agrees(self):
        """Whether the AI's first action matches the moderator's decision (None until decided)."""
        if not self.decision or self.ai_action not in ("publish", "hide"):
            return None
        return (self.ai_action == "publish") == (self.decision == "publish")


class AIVerdict(models.Model):
    case = models.ForeignKey(ModerationCase, on_delete=models.CASCADE, related_name="verdicts")
    categories = models.JSONField(default=list)
    score = models.FloatField(default=0)
    action = models.CharField(max_length=10)
    source = models.CharField(max_length=10)
    error_code = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Appeal(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", _("Open")
        UPHELD = "upheld", _("Decision kept")
        OVERTURNED = "overturned", _("Content restored")

    case = models.OneToOneField(ModerationCase, on_delete=models.CASCADE, related_name="appeal")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    text = models.TextField(max_length=1000)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    decision_reason = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)
