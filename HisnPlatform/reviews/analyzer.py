import re
import time
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses, parseaddr
from html.parser import HTMLParser
from urllib.parse import urlsplit

MAX_BYTES = 256 * 1024
MAX_PARTS = 50
MAX_DEPTH = 5
MAX_SECONDS = 2.0
MAX_TEXT_CHARS = 100_000

PAYMENT_CHANGE = [
    r"\bnew (bank|account|iban)\b", r"\bchange[ds]? (of|to|in)? ?(our|the)? ?(bank|account|banking)",
    r"\bupdated? (bank|banking|payment) (details|information|instructions)", r"\bdifferent account\b",
    r"\bplease (send|transfer|pay) (to|into) (the|this|our) new\b", r"\bIBAN\b",
    r"حساب(نا)? (البنكي )?الجديد", r"تغيير (رقم )?(الحساب|الآيبان|الايبان|البنك)", r"تحديث (بيانات|معلومات) (الحساب|البنك|الدفع)",
    r"آيبان|ايبان", r"حساب بنكي (آخر|جديد|مختلف)",
]
URGENCY = [
    r"\burgent(ly)?\b", r"\bimmediately\b", r"\btoday\b", r"\bwithin (24|48) hours\b", r"\bASAP\b", r"\bfinal notice\b",
    r"عاجل", r"فور[اًا]?", r"اليوم", r"خلال (24|48|٢٤|٤٨) ساعة", r"إنذار نهائي", r"بأسرع وقت",
]
SECRECY = [
    r"\bkeep (this|it) (confidential|between us|private)\b", r"\bdo not (tell|inform|call)\b", r"\bdon't call\b",
    r"لا (تخبر|تبلغ|تتصل)", r"سري(ة)? (للغاية|جدا)", r"بيننا فقط",
]
FREE_MAIL = {"gmail.com", "outlook.com", "hotmail.com", "yahoo.com", "icloud.com", "proton.me", "protonmail.com",
             "live.com", "aol.com", "mail.com", "gmx.com", "yandex.com"}
IBAN_PATTERN = re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){2,7}(?:\s?[A-Z0-9]{1,4})?\b")
ACCOUNT_PATTERN = re.compile(r"\b\d{8,20}\b")
URL_PATTERN = re.compile(r"https?://[^\s<>\"')]+", re.IGNORECASE)
DOMAIN_LIKE = re.compile(r"^(?:https?://)?(?:www\.)?([a-z0-9-]+(?:\.[a-z0-9-]+)+)", re.IGNORECASE)

WEIGHTS = {
    "payment_change": 3, "vendor_domain_mismatch": 3, "vendor_lookalike": 4, "account_suffix_mismatch": 4,
    "reply_to_mismatch": 3, "display_name_mismatch": 2, "misleading_link": 3, "urgency": 1, "secrecy": 2,
    "free_mail_sender": 1,
}


class AnalysisRejected(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


@dataclass
class Analysis:
    signals: list = field(default_factory=list)
    unknowns: list = field(default_factory=list)
    verdict: str = "no_signals"
    score: int = 0
    payment_related: bool = False
    headers_present: bool = False
    size_bytes: int = 0

    def add(self, code, **detail):
        if code not in {signal["code"] for signal in self.signals}:
            self.signals.append({"code": code, "weight": WEIGHTS.get(code, 1), "detail": detail})


class _LinkCollector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.text = []
        self._href = None
        self._anchor = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._href = dict(attrs).get("href") or ""
            self._anchor = []

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            self.links.append((self._href, "".join(self._anchor).strip()))
            self._href = None

    def handle_data(self, data):
        if self._href is not None:
            self._anchor.append(data)
        self.text.append(data)


def _domain_of(address):
    _name, email = parseaddr(address or "")
    if "@" not in email:
        return ""
    return email.rsplit("@", 1)[1].strip().lower().rstrip(">")


def _registrable(domain):
    parts = domain.lower().strip(".").split(".")
    if len(parts) >= 3 and parts[-2] in {"com", "net", "org", "gov", "edu", "co"} and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def _host(url):
    try:
        host = urlsplit(url if "://" in url else f"http://{url}").hostname or ""
    except ValueError:
        return ""
    return host.lower()


def _matches(patterns, text):
    return [pattern for pattern in patterns if re.search(pattern, text, re.IGNORECASE)]


def _parse_eml(raw, deadline):
    message = BytesParser(policy=policy.default).parsebytes(raw)
    headers = {key.lower(): str(value)[:500] for key, value in message.items()[:100]}
    bodies, links = [], []
    count = 0

    def walk(part, depth):
        nonlocal count
        if time.monotonic() > deadline:
            raise AnalysisRejected("timeout")
        if depth > MAX_DEPTH:
            raise AnalysisRejected("too_nested")
        count += 1
        if count > MAX_PARTS:
            raise AnalysisRejected("too_many_parts")
        if part.is_multipart():
            for child in part.iter_parts():
                walk(child, depth + 1)
            return
        if part.get_content_disposition() == "attachment":
            return
        content_type = part.get_content_type()
        if content_type not in ("text/plain", "text/html"):
            return
        try:
            content = part.get_content()
        except (LookupError, UnicodeError, ValueError):
            return
        if not isinstance(content, str):
            return
        content = content[:MAX_TEXT_CHARS]
        if content_type == "text/html":
            collector = _LinkCollector()
            collector.feed(content)
            links.extend(collector.links)
            bodies.append(" ".join(collector.text))
        else:
            bodies.append(content)

    walk(message, 0)
    return headers, "\n".join(bodies), links


def _parse_pasted(text):
    headers = {}
    lines = text.splitlines()
    body_start = 0
    for index, line in enumerate(lines[:40]):
        match = re.match(r"^(From|Reply-To|To|Subject|Return-Path|من|الرد إلى)\s*:\s*(.+)$", line.strip(), re.IGNORECASE)
        if match:
            key = {"من": "from", "الرد إلى": "reply-to"}.get(match.group(1), match.group(1).lower())
            headers[key] = match.group(2)[:500]
            body_start = index + 1
        elif headers and not line.strip():
            body_start = index + 1
            break
    body = "\n".join(lines[body_start:]) if headers else text
    return headers, body, []


def analyze(text=None, eml_bytes=None, vendor_domain="", expected_account_suffix=""):
    deadline = time.monotonic() + MAX_SECONDS
    analysis = Analysis()
    if eml_bytes is not None:
        if len(eml_bytes) > MAX_BYTES:
            raise AnalysisRejected("too_large")
        analysis.size_bytes = len(eml_bytes)
        headers, body, links = _parse_eml(eml_bytes, deadline)
    else:
        text = (text or "")
        encoded = text.encode("utf-8", errors="ignore")
        if len(encoded) > MAX_BYTES:
            raise AnalysisRejected("too_large")
        if not text.strip():
            raise AnalysisRejected("empty")
        analysis.size_bytes = len(encoded)
        headers, body, links = _parse_pasted(text)

    analysis.headers_present = bool(headers)
    sender = headers.get("from", "")
    sender_domain = _domain_of(sender)
    reply_domain = _domain_of(headers.get("reply-to", ""))
    combined = f"{headers.get('subject', '')}\n{body}"

    if reply_domain and sender_domain and _registrable(reply_domain) != _registrable(sender_domain):
        analysis.add("reply_to_mismatch", sender_domain=sender_domain, reply_domain=reply_domain)

    display_name = parseaddr(sender)[0]
    if display_name:
        embedded = re.findall(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)", display_name)
        if embedded and sender_domain and _registrable(embedded[0].lower()) != _registrable(sender_domain):
            analysis.add("display_name_mismatch", sender_domain=sender_domain)
    if sender_domain in FREE_MAIL:
        analysis.add("free_mail_sender", sender_domain=sender_domain)

    for match in URL_PATTERN.findall(body):
        links.append((match, ""))
    for href, anchor in links[:200]:
        href_host = _host(href)
        anchor_match = DOMAIN_LIKE.match(anchor.strip()) if anchor else None
        if href_host and anchor_match:
            anchor_host = anchor_match.group(1).lower()
            if _registrable(anchor_host) != _registrable(href_host):
                analysis.add("misleading_link", shown=_registrable(anchor_host), actual=_registrable(href_host))
                break

    if _matches(PAYMENT_CHANGE, combined):
        analysis.payment_related = True
        analysis.add("payment_change")
    if _matches(URGENCY, combined):
        analysis.add("urgency")
    if _matches(SECRECY, combined):
        analysis.add("secrecy")

    vendor = vendor_domain.strip().lower().removeprefix("@") if vendor_domain else ""
    if vendor:
        if not sender_domain:
            analysis.unknowns.append("sender_unknown")
        elif _registrable(sender_domain) != _registrable(vendor):
            ratio = SequenceMatcher(None, _registrable(sender_domain), _registrable(vendor)).ratio()
            if ratio >= 0.75:
                analysis.add("vendor_lookalike", expected=_registrable(vendor), seen=_registrable(sender_domain))
            else:
                analysis.add("vendor_domain_mismatch", expected=_registrable(vendor), seen=_registrable(sender_domain))

    suffix = re.sub(r"\D", "", expected_account_suffix or "")[-4:]
    if suffix:
        numbers = [re.sub(r"\s", "", iban) for iban in IBAN_PATTERN.findall(combined)] + ACCOUNT_PATTERN.findall(combined)
        if numbers:
            if all(not number.endswith(suffix) for number in numbers):
                analysis.add("account_suffix_mismatch")
        else:
            analysis.unknowns.append("no_account_number")

    if not headers:
        analysis.unknowns.append("no_headers")
    else:
        analysis.unknowns.append("headers_unverified")
    if not vendor:
        analysis.unknowns.append("no_vendor_reference")

    analysis.score = sum(signal["weight"] for signal in analysis.signals)
    strong = {"vendor_domain_mismatch", "vendor_lookalike", "account_suffix_mismatch", "reply_to_mismatch", "misleading_link"}
    has_strong = any(signal["code"] in strong for signal in analysis.signals)
    if (analysis.payment_related and has_strong) or analysis.score >= 6:
        analysis.verdict = "suspicious"
    elif analysis.signals:
        analysis.verdict = "inconclusive"
    else:
        analysis.verdict = "no_signals"
    return analysis
