from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

MIN_QUOTE_HALALAS = 100
MAX_QUOTE_HALALAS = 10_000_000


class Ticket(models.Model):
    class Status(models.TextChoices):
        REQUESTED = "requested", _("Requested")
        QUOTED = "quoted", _("Quoted")
        PAID = "paid", _("Paid")
        IN_PROGRESS = "in_progress", _("In progress")
        RESOLVED = "resolved", _("Awaiting workspace confirmation")
        CLOSED = "closed", _("Closed")
        DECLINED = "declined", _("Declined")
        CANCELLED = "cancelled", _("Cancelled")
        DISPUTED = "disputed", _("Disputed")
        ESCALATED = "escalated", _("Escalated")
        REFUNDED = "refunded", _("Refunded")

    class StuckReason(models.TextChoices):
        CONSULTANT = "consultant", _("The consultant reply deadline passed.")
        COMPANY = "company", _("The workspace reply deadline passed.")
        CONFIRMATION = "confirmation", _("The workspace confirmation deadline passed.")

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE)
    consultant = models.ForeignKey("consultants.ConsultantProfile", on_delete=models.PROTECT)
    opened_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    finding = models.ForeignKey("findings.Finding", null=True, blank=True, on_delete=models.SET_NULL)
    title = models.CharField(_("Title"), max_length=160)
    status = models.CharField(_("Status"), max_length=12, choices=Status, default=Status.REQUESTED)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(default=timezone.now)
    waiting_since = models.DateTimeField(default=timezone.now)
    waiting_for_consultant = models.BooleanField(default=True)
    stuck_reason = models.CharField(max_length=12, choices=StuckReason, blank=True)
    support_item = models.ForeignKey("staff.QueueItem", null=True, blank=True, on_delete=models.SET_NULL)
    quote_halalas = models.PositiveIntegerField(
        _("Quote (halalas)"), null=True, blank=True,
        validators=[MinValueValidator(MIN_QUOTE_HALALAS), MaxValueValidator(MAX_QUOTE_HALALAS)],
    )
    dispute_reason = models.TextField(_("Dispute reason"), max_length=500, blank=True)

    class Meta:
        ordering = ["-updated_at", "-pk"]
        indexes = [models.Index(fields=["status", "waiting_since"], name="ticket_stalled_idx")]

    def __str__(self):
        return self.title

    @property
    def is_paid(self):
        payment = getattr(self, "payment", None)
        return payment is not None and payment.paid_at is not None


class TicketMessage(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="messages")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    by_consultant = models.BooleanField()
    body = models.TextField(_("Message"), max_length=5000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]


class TicketPayment(models.Model):
    ticket = models.OneToOneField(Ticket, on_delete=models.PROTECT, related_name="payment")
    checkout_id = models.UUIDField(unique=True)
    checkout_url = models.URLField(max_length=500)
    provider_payment_id = models.UUIDField(unique=True, null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)


class Payout(models.Model):
    """What HISN owes a consultant for one ticket."""

    class Status(models.TextChoices):
        OWED = "recorded", _("Owed")
        SENDING = "sending", _("Transfer in progress")
        PAID = "paid", _("Paid")

    ticket = models.OneToOneField(Ticket, on_delete=models.PROTECT, related_name="payout")
    gross_halalas = models.PositiveIntegerField()
    commission_halalas = models.PositiveIntegerField()
    net_halalas = models.PositiveIntegerField()
    status = models.CharField(max_length=12, choices=Status, default=Status.OWED, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True, editable=False)
    paid_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="+", editable=False)
    bank_reference = models.CharField(_("Bank transfer reference"), max_length=60, blank=True, editable=False)
    manual_exported_at = models.DateTimeField(null=True, blank=True, editable=False)
    # Automatic transfer through Moyasar Payouts. transfer_id is sent as given_id, so a retry can never pay twice.
    transfer_id = models.UUIDField(null=True, blank=True, editable=False)
    transfer_status = models.CharField(max_length=12, blank=True, editable=False)
    transfer_error = models.CharField(max_length=200, blank=True, editable=False)


class PayoutAccount(models.Model):
    """A consultant's bank details. The IBAN is encrypted at rest; only its last four digits are readable."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="payout_account")
    holder_name = models.CharField(_("Account holder name"), max_length=140)
    bank_name = models.CharField(_("Bank"), max_length=80)
    mobile = models.CharField(_("Mobile number"), max_length=20, blank=True)
    city = models.CharField(_("City"), max_length=60, blank=True)
    encrypted_iban = models.TextField(editable=False)
    iban_last4 = models.CharField(max_length=4, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def masked_iban(self):
        return f"SA•• •••• •••• •••• •••• {self.iban_last4}"

    def iban(self):
        from integrations.crypto import decrypt

        return decrypt(self.encrypted_iban)["iban"]


class Refund(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", _("Awaiting platform admin approval")
        MOCKED = "mocked", _("Mock refund recorded")
        REFUNDED = "refunded", _("Refunded through Moyasar")

    ticket = models.OneToOneField(Ticket, on_delete=models.PROTECT, related_name="refund")
    amount_halalas = models.PositiveIntegerField()
    reason = models.TextField(max_length=500)
    status = models.CharField(max_length=12, choices=Status, default=Status.PENDING)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)


class ModeratedContent(models.Model):
    class Visibility(models.TextChoices):
        PENDING = "pending", _("Pending")
        PUBLIC = "public", _("Public")
        HIDDEN = "hidden", _("Hidden")

    visibility = models.CharField(max_length=7, choices=Visibility, default=Visibility.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True

    def make_public(self):
        self.visibility = self.Visibility.PUBLIC
        self.save(update_fields=["visibility"])


SCORE_VALIDATORS = [MinValueValidator(1), MaxValueValidator(5)]


class Rating(ModeratedContent):
    ticket = models.OneToOneField(Ticket, on_delete=models.PROTECT, related_name="rating")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    stars = models.PositiveSmallIntegerField(_("Stars"), validators=SCORE_VALIDATORS)
    expertise = models.PositiveSmallIntegerField(_("Expertise"), validators=SCORE_VALIDATORS)
    communication = models.PositiveSmallIntegerField(_("Communication"), validators=SCORE_VALIDATORS)
    timeliness = models.PositiveSmallIntegerField(_("Timeliness"), validators=SCORE_VALIDATORS)
    comment = models.TextField(_("Comment"), max_length=2000)


class RatingReply(ModeratedContent):
    rating = models.OneToOneField(Rating, on_delete=models.CASCADE, related_name="reply")
    body = models.TextField(_("Public reply"), max_length=2000)
