import ssl
from datetime import datetime, timezone
from urllib.parse import urlsplit

from . import failed, passed, unknown
from .netguard import TargetUnavailable, UnsafeTarget, fetch, fetch_root
from .surface_checks import cookie_result, mixed_content_result, tech_result

HEADER_CHECKS = ("x-content-type-options", "frame-protection", "referrer-policy", "content-security-policy",
                 "permissions-policy")
ROOT_BODY_BYTES = 256 * 1024
PAGE_CONTROLS = ("web.cookies", "web.tech_banner", "web.mixed_content")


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
        https = fetch(hostname, "https", "/", max_body=ROOT_BODY_BYTES)
    except UnsafeTarget:
        for control in ("web.https", "web.tls_trust", "web.tls_expiry", "web.hsts", "web.headers", "web.redirect",
                        *PAGE_CONTROLS):
            results.append(unknown(control, "unsafe_target"))
        return results
    except ssl.SSLCertVerificationError as error:
        results.append(passed("web.https", reachable=True))
        results.append(failed("web.tls_trust", "high", trusted=False, error=(error.verify_message or "")[:120]))
        results.append(unknown("web.tls_expiry", "no_tls"))
        results.append(unknown("web.hsts", "no_tls"))
        results.append(unknown("web.headers", "no_tls"))
        results.extend(unknown(control, "no_tls") for control in PAGE_CONTROLS)
    except TargetUnavailable as error:
        results.append(failed("web.https", "high", "unreachable", reachable=False, stage=str(error)))
        for control in ("web.tls_trust", "web.tls_expiry", "web.hsts", "web.headers", *PAGE_CONTROLS):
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
        directives = {part.strip().lower() for part in hsts.split(";")}
        include_subdomains = "includesubdomains" in directives
        preload_eligible = max_age >= 31536000 and include_subdomains and "preload" in directives
        if max_age >= 15552000:
            results.append(passed("web.hsts", max_age=max_age, include_subdomains=include_subdomains,
                                  preload_eligible=preload_eligible))
        else:
            results.append(failed("web.hsts", "low", max_age=max_age, header_present=bool(hsts)))
        present = {
            "x-content-type-options": headers.get("x-content-type-options", "").lower() == "nosniff",
            "frame-protection": bool(headers.get("x-frame-options"))
            or "frame-ancestors" in headers.get("content-security-policy", ""),
            "referrer-policy": bool(headers.get("referrer-policy")),
            "content-security-policy": bool(headers.get("content-security-policy")),
            "permissions-policy": bool(headers.get("permissions-policy")),
        }
        if sum(present.values()) >= 3:
            results.append(passed("web.headers", **present))
        else:
            results.append(failed("web.headers", "low", **present))
        results.append(cookie_result(https.get("cookies", [])))
        results.append(tech_result(headers, https.get("body", b"")))
        results.append(mixed_content_result(headers, https.get("body", b"")))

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
