from ipaddress import ip_address

from axes.helpers import get_client_ip_address
from django.conf import settings
from django.core.cache import cache


def trusted_proxy_client_ip(request):
    """Use the proxy's client address when the immediate peer is trusted."""
    peer = request.META.get("REMOTE_ADDR")
    forwarded = request.META.get("HTTP_X_REAL_IP")
    if peer in settings.HISN_TRUSTED_PROXY_IPS and forwarded:
        try:
            return str(ip_address(forwarded))
        except ValueError:
            pass
    return peer


def client_ip(request):
    """Same resolution as django-axes (``AXES_CLIENT_IP_CALLABLE`` / ipware settings), so a reverse
    proxy is handled in one place for lockouts and these limits."""
    return get_client_ip_address(request) or "unknown"


def hit(scope, request, limit, window_seconds):
    """Count one attempt; ``True`` once ``limit`` attempts were made in the window (F05-5).

    Uses the default cache. With the current LocMem cache each worker process counts on its own,
    so the effective limit is ``limit`` x workers until a shared cache is configured.
    """
    return hit_key(f"hisn-rl:{scope}:{client_ip(request)}", limit, window_seconds)


def hit_key(key, limit, window_seconds):
    """Atomic counter on ``key``: ``True`` once more than ``limit`` hits fell in the window."""
    cache.add(key, 0, window_seconds)
    try:
        count = cache.incr(key)
    except ValueError:  # expired between add and incr
        cache.add(key, 0, window_seconds)
        count = cache.incr(key)
    return count > limit


def clear_key(key):
    cache.delete(key)
