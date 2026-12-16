import re

import dns.exception
import dns.flags
import dns.resolver

from . import failed, not_applicable, passed, unknown

SELECTOR_PATTERN = re.compile(r"^[a-z0-9](?:[a-z0-9-_.]{0,61}[a-z0-9])?$")


class DnsTemporary(Exception):
    pass


def txt_records(name):
    resolver = dns.resolver.Resolver()
    resolver.lifetime = 5
    try:
        answers = resolver.resolve(name, "TXT")
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        return []
    except (dns.resolver.NoNameservers, dns.exception.Timeout) as error:
        raise DnsTemporary from error
    return [b"".join(answer.strings).decode("utf-8", errors="replace") for answer in answers]


def check_spf(domain_name):
    try:
        records = [r for r in txt_records(domain_name) if r.lower().startswith("v=spf1")]
    except DnsTemporary:
        return unknown("email.spf", "dns_temporary")
    if not records:
        return failed("email.spf", "medium", record=None)
    if len(records) > 1:
        return failed("email.spf", "medium", "multiple_spf", record=records[0][:255], count=len(records))
    record = records[0][:255]
    terms = record.lower().split()
    if "+all" in terms or "all" in terms:
        return failed("email.spf", "high", record=record, ending="+all")
    if "-all" in terms or "~all" in terms:
        return passed("email.spf", record=record)
    return failed("email.spf", "low", record=record, ending="?all or none")


def parse_tags(record):
    tags = {}
    for part in record.split(";"):
        if "=" in part:
            key, value = part.split("=", 1)
            tags[key.strip().lower()] = value.strip()
    return tags


def check_dmarc(domain_name):
    try:
        records = [r for r in txt_records(f"_dmarc.{domain_name}") if r.lower().startswith("v=dmarc1")]
    except DnsTemporary:
        return unknown("email.dmarc", "dns_temporary")
    if not records:
        return failed("email.dmarc", "high", record=None)
    record = records[0][:255]
    policy = parse_tags(record).get("p", "").lower()
    if policy in {"quarantine", "reject"}:
        return passed("email.dmarc", record=record, policy=policy)
    return failed("email.dmarc", "medium", record=record, policy=policy or "missing")


def check_dkim(domain_name, selector):
    if not selector:
        return unknown("email.dkim", "no_selector")
    selector = selector.strip().lower()
    if not SELECTOR_PATTERN.match(selector):
        return unknown("email.dkim", "no_selector")
    try:
        records = [r for r in txt_records(f"{selector}._domainkey.{domain_name}") if "p=" in r.lower()]
    except DnsTemporary:
        return unknown("email.dkim", "dns_temporary", selector=selector)
    if not records:
        return failed("email.dkim", "medium", selector=selector, key_found=False)
    key = parse_tags(records[0]).get("p", "")
    if not key:
        return failed("email.dkim", "medium", selector=selector, key_found=False, revoked=True)
    return passed("email.dkim", selector=selector, key_found=True, key_length_chars=len(key))


def check_dnssec(domain_name):
    resolver = dns.resolver.Resolver()
    resolver.lifetime = 5
    try:
        resolver.resolve(domain_name, "DS")
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        return failed("dns.dnssec", "low", ds_present=False)
    except (dns.resolver.NoNameservers, dns.exception.Timeout):
        return unknown("dns.dnssec", "dns_temporary")
    resolver.use_edns(0, dns.flags.DO, 1232)
    try:
        answer = resolver.resolve(domain_name, "SOA")
    except dns.exception.DNSException:
        return unknown("dns.dnssec", "dnssec_unvalidated", ds_present=True)
    if answer.response.flags & dns.flags.AD:
        return passed("dns.dnssec", ds_present=True, validated=True)
    return unknown("dns.dnssec", "dnssec_unvalidated", ds_present=True)


def caa_issuers(answers):
    issuers = set()
    for answer in answers:
        if answer.tag.lower() == b"issue":
            value = answer.value.decode("ascii", errors="replace").split(";", 1)[0].strip()
            issuers.add(value or "none")
    return sorted(issuers)


def check_caa(domain_name):
    """CAA applies from the closest name upward, so a parent record also covers this domain."""
    resolver = dns.resolver.Resolver()
    resolver.lifetime = 5
    labels = domain_name.split(".")
    for index in range(len(labels)):
        name = ".".join(labels[index:])
        try:
            answers = resolver.resolve(name, "CAA", search=False)
        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
            continue
        except (dns.resolver.NoNameservers, dns.exception.Timeout):
            return unknown("dns.caa", "dns_temporary")
        issuers = caa_issuers(answers)
        if issuers:
            return passed("dns.caa", found_at=name, issuers=issuers[:10])
        return failed("dns.caa", "low", found_at=name, issuers=[])
    return failed("dns.caa", "low", found_at=None, issuers=[])


def check_mx(domain_name):
    resolver = dns.resolver.Resolver()
    resolver.lifetime = 5
    try:
        answers = resolver.resolve(domain_name, "MX")
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        return []
    except dns.exception.DNSException:
        return None
    return sorted(answer.exchange.to_text().rstrip(".") for answer in answers)[:5]


def check_mta_sts(domain_name, mx):
    if mx == []:
        return not_applicable("email.mta_sts", "no_mail")
    try:
        records = [r for r in txt_records(f"_mta-sts.{domain_name}") if r.lower().startswith("v=stsv1")]
    except DnsTemporary:
        return unknown("email.mta_sts", "dns_temporary")
    if not records:
        return failed("email.mta_sts", "low", record=None)
    return passed("email.mta_sts", record=records[0][:120])


def email_results(domain_name, selector):
    mx = check_mx(domain_name)
    results = [check_spf(domain_name), check_dmarc(domain_name)]
    dkim = check_dkim(domain_name, selector)
    if mx == [] and dkim.result == "unknown" and dkim.reason == "no_selector":
        dkim = not_applicable("email.dkim", "no_selector")
    results.append(dkim)
    results.append(check_mta_sts(domain_name, mx))
    for result in results:
        result.observed.setdefault("mx", mx)
    return results
