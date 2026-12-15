import base64
import secrets
from datetime import timedelta
from urllib.parse import quote

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import AccountType
from organizations.tenancy import scrub

from . import permissions
from .models import (
    Level,
    PlatformSetting,
    QueueItem,
    QueueNote,
    RecoveryCode,
    StaffAuditEvent,
    StaffGroup,
    StaffInvitation,
    StaffMembership,
    StaffProfile,
    StaffTOTPDevice,
    hash_token,
)
from .queues import kind_for
from .settings_registry import SPECS, InvalidSetting, get_setting

INVITATION_TTL = timedelta(hours=72)
RECOVERY_CODE_COUNT = 10
ISSUER = "HISN"


class StaffError(Exception):
    """A refused staff action, with a short code for the UI."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


class QueueConflict(StaffError):
    pass


# ---------------------------------------------------------------- audit

def _client_ip(request):
    return request.META.get("REMOTE_ADDR") if request is not None else None


def audit_staff(actor, action, target=None, *, before=None, after=None, reason="", organization=None,
                request=None):
    target_type = target_id = ""
    if target is not None:
        target_type = f"{target._meta.app_label}.{target._meta.model_name}"
        target_id = str(target.pk)
    return StaffAuditEvent.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action, target_type=target_type, target_id=target_id, organization=organization,
        before=scrub(before), after=scrub(after), reason=(reason or "")[:500], ip=_client_ip(request),
    )


def _require_admin(actor):
    if not permissions.is_platform_admin(actor):
        raise PermissionDenied


# ---------------------------------------------------------------- invitations

def group_for(code):
    if code not in StaffGroup.values:
        raise StaffError("unknown_group")
    return Group.objects.get(name=code)


def invite_staff(actor, email, group_code, level, reason="", request=None, bootstrap=False):
    """Create an invitation. Returns ``(invitation, raw_token)``; only the hash is stored."""
    if not bootstrap:
        _require_admin(actor)
    if level not in Level.values:
        raise StaffError("unknown_level")
    email = email.strip().lower()
    if get_user_model().objects.filter(email__iexact=email).exclude(account_type=AccountType.STAFF).exists():
        raise StaffError("email_in_use")
    raw = secrets.token_urlsafe(32)
    try:
        with transaction.atomic():
            invitation = StaffInvitation.objects.create(
                email=email, group=group_for(group_code), level=level, token_hash=hash_token(raw),
                invited_by=actor if getattr(actor, "is_authenticated", False) else None,
                expires_at=timezone.now() + INVITATION_TTL,
            )
    except IntegrityError:
        raise StaffError("already_invited") from None
    audit_staff(actor, "staff.invited", invitation, after={"email": email, "group": group_code, "level": level},
                reason=reason, request=request)
    return invitation, raw


def open_invitation(raw_token):
    invitation = StaffInvitation.objects.select_related("group").filter(token_hash=hash_token(raw_token or "")).first()
    if invitation is None or not invitation.is_open:
        return None
    return invitation


def revoke_invitation(actor, invitation, reason="", request=None):
    _require_admin(actor)
    if invitation.accepted_at or invitation.revoked_at:
        raise StaffError("closed")
    invitation.revoked_at = timezone.now()
    invitation.save(update_fields=["revoked_at"])
    audit_staff(actor, "staff.invitation_revoked", invitation, reason=reason, request=request)


def accept_invitation(raw_token, password, display_name, request=None):
    """The only path that creates a staff account. Group and level come from the invitation."""
    User = get_user_model()
    with transaction.atomic():
        invitation = open_invitation(raw_token)
        if invitation is None:
            raise StaffError("invalid_invitation")
        invitation = StaffInvitation.objects.select_for_update().get(pk=invitation.pk)
        if not invitation.is_open:
            raise StaffError("invalid_invitation")
        user = User.objects.filter(email__iexact=invitation.email).first()
        if user is not None and user.account_type != AccountType.STAFF:
            raise StaffError("email_in_use")
        if user is None:
            user = User(username=invitation.email, email=invitation.email)
        validate_password(password, user)
        user.account_type = AccountType.STAFF
        user.is_staff = False
        user.is_superuser = False
        user.email_verified_at = user.email_verified_at or timezone.now()
        user.set_password(password)
        user.save()
        profile, _ = StaffProfile.objects.get_or_create(
            user=user, defaults={"display_name": display_name[:120] or invitation.email,
                                 "invited_by": invitation.invited_by},
        )
        _set_membership(profile, invitation.group, invitation.level, invitation.invited_by)
        invitation.accepted_at = timezone.now()
        invitation.accepted_user = user
        invitation.save(update_fields=["accepted_at", "accepted_user"])
    audit_staff(user, "staff.invitation_accepted", invitation,
                after={"group": invitation.group.name, "level": invitation.level}, request=request)
    return user


# ---------------------------------------------------------------- memberships

def _set_membership(profile, group, level, created_by):
    membership, created = StaffMembership.objects.get_or_create(
        profile=profile, group=group, defaults={"level": level, "created_by": created_by},
    )
    if not created and membership.level != level:
        membership.level = level
        membership.save(update_fields=["level"])
    profile.user.groups.add(group)
    return membership


def set_membership(actor, profile, group_code, level, reason="", request=None):
    _require_admin(actor)
    if level not in Level.values:
        raise StaffError("unknown_level")
    group = group_for(group_code)
    before = {m.group.name: m.level for m in profile.memberships.select_related("group")}
    _set_membership(profile, group, level, actor)
    after = {m.group.name: m.level for m in profile.memberships.select_related("group")}
    audit_staff(actor, "staff.membership_set", profile, before=before, after=after, reason=reason, request=request)


def remove_membership(actor, profile, group_code, reason="", request=None):
    _require_admin(actor)
    group = group_for(group_code)
    if profile.user_id == actor.pk and group_code == StaffGroup.PLATFORM_ADMIN:
        raise StaffError("self_lockout")
    before = {m.group.name: m.level for m in profile.memberships.select_related("group")}
    profile.memberships.filter(group=group).delete()
    profile.user.groups.remove(group)
    audit_staff(actor, "staff.membership_removed", profile, before=before,
                after={m.group.name: m.level for m in profile.memberships.select_related("group")},
                reason=reason, request=request)


def deactivate_staff(actor, profile, reason, request=None):
    _require_admin(actor)
    if not reason.strip():
        raise StaffError("reason_required")
    if profile.user_id == actor.pk:
        raise StaffError("self_lockout")
    with transaction.atomic():
        profile.deactivated_at = timezone.now()
        profile.deactivated_reason = reason[:500]
        profile.save(update_fields=["deactivated_at", "deactivated_reason"])
        profile.user.is_active = False
        profile.user.save(update_fields=["is_active"])
    audit_staff(actor, "staff.deactivated", profile, before={"active": True}, after={"active": False},
                reason=reason, request=request)


# ---------------------------------------------------------------- two-factor

def confirmed_device(user):
    return StaffTOTPDevice.objects.filter(user=user, confirmed=True).first()


def start_enrolment(user):
    """Return an unconfirmed device and its otpauth URI. Reuses a pending device."""
    if confirmed_device(user):
        raise StaffError("already_enrolled")
    device = StaffTOTPDevice.objects.filter(user=user, confirmed=False).first()
    if device is None:
        device = StaffTOTPDevice.objects.create(
            user=user, name="authenticator", confirmed=False,
            encrypted_key=StaffTOTPDevice.seal(secrets.token_hex(20)),
        )
    return device, provisioning_uri(device)


def provisioning_uri(device):
    secret = base64.b32encode(device.bin_key).decode().rstrip("=")
    label = quote(f"{ISSUER}:{device.user.email}")
    return (f"otpauth://totp/{label}?secret={secret}&issuer={ISSUER}"
            f"&algorithm=SHA1&digits={device.digits}&period={device.step}")


def confirm_enrolment(user, token, request=None):
    """Confirm the pending device with a first code. Returns the raw recovery codes (shown once)."""
    device = StaffTOTPDevice.objects.filter(user=user, confirmed=False).first()
    if device is None or not device.verify_token(token):
        raise StaffError("bad_code")
    device.confirmed = True
    device.confirmed_at = timezone.now()
    device.save(update_fields=["confirmed", "confirmed_at"])
    codes = regenerate_recovery_codes(user)
    audit_staff(user, "staff.2fa_enrolled", device, request=request)
    return codes


def _new_recovery_code():
    raw = base64.b32encode(secrets.token_bytes(15)).decode()  # 120 bits
    return "-".join(raw[i:i + 6] for i in range(0, 24, 6))


def _normalize_code(code):
    return "".join(ch for ch in (code or "").upper() if ch.isalnum())


def regenerate_recovery_codes(user):
    with transaction.atomic():
        RecoveryCode.objects.filter(user=user).delete()
        codes = [_new_recovery_code() for _ in range(RECOVERY_CODE_COUNT)]
        RecoveryCode.objects.bulk_create(
            [RecoveryCode(user=user, code_hash=hash_token(_normalize_code(code))) for code in codes]
        )
    return codes


def use_recovery_code(user, code):
    normalized = _normalize_code(code)
    if len(normalized) != 24:
        return False
    updated = RecoveryCode.objects.filter(
        user=user, code_hash=hash_token(normalized), used_at__isnull=True,
    ).update(used_at=timezone.now())
    return updated == 1


# ---------------------------------------------------------------- queue

def create_item(kind_code, title, *, subject=None, organization=None, priority=1, due_at=None):
    kind = kind_for(kind_code)
    item = QueueItem(queue=kind.queue, kind=kind.code, title=title[:200], organization=organization,
                     priority=priority, due_at=due_at or timezone.now() + timedelta(hours=kind.sla_hours))
    if subject is not None:
        item.subject = subject
    item.save()
    return item


def _snapshot(item):
    return {"status": item.status, "assignee": item.assignee_id}


def claim(actor, item, request=None):
    if not permissions.can_claim(actor, item):
        raise PermissionDenied
    with transaction.atomic():
        locked = QueueItem.objects.select_for_update().get(pk=item.pk)
        if locked.status != QueueItem.Status.OPEN or locked.assignee_id is not None:
            raise QueueConflict("taken")
        before = _snapshot(locked)
        locked.status = QueueItem.Status.CLAIMED
        locked.assignee = actor
        locked.save(update_fields=["status", "assignee"])
    audit_staff(actor, "queue.claimed", locked, before=before, after=_snapshot(locked),
                organization=locked.organization, request=request)
    return locked


def assign(actor, item, assignee, reason="", request=None):
    if not permissions.can_assign(actor, item, assignee):
        raise PermissionDenied
    with transaction.atomic():
        locked = QueueItem.objects.select_for_update().get(pk=item.pk)
        if locked.status == QueueItem.Status.DONE:
            raise QueueConflict("closed")
        before = _snapshot(locked)
        locked.assignee = assignee
        locked.status = QueueItem.Status.CLAIMED
        locked.save(update_fields=["status", "assignee"])
    audit_staff(actor, "queue.assigned", locked, before=before, after=_snapshot(locked), reason=reason,
                organization=locked.organization, request=request)
    return locked


def add_note(actor, item, body, request=None):
    if not permissions.can_view_queue(actor, item.queue):
        raise PermissionDenied
    body = body.strip()
    if not body:
        raise StaffError("empty")
    note = QueueNote.objects.create(item=item, author=actor, body=body[:2000])
    audit_staff(actor, "queue.note_added", item, organization=item.organization, request=request)
    return note


def close_item(actor, item, outcome, reason, request=None):
    if not (permissions.is_lead(actor, item.queue) or item.assignee_id == actor.pk):
        raise PermissionDenied
    if not reason.strip():
        raise StaffError("reason_required")
    with transaction.atomic():
        locked = QueueItem.objects.select_for_update().get(pk=item.pk)
        before = _snapshot(locked)
        locked.status = QueueItem.Status.DONE
        locked.outcome = outcome[:60]
        locked.closed_at = timezone.now()
        locked.save(update_fields=["status", "outcome", "closed_at"])
    audit_staff(actor, "queue.closed", locked, before=before, after={**_snapshot(locked), "outcome": outcome},
                reason=reason, organization=locked.organization, request=request)
    return locked


def grant_customer_view(actor, item, request=None):
    """Staff see customer data only through a queue item that grants it; every view is audited."""
    if item.organization is None or not permissions.can_view_queue(actor, item.queue):
        raise PermissionDenied
    audit_staff(actor, "staff.view_customer_data", item, organization=item.organization, request=request)
    return item.organization


# ---------------------------------------------------------------- settings

def set_setting(actor, key, raw_value, reason, request=None):
    _require_admin(actor)
    if key not in SPECS:
        raise InvalidSetting(key)
    if not reason.strip():
        raise StaffError("reason_required")
    spec = SPECS[key]
    value = spec.parse(raw_value)
    before = spec.to_json(get_setting(key))
    PlatformSetting.objects.update_or_create(key=key, defaults={"value": spec.to_json(value), "updated_by": actor})
    audit_staff(actor, "settings.changed", None, before={key: before}, after={key: spec.to_json(value)},
                reason=reason, request=request)
    return value
