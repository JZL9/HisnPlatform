import json
import logging
import urllib.request
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from core.jobs import enqueue

from .models import Delivery, Notification, NotificationPreference

logger = logging.getLogger(__name__)

ALLOWED_PARAMS = {"asset", "control", "days_left", "expires_on", "reference", "status"}
HOURLY_EXTERNAL_LIMIT = 20


def preference_for(membership):
    preference, _ = NotificationPreference.objects.get_or_create(membership=membership)
    return preference


def notify(organization, kind, params, url, dedupe_key, severity="info", roles=("owner", "analyst"),
           recipients=None, days_left=None):
    from billing.entitlements import has_feature
    from organizations.models import Membership

    clean = {key: value for key, value in (params or {}).items() if key in ALLOWED_PARAMS}
    memberships = Membership.objects.filter(organization=organization).select_related("user")
    if recipients is not None:
        memberships = memberships.filter(user__in=recipients)
    elif roles:
        memberships = memberships.filter(role__in=roles)
    created = []
    for membership in memberships:
        preference = preference_for(membership)
        if days_left is not None and days_left > preference.expiry_reminder_days:
            continue
        try:
            with transaction.atomic():
                notification = Notification.objects.create(
                    organization=organization,
                    recipient=membership.user,
                    kind=kind,
                    severity=severity,
                    params=clean,
                    url=url[:200],
                    dedupe_key=dedupe_key[:160],
                )
        except IntegrityError:
            continue
        created.append(notification)
        _plan_deliveries(notification, preference, organization, has_feature)
    return created


def _plan_deliveries(notification, preference, organization, has_feature):
    channels = []
    if preference.email_enabled and has_feature(organization, "email_alerts"):
        channels.append(Delivery.Channel.EMAIL)
    if preference.telegram_ready and has_feature(organization, "telegram"):
        channels.append(Delivery.Channel.TELEGRAM)
    for channel in channels:
        delivery = Delivery.objects.create(notification=notification, channel=channel)
        if organization.is_demo:
            _skip(delivery, "demo_workspace")
        elif _over_rate_limit(notification.recipient_id, channel):
            _skip(delivery, "rate_limited")
        else:
            transaction.on_commit(lambda pk=delivery.pk: enqueue(
                "deliver_notification", organization, {"delivery": pk}, dedupe_key=f"deliver:{pk}"
            ))


def _skip(delivery, reason):
    delivery.status = Delivery.Status.SKIPPED
    delivery.reason = reason
    delivery.save(update_fields=["status", "reason"])


def _over_rate_limit(user_id, channel):
    since = timezone.now() - timedelta(hours=1)
    return Delivery.objects.filter(
        notification__recipient_id=user_id, channel=channel, created_at__gte=since,
        status__in=[Delivery.Status.SENT, Delivery.Status.PENDING],
    ).count() > HOURLY_EXTERNAL_LIMIT


def telegram_send(chat_id, text):
    token = settings.TELEGRAM_BOT_TOKEN
    if not token:
        raise RuntimeError("telegram_not_configured")
    data = json.dumps({"chat_id": chat_id, "text": text, "disable_web_page_preview": True}).encode()
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage", data=data,
        headers={"Content-Type": "application/json"}, method="POST",
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        body = json.loads(response.read(64 * 1024))
    if not body.get("ok"):
        raise RuntimeError("telegram_rejected")


def deliver(delivery_id):
    from django.utils import translation

    from .email import send_templated_email

    delivery = Delivery.objects.select_related("notification__recipient", "notification__organization").get(pk=delivery_id)
    if delivery.status != Delivery.Status.PENDING:
        return delivery
    notification = delivery.notification
    link = f"{settings.SITE_URL}{notification.url}" if notification.url else settings.SITE_URL
    delivery.attempts += 1
    try:
        with translation.override(settings.LANGUAGE_CODE):
            if delivery.channel == Delivery.Channel.EMAIL:
                send_templated_email(notification.recipient.email, "alert", {
                    "message": notification.message, "link": link,
                    "organization": notification.organization.name,
                })
            else:
                from organizations.models import Membership

                membership = Membership.objects.get(organization=notification.organization, user=notification.recipient)
                preference = preference_for(membership)
                if not preference.telegram_ready:
                    _skip(delivery, "not_opted_in")
                    return delivery
                telegram_send(preference.telegram_chat_id, "HISN: you have a new alert. Open HISN to view it: " + link)
    except Exception as error:
        delivery.reason = type(error).__name__[:60]
        delivery.status = Delivery.Status.FAILED if delivery.attempts >= 3 else Delivery.Status.PENDING
        delivery.save(update_fields=["attempts", "reason", "status"])
        if delivery.status == Delivery.Status.PENDING:
            raise
        return delivery
    delivery.status = Delivery.Status.SENT
    delivery.sent_at = timezone.now()
    delivery.save(update_fields=["attempts", "status", "sent_at"])
    return delivery
