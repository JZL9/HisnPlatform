from urllib.parse import urlsplit
from uuid import UUID, uuid4

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.utils import timezone
from django.utils.translation import gettext as _

from billing import moyasar
from organizations.tenancy import audit

from .models import Ticket, TicketPayment
from .services import change_status


UNPAYABLE = {"expired", "canceled"}


def _provider_id(value):
    try:
        return UUID(str(value))
    except ValueError as error:
        raise moyasar.MoyasarError("invalid_id") from error


def _check_amount_and_ticket(data, ticket):
    metadata = data.get("metadata")
    if (
        type(data.get("amount")) is not int
        or data["amount"] != ticket.quote_halalas
        or data.get("currency") != "SAR"
        or not isinstance(metadata, dict)
        or metadata.get("ticket_id") != str(ticket.pk)
    ):
        raise moyasar.MoyasarError("quote_mismatch")


def _fetch_checkout(payment, ticket):
    data = moyasar.hosted_checkout("GET", payment.checkout_id)
    if _provider_id(data.get("id")) != payment.checkout_id:
        raise moyasar.MoyasarError("checkout_mismatch")
    _check_amount_and_ticket(data, ticket)
    return data


def start_checkout(ticket, actor, return_url, back_url):
    # The caller locks the ticket until this checkout is saved or reused.
    if ticket.organization.is_demo:
        raise PermissionDenied
    if ticket.status != Ticket.Status.QUOTED or ticket.is_paid:
        raise moyasar.MoyasarError("ticket_not_payable")
    if not moyasar.is_configured():
        raise moyasar.MoyasarError("not_configured")
    payment = getattr(ticket, "payment", None)
    if payment:
        checkout = _fetch_checkout(payment, ticket)
        if checkout.get("status") == "open":
            return payment.checkout_url
        if checkout.get("status") not in UNPAYABLE:
            if not _reconcile_checkout(ticket, payment, checkout, actor):
                raise moyasar.MoyasarError("payment_unconfirmed")
            return None
    data = moyasar.hosted_checkout("POST", payload={
        "amount": ticket.quote_halalas,
        "currency": "SAR",
        "description": _("HISN consultation %(ticket)s") % {"ticket": ticket.pk},
        "success_url": settings.SITE_URL.rstrip("/") + return_url,
        "back_url": settings.SITE_URL.rstrip("/") + back_url,
        "metadata": {"ticket_id": str(ticket.pk)},
    })
    _check_amount_and_ticket(data, ticket)
    url = data.get("url")
    if not isinstance(url, str) or len(url) > 500:
        raise moyasar.MoyasarError("invalid_checkout")
    try:
        parsed = urlsplit(url)
    except ValueError as error:
        raise moyasar.MoyasarError("invalid_checkout") from error
    if parsed.scheme != "https" or parsed.netloc != "checkout.moyasar.com" or data.get("status") != "open":
        raise moyasar.MoyasarError("invalid_checkout")
    checkout_id = _provider_id(data.get("id"))
    TicketPayment.objects.update_or_create(
        ticket=ticket, defaults={"checkout_id": checkout_id, "checkout_url": url},
    )
    audit(ticket.organization, actor, "marketplace.checkout.started", ticket.pk,
          checkout_id=str(checkout_id), amount_halalas=ticket.quote_halalas, currency="SAR")
    return url


def reconcile(ticket, actor):
    if ticket.organization.is_demo:
        raise PermissionDenied
    if ticket.is_paid:
        return True
    payment = getattr(ticket, "payment", None)
    if ticket.status != Ticket.Status.QUOTED or payment is None:
        return False
    checkout = _fetch_checkout(payment, ticket)
    return _reconcile_checkout(ticket, payment, checkout, actor)


def simulate_payment(ticket, actor):
    if not ticket.organization.is_demo or ticket.status != Ticket.Status.QUOTED or ticket.is_paid:
        raise PermissionDenied
    TicketPayment.objects.create(ticket=ticket, checkout_id=uuid4(), paid_at=timezone.now())
    change_status(ticket, actor, Ticket.Status.IN_PROGRESS, "demo_payment", amount_halalas=ticket.quote_halalas)


def _reconcile_checkout(ticket, payment, checkout, actor):
    if checkout.get("status") != "completed":
        return False
    payment_id = _provider_id(checkout.get("payment_id"))
    try:
        data = moyasar.fetch_payment(payment_id)
    except ValueError as error:
        raise moyasar.MoyasarError("invalid_response") from error
    if not isinstance(data, dict) or _provider_id(data.get("id")) != payment_id:
        raise moyasar.MoyasarError("payment_mismatch")
    _check_amount_and_ticket(data, ticket)
    if data.get("status") != "paid":
        return False
    payment.provider_payment_id = payment_id
    payment.paid_at = timezone.now()
    payment.save(update_fields=["provider_payment_id", "paid_at"])
    change_status(ticket, actor, Ticket.Status.PAID, "paid",
                  provider_payment_id=str(payment_id), amount_halalas=ticket.quote_halalas, currency="SAR")
    change_status(ticket, actor, Ticket.Status.IN_PROGRESS, "started")
    return True


def cancel_unpaid(ticket, actor):
    if ticket.status not in (Ticket.Status.REQUESTED, Ticket.Status.QUOTED) or ticket.is_paid:
        raise moyasar.MoyasarError("ticket_not_cancelable")
    payment = getattr(ticket, "payment", None)
    if payment:
        checkout = _fetch_checkout(payment, ticket)
        if checkout.get("status") == "open":
            checkout = moyasar.hosted_checkout("POST", payment.checkout_id, cancel=True)
        if _provider_id(checkout.get("id")) != payment.checkout_id or checkout.get("status") not in UNPAYABLE:
            raise moyasar.MoyasarError("checkout_not_cancelable")
        audit(ticket.organization, actor, "marketplace.checkout.cancelled", ticket.pk,
              checkout_id=str(payment.checkout_id), provider_status=checkout["status"])
    change_status(ticket, actor, Ticket.Status.CANCELLED, "cancelled")
