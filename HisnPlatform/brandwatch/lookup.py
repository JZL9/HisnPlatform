"""DNS and Certificate Transparency lookups. Network access stays here so tests can mock it."""
import logging

import dns.exception
import dns.resolver
import requests
from django.conf import settings

logger = logging.getLogger(__name__)


def registered(name):
    """(has_address, has_mx) for a name; NXDOMAIN gives (False, False). Errors give None."""
    resolver = dns.resolver.Resolver()
    resolver.lifetime = 3

    def answer(kind):
        try:
            return bool(resolver.resolve(name, kind))
        except (dns.resolver.NoAnswer, dns.resolver.NoNameservers):
            return False

    try:
        has_mx = answer("MX")
        has_address = answer("A") or has_mx
    except dns.resolver.NXDOMAIN:
        return False, False
    except (dns.exception.Timeout, dns.exception.DNSException):
        return None
    return has_address, has_mx


def ct_names(label):
    """Names containing the label in recent certificates (crt.sh). Off unless BRANDWATCH_CT_ENABLED."""
    if not settings.BRANDWATCH_CT_ENABLED or len(label) < 4:
        return set()
    try:
        response = requests.get("https://crt.sh/", params={"q": f"%{label}%", "output": "json", "exclude": "expired"},
                                timeout=20)
        response.raise_for_status()
        rows = response.json()
    except (requests.RequestException, ValueError):
        logger.warning("crt.sh lookup failed")
        return set()
    names = set()
    for row in rows[:2000] if isinstance(rows, list) else []:
        for name in str(row.get("name_value", "")).lower().split("\n"):
            name = name.strip().lstrip("*.")
            if name and len(name) <= 253:
                names.add(name)
    return names
