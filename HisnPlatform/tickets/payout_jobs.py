"""Automatic consultant payouts through Moyasar Payouts.

After a ticket closes, HISN keeps its commission and sends the rest to the consultant's IBAN.
Each payout carries a fixed transfer_id that Moyasar uses as given_id, so retries never pay twice.
A payout goes back for manual payment only when Moyasar rejects it, reports a terminal failure, or still
has no transfer with its id after HISN sent it again. If Moyasar cannot confirm a transfer for about a day,
the payout is held on the staff page until a platform admin asks HISN to check again.
"""
import logging
import uuid
from datetime import timedelta

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from billing import moyasar
from core.jobs import enqueue, handler
from core.models import Job
from staff import permissions
from staff.services import audit_staff

from .models import Payout, PayoutAccount

logger = logging.getLogger(__name__)

SEND = "consultant_payout_send"
CHECK = "consultant_payout_check"
CHECK_EVERY = timedelta(minutes=5)
CHECK_BACKOFF_MAX = timedelta(hours=1)
CHECK_FAILURE_LIMIT = 24  # Failed checks in a row, with growing gaps: about a day.
DONE = {"paid"}
FAILED = {"failed", "returned", "canceled"}


def _account_ready(account):
    return bool(account and account.mobile and account.city)


def can_send(payout):
    if not moyasar.payouts_configured() or payout.ticket.organization.is_demo:
        return False
    return _account_ready(PayoutAccount.objects.filter(user_id=payout.ticket.consultant.user_id).first())


def queue_send(payout):
    if can_send(payout):
        transaction.on_commit(lambda: enqueue(SEND, payout.ticket.organization, {"payout": payout.pk},
                                              dedupe_key=f"payout-send:{payout.pk}", max_attempts=5))
        return True
    return False


def queue_owed_for(user):
    """Send what is already owed once a consultant adds bank details."""
    for payout in Payout.objects.filter(status=Payout.Status.OWED, transfer_id__isnull=True,
                                        manual_exported_at__isnull=True, ticket__consultant__user=user).select_related(
        "ticket__organization", "ticket__consultant"
    ):
        queue_send(payout)


@handler(SEND)
def send(job):
    resent = bool(job.payload.get("resend"))
    with transaction.atomic():
        payout = Payout.objects.select_for_update(of=("self",)).select_related(
            "ticket__consultant", "ticket__organization").filter(pk=job.payload.get("payout")).first()
        if payout is None or payout.status == Payout.Status.PAID or payout.manual_exported_at is not None:
            return
        account = PayoutAccount.objects.filter(user_id=payout.ticket.consultant.user_id).first()
        initial_attempt = payout.transfer_id is None
        if initial_attempt:
            if not moyasar.payouts_configured() or payout.ticket.organization.is_demo or not _account_ready(account):
                return
            payout.transfer_id = uuid.uuid4()
            payout.transfer_error = ""
            payout.transfer_status = ""
        payout.status = Payout.Status.SENDING
        payout.save(update_fields=["status", "transfer_id", "transfer_error", "transfer_status"])

    if not moyasar.payouts_configured() or not _account_ready(account):
        # A transfer with this id may already exist: find out before the payout can go anywhere else.
        _queue_check(payout, resent=resent)
        return
    try:
        data = moyasar.create_payout(
            given_id=payout.transfer_id, amount_halalas=payout.net_halalas, iban=account.iban(),
            name=account.holder_name, mobile=account.mobile, city=account.city,
            comment=f"HISN consultation {payout.ticket_id}", metadata={"payout": payout.pk, "ticket": payout.ticket_id},
        )
    except moyasar.MoyasarError as error:
        if error.retryable and job.attempts < job.max_attempts:
            raise  # The job system retries; the same given_id makes the retry safe.
        if initial_attempt and not error.retryable:
            _give_back(payout, f"rejected: {error.code}")
        else:
            _queue_check(payout, resent=resent)
        return
    _apply(payout, data, resent=resent)


@handler(CHECK)
def check(job):
    payout = Payout.objects.select_related("ticket__organization").filter(
        pk=job.payload.get("payout"), status=Payout.Status.SENDING).first()
    if payout is None:
        return
    failures = int(job.payload.get("failures") or 0)
    resent = bool(job.payload.get("resent"))
    try:
        if not moyasar.payouts_configured():
            raise moyasar.MoyasarError("not_configured")
        data = moyasar.fetch_payout(payout.transfer_id)
    except moyasar.MoyasarError as error:
        if error.code == "not_found" and not payout.transfer_status:
            _not_created(payout, resent)
        else:
            _check_failed(payout, error.code, failures + 1, resent)
        return
    _apply(payout, data, failures=failures, resent=resent)


def recheck(actor, payout_id):
    """A platform admin asks HISN to confirm a held transfer with Moyasar again."""
    if not permissions.is_platform_admin(actor):
        raise PermissionDenied
    with transaction.atomic():
        payout = Payout.objects.select_for_update(of=("self",)).select_related("ticket__organization").filter(
            pk=payout_id, status=Payout.Status.SENDING).exclude(transfer_error="").first()
        if payout is None:
            return False
        audit_staff(actor, "marketplace.payout.recheck", payout, reason=payout.transfer_error)
        payout.transfer_error = ""
        payout.save(update_fields=["transfer_error"])
        _queue_check(payout, delay=timedelta(0))
    return True


def _apply(payout, data, *, failures=0, resent=False):
    if not isinstance(data, dict) or str(data.get("id", "")) != str(payout.transfer_id):
        _check_failed(payout, "id_mismatch", failures + 1, resent)
        return
    status = str(data.get("status", ""))[:12]
    with transaction.atomic():
        current = Payout.objects.select_for_update(of=("self",)).select_related(
            "ticket__consultant__user", "ticket__organization").get(pk=payout.pk)
        if current.status != Payout.Status.SENDING or current.transfer_id != payout.transfer_id:
            return
        payout = current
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
        if failed:
            _give_back(payout, str(data.get("failure_reason") or status), status)
            return
        payout.transfer_error = ""
        payout.save(update_fields=["transfer_status", "transfer_error"])
    _queue_check(payout)


def _not_created(payout, resent):
    """Moyasar has no transfer with this id, and HISN has never seen one."""
    if Job.objects.filter(kind=SEND, dedupe_key=f"payout-send:{payout.pk}",
                          status__in=[Job.Status.QUEUED, Job.Status.RUNNING]).exists():
        return  # That send queues its own check when it finishes.
    if resent:
        _give_back(payout, "not_created")
        return
    # The request may never have reached Moyasar. The same given_id makes sending it again safe.
    enqueue(SEND, payout.ticket.organization, {"payout": payout.pk, "resend": True},
            dedupe_key=f"payout-send:{payout.pk}", max_attempts=5, run_inline=False)


def _check_failed(payout, code, failures, resent):
    """Ask again with growing gaps. After CHECK_FAILURE_LIMIT failures in a row, hold it for staff."""
    if failures < CHECK_FAILURE_LIMIT:
        _queue_check(payout, failures=failures, resent=resent)
        return
    held = Payout.objects.filter(pk=payout.pk, status=Payout.Status.SENDING, transfer_id=payout.transfer_id).update(
        transfer_error=code[:200])
    if held:
        audit_staff(None, "marketplace.payout.unconfirmed", payout, reason=code)
        logger.warning("Consultant payout %s could not be confirmed: %s", payout.pk, code[:80])


def _queue_check(payout, *, failures=0, resent=False, delay=None):
    if delay is None:
        delay = min(CHECK_EVERY * 2 ** min(failures, 8), CHECK_BACKOFF_MAX)
    due = timezone.now() + delay
    enqueue(CHECK, payout.ticket.organization, {"payout": payout.pk, "failures": failures, "resent": resent},
            dedupe_key=f"payout-check:{payout.pk}:{due:%Y%m%d%H%M}", run_after=due, run_inline=False)


def _give_back(payout, reason, status=""):
    """The transfer did not happen: return the payout to the staff page with the reason."""
    updated = Payout.objects.filter(pk=payout.pk, status=Payout.Status.SENDING, transfer_id=payout.transfer_id).update(
        status=Payout.Status.OWED, transfer_id=None, transfer_error=reason[:200], transfer_status=status)
    if updated:
        audit_staff(None, "marketplace.payout.failed", payout, reason=reason)
        logger.warning("Consultant payout %s failed: %s", payout.pk, reason[:80])
