"""Registry of queue item kinds. Later phases register their kinds here
(for example consultant applications, stuck tickets, held reviews)."""
from dataclasses import dataclass


class UnknownKind(KeyError):
    pass


@dataclass(frozen=True)
class QueueKind:
    code: str
    queue: str
    label: str
    sla_hours: int = 48


KINDS = {}


def register_kind(kind):
    KINDS[kind.code] = kind
    return kind


def kind_for(code):
    try:
        return KINDS[code]
    except KeyError:
        raise UnknownKind(code) from None
