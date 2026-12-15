import socket
import ssl
import time
from dataclasses import dataclass
from datetime import datetime, timezone

import dns.exception
import dns.resolver
import requests

from .models import CheckResult
from .verification import VerificationError, find_txt_records

PASS = CheckResult.Outcome.PASS
WARN = CheckResult.Outcome.WARN
FAIL = CheckResult.Outcome.FAIL
ERROR = CheckResult.Outcome.ERROR
HIGH = CheckResult.Severity.HIGH
MEDIUM = CheckResult.Severity.MEDIUM
LOW = CheckResult.Severity.LOW

HTTP_TIMEOUT = 10
SLOW_RESPONSE_MS = 3000
SECURITY_HEADERS = (
    "Strict-Transport-Security",
    "Content-Security-Policy",
    "X-Content-Type-Options",
    "X-Frame-Options",
    "Referrer-Policy",
    "Permissions-Policy",
)


@dataclass
class Result:
    code: str
    title: str
    outcome: str
    severity: str = ""
    detail: str = ""
    recommendation: str = ""


def check_website(name):
    title = "Website availability"
    try:
        started = time.monotonic()
        response = requests.get(
            f"https://{name}",
            timeout=HTTP_TIMEOUT,
            headers={"User-Agent": "HisnScanner/1.0"},
        )
        elapsed_ms = int((time.monotonic() - started) * 1000)
    except requests.exceptions.SSLError:
        return Result("website", title, FAIL, HIGH, "The HTTPS connection failed because of the certificate.",
                      "Install a valid SSL certificate from your hosting panel."), None
    except requests.RequestException:
        return Result("website", title, FAIL, HIGH, "The website did not respond over HTTPS.",
                      "Make sure the site is online and HTTPS is enabled."), None

    if response.status_code >= 500:
        return Result("website", title, FAIL, HIGH, f"The server returned error {response.status_code}.",
                      "Check your server or hosting logs."), response
    if elapsed_ms > SLOW_RESPONSE_MS:
        return Result("website", title, WARN, LOW, f"The site responded slowly ({elapsed_ms} ms).",
                      "Ask your host about caching or a faster plan."), response
    return Result("website", title, PASS, detail=f"Online, responded in {elapsed_ms} ms."), response


def check_security_headers(response):
    title = "Security headers"
    if response is None:
        return Result("security_headers", title, ERROR, detail="Skipped because the website did not respond.")

    missing = [header for header in SECURITY_HEADERS if header not in response.headers]
    if not missing:
        return Result("security_headers", title, PASS, detail="All recommended headers are present.")

    outcome = WARN if len(missing) <= 2 else FAIL
    return Result("security_headers", title, outcome, MEDIUM,
                  f"Missing {len(missing)} of {len(SECURITY_HEADERS)}: {', '.join(missing)}.",
                  "Ask your developer or host to add the missing headers.")


def check_ssl_expiry(name):
    title = "SSL certificate"
    context = ssl.create_default_context()
    try:
        with socket.create_connection((name, 443), timeout=HTTP_TIMEOUT) as sock:
            with context.wrap_socket(sock, server_hostname=name) as secure_sock:
                cert = secure_sock.getpeercert()
    except ssl.SSLCertVerificationError:
        return Result("ssl_expiry", title, FAIL, HIGH, "The certificate is not valid for this domain.",
                      "Install a valid certificate that covers this domain.")
    except OSError:
        return Result("ssl_expiry", title, ERROR, detail="Could not connect on port 443.")

    expires_at = datetime.fromtimestamp(ssl.cert_time_to_seconds(cert["notAfter"]), tz=timezone.utc)
    days_left = (expires_at - datetime.now(timezone.utc)).days

    if days_left < 0:
        return Result("ssl_expiry", title, FAIL, HIGH, "The certificate has expired.",
                      "Renew the certificate now from your hosting panel.")
    if days_left < 14:
        return Result("ssl_expiry", title, FAIL, HIGH, f"The certificate expires in {days_left} days.",
                      "Renew the certificate or turn on auto-renewal.")
    if days_left < 30:
        return Result("ssl_expiry", title, WARN, MEDIUM, f"The certificate expires in {days_left} days.",
                      "Plan the renewal or turn on auto-renewal.")
    return Result("ssl_expiry", title, PASS, detail=f"Valid for {days_left} more days.")


def check_spf(name):
    title = "Email sender protection (SPF)"
    try:
        records = find_txt_records(name)
    except VerificationError:
        return Result("spf", title, ERROR, detail="Could not reach the DNS servers.")

    spf = [record for record in records if record.lower().startswith("v=spf1")]
    if not spf:
        return Result("spf", title, FAIL, MEDIUM, "No SPF record found.",
                      "Add an SPF TXT record listing the services that send your email.")
    if len(spf) > 1:
        return Result("spf", title, WARN, MEDIUM, "More than one SPF record found.",
                      "Merge them into one SPF record.")
    if "+all" in spf[0]:
        return Result("spf", title, FAIL, HIGH, "SPF allows any server to send as you (+all).",
                      "Replace +all with ~all or -all.")
    return Result("spf", title, PASS, detail="One valid SPF record found.")


def check_dmarc(name):
    title = "Email policy (DMARC)"
    try:
        records = find_txt_records(f"_dmarc.{name}")
    except VerificationError:
        return Result("dmarc", title, ERROR, detail="Could not reach the DNS servers.")

    dmarc = [record for record in records if record.lower().startswith("v=dmarc1")]
    if not dmarc:
        return Result("dmarc", title, FAIL, MEDIUM, "No DMARC record found.",
                      "Add a TXT record at _dmarc with at least p=none, then move to p=quarantine.")
    if "p=none" in dmarc[0].lower().replace(" ", ""):
        return Result("dmarc", title, WARN, LOW, "DMARC is in monitoring mode only (p=none).",
                      "When reports look clean, change it to p=quarantine or p=reject.")
    return Result("dmarc", title, PASS, detail="DMARC is enforced.")


def check_mx(name):
    title = "Mail servers (MX)"
    try:
        answers = dns.resolver.resolve(name, "MX", lifetime=5)
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        return Result("mx", title, WARN, LOW, "No mail servers found, so this domain cannot receive email.",
                      "Ignore this if the domain does not use email.")
    except (dns.resolver.NoNameservers, dns.exception.Timeout):
        return Result("mx", title, ERROR, detail="Could not reach the DNS servers.")
    return Result("mx", title, PASS, detail=f"{len(answers)} mail server(s) found.")


def run_all_checks(name):
    website, response = check_website(name)
    return [
        website,
        check_security_headers(response),
        check_ssl_expiry(name),
        check_spf(name),
        check_dmarc(name),
        check_mx(name),
    ]