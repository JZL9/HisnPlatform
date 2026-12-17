"""Two-step sign-in for customer accounts (companies and consultants).

Reuses the staff console's encrypted TOTP device and single-use recovery codes, which belong to a user
rather than to staff. A password alone never starts a session once two-step sign-in is on: the sign-in
waits in the session for at most five minutes until a code from the authenticator app, or a recovery
code, completes it.
"""
import logging
import secrets
import time

from django.utils import timezone

from integrations import crypto
from staff.models import RecoveryCode, StaffTOTPDevice
from staff.services import provisioning_uri, regenerate_recovery_codes, use_recovery_code

PENDING = "hisn-2fa-pending"
PENDING_SECONDS = 300
VERIFY_LIMIT = 5
VERIFY_WINDOW_SECONDS = 15 * 60
BROKEN = "broken"  # the authenticator secret cannot be read; only recovery codes can sign in

logger = logging.getLogger(__name__)


def _totp_ok(device, code):
    """Check a code, or return None when the stored secret cannot be decrypted (key changed or removed)."""
    try:
        return device.verify_token(code)
    except crypto.CredentialsUnavailable:
        logger.error("two-step secret for user %s cannot be decrypted; check CREDENTIALS_ENCRYPTION_KEY", device.user_id)
        return None


def available():
    """Secrets are stored encrypted, so two-step sign-in needs the encryption key."""
    return crypto.is_configured()


def device_for(user):
    return StaffTOTPDevice.objects.filter(user=user, confirmed=True).first()


def is_on(user):
    return device_for(user) is not None


def blocked_for(user):
    """Shared demo accounts must stay open to every visitor, and staff have their own console flow."""
    if user.is_platform_staff:
        return "staff"
    if user.memberships.filter(organization__is_demo=True).exists():
        return "demo"
    return ""


def start(user):
    """The pending device and its otpauth URI. A pending device sealed with an older key is replaced."""
    device = StaffTOTPDevice.objects.filter(user=user, confirmed=False).first()
    if device is not None:
        try:
            return device, provisioning_uri(device)
        except crypto.CredentialsUnavailable:
            device.delete()
    device = StaffTOTPDevice.objects.create(user=user, name="authenticator", confirmed=False,
                                            encrypted_key=StaffTOTPDevice.seal(secrets.token_hex(20)))
    return device, provisioning_uri(device)


def confirm(user, token):
    """Confirm the pending device with its first code. Returns the recovery codes, or None for a wrong code."""
    device = StaffTOTPDevice.objects.filter(user=user, confirmed=False).first()
    if device is None or not _totp_ok(device, token):
        return None
    device.confirmed = True
    device.confirmed_at = timezone.now()
    device.save(update_fields=["confirmed", "confirmed_at"])
    return regenerate_recovery_codes(user)


def check(user, code):
    """A current authenticator code, or an unused recovery code.

    Returns "totp", "recovery", "" for a wrong code, or BROKEN when the authenticator cannot be checked
    on this server and the code was not a recovery code either.
    """
    device = device_for(user)
    if device is None:
        return ""
    totp = _totp_ok(device, code)
    if totp:
        return "totp"
    if use_recovery_code(user, code):
        return "recovery"
    return BROKEN if totp is None else ""


def recovery_left(user):
    return RecoveryCode.objects.filter(user=user, used_at__isnull=True).count()


def turn_off(user):
    StaffTOTPDevice.objects.filter(user=user).delete()
    RecoveryCode.objects.filter(user=user).delete()


def new_recovery_codes(user):
    return regenerate_recovery_codes(user)


def hold(request, user, next_url):
    request.session[PENDING] = {"user": user.pk, "backend": user.backend, "at": int(time.time()), "next": next_url}


def held(request):
    pending = request.session.get(PENDING)
    if not pending or time.time() - pending.get("at", 0) > PENDING_SECONDS:
        request.session.pop(PENDING, None)
        return None
    return pending


def release(request):
    request.session.pop(PENDING, None)
