import dns.exception
import dns.resolver


class VerificationError(Exception):
    """DNS could not be reached, so we cannot say yes or no."""


def find_txt_records(name):
    try:
        answers = dns.resolver.resolve(name, "TXT", lifetime=5)
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        return []
    except (dns.resolver.NoNameservers, dns.exception.Timeout) as error:
        raise VerificationError(str(error)) from error

    records = []
    for answer in answers:
        text = b"".join(answer.strings).decode("utf-8", errors="ignore")
        records.append(text)
    return records


def has_verification_record(domain):
    return domain.verification_token in find_txt_records(domain.name)

VERIFICATION_FILE_PATH = "/.well-known/hisn-verify.txt"


def has_verification_file(domain):
    """Read the token file over HTTPS from the exact host, through netguard (public addresses only,
    no redirects, first 512 bytes). Only the first line counts."""
    from .checks import netguard

    try:
        response = netguard.fetch(domain.name, "https", VERIFICATION_FILE_PATH, max_body=512)
    except netguard.UnsafeTarget:
        return False
    except (netguard.TargetUnavailable, OSError) as error:
        raise VerificationError(str(error)) from error
    if response["status"] != 200:
        return False
    first_line = response["body"].decode("utf-8", errors="ignore").strip().splitlines()[:1]
    return first_line == [domain.verification_token]


def has_proof(domain, method=None):
    """Check the proof the domain was verified with (or ``method``)."""
    method = method or domain.verification_method
    if method == "file":
        return has_verification_file(domain)
    return has_verification_record(domain)
