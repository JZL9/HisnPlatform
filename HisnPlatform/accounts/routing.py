"""Where each kind of account lands after signing in (UX4)."""

from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

from core.flags import flag_enabled

from .models import AccountType

AREAS = {
    AccountType.COMPANY: ("/app/", "/accounts/"),
    AccountType.CONSULTANT: ("/consultant/", "/accounts/"),
    AccountType.STAFF: ("/staff/",),
}


def home_for(user):
    if user.account_type == AccountType.STAFF:
        return reverse("staff:dashboard")
    if user.account_type == AccountType.CONSULTANT:
        from consultants.models import ConsultantProfile

        verified = ConsultantProfile.objects.filter(user=user, status=ConsultantProfile.Status.VERIFIED).exists()
        return reverse("consultants:overview" if verified and flag_enabled("marketplace") else "consultants:home")
    return reverse("core:overview")


def safe_next(user, target, request):
    """``target`` if it is on this site and inside the account's own area, else ``None``."""
    if not target:
        return None
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()},
                                           require_https=request.is_secure()):
        return None
    if not target.startswith("/") or target.startswith("//"):
        return None
    prefixes = AREAS.get(user.account_type, ())
    return target if target.startswith(prefixes) else None


def destination(user, target, request):
    return safe_next(user, target, request) or home_for(user)
