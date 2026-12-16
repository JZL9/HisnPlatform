from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Ticket(models.Model):
    class Status(models.TextChoices):
        REQUESTED = "requested", _("Requested")
        IN_PROGRESS = "in_progress", _("In progress")
        RESOLVED = "resolved", _("Awaiting workspace confirmation")
        CLOSED = "closed", _("Closed")
        DECLINED = "declined", _("Declined")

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

    class Meta:
        ordering = ["-updated_at", "-pk"]
        indexes = [models.Index(fields=["status", "waiting_since"], name="ticket_stalled_idx")]

    def __str__(self):
        return self.title


class TicketMessage(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="messages")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    by_consultant = models.BooleanField()
    body = models.TextField(_("Message"), max_length=5000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]
