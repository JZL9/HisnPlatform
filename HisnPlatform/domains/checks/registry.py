import json
import urllib.error
import urllib.request
from datetime import datetime, timezone
from urllib.parse import urlsplit

from django.core.cache import cache

from . import failed, passed, unknown

BOOTSTRAP_URL = "https://data.iana.org/rdap/dns.json"
MAX_BYTES = 512 * 1024
TIMEOUT = 8


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def _get_json(url):
    if urlsplit(url).scheme != "https":
        raise ValueError("https only")
    request = urllib.request.Request(url, headers={"Accept": "application/rdap+json, application/json"})
    with _opener.open(request, timeout=TIMEOUT) as response:
        body = response.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise ValueError("response too large")
    return json.loads(body)


def rdap_base_for(tld):
    services = cache.get("hisn:rdap-bootstrap")
    if services is None:
        services = _get_json(BOOTSTRAP_URL).get("services", [])
        cache.set("hisn:rdap-bootstrap", services, 24 * 3600)
    for tlds, urls in services:
        if tld in tlds:
            for url in urls:
                if url.startswith("https://"):
                    return url.rstrip("/") + "/"
    return None


def check_domain_expiry(domain_name, now=None):
    now = now or datetime.now(timezone.utc)
    labels = domain_name.split(".")
    registrable = ".".join(labels[-2:])
    try:
        base = rdap_base_for(labels[-1])
    except (urllib.error.URLError, ValueError, OSError):
        return unknown("domain.expiry", "registry_unsupported")
    if base is None:
        return unknown("domain.expiry", "registry_unsupported")
    try:
        data = _get_json(f"{base}domain/{registrable}")
    except (urllib.error.URLError, ValueError, OSError):
        return unknown("domain.expiry", "registry_unsupported")
    for event in data.get("events", []):
        if event.get("eventAction") == "expiration":
            try:
                expires = datetime.fromisoformat(event["eventDate"].replace("Z", "+00:00"))
            except (KeyError, ValueError):
                break
            days = (expires - now).days
            observed = {"expires_on": expires.date().isoformat(), "days_left": days, "registry": urlsplit(base).hostname}
            if days < 30:
                return failed("domain.expiry", "high" if days < 7 else "medium", **observed)
            return passed("domain.expiry", **observed)
    return unknown("domain.expiry", "registry_unsupported")
