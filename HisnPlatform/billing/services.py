import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from notifications.services import notify
from organizations.models import Organization
from organizations.tenancy import audit

from . import moyasar
from .models import ACCESS_STATUSES, PaymentRecord, Subscription, WebhookEvent
from .plans import DEFAULT_PLAN_CODE

logger = logging.getLogger(__name__)

KNOWN_STATUSES = set(Subscription.Status.values)


def _period_end(data):
    for key in ("current_period_end", "next_billing_date", "current_period_ends_at", "ends_at"):
        value = data.get(key)
        if isinstance(value, str):
            parsed = parse_datetime(value)
            if parsed:
                return parsed
    return None


def apply_status(subscription, status, period_end=None, cancel_at_period_end=None, actor=None):
    if status not in KNOWN_STATUSES:
        logger.warning("unknown subscription status %s", status)
        return subscription
    with transaction.atomic():
        subscription = Subscription.objects.select_for_update().get(pk=subscription.pk)
        organization = Organization.objects.select_for_update().get(pk=subscription.organization_id)
        previous = subscription.status
        subscription.status = status
        if period_end:
            subscription.current_period_end = period_end
        if cancel_at_period_end is not None:
            subscription.cancel_at_period_end = cancel_at_period_end
        subscription.last_synced_at = timezone.now()
        subscription.save()
        plan_before = organization.plan_code
        if status in ACCESS_STATUSES:
            organization.plan_code = subscription.plan_code
        elif organization.plan_code == subscription.plan_code:
            organization.plan_code = DEFAULT_PLAN_CODE
        if organization.plan_code != plan_before:
            organization.save(update_fields=["plan_code"])
            audit(organization, actor, "billing.plan_changed", subscription.provider_id,
                  before=plan_before, after=organization.plan_code, status=status, synthetic=subscription.synthetic)
            notify(organization, "billing", {"status": status}, "/app/billing/",
                   f"billing:{subscription.pk}:{status}:{timezone.now():%Y%m%d%H%M}", roles=("owner",))
        if previous != status:
            subscription.orders.filter(status__in=["created", "redirected"]).update(
                status="completed" if status in ACCESS_STATUSES else "failed" if status in ("canceled", "expired") else "redirected"
            )
    return subscription


def reconcile(subscription):
    if subscription.synthetic:
        return subscription
    data = moyasar.fetch_subscription(subscription.provider_id)
    if str(data.get("id")) != subscription.provider_id:
        raise moyasar.MoyasarError("id_mismatch")
    metadata = data.get("metadata") or {}
    if metadata.get("organization") not in (None, str(subscription.organization_id)):
        raise moyasar.MoyasarError("organization_mismatch")
    return apply_status(subscription, data.get("status", ""), _period_end(data),
                        bool(data.get("cancel_at_period_end")) if "cancel_at_period_end" in data else None)


def reconcile_open():
    count = 0
    for subscription in Subscription.objects.filter(synthetic=False, status__in=[
        "initiated", "trialing", "active", "past_due", "paused"
    ]):
        try:
            reconcile(subscription)
            count += 1
        except moyasar.MoyasarError as error:
            logger.warning("reconcile failed for %s: %s", subscription.pk, error.code)
    return count


def verify_webhook_secret(received):
    expected = settings.MOYASAR_WEBHOOK_SECRET
    if not expected or not isinstance(received, str):
        return False
    return secrets.compare_digest(received.encode(), expected.encode())


def handle_webhook(event):
    from core.jobs import enqueue

    data = event.get("data") or {}
    clean = {key: value for key, value in event.items() if key != "secret_token"}
    record, created = WebhookEvent.objects.get_or_create(
        event_id=str(event.get("id"))[:64],
        defaults={"event_type": str(event.get("type", ""))[:60], "live": bool(event.get("live")), "payload": clean},
    )
    if not created:
        return record, False
    if bool(event.get("live")) != (settings.MOYASAR_ENVIRONMENT == "live"):
        record.result = WebhookEvent.Result.IGNORED
        record.detail = "environment_mismatch"
        record.processed_at = timezone.now()
        record.save()
        return record, True
    organization_id = (data.get("metadata") or {}).get("organization")
    organization = Organization.objects.filter(pk=organization_id).first() if str(organization_id or "").isdigit() else None
    record.organization = organization
    if str(record.event_type).startswith("payment_") and data.get("id"):
        enqueue("sync_payment", organization, {"payment": str(data["id"])[:64], "event": record.pk},
                dedupe_key=f"payment:{data['id']}")
    enqueue("reconcile_subscriptions", None, {}, dedupe_key="reconcile:all")
    record.result = WebhookEvent.Result.PROCESSED
    record.processed_at = timezone.now()
    record.save()
    return record, True


def sync_payment(provider_id):
    data = moyasar.fetch_payment(provider_id)
    if str(data.get("id")) != provider_id:
        raise moyasar.MoyasarError("id_mismatch")
    metadata = data.get("metadata") or {}
    organization = Organization.objects.filter(pk=metadata.get("organization")).first() if str(metadata.get("organization") or "").isdigit() else None
    subscription = None
    subscription_id = data.get("subscription_id") or (data.get("source") or {}).get("subscription_id")
    if subscription_id:
        subscription = Subscription.objects.filter(provider_id=str(subscription_id)).first()
        organization = organization or (subscription.organization if subscription else None)
    PaymentRecord.objects.update_or_create(
        provider_id=provider_id,
        defaults={
            "organization": organization, "subscription": subscription,
            "status": str(data.get("status", ""))[:20], "amount_halalas": int(data.get("amount") or 0),
            "currency": str(data.get("currency", "SAR"))[:3],
        },
    )


def request_cancel(subscription, actor):
    if subscription.synthetic:
        subscription.cancel_at_period_end = True
        subscription.save(update_fields=["cancel_at_period_end"])
    else:
        data = moyasar.cancel_subscription(subscription.provider_id)
        apply_status(subscription, data.get("status", subscription.status), _period_end(data), True, actor=actor)
    audit(subscription.organization, actor, "billing.cancel_requested", subscription.provider_id)
    return subscription


SYNTHETIC_TRANSITIONS = {
    "activate": "active",
    "payment_failed": "past_due",
    "recover": "active",
    "cancel": "canceled",
    "expire": "expired",
}


def simulate(organization, plan_code, transition, actor):
    if not organization.is_demo:
        raise PermissionError("synthetic billing is only for demo workspaces")
    status = SYNTHETIC_TRANSITIONS[transition]
    subscription = organization.subscriptions.filter(synthetic=True, status__in=[
        "initiated", "trialing", "active", "past_due", "paused"]).first()
    if subscription is None:
        subscription = Subscription.objects.create(
            organization=organization, plan_code=plan_code, synthetic=True,
            provider_id=f"synthetic-{secrets.token_hex(8)}",
            current_period_end=timezone.now() + timedelta(days=30),
        )
    event_id = f"synthetic-{secrets.token_hex(8)}"
    WebhookEvent.objects.create(event_id=event_id, event_type=f"synthetic_{transition}", organization=organization,
                                payload={"synthetic": True, "transition": transition},
                                result=WebhookEvent.Result.PROCESSED, processed_at=timezone.now())
    if transition in ("payment_failed", "recover", "activate"):
        PaymentRecord.objects.create(organization=organization, subscription=subscription, synthetic=True,
                                     provider_id=f"synthetic-{secrets.token_hex(8)}",
                                     status="failed" if transition == "payment_failed" else "paid", amount_halalas=0)
    return apply_status(subscription, status, actor=actor)
