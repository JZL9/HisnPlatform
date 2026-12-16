from datetime import date, timedelta

from . import CheckResult, failed, passed, unknown

FIXTURE_LABEL = "sample data"


def _base(today):
    soon = today + timedelta(days=12)
    return [
        passed("email.spf", record="v=spf1 include:spf.protection.example ~all", mx=["mail.example.com"]),
        failed("email.dmarc", "high", record=None, mx=["mail.example.com"]),
        unknown("email.dkim", "no_selector", mx=["mail.example.com"]),
        failed("dns.dnssec", "low", ds_present=False),
        passed("web.https", reachable=True, status=200, tls_version="TLSv1.3"),
        passed("web.redirect", status=301, permanent=True),
        passed("web.tls_trust", trusted=True, issuer="Example Trust CA"),
        failed("web.tls_expiry", "high", expires_on=soon.isoformat(), days_left=12),
        failed("web.hsts", "low", max_age=0, header_present=False),
        passed("web.headers", **{"x-content-type-options": True, "frame-protection": True,
                                  "referrer-policy": True, "content-security-policy": False}),
        passed("web.cookies", cookies=2, missing_secure=[], missing_httponly=[], missing_samesite=[]),
        failed("web.disclosure", "low", exposed={"server": "Apache/2.4.41 (Ubuntu)"}),
        failed("dns.caa", "low", found_at=None, issuers=[]),
        unknown("domain.expiry", "registry_unsupported"),
    ]


def _corrected(today):
    results = _base(today)
    for index, result in enumerate(results):
        if result.control == "email.dmarc":
            results[index] = passed(
                "email.dmarc", record="v=DMARC1; p=quarantine; rua=mailto:dmarc@example.com",
                policy="quarantine", mx=["mail.example.com"],
            )
    return results


SCENARIOS = {
    "initial": _base,
    "corrected": _corrected,
}


def fixture_results(state, today=None):
    today = today or date.today()
    builder = SCENARIOS.get(state or "initial", _base)
    return [CheckResult(r.control, r.result, r.severity, r.reason, dict(r.observed)) for r in builder(today)]
