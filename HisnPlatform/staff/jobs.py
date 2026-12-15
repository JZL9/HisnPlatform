from django.utils import timezone

from core.jobs import handler

from .models import StaffInvitation


@handler("staff_expire_invitations")
def expire_invitations(job):
    """Revoke invitations past their expiry so the email can be invited again. Idempotent."""
    return StaffInvitation.objects.filter(
        accepted_at__isnull=True, revoked_at__isnull=True, expires_at__lt=timezone.now(),
    ).update(revoked_at=timezone.now())
