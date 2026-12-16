from datetime import date, timedelta

from . import CheckResult, failed, not_applicable, passed, unknown

FIXTURE_LABEL = "sample data"


def _base(today):
    soon = today + timedelta(days=12)
    return [
        passed("email.spf", record="v=spf1 include:spf.protection.example ~all", mx=["mail.example.com"]),
        failed("email.dmarc", "high", record=None, mx=["mail.example.com"]),
        unknown("email.dkim", "no_selector", mx=["mail.example.com"]),
        failed("dns.dnssec", "low", ds_present=False),
        failed("dns.caa", "low", found_at=None, issuers=[]),
        passed("web.https", reachable=True, status=200, tls_version="TLSv1.3"),
        passed("web.redirect", status=301, permanent=True),
        passed("web.tls_trust", trusted=True, issuer="Example Trust CA"),
        failed("web.tls_expiry", "high", expires_on=soon.isoformat(), days_left=12),
        failed("web.hsts", "low", max_age=0, header_present=False),
        passed("web.headers", **{"x-content-type-options": True, "frame-protection": True,
                                  "referrer-policy": True, "content-security-policy": False,
                                  "permissions-policy": False}),
        failed("web.cookies", "medium", cookies=[{"name": "PHPSESSID", "secure": True, "httponly": False,
                                                    "samesite": ""}]),
        failed("web.tech_banner", "medium", banners={"server": "Apache/2.4.58", "x-powered-by": "PHP/7.4.33"},
               outdated=["php"]),
        passed("web.mixed_content", insecure_references=0),
        passed("web.exposure", exposed=[], checked=6),
        passed("web.tls_versions", legacy_accepted=[]),
        failed("web.security_txt", "low", present=False),
        failed("email.mta_sts", "low", record=None),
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


# The demo story: Dar Al-Nakheel Trading, its online store, and Al-Rawdah Dental Clinic.
# Names end in .example so they never point at a real business.
NAKHEEL_MX = ["daralnakheel-example.mail.protection.outlook.com"]
STORY_ISSUER = "Let's Encrypt"


def _with(results, *replacements):
    by_control = {result.control: result for result in results}
    for result in replacements:
        by_control[result.control] = result
    return [by_control[result.control] for result in results]


def _nakheel_start(today):
    mx = NAKHEEL_MX
    return [
        failed("email.spf", "low", record="v=spf1 include:spf.protection.outlook.com ?all", ending="?all or none", mx=mx),
        failed("email.dmarc", "high", record=None, mx=mx),
        unknown("email.dkim", "no_selector", mx=mx),
        failed("dns.dnssec", "low", ds_present=False),
        failed("dns.caa", "low", found_at=None, issuers=[]),
        passed("web.https", reachable=True, status=200, tls_version="TLSv1.2"),
        failed("web.redirect", "medium", status=200, location=""),
        passed("web.tls_trust", trusted=True, issuer=STORY_ISSUER),
        failed("web.tls_expiry", "high", expires_on=(today + timedelta(days=9)).isoformat(), days_left=9),
        failed("web.hsts", "low", max_age=0, header_present=False),
        failed("web.headers", "low", **{"x-content-type-options": False, "frame-protection": True,
                                        "referrer-policy": False, "content-security-policy": False,
                                        "permissions-policy": False}),
        passed("web.cookies", cookies=[]),
        failed("web.tech_banner", "medium", banners={"server": "Apache/2.4.41 (Ubuntu)", "x-powered-by": "PHP/7.4.3"},
               outdated=["php"]),
        passed("web.mixed_content", insecure_references=0),
        passed("web.exposure", exposed=[], checked=6),
        failed("web.tls_versions", "medium", legacy_accepted=["TLSv1.0", "TLSv1.1"]),
        failed("web.security_txt", "low", present=False),
        failed("email.mta_sts", "low", record=None, mx=mx),
        passed("domain.expiry", expires_on=(today + timedelta(days=210)).isoformat(), days_left=210),
    ]


def _nakheel_mid(today):
    return _with(
        _nakheel_start(today),
        passed("email.spf", record="v=spf1 include:spf.protection.outlook.com ~all", mx=NAKHEEL_MX),
        passed("web.redirect", status=301, permanent=True),
        passed("web.tls_expiry", expires_on=(today + timedelta(days=83)).isoformat(), days_left=83),
    )


def _nakheel_now(today):
    return _with(
        _nakheel_mid(today),
        passed("email.dmarc", record="v=DMARC1; p=quarantine; rua=mailto:dmarc@daralnakheel.example",
               policy="quarantine", mx=NAKHEEL_MX),
        passed("web.tech_banner", banners={}),
        passed("web.tls_versions", legacy_accepted=[]),
        passed("web.tls_expiry", expires_on=(today + timedelta(days=62)).isoformat(), days_left=62),
    )


def _store_start(today):
    return [
        failed("email.spf", "medium", record=None, mx=[]),
        failed("email.dmarc", "high", record=None, mx=[]),
        not_applicable("email.dkim", "no_selector", mx=[]),
        failed("dns.dnssec", "low", ds_present=False),
        failed("dns.caa", "low", found_at=None, issuers=[]),
        passed("web.https", reachable=True, status=200, tls_version="TLSv1.3"),
        passed("web.redirect", status=301, permanent=True),
        passed("web.tls_trust", trusted=True, issuer=STORY_ISSUER),
        passed("web.tls_expiry", expires_on=(today + timedelta(days=71)).isoformat(), days_left=71),
        failed("web.hsts", "low", max_age=0, header_present=False),
        failed("web.headers", "low", **{"x-content-type-options": True, "frame-protection": False,
                                        "referrer-policy": True, "content-security-policy": False,
                                        "permissions-policy": False}),
        failed("web.cookies", "medium", cookies=[{"name": "PHPSESSID", "secure": True, "httponly": False,
                                                    "samesite": ""}]),
        failed("web.tech_banner", "medium", banners={"server": "nginx/1.18.0", "x-powered-by": "PHP/8.0.30"},
               outdated=["php", "nginx"]),
        failed("web.mixed_content", "low", insecure_references=3),
        passed("web.exposure", exposed=[], checked=6),
        passed("web.tls_versions", legacy_accepted=[]),
        failed("web.security_txt", "low", present=False),
        not_applicable("email.mta_sts", "no_mail"),
        passed("domain.expiry", expires_on=(today + timedelta(days=95)).isoformat(), days_left=95),
    ]


def _store_now(today):
    return _with(
        _store_start(today),
        passed("email.spf", record="v=spf1 -all", mx=[]),
        passed("email.dmarc", record="v=DMARC1; p=reject", policy="reject", mx=[]),
        passed("web.cookies", cookies=[{"name": "PHPSESSID", "secure": True, "httponly": True, "samesite": "Lax"}]),
        passed("web.tech_banner", banners={}),
        passed("web.mixed_content", insecure_references=0),
        passed("web.headers", **{"x-content-type-options": True, "frame-protection": True,
                                 "referrer-policy": True, "content-security-policy": True,
                                 "permissions-policy": False}),
    )


def _clinic(today):
    mx = ["rawdahdental-example.mail.protection.outlook.com"]
    return _with(
        _nakheel_start(today),
        failed("email.spf", "medium", record=None, mx=mx),
        failed("email.dmarc", "high", record=None, mx=mx),
        failed("web.tls_expiry", "critical", expires_on=(today + timedelta(days=4)).isoformat(), days_left=4),
        failed("web.tech_banner", "medium", banners={"server": "Microsoft-IIS/8.5", "x-powered-by": "ASP.NET"},
               outdated=["iis"]),
        failed("email.mta_sts", "low", record=None, mx=mx),
    )


SCENARIOS = {
    "initial": _base,
    "corrected": _corrected,
    "nakheel_start": _nakheel_start,
    "nakheel_mid": _nakheel_mid,
    "nakheel_now": _nakheel_now,
    "store_start": _store_start,
    "store_now": _store_now,
    "clinic": _clinic,
}


def fixture_results(state, today=None):
    today = today or date.today()
    builder = SCENARIOS.get(state or "initial", _base)
    return [CheckResult(r.control, r.result, r.severity, r.reason, dict(r.observed)) for r in builder(today)]
