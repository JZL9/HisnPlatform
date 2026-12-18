"""Passive surface checks for the initial website scan (F1).

Every request goes through ``netguard`` (public addresses only, pinned, GET only,
no redirects followed). Results record names, flags and versions only, never
cookie values or file contents.
"""
import re
import time
from datetime import datetime, timezone

from . import failed, not_applicable, passed, unknown
from .netguard import TargetUnavailable, UnsafeTarget, fetch, legacy_tls_accepted

EXPOSURE_DELAY_SECONDS = 0.4
EXPOSURE_READ_BYTES = 4096

SESSION_NAME = re.compile(r"sess|sid|auth|token|login|jwt", re.I)
SCRIPT_READABLE_COOKIE = re.compile(r"csrf|xsrf", re.I)

# A fixed list. Each entry: path, severity, and a test on (status, headers, body)
# that must recognise the real file, so a catch-all 200 page is not reported.
_ENV_LINE = re.compile(rb"^[A-Z][A-Z0-9_]{1,60}=", re.M)


def _not_html(headers, body):
    return b"<html" not in body[:2048].lower() and "html" not in headers.get("content-type", "").lower()


EXPOSURE_PATHS = (
    ("/.git/HEAD", "high",
     lambda h, b: _not_html(h, b) and (b.startswith(b"ref: refs/") or re.fullmatch(rb"[0-9a-f]{40}\s*", b) is not None)),
    ("/.env", "critical", lambda h, b: _not_html(h, b) and len(_ENV_LINE.findall(b)) >= 2),
    ("/wp-config.php.bak", "critical", lambda h, b: _not_html(h, b) and b"DB_PASSWORD" in b),
    ("/backup.zip", "high", lambda h, b: b.startswith(b"PK\x03\x04")),
    ("/backup.sql", "high", lambda h, b: _not_html(h, b) and (b"CREATE TABLE" in b or b"INSERT INTO" in b)),
    ("/server-status", "medium", lambda h, b: b"Apache Server Status" in b),
)
_SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}

# Banner versions known to be out of support. Kept deliberately small and conservative.
OUTDATED = (
    ("php", re.compile(r"php/(\d+)\.(\d+)", re.I), (8, 2)),
    ("apache", re.compile(r"apache/(\d+)\.(\d+)", re.I), (2, 4)),
    ("iis", re.compile(r"microsoft-iis/(\d+)\.(\d+)", re.I), (10, 0)),
    ("wordpress", re.compile(r"wordpress (\d+)\.(\d+)", re.I), (6, 0)),
    ("openssl", re.compile(r"openssl/(\d+)\.(\d+)", re.I), (3, 0)),
)
VERSIONED = re.compile(r"/\d+|drupal \d+|joomla! ?\d+", re.I)
GENERATOR = re.compile(rb"""<meta[^>]+name=["']generator["'][^>]+content=["']([^"']{1,120})""", re.I)
MIXED = re.compile(
    rb"""<(script|iframe|link|img|audio|video|source|object|embed)\b[^>]*?\b(?:src|href|data)\s*=\s*["']http://""",
    re.I,
)
ACTIVE_MIXED = {b"script", b"iframe", b"link", b"object", b"embed"}


def cookie_result(cookies):
    if not cookies:
        return not_applicable("web.cookies", "no_cookies")
    seen = []
    worst = None
    for header in cookies[:20]:
        parts = [part.strip() for part in header.split(";")]
        name = parts[0].split("=", 1)[0][:40]
        flags = {part.split("=", 1)[0].lower(): part.split("=", 1)[1].lower() if "=" in part else ""
                 for part in parts[1:]}
        entry = {
            "name": name,
            "secure": "secure" in flags,
            "httponly": "httponly" in flags,
            "samesite": flags.get("samesite", "")[:10],
        }
        seen.append(entry)
        session_cookie = SESSION_NAME.search(name) and not SCRIPT_READABLE_COOKIE.search(name)
        if session_cookie and (not entry["secure"] or not entry["httponly"]):
            worst = "medium"
        elif (not entry["secure"] or not entry["samesite"]) and worst is None:
            worst = "low"
    if worst:
        return failed("web.cookies", worst, cookies=seen)
    return passed("web.cookies", cookies=seen)


def _outdated(banner):
    for product, pattern, minimum in OUTDATED:
        match = pattern.search(banner)
        if match and (int(match.group(1)), int(match.group(2))) < minimum:
            return product
    return None


def tech_result(headers, body):
    banners = {}
    for key in ("server", "x-powered-by", "x-aspnet-version", "x-aspnetmvc-version", "x-generator"):
        if headers.get(key):
            banners[key] = headers[key][:120]
    match = GENERATOR.search(body or b"")
    if match:
        banners["generator"] = match.group(1).decode("utf-8", "replace")[:120]
    versioned = sorted({value for value in banners.values() if VERSIONED.search(value) or re.search(r"\d+\.\d+", value)})
    outdated = sorted({product for value in banners.values() if (product := _outdated(value))})
    if outdated:
        return failed("web.tech_banner", "medium", banners=banners, outdated=outdated)
    if versioned:
        return failed("web.tech_banner", "low", banners=banners, outdated=[])
    return passed("web.tech_banner", banners=banners)


def mixed_content_result(headers, body):
    if not body or "html" not in headers.get("content-type", "text/html").lower():
        return not_applicable("web.mixed_content", "not_html")
    tags = [match.group(1).lower() for match in MIXED.finditer(body)]
    if not tags:
        return passed("web.mixed_content", insecure_references=0)
    active = sum(1 for tag in tags if tag in ACTIVE_MIXED)
    return failed("web.mixed_content", "medium" if active else "low",
                  insecure_references=len(tags), active=active)


def security_txt_result(hostname, addresses, now=None):
    now = now or datetime.now(timezone.utc)
    try:
        response = fetch(hostname, "https", "/.well-known/security.txt", max_body=EXPOSURE_READ_BYTES,
                         addresses=addresses)
    except (UnsafeTarget, TargetUnavailable):
        return unknown("web.security_txt", "unreachable")
    body = response["body"]
    if response["status"] != 200 or not _not_html(response["headers"], body) or b"contact:" not in body.lower():
        return failed("web.security_txt", "low", present=False)
    expires = re.search(rb"^expires:\s*(\S+)", body, re.I | re.M)
    if expires:
        try:
            when = datetime.fromisoformat(expires.group(1).decode().replace("Z", "+00:00"))
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
            if when < now:
                return failed("web.security_txt", "low", present=True, expired=True)
        except ValueError:
            pass
    return passed("web.security_txt", present=True, expired=False)


def exposure_result(hostname, addresses, sleep=time.sleep):
    found = []
    checked = 0
    for index, (path, severity, matches) in enumerate(EXPOSURE_PATHS):
        if index:
            sleep(EXPOSURE_DELAY_SECONDS)
        try:
            response = fetch(hostname, "https", path, max_body=EXPOSURE_READ_BYTES, addresses=addresses)
        except (UnsafeTarget, TargetUnavailable):
            continue
        checked += 1
        if response["status"] == 200 and matches(response["headers"], response["body"]):
            found.append({"path": path, "severity": severity})
    if not checked:
        return unknown("web.exposure", "unreachable")
    if found:
        worst = min((item["severity"] for item in found), key=_SEVERITY_ORDER.get)
        return failed("web.exposure", worst, exposed=found, checked=checked)
    return passed("web.exposure", exposed=[], checked=checked)


def tls_versions_result(hostname, addresses):
    try:
        accepted = legacy_tls_accepted(hostname, addresses)
    except (UnsafeTarget, TargetUnavailable):
        return unknown("web.tls_versions", "unreachable")
    if accepted is None:
        return unknown("web.tls_versions", "client_unsupported")
    if accepted:
        return failed("web.tls_versions", "medium", legacy_accepted=accepted)
    return passed("web.tls_versions", legacy_accepted=[])


def surface_results(hostname, addresses=None, include_exposure=True):
    """Checks that each need their own request: exposure paths, security.txt, TLS versions."""
    from .netguard import resolve_public_addresses

    controls = ("web.exposure", "web.security_txt", "web.tls_versions")
    try:
        addresses = addresses or resolve_public_addresses(hostname)
    except UnsafeTarget:
        return [unknown(control, "unsafe_target") for control in controls]
    except TargetUnavailable:
        return [unknown(control, "unreachable") for control in controls]
    return [
        exposure_result(hostname, addresses) if include_exposure else unknown("web.exposure", "needs_ownership"),
        security_txt_result(hostname, addresses),
        tls_versions_result(hostname, addresses),
    ]
