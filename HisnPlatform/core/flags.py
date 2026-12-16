"""Feature flags: every new HISN 2.0 surface ships dark until its flag is on.

Defaults live here. Deployments override them with the HISN_FLAGS_ON and
HISN_FLAGS_OFF environment variables (comma-separated names), read in settings.
"""
from functools import wraps

from django.conf import settings
from django.http import Http404

DEFAULTS = {
    "landing_v2": False,
    "staff_console": True,
    "marketplace": False,
    "scan_ai": False,
    "mailguard": False,
    "awareness": False,
    "brandwatch": False,
    "pentest": False,
    "moderation": False,
    "extension": False,
}


class UnknownFlag(KeyError):
    pass


def flag_enabled(name):
    if name not in DEFAULTS:
        raise UnknownFlag(name)
    if name in getattr(settings, "HISN_FLAGS_OFF", ()):
        return False
    if name in getattr(settings, "HISN_FLAGS_ON", ()):
        return True
    return DEFAULTS[name]


def flag_required(name):
    if name not in DEFAULTS:
        raise UnknownFlag(name)

    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if not flag_enabled(name):
                raise Http404
            return view(request, *args, **kwargs)

        return wrapped

    return decorator
