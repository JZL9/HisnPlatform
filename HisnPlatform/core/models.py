from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Job(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        DONE = "done", "Done"
        FAILED = "failed", "Failed"
        CANCELED = "canceled", "Canceled"

    kind = models.CharField(max_length=60)
    organization = models.ForeignKey(
        "organizations.Organization", null=True, blank=True, on_delete=models.CASCADE, related_name="jobs"
    )
    payload = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED)
    dedupe_key = models.CharField(max_length=120, blank=True)
    run_after = models.DateTimeField(default=timezone.now)
    attempts = models.PositiveSmallIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=3)
    locked_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["run_after", "pk"]
        indexes = [models.Index(fields=["status", "run_after"])]
        constraints = [
            models.UniqueConstraint(
                fields=["dedupe_key"],
                condition=Q(status__in=["queued", "running"]) & ~Q(dedupe_key=""),
                name="unique_active_job_dedupe_key",
            ),
        ]

    def __str__(self):
        return f"{self.kind} #{self.pk} ({self.status})"


class AIBudget(models.Model):
    cap_usd = models.DecimalField(max_digits=12, decimal_places=6, default=Decimal("5.000000"))
    reserved_usd = models.DecimalField(max_digits=12, decimal_places=6, default=Decimal("0"))
    spent_usd = models.DecimalField(max_digits=12, decimal_places=6, default=Decimal("0"))
    kill_switch = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def remaining_usd(self):
        return self.cap_usd - self.reserved_usd - self.spent_usd


class AIRequest(models.Model):
    class Status(models.TextChoices):
        RESERVED = "reserved", "Reserved"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        AMBIGUOUS = "ambiguous", "Ambiguous charge"

    # Empty for platform-level purposes such as moderation, which belong to no workspace.
    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE, related_name="ai_requests", null=True, blank=True
    )
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    purpose = models.CharField(max_length=30, default="finding_explain")
    cache_key = models.CharField(max_length=64, db_index=True)
    model = models.CharField(max_length=40)
    language = models.CharField(max_length=8)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.RESERVED)
    reserved_usd = models.DecimalField(max_digits=12, decimal_places=6, default=Decimal("0"))
    actual_usd = models.DecimalField(max_digits=12, decimal_places=6, null=True, blank=True)
    input_tokens = models.PositiveIntegerField(null=True, blank=True)
    output_tokens = models.PositiveIntegerField(null=True, blank=True)
    payload = models.JSONField(default=dict)
    response = models.JSONField(default=dict, blank=True)
    error_code = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["organization", "cache_key", "status"]),
            models.Index(fields=["purpose", "cache_key", "status"]),
        ]


class ContactMessage(models.Model):
    """A message sent from the public "Contact us" page. Staff read it in the admin."""

    class Topic(models.TextChoices):
        GENERAL = "general", _("General question")
        PRICING = "pricing", _("Plans and pricing")
        ACCOUNT = "account", _("A problem with my account")
        PARTNERSHIP = "partnership", _("Partnership")

    topic = models.CharField(_("topic"), max_length=12, choices=Topic.choices, default=Topic.GENERAL)
    name = models.CharField(_("name"), max_length=100)
    email = models.EmailField(_("email"))
    message = models.TextField(_("message"), max_length=2000)
    handled = models.BooleanField(_("handled"), default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("contact message")
        verbose_name_plural = _("contact messages")

    def __str__(self):
        return f"{self.name} <{self.email}>"
