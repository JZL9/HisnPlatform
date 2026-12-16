"""Moderation workflow (F4b, MD1 and MD2).

Pre-screen: the AI suggests categories and a score; HISN picks the action.
Low score and no category -> publish. High score -> hide and queue for a human.
Anything else, and any AI outage -> hold for a human (fail closed). The AI
never deletes. Moderators publish, hide or delete with a reason; the author is
told and may appeal once.
"""
import logging
from functools import partial

from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from core import ai_gateway as gateway
from staff import permissions
from staff import services as staff_services
from staff.models import QueueItem, StaffGroup

from . import queues
from .adapters import adapter_for
from .ai import local_signals
from .models import AIVerdict, Appeal, ModerationCase

logger = logging.getLogger(__name__)

MAX_TEXT = 4000
QUEUE = StaffGroup.MODERATION
STATE_FOR_STATUS = {
    ModerationCase.Status.PUBLISHED: "public",
    ModerationCase.Status.HELD: "pending",
    ModerationCase.Status.HIDDEN: "hidden",
    ModerationCase.Status.DELETED: "deleted",
}


class ModerationError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def publish_below():
    return float(getattr(settings, "MODERATION_PUBLISH_BELOW", 0.3))


def hide_at():
    return float(getattr(settings, "MODERATION_HIDE_AT", 0.85))


def choose_action(categories, score):
    if score >= hide_at():
        return "hide"
    if not categories and score < publish_below():
        return "publish"
    return "hold"


def _apply(case, obj=None):
    obj = obj if obj is not None else case.subject
    if obj is not None:
        adapter_for(obj).apply(obj, STATE_FOR_STATUS[case.status])


def _notify_author(case, subject, body):
    if case.author and case.author.email:
        transaction.on_commit(
            partial(send_mail, subject, body, settings.DEFAULT_FROM_EMAIL, [case.author.email]), robust=True
        )


def _queue(case, kind_code, title, priority=1):
    return staff_services.create_item(kind_code, title, subject=case, priority=priority)


def prescreen(text):
    """Return ``(categories, score, action, source, error_code)``. Never raises."""
    local = local_signals(text)
    result = gateway.call(gateway.MODERATION, organization=None, user=None, payload={"text": text[:2000]})
    source = result.get("source", "fallback")
    categories = sorted(set(result.get("categories", [])) | set(local))
    score = float(result.get("score", 0.5))
    if source == "fallback":
        return categories, score, "hold", source, result.get("fallback_reason", "")
    action = choose_action(categories, score)
    if local and action == "publish":
        action = "hold"
    return categories, score, action, source, ""


def submit(obj):
    """Pre-screen new or edited public content. Returns the case."""
    adapter = adapter_for(obj)
    text = (adapter.text(obj) or "")[:MAX_TEXT]
    categories, score, action, source, error = prescreen(text)
    status = {"publish": ModerationCase.Status.PUBLISHED, "hold": ModerationCase.Status.HELD,
              "hide": ModerationCase.Status.HIDDEN}[action]
    with transaction.atomic():
        case = ModerationCase.objects.create(
            content_type=ContentType.objects.get_for_model(obj), object_id=str(obj.pk), kind=adapter.kind,
            author=adapter.author(obj), text=text, status=status, ai_action=action,
        )
        AIVerdict.objects.create(case=case, categories=categories, score=score, action=action, source=source,
                                 error_code=error)
        _apply(case, obj)
        if action == "hold":
            _queue(case, queues.HELD, _("Held: %(kind)s") % {"kind": adapter.label or adapter.kind})
        elif action == "hide":
            _queue(case, queues.HIDDEN, _("Hidden by AI: %(kind)s") % {"kind": adapter.label or adapter.kind},
                   priority=2)
            _notify_author(case, _("Your HISN post is hidden for review"),
                           _("Our automatic check hid your post until a moderator reviews it."))
    return case


def report(obj, reporter, reason):
    """A user reports content (for example a private ticket message). Visibility is unchanged until reviewed."""
    reason = (reason or "").strip()
    if not reason:
        raise ModerationError("reason_required")
    adapter = adapter_for(obj)
    content_type = ContentType.objects.get_for_model(obj)
    open_case = ModerationCase.objects.filter(
        content_type=content_type, object_id=str(obj.pk), origin=ModerationCase.Origin.REPORTED,
        decision="",
    ).first()
    if open_case:
        return open_case
    with transaction.atomic():
        case = ModerationCase.objects.create(
            content_type=content_type, object_id=str(obj.pk), kind=adapter.kind, author=adapter.author(obj),
            text=(adapter.text(obj) or "")[:MAX_TEXT], origin=ModerationCase.Origin.REPORTED,
            report_reason=reason[:500], reported_by=reporter, status=ModerationCase.Status.PUBLISHED,
        )
        _queue(case, queues.REPORTED, _("Reported: %(kind)s") % {"kind": adapter.label or adapter.kind})
    return case


def latest_case(obj):
    return ModerationCase.objects.filter(
        content_type=ContentType.objects.get_for_model(obj), object_id=str(obj.pk)
    ).order_by("-created_at", "-pk").first()


def is_public(obj):
    case = latest_case(obj)
    return case is None or case.is_public


def _can_decide(actor, item):
    return permissions.is_lead(actor, QUEUE) or item.assignee_id == actor.pk


def decide(actor, item, decision, reason, request=None):
    """Moderator decision on a queue item: publish, hide or delete. Hide and delete need a reason."""
    if decision not in ("publish", "hide", "delete"):
        raise ModerationError("bad_decision")
    reason = (reason or "").strip()
    if decision in ("hide", "delete") and not reason:
        raise ModerationError("reason_required")
    with transaction.atomic():
        item = QueueItem.objects.select_for_update().get(pk=item.pk)
        if not _can_decide(actor, item):
            raise PermissionDenied
        if item.status == QueueItem.Status.DONE:
            raise ModerationError("closed")
        case = ModerationCase.objects.select_for_update().get(pk=item.object_id)
        before = case.status
        case.status = {"publish": ModerationCase.Status.PUBLISHED, "hide": ModerationCase.Status.HIDDEN,
                       "delete": ModerationCase.Status.DELETED}[decision]
        case.decision = decision
        case.decision_reason = reason[:500]
        case.decided_by = actor
        case.decided_at = timezone.now()
        if decision == "delete":
            case.text = ""
        case.save()
        _apply(case)
        staff_services.close_item(actor, item, decision, reason or _("Published"), request=request)
        staff_services.audit_staff(actor, f"moderation.{decision}", case, before={"status": before},
                                   after={"status": case.status, "ai_action": case.ai_action}, reason=reason,
                                   request=request)
        if decision in ("hide", "delete"):
            _notify_author(case, _("Your HISN post was removed"),
                           _("A moderator removed your post. Reason: %(reason)s\n\nYou may appeal once from your "
                             "account.") % {"reason": reason})
    return case


def appeal(case, author, text):
    text = (text or "").strip()
    if case.author_id != author.pk:
        raise PermissionDenied
    if not text:
        raise ModerationError("reason_required")
    with transaction.atomic():
        case = ModerationCase.objects.select_for_update().get(pk=case.pk)
        if not case.can_appeal:
            raise ModerationError("not_appealable")
        created = Appeal.objects.create(case=case, author=author, text=text[:1000])
        staff_services.create_item(queues.APPEAL, _("Appeal: %(kind)s") % {"kind": case.kind}, subject=created)
    return created


def decide_appeal(actor, item, overturn, reason, request=None):
    reason = (reason or "").strip()
    if not reason:
        raise ModerationError("reason_required")
    with transaction.atomic():
        item = QueueItem.objects.select_for_update().get(pk=item.pk)
        if not _can_decide(actor, item):
            raise PermissionDenied
        if item.status == QueueItem.Status.DONE:
            raise ModerationError("closed")
        appeal_obj = Appeal.objects.select_for_update().select_related("case").get(pk=item.object_id)
        case = appeal_obj.case
        if case.decided_by_id == actor.pk and not permissions.is_lead(actor, QUEUE):
            # A second person reviews an appeal unless a lead takes it.
            raise PermissionDenied
        appeal_obj.status = Appeal.Status.OVERTURNED if overturn else Appeal.Status.UPHELD
        appeal_obj.decided_by = actor
        appeal_obj.decision_reason = reason[:500]
        appeal_obj.decided_at = timezone.now()
        appeal_obj.save()
        restorable = overturn and case.status == ModerationCase.Status.HIDDEN
        if restorable:
            case.status = ModerationCase.Status.PUBLISHED
            case.save(update_fields=["status"])
            _apply(case)
        staff_services.close_item(actor, item, appeal_obj.status, reason, request=request)
        staff_services.audit_staff(actor, "moderation.appeal_decided", appeal_obj,
                                   after={"status": appeal_obj.status, "restored": restorable}, reason=reason,
                                   request=request)
        _notify_author(case, _("Your HISN appeal was decided"),
                       _("%(status)s\n\n%(reason)s") % {"status": appeal_obj.get_status_display(), "reason": reason})
    return appeal_obj


def agreement_stats():
    decided = ModerationCase.objects.exclude(decision="").filter(ai_action__in=("publish", "hide"))
    total = decided.count()
    agreed = sum(1 for case in decided.only("ai_action", "decision") if case.ai_agrees)
    return {"total": total, "agreed": agreed, "rate": round(agreed * 100 / total) if total else None}
