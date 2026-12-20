from datetime import timedelta
from decimal import ROUND_HALF_UP
from functools import partial

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from accounts.models import AccountType
from core.flags import flag_enabled
from organizations.models import Role
from organizations.tenancy import audit
from staff.models import QueueItem
from staff.services import create_item
from staff.settings_registry import get_setting

from .models import Payout, Ticket, TicketMessage


SUPPORT_KIND = "stalled_consultation"
DISPUTE_KIND = "disputed_consultation"

TRANSITIONS = {
    (Ticket.Status.REQUESTED, True): {
        "decline": (Ticket.Status.DECLINED, _("Decline")),
    },
    (Ticket.Status.IN_PROGRESS, True): {"resolve": (Ticket.Status.RESOLVED, _("Mark resolved"))},
    (Ticket.Status.RESOLVED, False): {
        "confirm": (Ticket.Status.CLOSED, _("Confirm and close")),
        "reopen": (Ticket.Status.IN_PROGRESS, _("Reopen")),
    },
}
MESSAGE_STATES = (Ticket.Status.IN_PROGRESS, Ticket.Status.RESOLVED)


def add_message(ticket, actor, by_consultant, body):
    TicketMessage.objects.create(ticket=ticket, author=actor, by_consultant=by_consultant, body=body)
    now = timezone.now()
    ticket.updated_at = now
    # Follow-ups by the sender must never extend the other side's deadline.
    if ticket.status == Ticket.Status.IN_PROGRESS and ticket.waiting_for_consultant == by_consultant:
        ticket.waiting_for_consultant = not by_consultant
        ticket.waiting_since = now
        ticket.stuck_reason = ""
    ticket.save(update_fields=["updated_at", "waiting_for_consultant", "waiting_since", "stuck_reason"])


def transition(ticket, actor, by_consultant, action):
    next_status, _label = TRANSITIONS[ticket.status, by_consultant][action]
    change_status(ticket, actor, next_status, action)
    if next_status == Ticket.Status.CLOSED and ticket.is_paid:
        record_payout(ticket, actor, ticket.quote_halalas)


def change_status(ticket, actor, next_status, action, **detail):
    previous = ticket.status
    ticket.status = next_status
    ticket.updated_at = ticket.waiting_since = timezone.now()
    ticket.waiting_for_consultant = next_status == Ticket.Status.IN_PROGRESS
    ticket.stuck_reason = ""
    ticket.save(update_fields=["status", "updated_at", "waiting_since", "waiting_for_consultant", "stuck_reason"])
    audit(ticket.organization, actor, f"marketplace.ticket.{action}", ticket.pk,
          previous=previous, status=next_status, **detail)


def record_payout(ticket, actor, gross):
    commission = int((gross * get_setting("commission_percent") / 100).quantize(1, rounding=ROUND_HALF_UP))
    demo = ticket.organization.is_demo
    payout = Payout.objects.create(
        ticket=ticket, gross_halalas=gross, commission_halalas=commission, net_halalas=gross - commission,
        status=Payout.Status.PAID if demo else Payout.Status.OWED,
        paid_at=timezone.now() if demo else None, bank_reference=f"DEMO-{ticket.pk}" if demo else "",
    )
    audit(ticket.organization, actor, "marketplace.payout.recorded", ticket.pk,
          gross_halalas=gross, commission_halalas=commission, net_halalas=payout.net_halalas, currency="SAR")
    if not demo:
        from .payout_jobs import queue_send

        queue_send(payout)


def open_dispute(ticket, actor, reason):
    ticket.dispute_reason = reason
    ticket.save(update_fields=["dispute_reason"])
    change_status(ticket, actor, Ticket.Status.DISPUTED, "disputed", reason=reason)
    ticket.support_item = _support_item(ticket, DISPUTE_KIND, _("Disputed consultation"))
    ticket.save(update_fields=["support_item"])
    change_status(ticket, actor, Ticket.Status.ESCALATED, "escalated", queue_item=ticket.support_item_id)
    if not ticket.organization.is_demo:
        _notify_escalation(ticket, _("A party opened a dispute."))


def _support_item(ticket, kind, title):
    item = ticket.support_item
    if item and item.status in QueueItem.ACTIVE:
        item.kind = kind
        item.title = title
        item.save(update_fields=["kind", "title"])
        return item
    return create_item(kind, title, subject=ticket, organization=ticket.organization)


def escalate_stuck_tickets(now=None):
    if not flag_enabled("marketplace"):
        return 0
    now = now or timezone.now()
    consultant_due = now - timedelta(hours=get_setting("stuck_consultant_reply_hours"))
    company_due = now - timedelta(days=get_setting("stuck_company_confirm_days"))
    candidates = Ticket.objects.filter(stuck_reason="").filter(
        Q(status=Ticket.Status.REQUESTED, waiting_since__lte=consultant_due)
        | Q(status=Ticket.Status.IN_PROGRESS, waiting_for_consultant=True, waiting_since__lte=consultant_due)
        | Q(status=Ticket.Status.IN_PROGRESS, waiting_for_consultant=False, waiting_since__lte=company_due)
        | Q(status=Ticket.Status.RESOLVED, waiting_since__lte=company_due)
    )
    count = 0
    for pk in candidates.values_list("pk", flat=True).iterator():
        with transaction.atomic():
            ticket = candidates.select_for_update().filter(pk=pk).first()
            if ticket is None:
                continue
            if ticket.status == Ticket.Status.RESOLVED:
                reason = Ticket.StuckReason.CONFIRMATION
            elif ticket.waiting_for_consultant:
                reason = Ticket.StuckReason.CONSULTANT
            else:
                reason = Ticket.StuckReason.COMPANY
            if ticket.is_paid:
                change_status(ticket, None, Ticket.Status.ESCALATED, "escalated", reason=reason)
            ticket.stuck_reason = reason
            ticket.support_item = _support_item(ticket, SUPPORT_KIND, reason.label)
            ticket.save(update_fields=["stuck_reason", "support_item"])
            if not ticket.organization.is_demo:
                _notify_escalation(ticket, reason.label)
            count += 1
    return count


def _notify_escalation(ticket, reason):
    members = ticket.organization.memberships.filter(
        role__in=[Role.OWNER, Role.ANALYST], user__is_active=True, user__account_type=AccountType.COMPANY,
    )
    company_emails = set(members.values_list("user__email", flat=True)) - {""}
    consultant_email = ticket.consultant.user.email
    subject = _("HISN customer service is reviewing a ticket")
    recipients = [
        ("tickets:detail", company_emails),
        ("consultants:consultant_tickets:detail", {consultant_email} - {""}),
    ]
    for route, emails in recipients:
        body = _("%(reason)s\n\nView the ticket: %(url)s") % {
            "reason": reason,
            "url": settings.SITE_URL.rstrip("/") + reverse(route, args=[ticket.pk]),
        }
        for email in sorted(emails):
            transaction.on_commit(partial(send_mail, subject, body, settings.DEFAULT_FROM_EMAIL, [email]), robust=True)
