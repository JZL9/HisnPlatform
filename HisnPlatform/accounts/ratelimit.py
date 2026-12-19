from functools import lru_cache
from ipaddress import ip_address, ip_network

from axes.helpers import get_client_ip_address
from django.conf import settings
from django.core.cache import cache


CLIENT_IP_HEADERS = {
    "cf-connecting-ip": "HTTP_CF_CONNECTING_IP",
    "x-real-ip": "HTTP_X_REAL_IP",
}


@lru_cache(maxsize=8)
def _trusted_networks(entries):
    networks = []
    for entry in entries:
        try:
            networks.append(ip_network(entry.strip()))
        except ValueError:
            continue
    return tuple(networks)


def _is_trusted(peer):
    try:
        address = ip_address(peer)
    except (TypeError, ValueError):
        return False
    return any(address in network for network in _trusted_networks(tuple(settings.HISN_TRUSTED_PROXY_IPS)))


def trusted_proxy_client_ip(request):
    """Read the single header the trusted, directly connected proxy overwrites."""
    peer = request.META.get("REMOTE_ADDR")
    header = CLIENT_IP_HEADERS.get(settings.HISN_TRUSTED_PROXY_HEADER.lower())
    if not header or not _is_trusted(peer):
        return peer
    try:
        return str(ip_address(request.META.get(header, "").strip()))
    except ValueError:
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
