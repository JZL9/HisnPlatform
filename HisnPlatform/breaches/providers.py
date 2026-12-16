from dataclasses import dataclass
from datetime import date
from typing import Protocol

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils.translation import gettext as _


@dataclass(frozen=True)
class BreachRecord:
    breach_name: str
    breach_date: date
    added_date: date
    email: str
    data_classes: list[str]


class BreachProvider(Protocol):
    def search_domain(self, domain: str) -> list[BreachRecord]: ...


class MockBreachProvider:
    def search_domain(self, domain: str) -> list[BreachRecord]:
        domain = domain.lower()
        if not domain.endswith(".example"):
            return []
        return [
            BreachRecord(
                "Sample Directory Breach", date(2025, 1, 10), date(2025, 1, 20),
                f"{mailbox}@{domain}", ["Email addresses", "Names", "Password hashes"],
            )
            for mailbox in ("admin", "support")
        ]


def get_provider() -> BreachProvider:
    if getattr(settings, "BREACH_PROVIDER", "mock") == "mock":
        return MockBreachProvider()
    raise ImproperlyConfigured(_("BREACH_PROVIDER must be set to 'mock'."))
