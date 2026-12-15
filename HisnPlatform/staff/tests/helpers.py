import base64
import os

from django.contrib.auth.models import Group
from django.utils import timezone
from django_otp.oath import totp

from accounts.models import AccountType
from core.testing import make_user
from staff import services
from staff.middleware import SESSION_2FA
from staff.models import StaffMembership, StaffProfile, StaffTOTPDevice
from staff.queues import QueueKind, register_kind

TEST_KEY = base64.urlsafe_b64encode(os.urandom(32)).decode()

register_kind(QueueKind("test_case", "customer_service", "Test case", sla_hours=1))
register_kind(QueueKind("test_review", "moderation", "Test review"))


def make_staff(username, groups=None, enrol=True):
    """Create an active staff user. ``groups``: {group_code: level}."""
    user = make_user(username)
    user.account_type = AccountType.STAFF
    user.save()
    profile = StaffProfile.objects.create(user=user, display_name=username.title())
    for code, level in (groups or {}).items():
        group = Group.objects.get(name=code)
        StaffMembership.objects.create(profile=profile, group=group, level=level)
        user.groups.add(group)
    if enrol:
        key_hex = os.urandom(20).hex()
        StaffTOTPDevice.objects.create(user=user, name="authenticator", confirmed=True,
                                       confirmed_at=timezone.now(), encrypted_key=StaffTOTPDevice.seal(key_hex))
        user.totp_key = bytes.fromhex(key_hex)
    return user


def current_code(user):
    device = services.confirmed_device(user) or StaffTOTPDevice.objects.filter(user=user).first()
    return f"{totp(device.bin_key):06d}"


def sign_in(client, user, verified=True):
    client.force_login(user)
    if verified:
        session = client.session
        session[SESSION_2FA] = user.pk
        session.save()
