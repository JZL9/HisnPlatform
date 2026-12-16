import secrets

from django.conf import settings
from django.db import models
from django.utils import timezone


def generate_verification_token():
    return f"hisn-verify-{secrets.token_hex(16)}"


class Domain(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending verification"
        VERIFIED = "verified", "Verified"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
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
    verified_at = models.DateTimeField(null=True, blank=True)
    last_scanned_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "name"],
                name="unique_domain_per_owner",
            ),
        ]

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
    def is_verified(self):
        return self.status == self.Status.VERIFIED
    
    def reset_verification(self):
        self.status = self.Status.PENDING
        self.verified_at = None
        self.verification_token = generate_verification_token()

    
    def mark_verified(self):
        self.status = self.Status.VERIFIED
        self.verified_at = timezone.now()




class Scan(models.Model):
    class Status(models.TextChoices):
        RUNNING = "running", "Running"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    domain = models.ForeignKey(Domain, on_delete=models.CASCADE, related_name="scans")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.RUNNING)
    score = models.PositiveSmallIntegerField(null=True, blank=True)
    error_message = models.CharField(max_length=255, blank=True)
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]

    def __str__(self):
        return f"{self.domain.name} · {self.started_at:%Y-%m-%d %H:%M}"


class CheckResult(models.Model):
    class Outcome(models.TextChoices):
        PASS = "pass", "Pass"
        WARN = "warn", "Warning"
        FAIL = "fail", "Fail"
        ERROR = "error", "Could not check"

    class Severity(models.TextChoices):
        HIGH = "high", "High"
        MEDIUM = "medium", "Medium"
        LOW = "low", "Low"

    scan = models.ForeignKey(Scan, on_delete=models.CASCADE, related_name="results")
    code = models.CharField(max_length=40)
    title = models.CharField(max_length=120)
    outcome = models.CharField(max_length=5, choices=Outcome.choices)
    severity = models.CharField(max_length=6, choices=Severity.choices, blank=True)
    detail = models.CharField(max_length=255, blank=True)
    recommendation = models.TextField(blank=True)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(fields=["scan", "code"], name="unique_check_per_scan"),
        ]

    def __str__(self):
        return f"{self.code}: {self.outcome}"