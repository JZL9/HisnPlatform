from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

from core.flags import flag_required

from . import permissions
from .services import confirmed_device


def staff_required(platform_admin=False, require_2fa=True):
    """Signed-in, active platform staff with 2FA verified in this session."""

    def decorator(view):
        @flag_required("staff_console")
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            user = request.user
            if not user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not permissions.is_active_staff(user):
                raise PermissionDenied
            if require_2fa and not request.staff_2fa_ok:
                if confirmed_device(user) is None:
                    return redirect("staff:totp_setup")
                return redirect(f"{_url('staff:totp_verify')}?next={request.path}")
            if platform_admin and not permissions.is_platform_admin(user):
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapped

    return decorator


def _url(name):
    from django.urls import reverse

    return reverse(name)
