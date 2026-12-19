"""Step-by-step fix guides: where to click at the customer's own DNS host, and the exact record to paste.

HISN only reads settings, so a guide never changes anything itself. It works out the provider from the
domain's nameservers (cached for a day), builds the record from what the last check observed, and ends
with a recheck. Anyone can pick a different provider if the guess is wrong.
"""
from dataclasses import dataclass, field
from datetime import date

import dns.exception
import dns.resolver
from django.core.cache import cache
from django.utils.translation import gettext_lazy as _

NS_CACHE_SECONDS = 24 * 60 * 60


@dataclass(frozen=True)
class Provider:
    key: str
    name: str
    nameserver_hints: tuple
    console: str
    open_zone: str  # where the DNS records are, in that provider's own words
    add_record: str  # how to add one record there


PROVIDERS = [
    Provider(
        "cloudflare", "Cloudflare", ("cloudflare.com",), "https://dash.cloudflare.com/",
        _("Sign in to Cloudflare and open your domain."),
        _("Go to DNS, then Records, and choose Add record."),
    ),
    Provider(
        "godaddy", "GoDaddy", ("domaincontrol.com",), "https://dcc.godaddy.com/",
        _("Sign in to GoDaddy, open My Products, and choose DNS next to your domain."),
        _("Choose Add New Record."),
    ),
    Provider(
        "namecheap", "Namecheap", ("registrar-servers.com",), "https://ap.www.namecheap.com/domains/list/",
        _("Sign in to Namecheap, open Domain List, and choose Manage next to your domain."),
        _("Open Advanced DNS and choose Add New Record."),
    ),
    Provider(
        "route53", "Amazon Route 53", ("awsdns-",), "https://console.aws.amazon.com/route53/v2/hostedzones",
        _("Sign in to the AWS console, open Route 53, then Hosted zones, and choose your domain."),
        _("Choose Create record."),
    ),
    Provider(
        "google", "Google Cloud DNS", ("googledomains.com",), "https://console.cloud.google.com/net-services/dns/zones",
        _("Sign in to Google Cloud, open Cloud DNS, and choose your domain's zone."),
        _("Choose Add standard."),
    ),
    Provider(
        "azure", "Azure DNS", ("azure-dns.",), "https://portal.azure.com/#browse/Microsoft.Network%2FdnsZones",
        _("Sign in to the Azure portal, open DNS zones, and choose your domain."),
        _("Choose Recordsets, then Add."),
    ),
    Provider(
        "hostinger", "Hostinger", ("dns-parking.com", "hostinger."), "https://hpanel.hostinger.com/",
        _("Sign in to hPanel, open Domains, and choose your domain."),
        _("Open DNS / Nameservers and add the record in the form at the top."),
    ),
    Provider(
        "wix", "Wix", ("wixdns.net",), "https://manage.wix.com/account/domains",
        _("Sign in to Wix, open Domains, and choose Manage DNS Records next to your domain."),
        _("Choose Add Record in the right section."),
    ),
]
OTHER = Provider(
    "other", _("Another provider"), (), "",
    _("Sign in where your domain's DNS is managed. That is the company your nameservers point to, often your web host."),
    _("Find the DNS or Zone editor and add a new record."),
)
BY_KEY = {provider.key: provider for provider in PROVIDERS}


def nameservers(domain_name):
    """The domain's nameservers, or [] when they cannot be read right now."""
    resolver = dns.resolver.Resolver()
    resolver.lifetime = 3
    try:
        answers = resolver.resolve(domain_name, "NS")
    except dns.exception.DNSException:
        return []
    return sorted(answer.target.to_text().rstrip(".").lower() for answer in answers)


def detect_provider(domain_name):
    key = f"guide-ns:{domain_name}"
    servers = cache.get(key)
    if servers is None:
        servers = nameservers(domain_name)
        cache.set(key, servers, NS_CACHE_SECONDS if servers else 600)
    for provider in PROVIDERS:
        if any(hint in server for server in servers for hint in provider.nameserver_hints):
            return provider
    return None


@dataclass
class Record:
    type: str
    host: str  # what most DNS panels want in the Name field
    full_name: str
    value: str
    current: str = ""


@dataclass
class Guide:
    provider: Provider
    detected: bool
    steps: list = field(default_factory=list)
    records: list = field(default_factory=list)
    files: list = field(default_factory=list)  # (title, address, content) for files to put on a web server
    note: str = ""
    wait: str = _("DNS changes usually show within minutes, but can take up to an hour.")

    @property
    def providers(self):
        return PROVIDERS + [OTHER]


def _host(name, domain_name):
    return "@" if name == domain_name else name[: -len(domain_name) - 1]


def _record(kind, name, domain_name, value, current=""):
    return Record(kind, _host(name, domain_name), name, value, current or "")


def _mail_service(mx):
    joined = " ".join(mx or []).lower()
    if "google" in joined:
        return "google"
    if "outlook.com" in joined:
        return "microsoft"
    return ""


SPF_INCLUDES = {"google": "include:_spf.google.com", "microsoft": "include:spf.protection.outlook.com"}


def spf_value(current, mx):
    """Suggest a replacement only when the observed policy can be kept locally."""
    terms = []
    for record in (current if isinstance(current, list) else [current] if current else []):
        for term in record.split()[1:]:
            lowered = term.lower()
            if lowered.startswith("redirect="):
                return None
            if lowered.lstrip("+-~?") == "all":
                continue
            if lowered not in (t.lower() for t in terms):
                terms.append(term)
    include = SPF_INCLUDES.get(_mail_service(mx))
    if include and include not in (t.lower() for t in terms):
        terms.append(include)
    if not terms:
        terms.append("mx")
    return "v=spf1 " + " ".join(terms) + " ~all"


def dmarc_value(current, domain_name):
    tags = {}
    for part in (current or "").split(";"):
        if "=" in part:
            key, value = part.split("=", 1)
            tags[key.strip().lower()] = value.strip()
    tags.pop("v", None)
    if tags.get("p", "").lower() not in ("quarantine", "reject"):
        tags["p"] = "quarantine"
    tags.setdefault("rua", f"mailto:dmarc@{domain_name}")
    ordered = ["p"] + [key for key in tags if key != "p"]
    return "v=DMARC1; " + "; ".join(f"{key}={tags[key]}" for key in ordered)


CA_DOMAINS = [
    ("let's encrypt", "letsencrypt.org"), ("google trust", "pki.goog"), ("digicert", "digicert.com"),
    ("sectigo", "sectigo.com"), ("comodo", "sectigo.com"), ("globalsign", "globalsign.com"),
    ("amazon", "amazon.com"), ("godaddy", "godaddy.com"), ("zerossl", "sectigo.com"),
]


def ca_domain(issuer):
    lowered = (issuer or "").lower()
    for hint, value in CA_DOMAINS:
        if hint in lowered:
            return value
    return ""


def _latest(domain, control):
    observation = domain.observations.filter(control=control).order_by("-checked_at").first()
    return observation.observed if observation else {}


def _dns_steps(guide):
    guide.steps = [guide.provider.open_zone, guide.provider.add_record]


def build(finding, provider_key=""):
    """The guide for this finding, or None when there is nothing more specific than the general advice."""
    if not finding.domain_id or finding.source != "check" or not finding.is_open:
        return None
    domain = finding.domain
    name = domain.name
    detected = detect_provider(name)
    provider = BY_KEY.get(provider_key) or (OTHER if provider_key == "other" else None) or detected or OTHER
    guide = Guide(provider=provider, detected=detected is not None and provider is detected)
    observed = (finding.latest_observation.observed if finding.latest_observation else {}) or {}
    control = finding.control

    if control == "email.spf":
        current = observed.get("record") or ""
        value = spf_value(current, observed.get("mx"))
        if value is None or len(current) >= 255 or observed.get("count", 1) > 1:
            guide.steps = [guide.provider.open_zone, _(
                "Review the full SPF policy with your email provider before editing the record. Confirm which services are allowed to send mail for your domain.",
            )]
            return guide
        _dns_steps(guide)
        guide.records = [_record("TXT", name, name, value, current)]
        guide.steps.append(_("If a TXT record starting with v=spf1 already exists, edit it instead of adding a second one. A domain may have only one."))
        if not _mail_service(observed.get("mx")):
            guide.note = _("Add an include: for every other service that sends email as your domain, such as a newsletter or invoicing tool. Their help pages give the exact value.")
    elif control == "email.dmarc":
        _dns_steps(guide)
        current = observed.get("record") or ""
        full = f"_dmarc.{name}"
        guide.records = [_record("TXT", full, name, dmarc_value(current, name), current)]
        guide.note = _("Reports go to the rua address. Create that mailbox, or change it to another address at your domain. After a few weeks of clean reports, change p=quarantine to p=reject.")
    elif control == "dns.caa":
        _dns_steps(guide)
        issuer = ca_domain(_latest(domain, "web.tls_trust").get("issuer"))
        guide.records = [_record("CAA", name, name, f'0 issue "{issuer or "letsencrypt.org"}"')]
        guide.steps.append(_("Choose CAA as the type. Some panels ask for the flag (0), the tag (issue) and the value separately."))
        guide.note = _("Add one record for each certificate authority you use.") if issuer else _(
            "We could not tell which authority issued your certificate. Replace letsencrypt.org with yours, or ask your web host.")
        if provider.key == "cloudflare":
            guide.note = _("Cloudflare adds the records for its own certificate authorities automatically once you add one CAA record.")
    elif control == "email.mta_sts":
        _dns_steps(guide)
        stamp = date.today().strftime("%Y%m%d") + "01"
        guide.records = [_record("TXT", f"_mta-sts.{name}", name, f"v=STSv1; id={stamp}")]
        mx_lines = "\n".join(f"mx: {server}" for server in (observed.get("mx") or [])) or "mx: <your mail server>"
        guide.files = [(_("Policy file"), f"https://mta-sts.{name}/.well-known/mta-sts.txt",
                        f"version: STSv1\nmode: testing\n{mx_lines}\nmax_age: 604800")]
        guide.steps.append(_("Publish the policy file at the address shown, over HTTPS. Your web host can add the mta-sts subdomain."))
        guide.note = _("Start in testing mode. After a few weeks without problems, change mode to enforce and raise the id.")
    elif control == "dns.dnssec":
        if provider.key == "cloudflare":
            guide.steps = [provider.open_zone, _("Go to DNS, then Settings, and choose Enable DNSSEC."),
                           _("Copy the DS record Cloudflare shows and add it at the company where you registered the domain.")]
        else:
            guide.steps = [provider.open_zone, _("Find the DNSSEC setting and turn it on."),
                           _("Copy the DS record it gives you and add it at the company where you registered the domain.")]
        guide.note = _("For .sa domains the DS record is added through your SaudiNIC registrar.")
    elif control == "email.dkim":
        service = _mail_service(observed.get("mx"))
        if service == "google":
            guide.steps = [
                _("Sign in to the Google Admin console."),
                _("Open Apps, Google Workspace, Gmail, then Authenticate email."),
                _("Choose Generate new record and copy the TXT value it shows for google._domainkey."),
                guide.provider.open_zone, guide.provider.add_record,
                _("Paste it as a TXT record named google._domainkey, then return to Google and choose Start authentication."),
            ]
        elif service == "microsoft":
            guide.steps = [
                _("Sign in to the Microsoft Defender portal."),
                _("Open Email & collaboration, Policies & rules, Threat policies, then Email authentication settings, DKIM."),
                _("Choose your domain and copy the two CNAME records it shows (selector1 and selector2)."),
                guide.provider.open_zone, guide.provider.add_record,
                _("Add both CNAME records, then return to Defender and turn on Sign messages for this domain with DKIM signatures."),
            ]
        else:
            guide.steps = [
                _("In your email service's admin settings, find DKIM and turn it on."),
                guide.provider.open_zone, guide.provider.add_record,
                _("Add the record your email service shows, exactly as given."),
            ]
    elif control in CLOUDFLARE_STEPS and provider.key == "cloudflare":
        guide.steps = [provider.open_zone, *CLOUDFLARE_STEPS[control]]
    else:
        return None
    return guide


CLOUDFLARE_STEPS = {
    "web.https": [_("Go to SSL/TLS, then Overview, and choose Full (strict)."),
                  _("If Full (strict) shows errors, ask your web host to install a free certificate on the server.")],
    "cloudflare.ssl_mode": [_("Go to SSL/TLS, then Overview, and choose Full (strict).")],
    "web.redirect": [_("Go to SSL/TLS, then Edge Certificates, and turn on Always Use HTTPS.")],
    "cloudflare.always_https": [_("Go to SSL/TLS, then Edge Certificates, and turn on Always Use HTTPS.")],
    "web.hsts": [_("Go to SSL/TLS, then Edge Certificates, and choose Enable HSTS."),
                 _("Set Max Age to at least 6 months. Turn on Include subdomains only if every subdomain works over HTTPS.")],
    "web.tls_versions": [_("Go to SSL/TLS, then Edge Certificates, and set Minimum TLS Version to TLS 1.2.")],
    "cloudflare.min_tls": [_("Go to SSL/TLS, then Edge Certificates, and set Minimum TLS Version to TLS 1.2.")],
}
