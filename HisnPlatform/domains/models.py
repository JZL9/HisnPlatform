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