"""Registry of queue item kinds and their shared detail-page configuration."""
from dataclasses import dataclass

from django.utils.translation import gettext_lazy as _

from core.flags import flag_enabled


class UnknownKind(KeyError):
    pass


@dataclass(frozen=True)
class QueueKind:
    code: str
    queue: str
    label: str
    sla_hours: int = 48
    feature_flag: str = ""
    detail_template: str = "staff/queue_item.html"


KINDS = {}


def register_kind(kind):
    KINDS[kind.code] = kind
    return kind


def kind_for(code):
    try:
        return KINDS[code]
    except KeyError:
        raise UnknownKind(code) from None


def visible_items(items):
    hidden = [kind.code for kind in KINDS.values() if kind.feature_flag and not flag_enabled(kind.feature_flag)]
    return items.exclude(kind__in=hidden)


register_kind(QueueKind(
    "consultant_application", "consultant_verification", _("Consultant application"),
    feature_flag="marketplace", detail_template="consultants/queue_item.html",
))
register_kind(QueueKind(
    "stalled_consultation", "customer_service", _("Stalled consultation"),
    feature_flag="marketplace", detail_template="tickets/queue_item.html",
))
register_kind(QueueKind(
    "disputed_consultation", "customer_service", _("Disputed consultation"),
    feature_flag="marketplace", detail_template="tickets/queue_item.html",
))
