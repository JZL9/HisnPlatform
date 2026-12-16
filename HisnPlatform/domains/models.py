import secrets
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


def generate_verification_token():
    return f"hisn-verify-{secrets.token_hex(16)}"


def challenge_expiry():
    return timezone.now() + timedelta(days=settings.DOMAIN_CHALLENGE_TTL_DAYS)


class Domain(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", _("Pending verification")
        VERIFIED = "verified", _("Verified")
        LAPSED = "lapsed", _("Verification lapsed")

    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.CASCADE,
        related_name="domains",
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="domains",
    )
    name = models.CharField(max_length=253)
    label = models.CharField(max_length=100, blank=True)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    verification_token = models.CharField(
        max_length=64,
        default=generate_verification_token,
        editable=False,
    )
    verification_expires_at = models.DateTimeField(default=challenge_expiry)
    verification_checked_at = models.DateTimeField(null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    last_scanned_at = models.DateTimeField(null=True, blank=True)
    dkim_selector = models.CharField(_("DKIM selector"), max_length=63, blank=True)
    monitoring_enabled = models.BooleanField(default=True)
    fixture_state = models.CharField(max_length=20, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "name"],
                name="unique_domain_per_organization",
            ),
        ]
        indexes = [models.Index(fields=["organization", "status"])]

    def __str__(self):
        return self.name

    def clean(self):
        super().clean()
        if self.name:
            self.name = self.name.strip().lower()

    def save(self, *args, **kwargs):
        self.name = self.name.strip().lower()
        super().save(*args, **kwargs)

    @property
    def display_name(self):
        try:
            return self.name.encode("ascii").decode("idna")
        except (UnicodeError, ValueError):
            return self.name

    @property
    def is_verified(self):
        return self.status == self.Status.VERIFIED

    @property
    def challenge_expired(self):
        return not self.is_verified and self.verification_expires_at <= timezone.now()

    @property
    def can_be_checked(self):
        return self.is_verified and self.monitoring_enabled

    def reset_verification(self):
        self.status = self.Status.PENDING
        self.verified_at = None
        self.verification_token = generate_verification_token()
        self.verification_expires_at = challenge_expiry()

    def mark_verified(self):
        self.status = self.Status.VERIFIED
        self.verified_at = timezone.now()
        self.verification_checked_at = self.verified_at

    def mark_lapsed(self):
        self.status = self.Status.LAPSED
        self.verification_checked_at = timezone.now()


class CheckRun(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued", _("Queued")
        RUNNING = "running", _("Running")
        PARTIAL = "partial", _("Partial")
        COMPLETE = "complete", _("Complete")
        FAILED = "failed", _("Failed")

    class Source(models.TextChoices):
        LIVE = "live", _("Live check")
        FIXTURE = "fixture", _("Sample data")

    ACTIVE = (Status.QUEUED, Status.RUNNING)

    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE, related_name="check_runs"
    )
    domain = models.ForeignKey(Domain, on_delete=models.CASCADE, related_name="runs")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.LIVE)
    trigger = models.CharField(max_length=20, default="manual")
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    score = models.PositiveSmallIntegerField(null=True, blank=True)
    coverage = models.PositiveSmallIntegerField(null=True, blank=True)
    score_version = models.CharField(max_length=20, blank=True)
    error_code = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["organization", "domain", "-created_at"])]
        constraints = [
            models.UniqueConstraint(
                fields=["domain"],
                condition=Q(status__in=["queued", "running"]),
                name="one_active_run_per_domain",
            ),
        ]

    def __str__(self):
        return f"{self.domain} run {self.pk}"

    @property
    def is_active(self):
        return self.status in self.ACTIVE

    @property
    def is_finished_ok(self):
        return self.status in (self.Status.COMPLETE, self.Status.PARTIAL)


class Observation(models.Model):
    class Result(models.TextChoices):
        PASS = "pass", _("Pass")
        FAIL = "fail", _("Needs attention")
        UNKNOWN = "unknown", _("Unknown")
        NOT_APPLICABLE = "not_applicable", _("Not applicable")

    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE, related_name="observations"
    )
    run = models.ForeignKey(CheckRun, null=True, blank=True, on_delete=models.CASCADE, related_name="observations")
    domain = models.ForeignKey(Domain, null=True, blank=True, on_delete=models.CASCADE, related_name="observations")
    connection = models.ForeignKey(
        "integrations.ProviderConnection", null=True, blank=True, on_delete=models.CASCADE,
        related_name="observations",
    )
    control = models.CharField(max_length=60)
    result = models.CharField(max_length=16, choices=Result.choices)
    severity = models.CharField(max_length=10, default="info")
    reason = models.CharField(max_length=60, blank=True)
    observed = models.JSONField(default=dict, blank=True)
    source = models.CharField(max_length=10, default="live")
    checked_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["control"]
        indexes = [
            models.Index(fields=["organization", "domain", "control", "-checked_at"]),
        ]

    def __str__(self):
        return f"{self.control}: {self.result}"

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Observations are immutable")
        super().save(*args, **kwargs)


class RunReport(models.Model):
    """The AI-written analysis of one check run, in one language."""

    run = models.ForeignKey(CheckRun, on_delete=models.CASCADE, related_name="reports")
    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE, related_name="run_reports"
    )
    language = models.CharField(max_length=8)
    headline = models.CharField(max_length=200)
    summary = models.TextField()
    priorities = models.JSONField(default=list, blank=True)
    explanations = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["run", "language"], name="one_report_per_run_language"),
        ]

    def __str__(self):
        return f"{self.run} report ({self.language})"
