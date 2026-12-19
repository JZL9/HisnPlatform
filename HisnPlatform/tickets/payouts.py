"""Manual payouts (decision D5): HISN records what it owes; a platform admin pays by bank transfer."""
import csv
import io
import re
import string

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Count, Sum
from django.utils import timezone
from django.utils.translation import gettext as _

from integrations.crypto import encrypt
from staff import permissions
from staff.services import audit_staff

from .models import Payout, PayoutAccount

IBAN_SA = re.compile(r"^SA\d{22}$")


def normalize_iban(value):
    iban = re.sub(r"\s+", "", value or "").upper()
    if not IBAN_SA.match(iban):
        raise ValidationError(_("Enter a Saudi IBAN: SA followed by 22 digits."))
    rearranged = iban[4:] + iban[:4]
    digits = "".join(str(string.ascii_uppercase.index(c) + 10) if c.isalpha() else c for c in rearranged)
    if int(digits) % 97 != 1:
        raise ValidationError(_("This IBAN's check digits are wrong. Copy it again from your bank."))
    return iban


def normalize_mobile(value):
    digits = re.sub(r"[\s-]", "", value or "")
    if digits.startswith("+966"):
        digits = "0" + digits[4:]
    elif digits.startswith("966"):
        digits = "0" + digits[3:]
    if not re.fullmatch(r"05\d{8}", digits):
        raise ValidationError(_("Enter a Saudi mobile number, for example 05XXXXXXXX."))
    return digits


def save_account(user, holder_name, bank_name, iban, mobile="", city=""):
    iban = normalize_iban(iban)
    account, _created = PayoutAccount.objects.update_or_create(user=user, defaults=dict(
        holder_name=holder_name.strip(), bank_name=bank_name.strip(),
        encrypted_iban=encrypt({"iban": iban}), iban_last4=iban[-4:],
        mobile=normalize_mobile(mobile) if mobile else "", city=(city or "").strip()[:60],
    ))
    audit_staff(user, "marketplace.payout_account.saved", account, after={"iban_last4": iban[-4:]})
    from .payout_jobs import queue_owed_for

    queue_owed_for(user)
    return account


def _manual_payouts():
    return Payout.objects.filter(status=Payout.Status.OWED, transfer_id__isnull=True)


def owed_by_consultant(payouts=None):
    """One row per consultant with owed payouts: what a single bank transfer should cover."""
    if payouts is None:
        payouts = _manual_payouts()
    rows = (payouts
            .values("ticket__consultant__user_id", "ticket__consultant__display_name")
            .annotate(total=Sum("net_halalas"), tickets=Count("pk")).order_by("ticket__consultant__display_name"))
    accounts = {a.user_id: a for a in PayoutAccount.objects.filter(
        user_id__in=[row["ticket__consultant__user_id"] for row in rows])}
    errors = dict(payouts.exclude(transfer_error="")
                  .values_list("ticket__consultant__user_id", "transfer_error"))
    return [{"user_id": row["ticket__consultant__user_id"], "name": row["ticket__consultant__display_name"],
             "total": row["total"], "tickets": row["tickets"], "account": accounts.get(row["ticket__consultant__user_id"]),
             "error": errors.get(row["ticket__consultant__user_id"], "")}
            for row in rows]


@transaction.atomic
def export_csv(actor):
    """Transfer list for the bank. Only platform admins; every export is audited."""
    if not permissions.is_platform_admin(actor):
        raise PermissionDenied
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["account_holder", "bank", "iban", "amount_sar", "tickets"])
    locked_ids = list(_manual_payouts().select_for_update().order_by("pk").values_list("pk", flat=True))
    payouts = _manual_payouts().filter(pk__in=locked_ids)
    exported = []
    for row in owed_by_consultant(payouts):
        account = row["account"]
        if account is None:
            continue
        writer.writerow([_safe(account.holder_name), _safe(account.bank_name), account.iban(),
                         f"{row['total'] / 100:.2f}", row["tickets"]])
        exported.append(row["user_id"])
    payouts.filter(ticket__consultant__user_id__in=exported, manual_exported_at__isnull=True).update(
        manual_exported_at=timezone.now())
    audit_staff(actor, "marketplace.payouts.exported", None, after={"consultants": len(exported)})
    return out.getvalue()


def _safe(value):
    """Stop spreadsheet formula injection in exported text."""
    return "'" + value if value[:1] in ("=", "+", "-", "@") else value


def mark_paid(actor, consultant_user_id, bank_reference):
    if not permissions.is_platform_admin(actor):
        raise PermissionDenied
    reference = (bank_reference or "").strip()
    if not reference or len(reference) > 60:
        raise ValidationError(_("Enter the bank transfer reference."))
    with transaction.atomic():
        payouts = list(_manual_payouts().select_for_update(of=("self",)).filter(
            ticket__consultant__user_id=consultant_user_id).select_related("ticket__consultant__user").order_by("pk"))
        if not payouts:
            return 0
        now = timezone.now()
        Payout.objects.filter(pk__in=[p.pk for p in payouts]).update(
            status=Payout.Status.PAID, paid_at=now, paid_by=actor, bank_reference=reference)
        total = sum(p.net_halalas for p in payouts)
        audit_staff(actor, "marketplace.payouts.paid", None, reason=reference,
                    after={"consultant": consultant_user_id, "payouts": len(payouts), "net_halalas": total})
        user = payouts[0].ticket.consultant.user
        transaction.on_commit(lambda: _tell_consultant(user, total, reference))
    return len(payouts)


def _tell_consultant(user, total, reference):
    body = _("HISN sent your consultation earnings by bank transfer.\n\nAmount: %(amount)s SAR\n"
             "Transfer reference: %(reference)s\n\nIt can take one to two working days to arrive.") % {
        "amount": f"{total / 100:,.2f}", "reference": reference}
    send_mail(_("Your HISN payout was sent"), body, None, [user.email], fail_silently=True)
