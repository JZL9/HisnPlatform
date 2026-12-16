"""How moderation reads and changes each kind of content.

Content models are not changed by this app. Each one registers an adapter
that gives its text and author and applies a visibility state:
``public``, ``pending``, ``hidden`` or ``deleted``.
"""
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Adapter:
    kind: str
    text: Callable
    author: Callable
    apply: Callable = lambda obj, state: None
    label: str = ""
    # Who may report this content (for example only the two sides of a ticket).
    can_report: Callable = lambda obj, user: False


ADAPTERS = {}


def register(model, adapter):
    ADAPTERS[model._meta.label_lower] = adapter
    return adapter


def adapter_for(obj):
    try:
        return ADAPTERS[obj._meta.label_lower]
    except KeyError:
        raise LookupError(f"no moderation adapter for {obj._meta.label_lower}") from None
