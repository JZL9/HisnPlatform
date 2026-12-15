from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from domains.controls import SEVERITIES, control_for


class Finding(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", _("Open")
        ASSIGNED = "assigned", _("Assigned")
        AWAITING = "awaiting", _("Awaiting verification")
        RESOLVED = "resolved", _("Resolved")
        ACCEPTED = "accepted", _("Accepted risk")

    class Source(models.TextChoices):
        CHECK = "check", _("Domain check")
        PROVIDER = "provider", _("Connected service")
        IMPORTED = "imported", _("Imported")

    OPEN_STATES = (Status.OPEN, Status.ASSIGNED, Status.AWAITING)

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="findings")
    domain = models.ForeignKey("domains.Domain", null=True, blank=True, on_delete=models.CASCADE, related_name="findings")
    connection = models.ForeignKey(
        "integrations.ProviderConnection", null=True, blank=True, on_delete=models.CASCADE, related_name="findings"
    )
    control = models.CharField(max_length=60)
    fingerprint = models.CharField(max_length=160)
    asset = models.CharField(max_length=253)
    title_override = models.CharField(max_length=200, blank=True)
    description_override = models.TextField(blank=True)
    remediation_override = models.TextField(blank=True)
    severity = models.CharField(max_length=10, default="medium")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.CHECK)
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_findings"
    )
    due_date = models.DateField(null=True, blank=True)
    first_observation = models.ForeignKey(
        "domains.Observation", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    latest_observation = models.ForeignKey(
        "domains.Observation", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    last_result = models.CharField(max_length=16, blank=True)
    first_seen_at = models.DateTimeField(default=timezone.now)
    last_seen_at = models.DateTimeField(default=timezone.now)
    last_checked_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    reopened_count = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["status", "-updated_at"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "fingerprint"], name="unique_finding_fingerprint"),
        ]
        indexes = [
            models.Index(fields=["organization", "status"]),
            models.Index(fields=["organization", "assignee"]),
        ]

    def __str__(self):
        return f"{self.asset}: {self.title}"

    @property
    def control_info(self):
        return control_for(self.control)

    @property
    def title(self):
        return self.title_override or self.control_info.title

    @property
    def impact(self):
        return self.description_override or self.control_info.impact

    @property
    def remediation(self):
        return self.remediation_override or self.control_info.remediation

    @property
    def is_open(self):
        return self.status in self.OPEN_STATES

    @property
    def is_overdue(self):
        return self.is_open and self.due_date is not None and self.due_date < timezone.localdate()

    @property
    def severity_rank(self):
        return SEVERITIES.index(self.severity) if self.severity in SEVERITIES else len(SEVERITIES)

    @property
    def active_exception(self):
        return self.exceptions.filter(ended_at__isnull=True, expires_at__gt=timezone.now()).first()


class FindingEvent(models.Model):
    class Kind(models.TextChoices):
        CREATED = "created", _("Detected")
        ASSIGNED = "assigned", _("Assigned")
        MARKED_FIXED = "marked_fixed", _("Marked as fixed")
        RECHECK_REQUESTED = "recheck_requested", _("Recheck requested")
        VERIFIED = "verified", _("Verified fixed by recheck")
        RECHECK_FAILED = "recheck_failed", _("Recheck still failing")
        INCONCLUSIVE = "inconclusive", _("Recheck inconclusive")
        REOPENED = "reopened", _("Reopened after regression")
        EXCEPTION_ADDED = "exception_added", _("Risk accepted")
        EXCEPTION_ENDED = "exception_ended", _("Risk acceptance ended")
        CLOSED = "closed", _("Closed manually")
        COMMENT = "comment", _("Comment")

    finding = models.ForeignKey(Finding, on_delete=models.CASCADE, related_name="events")
    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="+")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    from_status = models.CharField(max_length=10, blank=True)
    to_status = models.CharField(max_length=10, blank=True)
    note = models.CharField(max_length=500, blank=True)
    observation = models.ForeignKey("domains.Observation", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["organization", "-created_at"])]


class RiskException(models.Model):
    finding = models.ForeignKey(Finding, on_delete=models.CASCADE, related_name="exceptions")
    reason = models.CharField(_("reason"), max_length=500)
    expires_at = models.DateTimeField(_("expires on"))
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
