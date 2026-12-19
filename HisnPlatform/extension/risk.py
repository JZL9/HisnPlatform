"""Rate a website for the browser extension. Only the scheme and host are used; paths never leave the browser."""
import ipaddress
import re
from difflib import SequenceMatcher
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from django.utils.translation import gettext_lazy as _

from mailguard.detect import SHORTENERS, _registrable, _skeleton, is_lookalike

LEVELS = ("safe", "caution", "warning", "danger")
LEVEL_LABELS = {"safe": _("Looks safe"), "caution": _("Be careful"), "warning": _("Suspicious"),
                "danger": _("Dangerous")}

# Brands criminals often imitate in Saudi Arabia, with their real registrable domains.
BRANDS = {
    "alrajhi": {"alrajhibank.com.sa"}, "absher": {"absher.sa"}, "nafath": {"iam.gov.sa"},
    "stcpay": {"stcpay.com.sa"}, "sadad": {"sadad.com"}, "zatca": {"zatca.gov.sa"}, "aramex": {"aramex.com"},
    "smsa": {"smsaexpress.com"}, "splonline": {"splonline.com.sa"}, "alinma": {"alinma.com"},
    "snb": {"alahli.com", "snb.com"}, "riyadbank": {"riyadbank.com"}, "paypal": {"paypal.com"},
    "microsoft": {"microsoft.com", "live.com", "office.com"}, "apple": {"apple.com", "icloud.com"},
}
BAIT_WORDS = ("login", "signin", "verify", "update", "secure", "account", "wallet", "refund", "invoice", "otp")
REASONS = {
    "own_lookalike": (3, _("This site imitates your company's address (%(target)s).")),
    "watched_lookalike": (3, _("Your company is watching this address as a lookalike of its own.")),
    "brand_lookalike": (3, _("This site uses the name %(target)s but is not its real website.")),
    "punycode": (2, _("The address uses look-alike international letters.")),
    "ip_address": (2, _("The address is a bare number (IP address) instead of a name.")),
    "bait_words": (1, _("The address uses words often seen in fake login pages.")),
    "no_https": (1, _("The connection is not encrypted (no HTTPS). Do not type passwords or card details.")),
    "shortener": (1, _("This is a link shortener; the real destination is hidden.")),
    "many_subdomains": (1, _("The address is unusually long and nested, a common trick to hide the real site.")),
    "trusted": (0, _("Your company marked this site as trusted.")),
}


@dataclass
class Verdict:
    host: str
    level: str = "safe"
    reasons: list = field(default_factory=list)

    def add(self, code, **params):
        points, text = REASONS[code]
        self.reasons.append({"code": code, "text": str(text) % params if params else str(text), "points": points})

    def finish(self):
        score = max((reason["points"] for reason in self.reasons), default=0)
        total = sum(reason["points"] for reason in self.reasons)
        self.level = LEVELS[min(3, max(score, 2 if total >= 2 else score))]
        return self


def _imitates_company(host, company_domains):
    """Like mailguard's is_lookalike, but judges an international address by how it reads, not by being one."""
    name = _skeleton(_registrable(host)).split(".")[0]
    for own in company_domains:
        own_name = _registrable(own).split(".")[0]
        if name != own_name and SequenceMatcher(None, name, own_name).ratio() >= 0.8:
            return True
    return is_lookalike(host, company_domains) and not host.startswith("xn--")


def rate(url, company_domains=(), watched=(), trusted=()):
    try:
        parts = urlsplit(url.strip())
        host = (parts.hostname or "").lower().rstrip(".")
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not host:
        return None
    verdict = Verdict(host)
    if any(host == site or host.endswith("." + site) for site in trusted):
        verdict.add("trusted")  # The owner's decision wins over every warning sign.
        return verdict.finish()
    try:
        ipaddress.ip_address(host)
        verdict.add("ip_address")
    except ValueError:
        pass
    registrable = _registrable(host)
    if registrable in {_registrable(domain) for domain in company_domains}:
        return verdict.finish()  # The company's own sites.
    try:
        readable = host.encode().decode("idna")
    except UnicodeError:
        readable = host
    punycode = host.startswith("xn--") or ".xn--" in host
    if registrable in watched or host in watched:
        verdict.add("watched_lookalike")
    elif company_domains and _imitates_company(readable if punycode else host, company_domains):
        verdict.add("own_lookalike", target=", ".join(sorted(company_domains)[:2]))
    if punycode:
        verdict.add("punycode")
    labels = re.split(r"[.\-]", _skeleton(readable)) + re.split(r"[.\-]", host)
    for brand, official in BRANDS.items():
        if registrable not in official and any(brand in label for label in labels):
            verdict.add("brand_lookalike", target=brand)
            break
    if any(word in label for label in labels for word in BAIT_WORDS) and not any(
            r["code"] == "brand_lookalike" for r in verdict.reasons):
        verdict.add("bait_words")
    if registrable in SHORTENERS:
        verdict.add("shortener")
    if host.count(".") >= 4:
        verdict.add("many_subdomains")
    if parts.scheme == "http" and host not in ("localhost",):
        verdict.add("no_https")
    return verdict.finish()
