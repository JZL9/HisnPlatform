from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class ReviewCase(models.Model):
    class Kind(models.TextChoices):
        EMAIL = "email", _("Email")
        INVOICE = "invoice", _("Invoice or payment instruction")

    class Status(models.TextChoices):
        OPEN = "open", _("Open")
        ASSIGNED = "assigned", _("Assigned")
        VERIFYING = "verifying", _("Being verified")
        CLOSED = "closed", _("Closed")
        ESCALATED = "escalated", _("Escalated")

    class Outcome(models.TextChoices):
        CONFIRMED_LEGITIMATE = "legitimate", _("Confirmed legitimate through a known contact")
        CONFIRMED_FRAUD = "fraud", _("Confirmed fraudulent")
        UNABLE = "unable", _("Could not be confirmed")

    class Method(models.TextChoices):
        KNOWN_PHONE = "known_phone", _("Called a phone number we already had on file")
        KNOWN_EMAIL = "known_email", _("Emailed a known contact in a new message")
        IN_PERSON = "in_person", _("Confirmed in person")
        PORTAL = "portal", _("Checked the supplier's official portal")

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="review_cases")
    reference = models.CharField(max_length=20, blank=True)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.EMAIL)
    verdict = models.CharField(max_length=15)
    score = models.PositiveSmallIntegerField(default=0)
    signals = models.JSONField(default=list)
    unknowns = models.JSONField(default=list)
    payment_related = models.BooleanField(default=False)
    vendor_domain = models.CharField(max_length=253, blank=True)
    input_size_bytes = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    assignee = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_reviews")
    verification_method = models.CharField(max_length=15, choices=Method.choices, blank=True)
    outcome = models.CharField(max_length=12, choices=Outcome.choices, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["organization", "status"]), models.Index(fields=["organization", "created_at"])]

    def __str__(self):
        return self.reference or f"review {self.pk}"

    @property
    def is_open(self):
        return self.status not in (self.Status.CLOSED, self.Status.ESCALATED)


class ReviewEvent(models.Model):
    case = models.ForeignKey(ReviewCase, on_delete=models.CASCADE, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    kind = models.CharField(max_length=20)
    note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
