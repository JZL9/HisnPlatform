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