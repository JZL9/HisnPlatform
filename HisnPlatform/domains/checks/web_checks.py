import re
import ssl
from datetime import datetime, timezone
from urllib.parse import urlsplit

from . import failed, not_applicable, passed, unknown
from .netguard import TargetUnavailable, UnsafeTarget, fetch_root

HEADER_CHECKS = ("x-content-type-options", "frame-protection", "referrer-policy", "content-security-policy")
TLS_CONTROLS = ("web.tls_trust", "web.tls_expiry", "web.hsts", "web.headers", "web.cookies", "web.disclosure")
SESSION_COOKIE_HINTS = ("session", "sess", "sid", "auth", "token", "login", "jwt")
SCRIPT_READABLE_HINTS = ("csrf", "xsrf")
DISCLOSURE_HEADERS = ("server", "x-powered-by", "x-aspnet-version", "x-aspnetmvc-version", "x-generator")
VERSION_PATTERN = re.compile(r"\d+\.\d+")
MAX_LISTED = 10


def parse_cookie(header):
    """Name and lower-case attributes of one Set-Cookie header. The value is never kept."""
    parts = [part.strip() for part in header.split(";")]
    name = parts[0].split("=", 1)[0].strip()[:60]
    attributes = {}
    for part in parts[1:]:
        if part:
            key, _, value = part.partition("=")
            attributes[key.strip().lower()] = value.strip().lower()
    return name, attributes


def is_session_cookie(name):
    lowered = name.lower()
    if any(hint in lowered for hint in SCRIPT_READABLE_HINTS):
        return False
    return any(hint in lowered for hint in SESSION_COOKIE_HINTS)


def check_cookies(cookie_headers):
    if not cookie_headers:
        return not_applicable("web.cookies", "no_cookies")
    missing_secure, missing_httponly, missing_samesite = [], [], []
    session_at_risk = False
    for header in cookie_headers:
        name, attributes = parse_cookie(header)
        if not name:
            continue
        session = is_session_cookie(name)
        if "secure" not in attributes:
            missing_secure.append(name)
            session_at_risk = session_at_risk or session
        if session and "httponly" not in attributes:
            missing_httponly.append(name)
            session_at_risk = True
        if "samesite" not in attributes:
            missing_samesite.append(name)
    observed = {
        "cookies": len(cookie_headers),
        "missing_secure": missing_secure[:MAX_LISTED],
        "missing_httponly": missing_httponly[:MAX_LISTED],
        "missing_samesite": missing_samesite[:MAX_LISTED],
    }
    if session_at_risk:
        return failed("web.cookies", "medium", **observed)
    if missing_secure or missing_samesite:
        return failed("web.cookies", "low", **observed)
    return passed("web.cookies", **observed)


def check_disclosure(headers):
    exposed = {
        name: headers[name][:80]
        for name in DISCLOSURE_HEADERS
        if VERSION_PATTERN.search(headers.get(name, ""))
    }
    if exposed:
        return failed("web.disclosure", "low", exposed=exposed)
    return passed("web.disclosure", checked=[name for name in DISCLOSURE_HEADERS if name in headers])


def certificate_expiry(certificate):
    value = (certificate or {}).get("notAfter")
    if not value:
        return None
    return datetime.fromtimestamp(ssl.cert_time_to_seconds(value), tz=timezone.utc)


def issuer_name(certificate):
    for entry in (certificate or {}).get("issuer", ()):
        for key, value in entry:
            if key == "organizationName":
                return value[:100]
    return ""


def web_results(hostname, now=None):
    now = now or datetime.now(timezone.utc)
    results = []
    https = None
    try:
        https = fetch_root(hostname, "https")
    except UnsafeTarget:
        for control in ("web.https", "web.redirect", *TLS_CONTROLS):
            results.append(unknown(control, "unsafe_target"))
        return results
    except ssl.SSLCertVerificationError as error:
        results.append(passed("web.https", reachable=True))
        results.append(failed("web.tls_trust", "high", trusted=False, error=(error.verify_message or "")[:120]))
        for control in TLS_CONTROLS[1:]:
            results.append(unknown(control, "no_tls"))
    except TargetUnavailable as error:
        results.append(failed("web.https", "high", "unreachable", reachable=False, stage=str(error)))
        for control in TLS_CONTROLS:
            results.append(unknown(control, "no_tls"))

    if https is not None:
        headers = https["headers"]
        results.append(passed("web.https", reachable=True, status=https["status"], tls_version=https["tls_version"]))
        results.append(passed("web.tls_trust", trusted=True, issuer=issuer_name(https["certificate"])))
        expires = certificate_expiry(https["certificate"])
        if expires is None:
            results.append(unknown("web.tls_expiry", "no_tls"))
        else:
            days = (expires - now).days
            observed = {"expires_on": expires.date().isoformat(), "days_left": days}
            if days < 0:
                results.append(failed("web.tls_expiry", "critical", **observed))
            elif days < 14:
                results.append(failed("web.tls_expiry", "high", **observed))
            elif days < 30:
                results.append(failed("web.tls_expiry", "medium", **observed))
            else:
                results.append(passed("web.tls_expiry", **observed))
        hsts = headers.get("strict-transport-security", "")
        max_age = 0
        for part in hsts.split(";"):
            if part.strip().lower().startswith("max-age="):
                try:
                    max_age = int(part.split("=", 1)[1].strip())
                except ValueError:
                    max_age = 0
        if max_age >= 15552000:
            results.append(passed("web.hsts", max_age=max_age))
        else:
            results.append(failed("web.hsts", "low", max_age=max_age, header_present=bool(hsts)))
        present = {
            "x-content-type-options": headers.get("x-content-type-options", "").lower() == "nosniff",
            "frame-protection": bool(headers.get("x-frame-options"))
            or "frame-ancestors" in headers.get("content-security-policy", ""),
            "referrer-policy": bool(headers.get("referrer-policy")),
            "content-security-policy": bool(headers.get("content-security-policy")),
        }
        if sum(present.values()) >= 3:
            results.append(passed("web.headers", **present))
        else:
            results.append(failed("web.headers", "low", **present))
        results.append(check_cookies(https.get("cookies", [])))
        results.append(check_disclosure(headers))

    try:
        plain = fetch_root(hostname, "http")
    except UnsafeTarget:
        results.append(unknown("web.redirect", "unsafe_target"))
        return results
    except TargetUnavailable:
        results.append(passed("web.redirect", http_open=False))
        return results
    location = plain["headers"].get("location", "")
    parts = urlsplit(location)
    if plain["status"] in (301, 302, 307, 308) and parts.scheme == "https" and parts.hostname == hostname:
        results.append(passed("web.redirect", status=plain["status"], permanent=plain["status"] in (301, 308)))
    else:
        target_host = parts.hostname or ""
        results.append(failed(
            "web.redirect", "medium", status=plain["status"],
            redirects_to_https=parts.scheme == "https", same_host=target_host == hostname,
        ))
    return results
