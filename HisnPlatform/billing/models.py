import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

ACCESS_STATUSES = ("active", "trialing")


class Subscription(models.Model):
    class Status(models.TextChoices):
        INITIATED = "initiated", _("Waiting for payment")
        TRIALING = "trialing", _("Trial")
        ACTIVE = "active", _("Active")
        PAST_DUE = "past_due", _("Payment overdue")
        PAUSED = "paused", _("Paused")
        CANCELED = "canceled", _("Canceled")
        EXPIRED = "expired", _("Expired")

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="subscriptions")
    plan_code = models.CharField(max_length=20)
    provider_id = models.CharField(max_length=64, unique=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.INITIATED)
    synthetic = models.BooleanField(default=False)
    live = models.BooleanField(default=False)
    current_period_end = models.DateTimeField(null=True, blank=True)
    cancel_at_period_end = models.BooleanField(default=False)
    # A plan change waiting for the next renewal (Moyasar never prorates or charges twice in one period).
    next_plan_code = models.CharField(max_length=20, blank=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization"],
                condition=Q(status__in=["initiated", "trialing", "active", "past_due", "paused"]),
                name="one_open_subscription_per_organization",
            ),
        ]

    @property
    def grants_access(self):
        return self.status in ACCESS_STATUSES

    @property
    def is_open(self):
        return self.status in ("initiated", "trialing", "active", "past_due", "paused")


class CheckoutOrder(models.Model):
    class Status(models.TextChoices):
        CREATED = "created", _("Created")
        REDIRECTED = "redirected", _("Sent to payment page")
        COMPLETED = "completed", _("Completed")
        ABANDONED = "abandoned", _("Not completed")
        FAILED = "failed", _("Failed")

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="checkout_orders")
    plan_code = models.CharField(max_length=20)
    given_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    subscription = models.ForeignKey(Subscription, null=True, blank=True, on_delete=models.SET_NULL, related_name="orders")
    checkout_url = models.URLField(blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.CREATED)
    amount_halalas = models.PositiveIntegerField()
    terms_version = models.CharField(max_length=40)
    consented_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    consented_at = models.DateTimeField()
    error_code = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class PaymentRecord(models.Model):
    organization = models.ForeignKey("organizations.Organization", null=True, on_delete=models.SET_NULL, related_name="payments")
    subscription = models.ForeignKey(Subscription, null=True, blank=True, on_delete=models.SET_NULL, related_name="payments")
    provider_id = models.CharField(max_length=64, unique=True)
    status = models.CharField(max_length=20)
    amount_halalas = models.PositiveIntegerField(default=0)
    currency = models.CharField(max_length=3, default="SAR")
    synthetic = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]


class WebhookEvent(models.Model):
    class Result(models.TextChoices):
        PROCESSED = "processed", _("Processed")
        IGNORED = "ignored", _("Ignored")
        FAILED = "failed", _("Failed")

    event_id = models.CharField(max_length=64, unique=True)
    event_type = models.CharField(max_length=60)
    live = models.BooleanField(default=False)
    organization = models.ForeignKey("organizations.Organization", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    payload = models.JSONField(default=dict)
    result = models.CharField(max_length=10, choices=Result.choices, blank=True)
    detail = models.CharField(max_length=200, blank=True)
    received_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-received_at"]
