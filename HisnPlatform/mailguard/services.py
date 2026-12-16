"""Email protection workflow (F2 core, EM1 to EM5)."""
import logging
import secrets

from django.db import IntegrityError, transaction
from django.utils import timezone

from organizations.models import Membership
from organizations.tenancy import audit

from . import ai
from .detect import Context, analyze, redact_subject
from .models import ACCESS_FOR_MODE, Detection, MailConnection, Mode, SeenSender, SenderRule
from .providers import ProviderError, provider_for

logger = logging.getLogger(__name__)
MAX_PER_POLL = 500


class MailguardError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def active_connection(organization):
    return organization.mail_connections.exclude(status=MailConnection.Status.REVOKED).first()


def start_connection(organization, user, provider_code, request=None):
    if active_connection(organization):
        raise MailguardError("already_connected")
    if organization.is_demo:
        provider_code = MailConnection.Provider.FIXTURE
    connection = MailConnection.objects.create(organization=organization, provider=provider_code, created_by=user,
                                               mode=Mode.MONITOR, pending_mode=Mode.MONITOR)
    audit(organization, user, "mailguard.connect_started", connection.get_provider_display())
    return connection


def consent_url(connection, state):
    access = ACCESS_FOR_MODE[connection.pending_mode or connection.mode]
    return provider_for(connection).consent_url(connection, access, state)


def new_state():
    return secrets.token_urlsafe(24)


def owns_address(organization, address):
    """True when the address is on one of the workspace's verified domains (or a subdomain of one)."""
    domain = (address or "").rpartition("@")[2].strip().lower()
    if not domain:
        return False
    verified = organization.domains.filter(status="verified").values_list("name", flat=True)
    return any(domain == name or domain.endswith("." + name) for name in verified)


def finish_consent(connection, user, params):
    """Record the access the admin granted. Only the pending mode's access is ever recorded (EM1, EM2)."""
    if connection.provider == MailConnection.Provider.GOOGLE:
        # One HISN service account serves every customer, so the address alone must prove
        # the workspace owns that Google domain; otherwise another company's mail is reachable.
        if not owns_address(connection.organization, params.get("admin_email", "")):
            raise ProviderError("domain_not_verified")
    tenant = provider_for(connection).finish_consent(connection, params)
    target = connection.pending_mode or connection.mode
    connection.tenant = tenant
    connection.granted_access = ACCESS_FOR_MODE[target]
    connection.mode = target
    connection.pending_mode = ""
    connection.status = MailConnection.Status.CONNECTED
    connection.last_error_code = ""
    connection.save()
    audit(connection.organization, user, "mailguard.consent_granted", connection.get_provider_display(),
          mode=target, access=connection.granted_access)
    return connection


def change_mode(connection, user, new_mode, confirmed):
    """EM2: a mode needing more access waits for a new consent; a downgrade drops the write access at once."""
    if new_mode not in Mode.values:
        raise MailguardError("bad_mode")
    if not confirmed:
        raise MailguardError("confirmation_required")
    before = connection.mode
    needs = ACCESS_FOR_MODE[new_mode]
    if needs == "write" and not connection.can_write and connection.provider != MailConnection.Provider.FIXTURE:
        connection.pending_mode = new_mode
        connection.save(update_fields=["pending_mode"])
        audit(connection.organization, user, "mailguard.mode_upgrade_requested", connection.get_provider_display(),
              before=before, after=new_mode)
        return "consent_needed"
    connection.mode = new_mode
    connection.pending_mode = ""
    if needs == "read" and connection.provider != MailConnection.Provider.FIXTURE:
        connection.granted_access = "read"
    elif connection.provider == MailConnection.Provider.FIXTURE:
        connection.granted_access = needs
    connection.save(update_fields=["mode", "pending_mode", "granted_access"])
    audit(connection.organization, user, "mailguard.mode_changed", connection.get_provider_display(),
          before=before, after=new_mode)
    return "changed"


def revoke(connection, user):
    connection.status = MailConnection.Status.REVOKED
    connection.revoked_at = timezone.now()
    connection.encrypted_credentials = ""
    connection.granted_access = ""
    connection.save(update_fields=["status", "revoked_at", "encrypted_credentials", "granted_access"])
    audit(connection.organization, user, "mailguard.revoked", connection.get_provider_display())


def _context(organization):
    domains = set(organization.domains.filter(status="verified").values_list("name", flat=True))
    names = set()
    for membership in Membership.objects.filter(organization=organization).select_related("user"):
        full = membership.user.get_full_name().strip().lower()
        if len(full) >= 5:
            names.add(full)
    rules = SenderRule.objects.filter(organization=organization)
    allowed = {r.value for r in rules if r.kind in (SenderRule.Kind.ALLOW, SenderRule.Kind.LEARNED)}
    blocked = {r.value for r in rules if r.kind == SenderRule.Kind.BLOCK}
    from brandwatch.services import known_lookalikes

    return Context(company_domains=domains, staff_names=names, allowed=allowed, blocked=blocked,
                   known_lookalikes=known_lookalikes(organization))


def choose_action(connection, verdict, confidence):
    mode = connection.effective_mode
    if verdict == Detection.Verdict.CLEAN or mode == Mode.MONITOR:
        return Detection.Action.NONE
    serious = verdict in (Detection.Verdict.PHISHING, Detection.Verdict.BEC)
    if mode == Mode.BLOCK and serious and confidence >= connection.threshold("block"):
        return Detection.Action.BLOCKED
    if mode in (Mode.QUARANTINE, Mode.BLOCK) and serious and confidence >= connection.threshold("quarantine"):
        return Detection.Action.QUARANTINED
    if confidence >= connection.threshold("flag"):
        return Detection.Action.FLAGGED
    return Detection.Action.NONE


def poll(connection):
    """Fetch new messages, score them, act as far as the mode allows. Returns detections created."""
    organization = connection.organization
    provider = provider_for(connection)
    if connection.provider == MailConnection.Provider.GOOGLE and not all(
            owns_address(organization, mailbox) for mailbox in connection.covered_mailboxes):
        connection.last_error_code = "domain_not_verified"
        connection.save(update_fields=["last_error_code"])
        return []
    try:
        messages, cursor = provider.fetch_new(connection)
    except ProviderError as error:
        connection.last_error_code = error.code
        connection.last_polled_at = timezone.now()
        if error.code in ("permission", "token_refused"):
            connection.status = MailConnection.Status.UNAVAILABLE
        connection.save(update_fields=["last_error_code", "last_polled_at", "status"])
        return []
    context = _context(organization)
    classify = ai.classifier(organization)
    created = []
    for message in messages[:MAX_PER_POLL]:
        if Detection.objects.filter(connection=connection, message_id=message.id).exists():
            continue
        sender = (message.from_header or "").lower()
        address = sender[sender.find("<") + 1:sender.rfind(">")] if "<" in sender else sender
        context.seen_before = SeenSender.objects.filter(organization=organization, address=address).exists()
        result = analyze(message, context, ai=classify)
        message.body_text = ""  # never kept past scoring
        action = choose_action(connection, result.verdict, result.confidence)
        try:
            detection = Detection.objects.create(
                organization=organization, connection=connection, message_id=message.id[:255],
                internet_message_id=message.internet_message_id[:255], mailbox=message.mailbox[:254],
                sender=result.sender[:254], sender_domain=result.sender_domain[:253],
                subject=redact_subject(message.subject), received_at=message.received_at,
                verdict=result.verdict, confidence=result.confidence, reasons=result.reasons,
                ai_used=result.ai_used,
            )
        except IntegrityError:
            continue
        SeenSender.objects.get_or_create(organization=organization, address=address[:254])
        if action != Detection.Action.NONE:
            _act(connection, provider, detection, action)
        created.append(detection)
    connection.cursor = cursor or connection.cursor
    connection.last_polled_at = timezone.now()
    connection.last_error_code = ""
    connection.save(update_fields=["cursor", "last_polled_at", "last_error_code"])
    return created


def _act(connection, provider, detection, action):
    try:
        new_id = provider.apply(connection, detection, action)
    except ProviderError as error:
        detection.action_error = error.code
        detection.save(update_fields=["action_error"])
        return
    detection.action = action
    if new_id:
        detection.message_id = new_id[:255]
    detection.save(update_fields=["action", "message_id"])


def release(detection, user, learn_sender=False):
    """EM4: move a message back, record who did it, learn the sender only when asked."""
    if detection.action not in (Detection.Action.QUARANTINED, Detection.Action.BLOCKED, Detection.Action.FLAGGED):
        raise MailguardError("not_released")
    connection = detection.connection
    provider = provider_for(connection)
    if detection.action != Detection.Action.FLAGGED:
        try:
            new_id = provider.release(connection, detection)
        except ProviderError as error:
            raise MailguardError(error.code) from None
        if new_id:
            detection.message_id = new_id[:255]
    with transaction.atomic():
        detection.action = Detection.Action.RELEASED
        detection.released_by = user
        detection.released_at = timezone.now()
        detection.save(update_fields=["action", "released_by", "released_at", "message_id"])
        if learn_sender and detection.sender:
            SenderRule.objects.get_or_create(organization=detection.organization, kind=SenderRule.Kind.LEARNED,
                                             value=detection.sender, defaults={"added_by": user})
        audit(detection.organization, user, "mailguard.released", detection.sender, detection=detection.pk,
              learned=bool(learn_sender))
    return detection
