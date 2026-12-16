from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol
from urllib.parse import quote

import requests
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


@dataclass(frozen=True)
class BreachRecord:
    breach_name: str
    breach_date: date
    added_date: date
    email: str
    data_classes: list[str]


class BreachProvider(Protocol):
    def search_domain(self, domain: str) -> list[BreachRecord]: ...


class BreachProviderError(Exception):
    def __init__(self, code: str, *, retry_after: str | None = None):
        super().__init__(code)
        self.code = code
        self.retry_after = retry_after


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


class HIBPBreachProvider:
    BASE_URL = "https://haveibeenpwned.com/api/v3"

    def search_domain(self, domain: str) -> list[BreachRecord]:
        key = getattr(settings, "HIBP_API_KEY", None)
        if not key:
            raise ImproperlyConfigured("HIBP_API_KEY is required when BREACH_PROVIDER is 'hibp'.")
        headers = {"user-agent": getattr(settings, "HIBP_USER_AGENT", "HISN-breach-check")}
        aliases = self._get_json(
            f"breacheddomain/{quote(domain, safe='')}",
            {**headers, "hibp-api-key": key},
            domain_search=True,
        )
        if not isinstance(aliases, dict):
            raise BreachProviderError("unavailable")
        if not aliases:
            return []

        catalog = self._get_json("breaches", headers)
        if not isinstance(catalog, list):
            raise BreachProviderError("unavailable")
        details = {}
        try:
            for breach in catalog:
                name = breach.get("Name") or breach["Title"]
                classes = breach["DataClasses"]
                if not isinstance(name, str) or not isinstance(classes, list) or any(
                    not isinstance(label, str) for label in classes
                ):
                    raise BreachProviderError("unavailable")
                details[name] = (
                    date.fromisoformat(breach["BreachDate"]),
                    datetime.fromisoformat(breach["AddedDate"]).date(),
                    classes,
                )
        except (AttributeError, KeyError, TypeError, ValueError):
            raise BreachProviderError("unavailable") from None

        records = []
        for alias, names in aliases.items():
            if not alias or len(alias) > 64 or "@" in alias or any(char.isspace() for char in alias):
                continue
            if not isinstance(names, list) or any(not isinstance(name, str) for name in names):
                raise BreachProviderError("unavailable")
            for name in names:
                if name in details:
                    breach_date, added_date, classes = details[name]
                    records.append(BreachRecord(name, breach_date, added_date, f"{alias}@{domain}", classes))
        return records

    def _get_json(self, path, headers, *, domain_search=False):
        try:
            response = requests.get(
                f"{self.BASE_URL}/{path}", headers=headers, timeout=20, allow_redirects=False,
            )
        except requests.RequestException:
            raise BreachProviderError("unavailable") from None

        if domain_search and response.status_code == 404:
            return {}
        if response.status_code in (401, 403):
            raise BreachProviderError("not_authorized")
        if response.status_code == 429:
            raise BreachProviderError("rate_limited", retry_after=response.headers.get("Retry-After"))
        if response.status_code != 200:
            raise BreachProviderError("unavailable")
        try:
            return response.json()
        except ValueError:
            raise BreachProviderError("unavailable") from None


def get_provider(organization=None) -> BreachProvider:
    provider = getattr(settings, "BREACH_PROVIDER", "mock")
    if provider == "mock" or getattr(organization, "is_demo", False):
        return MockBreachProvider()
    if provider == "hibp":
        return HIBPBreachProvider()
    raise ImproperlyConfigured("BREACH_PROVIDER must be set to 'mock' or 'hibp'.")
