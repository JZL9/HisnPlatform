"""Automatic consultant payouts through Moyasar Payouts.

After a ticket closes, HISN keeps its commission and sends the rest to the consultant's IBAN.
Each payout carries a fixed transfer_id that Moyasar uses as given_id, so retries never pay twice.
If anything fails, the payout goes back to the staff Payouts page to be paid by hand.
"""
import logging
import uuid
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from billing import moyasar
from core.jobs import enqueue, handler
from staff.services import audit_staff

from .models import Payout, PayoutAccount

logger = logging.getLogger(__name__)

SEND = "consultant_payout_send"
CHECK = "consultant_payout_check"
CHECK_EVERY = timedelta(minutes=5)
DONE = {"paid"}
FAILED = {"failed", "returned", "canceled"}


def can_send(payout):
    if not moyasar.payouts_configured() or payout.ticket.organization.is_demo:
        return False
    account = PayoutAccount.objects.filter(user_id=payout.ticket.consultant.user_id).first()
    return bool(account and account.mobile and account.city)


def queue_send(payout):
    if can_send(payout):
        transaction.on_commit(lambda: enqueue(SEND, payout.ticket.organization, {"payout": payout.pk},
                                              dedupe_key=f"payout-send:{payout.pk}", max_attempts=5))
        return True
    return False


def queue_owed_for(user):
    """Send what is already owed once a consultant adds bank details."""
    for payout in Payout.objects.filter(status=Payout.Status.OWED, ticket__consultant__user=user).select_related(
            "ticket__organization", "ticket__consultant"):
        queue_send(payout)


@handler(SEND)
def send(job):
    with transaction.atomic():
        payout = Payout.objects.select_for_update().select_related(
            "ticket__consultant__user", "ticket__organization").filter(pk=job.payload.get("payout")).first()
        if payout is None or payout.status != Payout.Status.OWED or not can_send(payout):
            return
        if payout.transfer_id is None:
            payout.transfer_id = uuid.uuid4()
            payout.save(update_fields=["transfer_id"])
    account = PayoutAccount.objects.get(user=payout.ticket.consultant.user)
    try:
        data = moyasar.create_payout(
            given_id=payout.transfer_id, amount_halalas=payout.net_halalas, iban=account.iban(),
            name=account.holder_name, mobile=account.mobile, city=account.city,
            comment=f"HISN consultation {payout.ticket_id}", metadata={"payout": payout.pk, "ticket": payout.ticket_id},
        )
    except moyasar.MoyasarError as error:
        if error.retryable:
            raise  # The job system retries; the same given_id makes the retry safe.
        _give_back(payout, f"rejected: {error.code}")
        return
    _apply(payout, data)


@handler(CHECK)
def check(job):
    payout = Payout.objects.filter(pk=job.payload.get("payout"), status=Payout.Status.SENDING).first()
    if payout is None:
        return
    _apply(payout, moyasar.fetch_payout(payout.transfer_id))


def _apply(payout, data):
    status = str(data.get("status", ""))[:12]
    if str(data.get("id", "")) != str(payout.transfer_id):
        _give_back(payout, "id_mismatch")
        return
    with transaction.atomic():
        payout = Payout.objects.select_for_update().select_related("ticket__consultant__user").get(pk=payout.pk)
        if payout.status == Payout.Status.PAID:
            return
        payout.transfer_status = status
        if status in DONE:
            payout.status = Payout.Status.PAID
            payout.paid_at = timezone.now()
            payout.bank_reference = str(data.get("sequence_number") or data.get("id"))[:60]
            payout.save(update_fields=["status", "paid_at", "bank_reference", "transfer_status"])
            audit_staff(None, "marketplace.payout.sent", payout, after={"net_halalas": payout.net_halalas,
                                                                         "channel": str(data.get("channel", ""))[:10]})
            from .payouts import _tell_consultant

            user, total, reference = payout.ticket.consultant.user, payout.net_halalas, payout.bank_reference
            transaction.on_commit(lambda: _tell_consultant(user, total, reference))
            return
        failed = status in FAILED
        if not failed:
            payout.status = Payout.Status.SENDING
        payout.save(update_fields=["status", "transfer_status"])
    if failed:
        _give_back(payout, str(data.get("failure_reason") or status))
        return
    enqueue(CHECK, payout.ticket.organization, {"payout": payout.pk},
            dedupe_key=f"payout-check:{payout.pk}:{timezone.now():%Y%m%d%H%M}", run_after=timezone.now() + CHECK_EVERY)


def _give_back(payout, reason):
    """The transfer did not happen: return the payout to the staff page with the reason."""
    Payout.objects.filter(pk=payout.pk).exclude(status=Payout.Status.PAID).update(
        status=Payout.Status.OWED, transfer_id=None, transfer_error=reason[:200])
    audit_staff(None, "marketplace.payout.failed", payout, reason=reason)
    logger.warning("Consultant payout %s failed: %s", payout.pk, reason[:80])
