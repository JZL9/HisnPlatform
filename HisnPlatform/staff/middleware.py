import time

from django.conf import settings
from django.contrib.auth import logout
from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver

SESSION_2FA = "staff_2fa_user"
SESSION_STARTED = "staff_session_started"
SESSION_SEEN = "staff_last_seen"


def mark_2fa_verified(request):
    request.session[SESSION_2FA] = request.user.pk
    request.staff_2fa_ok = True


@receiver(user_logged_in)
def _reset_staff_session(sender, request, user, **kwargs):
    if request is None or not hasattr(request, "session"):
        return
    request.session.pop(SESSION_2FA, None)
    now = int(time.time())
    request.session[SESSION_STARTED] = now
    request.session[SESSION_SEEN] = now


class StaffSecurityMiddleware:
    """Shorter sessions and a 2FA marker for platform staff (F0-SA1, F0-SA5).

    Customer sessions are untouched.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.staff_2fa_ok = False
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and getattr(user, "is_platform_staff", False):
            if self._expired(request) or not self._active(user):
                logout(request)
            else:
                request.staff_2fa_ok = request.session.get(SESSION_2FA) == user.pk
        return self.get_response(request)

    @staticmethod
    def _active(user):
        profile = getattr(user, "staff_profile", None)
        return profile is not None and profile.is_active

    @staticmethod
    def _expired(request):
        now = int(time.time())
        started = request.session.get(SESSION_STARTED)
        seen = request.session.get(SESSION_SEEN)
        if started is None or seen is None:
            return True
        if now - started > settings.STAFF_SESSION_MAX_SECONDS or now - seen > settings.STAFF_SESSION_IDLE_SECONDS:
            return True
        request.session[SESSION_SEEN] = now
        return False
