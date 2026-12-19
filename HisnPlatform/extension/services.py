import secrets
from datetime import timedelta

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from billing.entitlements import has_feature, plan_for
from integrations.crypto import encrypt
from organizations.tenancy import audit

from .models import ExtensionDevice, ExtensionKey, WarningSettings, hash_secret, new_key

GRACE = timedelta(days=3)
FALLBACK_PERIOD = timedelta(days=7)
DAILY_CHECKS = 5000


class ActivationError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def seats_for(organization):
    return plan_for(organization).extension_seats


def entitled_until(organization):
    """When this workspace's right to use the extension ends: the paid period plus a short grace."""
    if organization.is_demo:
        return timezone.now() + timedelta(days=30)
    if seats_for(organization) == 0:
        return None
    subscription = organization.subscriptions.filter(
        status__in=["trialing", "active", "past_due"]).order_by("-current_period_end").first()
    if subscription and subscription.current_period_end:
        return subscription.current_period_end + GRACE
    return timezone.now() + FALLBACK_PERIOD


def active_devices(organization):
    return ExtensionDevice.objects.filter(organization=organization, revoked_at=None, expires_at__gt=timezone.now())


def ensure_key(organization, actor):
    existing = ExtensionKey.objects.filter(organization=organization).first()
    return existing or rotate_key(organization, actor)


def rotate_key(organization, actor):
    """A new key. Browsers already activated keep working; only new activations need the new key."""
    key = new_key()
    record, _created = ExtensionKey.objects.update_or_create(organization=organization, defaults=dict(
        key_hash=hash_secret(key), encrypted_key=encrypt({"key": key}), created_by=actor))
    audit(organization, actor, "extension.key_created", record.pk)
    return record


def activate(key, device_id, label):
    record = ExtensionKey.objects.select_related("organization").filter(key_hash=hash_secret(key or "")).first()
    if record is None:
        raise ActivationError("invalid_key")
    organization = record.organization
    until = entitled_until(organization)
    if until is None:
        raise ActivationError("not_included")
    token = secrets.token_urlsafe(32)
    with transaction.atomic():
        from organizations.models import Organization

        Organization.objects.select_for_update().get(pk=organization.pk)
        devices = active_devices(organization)
        same = devices.filter(device_id=device_id).first()
        if same is None and devices.count() >= seats_for(organization):
            # Every fresh demo browser is a new device; free the seat used longest ago instead of refusing.
            oldest = devices.order_by("last_seen_at", "pk").first() if organization.is_demo else None
            if oldest is None:
                raise ActivationError("no_seats")
            oldest.revoked_at = timezone.now()
            oldest.save(update_fields=["revoked_at"])
        if same:
            same.revoked_at = timezone.now()
            same.save(update_fields=["revoked_at"])
        device = ExtensionDevice.objects.create(organization=organization, device_id=device_id[:64],
                                                label=(label or "")[:120], token_hash=hash_secret(token),
                                                expires_at=until, last_seen_at=timezone.now())
    audit(organization, None, "extension.activated", device.pk, label=device.label)
    return device, token


def device_for(token):
    """The device for a token, refreshed against the current plan; raises ActivationError when it must stop."""
    device = ExtensionDevice.objects.select_related("organization").filter(token_hash=hash_secret(token or "")).first()
    if device is None or device.revoked_at:
        raise ActivationError("revoked")
    organization = device.organization
    until = entitled_until(organization)
    now = timezone.now()
    if until is None or until <= now:
        raise ActivationError("subscription_ended")
    seats = seats_for(organization)
    allowed = list(active_devices(organization).values_list("pk", flat=True)[:seats])
    if device.pk not in allowed:
        raise ActivationError("no_seats")
    fields = {}
    if device.expires_at != until:
        fields["expires_at"] = until
    if not device.last_seen_at or now - device.last_seen_at > timedelta(minutes=10):
        fields["last_seen_at"] = now
    if device.checks_day != now.date():
        fields.update(checks_day=now.date(), checks_today=0)
    if fields:
        ExtensionDevice.objects.filter(pk=device.pk).update(**fields)
        for name, value in fields.items():
            setattr(device, name, value)
    return device


def count_check(device):
    """Returns False once a device passes its daily limit."""
    updated = ExtensionDevice.objects.filter(pk=device.pk, checks_today__lt=DAILY_CHECKS).update(
        checks_today=F("checks_today") + 1)
    return bool(updated)


def can_customize(organization):
    return has_feature(organization, "extension_custom")


def warning_settings(organization):
    """The workspace's saved warning settings, or None when there are none or the plan does not include them."""
    if not can_customize(organization):
        return None
    return WarningSettings.objects.filter(organization=organization).first()


def trusted_hosts(organization):
    settings = warning_settings(organization)
    return settings.trusted_hosts() if settings else []


def report_target(contact):
    """How the warning's Report button reaches IT: an email address or an https:// page."""
    if not contact:
        return None
    return {"kind": "url" if contact.lower().startswith("https://") else "email", "address": contact}


def policy_for(organization):
    """What the extension needs to draw the warning. Changes in "version" tell browsers to recheck sites."""
    domain = organization.domains.filter(status="verified").order_by("pk").values_list("name", flat=True).first()
    policy = {"version": "standard", "sample_domain": domain or ""}
    if not can_customize(organization):
        return policy
    settings = WarningSettings.objects.filter(organization=organization).first()
    policy.update(version="custom", company=organization.name)
    if settings:
        policy.update(
            version=f"custom-{settings.updated_at.timestamp():.6f}", accent=settings.accent_color,
            message=settings.message, report=report_target(settings.report_contact),
            block_dangerous=settings.block_dangerous,
        )
    return policy


def save_warning_settings(form, organization, actor):
    settings = form.save(commit=False)
    settings.organization = organization
    settings.updated_by = actor
    settings.save()
    audit(organization, actor, "extension.warning_updated", settings.pk,
          block_dangerous=settings.block_dangerous, trusted_sites=len(settings.trusted_hosts()))
    return settings


def revoke(device, actor):
    if device.revoked_at is None:
        device.revoked_at = timezone.now()
        device.save(update_fields=["revoked_at"])
        audit(device.organization, actor, "extension.device_removed", device.pk, label=device.label)
