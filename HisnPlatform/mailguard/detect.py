"""Email detection pipeline (F2): cheap signals first, AI only for the uncertain band.

The message body is read in memory to find signals and then dropped. The AI
sees signal codes and the sender domain only, never the body or subject, so
text inside an email cannot steer the verdict (EM5). The AI may raise a
verdict inside the uncertain band; it can never lower the signals' verdict.
"""
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from difflib import SequenceMatcher
from email.utils import parseaddr
from urllib.parse import urlsplit

from reviews.analyzer import PAYMENT_CHANGE, SECRECY, URGENCY, _registrable

WEIGHTS = {
    "blocklisted_sender": 100,
    "dmarc_fail": 30, "spf_fail": 15, "dkim_fail": 10,
    "reply_to_mismatch": 25, "return_path_mismatch": 10, "first_time_sender": 10,
    "display_name_impersonation": 35, "lookalike_domain": 40,
    "misleading_link": 30, "ip_link": 20, "punycode_link": 20, "url_shortener": 10,
    "risky_attachment": 35, "macro_attachment": 30, "encrypted_archive": 30,
    "payment_change": 25, "urgency": 10, "secrecy": 15,
}
STRONG_PHISH = {"misleading_link", "risky_attachment", "ip_link", "punycode_link", "lookalike_domain", "dmarc_fail",
                "encrypted_archive", "blocklisted_sender"}
BEC_CONTEXT = {"reply_to_mismatch", "lookalike_domain", "display_name_impersonation", "dmarc_fail"}
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "buff.ly", "rebrand.ly", "cutt.ly",
              "shorturl.at", "rb.gy", "t.ly"}
RISKY_EXTENSIONS = {"exe", "scr", "js", "jse", "vbs", "vbe", "wsf", "hta", "bat", "cmd", "ps1", "lnk", "iso", "img",
                    "msi", "jar", "html", "htm", "svg", "one"}
MACRO_EXTENSIONS = {"docm", "xlsm", "pptm", "dotm", "xlam", "xls", "doc"}
ARCHIVE_EXTENSIONS = {"zip", "rar", "7z"}
UNCERTAIN_BAND = (35, 70)
# Digits and Cyrillic or dotless letters that look like Latin ones.
CONFUSABLES = str.maketrans({"0": "o", "1": "l", "3": "e", "5": "s", "ı": "i", "і": "i", "а": "a", "е": "e",
                             "о": "o", "р": "p", "с": "c", "х": "x", "у": "y"})


@dataclass
class MessageMeta:
    """What a provider hands to the pipeline. ``body_text`` is transient and never stored."""

    id: str
    mailbox: str
    from_header: str
    subject: str = ""
    reply_to: str = ""
    return_path: str = ""
    internet_message_id: str = ""
    received_at: datetime | None = None
    auth_results: str = ""
    body_text: str = ""
    links: list = field(default_factory=list)          # [(href, shown_text)]
    attachments: list = field(default_factory=list)    # [{"name", "encrypted"}]


@dataclass
class Context:
    company_domains: set = field(default_factory=set)
    staff_names: set = field(default_factory=set)
    allowed: set = field(default_factory=set)
    blocked: set = field(default_factory=set)
    seen_before: bool = True
    known_lookalikes: set = field(default_factory=set)  # registered lookalikes found by brandwatch (F2b)


@dataclass
class Result:
    verdict: str
    confidence: int
    reasons: list
    sender: str
    sender_domain: str
    ai_used: bool = False


def _address(header):
    return (parseaddr(header or "")[1] or "").strip().lower()


def _domain(address):
    return address.rsplit("@", 1)[1] if "@" in address else ""


def _skeleton(name):
    text = unicodedata.normalize("NFKC", name.lower()).translate(CONFUSABLES)
    return text.replace("rn", "m").replace("vv", "w")


def is_lookalike(domain, company_domains):
    if not domain:
        return False
    candidate = _registrable(domain)
    for own in company_domains:
        own = _registrable(own)
        if candidate == own:
            return False
        if domain.startswith("xn--") or _skeleton(candidate) == _skeleton(own):
            return True
        if SequenceMatcher(None, candidate.split(".")[0], own.split(".")[0]).ratio() >= 0.8:
            return True
    return False


def _auth(results, mechanism):
    match = re.search(rf"\b{mechanism}=(\w+)", results or "", re.I)
    return match.group(1).lower() if match else ""


def _matches(patterns, text):
    return any(re.search(pattern, text, re.I) for pattern in patterns)


def _rule_hit(address, domain, values):
    return address in values or domain in values or _registrable(domain) in values


def redact_subject(subject):
    subject = re.sub(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", "[email]", subject or "")
    subject = re.sub(r"\d{4,}", lambda m: "•" * len(m.group()), subject)
    return subject[:200]


def signals(message, context):
    found = []

    def add(code, **detail):
        if code not in {item["code"] for item in found}:
            found.append({"code": code, "weight": WEIGHTS[code], **({"detail": detail} if detail else {})})

    sender = _address(message.from_header)
    sender_domain = _domain(sender)
    if _rule_hit(sender, sender_domain, context.blocked):
        add("blocklisted_sender")
    for mechanism, code in (("dmarc", "dmarc_fail"), ("spf", "spf_fail"), ("dkim", "dkim_fail")):
        if _auth(message.auth_results, mechanism) in ("fail", "softfail", "permerror"):
            add(code)
    reply_domain = _domain(_address(message.reply_to))
    if reply_domain and sender_domain and _registrable(reply_domain) != _registrable(sender_domain):
        add("reply_to_mismatch", reply_domain=_registrable(reply_domain))
    path_domain = _domain(_address(message.return_path))
    if path_domain and sender_domain and _registrable(path_domain) != _registrable(sender_domain):
        add("return_path_mismatch")
    if not context.seen_before:
        add("first_time_sender")
    display = parseaddr(message.from_header or "")[0].strip().lower()
    own_sender = any(_registrable(sender_domain) == _registrable(d) for d in context.company_domains)
    if display and not own_sender and any(name and name in display for name in context.staff_names):
        add("display_name_impersonation")
    if is_lookalike(sender_domain, context.company_domains) or (
            sender_domain and _registrable(sender_domain) in context.known_lookalikes):
        add("lookalike_domain", domain=sender_domain)

    for href, shown in message.links[:200]:
        host = (urlsplit(href).hostname or "").lower()
        if not host:
            continue
        if re.fullmatch(r"[\d.]+|\[?[0-9a-f:]+\]?", host):
            add("ip_link")
        if host.startswith("xn--") or ".xn--" in host:
            add("punycode_link")
        if _registrable(host) in SHORTENERS:
            add("url_shortener")
        shown_host = re.match(r"^(?:https?://)?(?:www\.)?([a-z0-9-]+(?:\.[a-z0-9-]+)+)", (shown or "").strip(), re.I)
        if shown_host and _registrable(shown_host.group(1).lower()) != _registrable(host):
            add("misleading_link")
        if is_lookalike(host, context.company_domains):
            add("lookalike_domain", domain=host)

    for attachment in message.attachments[:50]:
        name = (attachment.get("name") or "").lower()
        extension = name.rsplit(".", 1)[-1] if "." in name else ""
        if extension in RISKY_EXTENSIONS or re.search(r"\.(pdf|docx?|xlsx?)\.(exe|js|scr|html?)$", name):
            add("risky_attachment")
        if extension in MACRO_EXTENSIONS:
            add("macro_attachment")
        if extension in ARCHIVE_EXTENSIONS and attachment.get("encrypted"):
            add("encrypted_archive")

    text = f"{message.subject}\n{message.body_text[:100_000]}"
    if _matches(PAYMENT_CHANGE, text):
        add("payment_change")
    if _matches(URGENCY, text):
        add("urgency")
    if _matches(SECRECY, text):
        add("secrecy")
    return found, sender, sender_domain


def verdict_from(found):
    codes = {item["code"] for item in found}
    confidence = min(100, sum(item["weight"] for item in found))
    if "blocklisted_sender" in codes:
        return "phishing", 100
    if "payment_change" in codes and codes & BEC_CONTEXT:
        return "bec", max(confidence, 70)
    if confidence >= 70 and codes & STRONG_PHISH:
        return "phishing", confidence
    if confidence >= 40:
        return "suspicious", confidence
    return "clean", confidence


RANK = {"clean": 0, "suspicious": 1, "phishing": 2, "bec": 2}


def analyze(message, context, ai=None):
    """Score one message. ``ai`` is an optional callable(features) -> dict or None."""
    found, sender, sender_domain = signals(message, context)
    codes = {item["code"] for item in found}
    if _rule_hit(sender, sender_domain, context.allowed) and not codes & {"dmarc_fail", "spf_fail",
                                                                          "blocklisted_sender"}:
        return Result("clean", 0, [{"code": "allowlisted_sender", "weight": 0}], sender, sender_domain)
    verdict, confidence = verdict_from(found)
    ai_used = False
    if ai is not None and verdict in ("clean", "suspicious") and UNCERTAIN_BAND[0] <= confidence < UNCERTAIN_BAND[1]:
        features = {"signals": sorted(codes), "sender_domain": sender_domain,
                    "links": len(message.links), "attachments": len(message.attachments)}
        answer = ai(features)
        if answer:
            ai_used = True
            ai_verdict = answer.get("verdict", "clean")
            ai_confidence = int(round(float(answer.get("confidence", 0)) * 100))
            if RANK.get(ai_verdict, 0) > RANK[verdict]:
                verdict, confidence = ai_verdict, max(confidence, min(ai_confidence, 90))
            found.append({"code": "ai_assessment", "weight": 0,
                          "detail": {"verdict": ai_verdict, "reasons": answer.get("reasons", [])[:3]}})
    return Result(verdict, confidence, found, sender, sender_domain, ai_used)
