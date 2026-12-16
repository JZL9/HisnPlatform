from django.core.exceptions import PermissionDenied
from django.utils.translation import gettext_lazy as _

from organizations.tenancy import audit
from staff import permissions
from staff.models import QueueItem
from staff.services import audit_staff, close_item
from staff.settings_registry import get_setting

from . import refund_adapter
from .models import Refund, Ticket
from .services import change_status, record_payout

OUTCOMES = (
    ("release", _("Release to consultant")),
    ("partial_refund", _("Partial refund")),
    ("full_refund", _("Full refund")),
)


def may_resolve(actor, item):
    return permissions.can_view_queue(actor, item.queue) and (
        permissions.is_lead(actor, item.queue) or item.assignee_id == actor.pk
    )


def resolve(ticket, item, actor, outcome, reason, partial_amount=None, request=None):
    if not may_resolve(actor, item):
        raise PermissionDenied
    if outcome == "release":
        change_status(ticket, actor, Ticket.Status.CLOSED, outcome)
        record_payout(ticket, actor, ticket.quote_halalas)
        close_item(actor, item, outcome, reason, request=request)
        return

    amount = ticket.quote_halalas if outcome == "full_refund" else partial_amount
    refund = Refund.objects.create(ticket=ticket, amount_halalas=amount, reason=reason, requested_by=actor)
    audit(ticket.organization, actor, "marketplace.refund.requested", ticket.pk,
          refund_id=refund.pk, amount_halalas=amount, currency="SAR")
    audit_staff(actor, "marketplace.refund.requested", item, after={"amount_halalas": amount},
                reason=reason, organization=ticket.organization, request=request)
    if amount > get_setting("refund_admin_threshold_sar") * 100:
        before = item.status
        item.status = QueueItem.Status.WAITING
        item.save(update_fields=["status"])
        audit_staff(actor, "marketplace.refund.pending_approval", item, before={"status": before},
                    after={"status": item.status}, reason=reason, organization=ticket.organization, request=request)
        return
    _apply_refund(ticket, item, refund, actor, request=request)


def approve(ticket, item, refund, actor, request=None):
    if not permissions.is_platform_admin(actor):
        raise PermissionDenied
    refund.approved_by = actor
    audit(ticket.organization, actor, "marketplace.refund.approved", ticket.pk,
          refund_id=refund.pk, amount_halalas=refund.amount_halalas, currency="SAR")
    audit_staff(actor, "marketplace.refund.approved", item, after={"amount_halalas": refund.amount_halalas},
                reason=refund.reason, organization=ticket.organization, request=request)
    _apply_refund(ticket, item, refund, actor, request=request)


def _apply_refund(ticket, item, refund, actor, request=None):
    result = refund_adapter.refund_payment(ticket.payment.provider_payment_id, refund.amount_halalas)
    refund.status = Refund.Status.REFUNDED if result == "refunded" else Refund.Status.MOCKED
    refund.save(update_fields=["status", "approved_by"])
    audit(ticket.organization, actor, f"marketplace.refund.{result}", ticket.pk,
          refund_id=refund.pk, amount_halalas=refund.amount_halalas, currency="SAR")
    retained = ticket.quote_halalas - refund.amount_halalas
    if retained:
        change_status(ticket, actor, Ticket.Status.CLOSED, "partial_refund")
        record_payout(ticket, actor, retained)
        outcome = "partial_refund"
    else:
        change_status(ticket, actor, Ticket.Status.REFUNDED, "full_refund")
        outcome = "full_refund"
    close_item(actor, item, outcome, refund.reason, request=request)
