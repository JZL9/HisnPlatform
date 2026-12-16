"""Report-phish (F2c, EM8).

An employee forwards a suspicious email to the workspace's private report
address. HISN parses it in memory, scores it with the same pipeline, replies
to the reporter with the verdict, and keeps only metadata. When the verdict is
confirmed and the mode allows, copies in other mailboxes are quarantined.
"""
import email
import logging
import re
import secrets
from datetime import timedelta
from email import policy
from html.parser import HTMLParser

from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from notifications.services import notify
from organizations.tenancy import audit
from reviews.models import ReviewCase, ReviewEvent

from . import ai
from .detect import MessageMeta, analyze, redact_subject
from .labels import REASONS
from .models import Detection, MailConnection, Mode, PhishReport, ReportAddress, SeenSender
from .providers import ProviderError, provider_for
from .services import _act, _context, active_connection, owns_address

logger = logging.getLogger(__name__)
MAX_BYTES = 5 * 1024 * 1024
DAILY_LIMIT = 200
ADDRESS = re.compile(r"^report\+([A-Za-z0-9_-]{16,40})@", re.I)
REVIEW_VERDICT = {"phishing": "suspicious", "bec": "suspicious", "suspicious": "inconclusive", "clean": "no_signals"}


class ReportRejected(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def address_for(organization):
    report_address, _created = ReportAddress.objects.get_or_create(
        organization=organization, defaults={"token": secrets.token_urlsafe(18)})
    return report_address


class _Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links, self._href, self._text = [], None, []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._href, self._text = dict(attrs).get("href") or "", []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            self.links.append((self._href[:500], "".join(self._text).strip()[:200]))
            self._href = None


def _address(header):
    _name, address = email.utils.parseaddr(str(header or ""))
    return address.strip().lower()


def _reported_part(outer):
    """The forwarded original: an attached message/rfc822 if there is one, else the forward itself."""
    for part in outer.walk():
        if part.get_content_type() == "message/rfc822":
            payload = part.get_payload()
            if isinstance(payload, list) and payload:
                return payload[0], True
    return outer, False


def to_meta(message, mailbox):
    texts, links, attachments = [], [], []
    for part in message.walk():
        if part.is_multipart() or part.get_content_type() == "message/rfc822":
            continue
        filename = part.get_filename()
        if filename or part.get_content_disposition() == "attachment":
            attachments.append({"name": (filename or "")[:200],
                                "encrypted": part.get_content_type() in ("application/x-7z-compressed",)})
            continue
        if part.get_content_type() in ("text/plain", "text/html"):
            try:
                content = part.get_content()
            except (LookupError, ValueError):
                continue
            texts.append(content[:200_000])
            if part.get_content_type() == "text/html":
                parser = _Links()
                try:
                    parser.feed(content[:200_000])
                except Exception:  # malformed HTML must not stop scoring
                    pass
                links.extend(parser.links[:100])
    return MessageMeta(
        id="", mailbox=mailbox, from_header=str(message.get("From", ""))[:500],
        subject=str(message.get("Subject", ""))[:500], reply_to=_address(message.get("Reply-To")),
        return_path=_address(message.get("Return-Path")),
        internet_message_id=str(message.get("Message-ID", "")).strip()[:255],
        auth_results=" ".join(str(v) for v in message.get_all("Authentication-Results", []))[:2000],
        body_text="\n".join(texts), links=links, attachments=attachments[:50],
    )


def handle_inbound(recipient, raw):
    """Process one forwarded report. Returns the PhishReport. Raw bytes are never stored."""
    if len(raw) > MAX_BYTES:
        raise ReportRejected("too_large")
    match = ADDRESS.match(recipient or "")
    if not match:
        raise ReportRejected("unknown_address")
    report_address = ReportAddress.objects.select_related("organization").filter(token=match.group(1)).first()
    if report_address is None:
        raise ReportRejected("unknown_address")
    organization = report_address.organization
    outer = email.message_from_bytes(raw, policy=policy.default)
    reporter = _address(outer.get("From"))
    # Only staff on the workspace's verified domains may report, so outsiders cannot spam the queue.
    if not owns_address(organization, reporter):
        raise ReportRejected("reporter_not_allowed")
    since = timezone.now() - timedelta(days=1)
    if PhishReport.objects.filter(organization=organization, created_at__gte=since).count() >= DAILY_LIMIT:
        raise ReportRejected("rate_limited")
    original, attached = _reported_part(outer)
    meta = to_meta(original, reporter)
    if not attached:
        meta.auth_results = ""  # a plain forward carries the reporter's headers, not the sender's
    context = _context(organization)
    context.seen_before = SeenSender.objects.filter(organization=organization,
                                                    address=_address(meta.from_header)).exists()
    result = analyze(meta, context, ai=ai.classifier(organization))
    meta.body_text = ""
    with transaction.atomic():
        case = ReviewCase.objects.create(
            organization=organization, verdict=REVIEW_VERDICT[result.verdict], score=result.confidence,
            signals=result.reasons, vendor_domain=result.sender_domain[:253], input_size_bytes=len(raw),
        )
        case.reference = f"MR-{case.pk:05d}"
        case.save(update_fields=["reference"])
        ReviewEvent.objects.create(case=case, kind="created", note=_("Reported by an employee"))
        report = PhishReport.objects.create(
            organization=organization, review_case=case, reporter=reporter, sender=result.sender[:254],
            sender_domain=result.sender_domain[:253], subject=redact_subject(meta.subject),
            internet_message_id=meta.internet_message_id, verdict=result.verdict, confidence=result.confidence,
            reasons=result.reasons,
        )
        audit(organization, None, "mailguard.phish_reported", report.sender, report=report.pk,
              verdict=report.verdict)
    del raw
    _reply(report)
    connection = active_connection(organization)
    if (connection and result.verdict in (Detection.Verdict.PHISHING, Detection.Verdict.BEC)
            and connection.effective_mode in (Mode.QUARANTINE, Mode.BLOCK)
            and result.confidence >= connection.threshold("quarantine")):
        confirm(report, None)
    return report


def _reply(report):
    labels = dict(Detection.Verdict.choices)
    reasons = "\n".join(f"- {REASONS.get(r['code'], r['code'])}" for r in report.reasons[:8])
    body = _("Thank you for reporting this email. HISN checked it.\n\nVerdict: %(verdict)s\n%(reasons)s\n\n"
             "Do not open its links or attachments while your team reviews it.") % {
        "verdict": labels.get(report.verdict, report.verdict), "reasons": reasons}
    try:
        send_mail(_("HISN checked the email you reported"), body, None, [report.reporter])
    except Exception:  # the report is kept even when the reply cannot be sent
        logger.warning("phish report reply failed", extra={"report": report.pk})


def confirm(report, actor):
    """Confirm phishing: close the review as fraud and quarantine copies where the mode allows (EM8)."""
    with transaction.atomic():
        report = PhishReport.objects.select_for_update().get(pk=report.pk)
        if report.status == PhishReport.Status.CONFIRMED:
            return report
        report.status = PhishReport.Status.CONFIRMED
        report.decided_by = actor
        report.decided_at = timezone.now()
        report.save(update_fields=["status", "decided_by", "decided_at"])
        if report.review_case and report.review_case.is_open:
            case = report.review_case
            case.status, case.outcome, case.closed_at = ReviewCase.Status.CLOSED, ReviewCase.Outcome.CONFIRMED_FRAUD, timezone.now()
            case.save(update_fields=["status", "outcome", "closed_at"])
            ReviewEvent.objects.create(case=case, actor=actor, kind="close", note=_("Confirmed phishing"))
        audit(report.organization, actor, "mailguard.report_confirmed", report.sender, report=report.pk)
    sweep(report)
    notify(report.organization, "phish_reported", {"reference": report.review_case.reference if report.review_case
                                                   else str(report.pk)},
           f"/app/email/reports/{report.pk}/", f"phish-report:{report.pk}", severity="high")
    return report


def dismiss(report, actor):
    with transaction.atomic():
        report = PhishReport.objects.select_for_update().get(pk=report.pk)
        if report.status != PhishReport.Status.RECEIVED:
            return report
        report.status, report.decided_by, report.decided_at = PhishReport.Status.DISMISSED, actor, timezone.now()
        report.save(update_fields=["status", "decided_by", "decided_at"])
        if report.review_case and report.review_case.is_open:
            case = report.review_case
            case.status, case.outcome, case.closed_at = ReviewCase.Status.CLOSED, ReviewCase.Outcome.CONFIRMED_LEGITIMATE, timezone.now()
            case.save(update_fields=["status", "outcome", "closed_at"])
            ReviewEvent.objects.create(case=case, actor=actor, kind="close", note=_("Not phishing"))
        audit(report.organization, actor, "mailguard.report_dismissed", report.sender, report=report.pk)
    return report


def sweep(report):
    """Quarantine other copies of a confirmed report. Only acts in Quarantine or Block mode."""
    connection = active_connection(report.organization)
    if (connection is None or connection.status != MailConnection.Status.CONNECTED
            or connection.effective_mode not in (Mode.QUARANTINE, Mode.BLOCK)):
        return 0
    if connection.provider == MailConnection.Provider.GOOGLE and not all(
            owns_address(report.organization, mailbox) for mailbox in connection.covered_mailboxes):
        return 0
    provider = provider_for(connection)
    subject = report.subject if "•" not in report.subject and "[email]" not in report.subject else ""
    try:
        copies = provider.find_copies(connection, report.internet_message_id, report.sender, subject)
    except ProviderError as error:
        logger.warning("copy search failed", extra={"report": report.pk, "code": error.code})
        return 0
    quarantined = 0
    reasons = [*report.reasons, {"code": "reported_by_staff", "weight": 0}]
    for mailbox, message_id in copies[:500]:
        detection, _created = Detection.objects.get_or_create(
            connection=connection, message_id=message_id[:255],
            defaults=dict(organization=report.organization, internet_message_id=report.internet_message_id,
                          mailbox=mailbox[:254], sender=report.sender, sender_domain=report.sender_domain,
                          subject=report.subject, verdict=report.verdict, confidence=report.confidence,
                          reasons=reasons))
        if detection.action in (Detection.Action.NONE, Detection.Action.FLAGGED):
            _act(connection, provider, detection, Detection.Action.QUARANTINED)
            if detection.action == Detection.Action.QUARANTINED:
                quarantined += 1
    PhishReport.objects.filter(pk=report.pk).update(copies_found=len(copies), copies_quarantined=quarantined)
    report.copies_found, report.copies_quarantined = len(copies), quarantined
    return quarantined
