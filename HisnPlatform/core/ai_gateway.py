"""Provider-agnostic AI gateway (master-prompt section 8).

Every call names a registered ``Purpose``. The gateway owns the global budget
(reserve, then settle), the optional per-organization monthly budget, the cache,
the provider call and JSON-schema validation of the answer. ``call()`` never
raises for provider trouble: it returns the purpose's fallback with a reason.
``run()`` is the strict form that raises ``AIUnavailable``.
"""
import hashlib
import json
import logging
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Callable

import requests
from django.conf import settings
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from .models import AIBudget, AIRequest

logger = logging.getLogger(__name__)
MILLION = Decimal("1000000")

# Purposes reserved for later phases; each registers itself when it lands.
SCAN_REPORT = "scan_report"
EMAIL_TRIAGE = "email_triage"
MODERATION = "moderation"
PENTEST_DEDUPE = "pentest_dedupe"
PENTEST_REPORT = "pentest_report"
FINDING_EXPLAIN = "finding_explain"


class AIUnavailable(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


class UnknownPurpose(KeyError):
    pass


class SchemaError(ValueError):
    pass


@dataclass(frozen=True)
class Purpose:
    code: str
    system_prompt: str
    schema: dict
    fallback: Callable[[dict], dict]
    tenant_scoped: bool = True
    max_output_tokens: int = 500
    temperature: float = 0.2
    extra_checks: tuple = field(default_factory=tuple)


PURPOSES = {}


def register_purpose(purpose):
    PURPOSES[purpose.code] = purpose
    return purpose


def purpose_for(code):
    try:
        return PURPOSES[code]
    except KeyError:
        raise UnknownPurpose(code) from None


# ---------------------------------------------------------------- validation

def validate(schema, data):
    """Validate and trim ``data`` against a small fixed schema.

    Schema format: ``{"key": {"type": "string"|"list"|"integer"|"number"|"boolean",
    "required": bool, "max_length": int, "max_items": int, "enum": [...],
    "items": {...}}}``, plus ``"object"`` with ``"fields": {<schema>}``.
    Unknown keys in ``data`` are dropped.
    """
    if not isinstance(data, dict):
        raise SchemaError("not an object")
    clean = {}
    for key, rule in schema.items():
        if key not in data:
            if rule.get("required", True):
                raise SchemaError(f"missing {key}")
            continue
        clean[key] = _validate_value(key, rule, data[key])
    return clean


def _validate_value(key, rule, value):
    kind = rule["type"]
    if kind == "string":
        if not isinstance(value, str):
            raise SchemaError(f"{key} not a string")
        if "enum" in rule and value not in rule["enum"]:
            raise SchemaError(f"{key} not allowed")
        return value[: rule.get("max_length", 1000)]
    if kind == "list":
        if not isinstance(value, list):
            raise SchemaError(f"{key} not a list")
        items = rule.get("items", {"type": "string"})
        return [_validate_value(key, items, item) for item in value[: rule.get("max_items", 20)]]
    if kind == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            raise SchemaError(f"{key} not an integer")
        return value
    if kind == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise SchemaError(f"{key} not a number")
        return value
    if kind == "boolean":
        if not isinstance(value, bool):
            raise SchemaError(f"{key} not a boolean")
        return value
    if kind == "object":
        return validate(rule["fields"], value)
    raise SchemaError(f"unknown type for {key}")


# ---------------------------------------------------------------- budget

def _pricing():
    return settings.DEEPSEEK_PRICING.get(settings.DEEPSEEK_MODEL)


def provider_configured():
    return bool(settings.DEEPSEEK_ENABLED and settings.DEEPSEEK_API_KEY and _pricing() is not None)


def reservation_usd():
    pricing = _pricing()
    estimate = (Decimal(settings.DEEPSEEK_MAX_INPUT_TOKENS) * Decimal(pricing["input_cache_miss_per_million"])
                + Decimal(settings.DEEPSEEK_MAX_OUTPUT_TOKENS) * Decimal(pricing["output_per_million"])) / MILLION
    return (estimate * Decimal(settings.DEEPSEEK_SAFETY_MARGIN)).quantize(Decimal("0.000001"))


def actual_usd(input_tokens, output_tokens):
    pricing = _pricing()
    return ((Decimal(input_tokens) * Decimal(pricing["input_cache_miss_per_million"])
             + Decimal(output_tokens) * Decimal(pricing["output_per_million"])) / MILLION).quantize(Decimal("0.000001"))


def budget():
    record, _ = AIBudget.objects.get_or_create(pk=1, defaults={"cap_usd": Decimal(settings.DEEPSEEK_BUDGET_USD)})
    return record


def organization_spent_this_month(organization):
    start = timezone.localtime().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    totals = AIRequest.objects.filter(organization=organization, created_at__gte=start).aggregate(
        spent=Sum("actual_usd"), held=Sum("reserved_usd", filter=Q(status=AIRequest.Status.RESERVED)),
    )
    return (totals["spent"] or Decimal("0")) + (totals["held"] or Decimal("0"))


def organization_budget_left(organization):
    cap = getattr(organization, "ai_monthly_budget_usd", None)
    if cap is None:
        return None
    return cap - organization_spent_this_month(organization)


def reserve(organization, user, payload, key, purpose=FINDING_EXPLAIN, language=""):
    amount = reservation_usd()
    with transaction.atomic():
        current = AIBudget.objects.select_for_update().get(pk=budget().pk)
        if current.kill_switch or current.remaining_usd < amount:
            raise AIUnavailable("budget")
        if organization is not None:
            left = organization_budget_left(organization)
            if left is not None and left < amount:
                raise AIUnavailable("org_budget")
        current.reserved_usd += amount
        current.save(update_fields=["reserved_usd", "updated_at"])
        return AIRequest.objects.create(
            organization=organization, user=user, cache_key=key, model=settings.DEEPSEEK_MODEL, purpose=purpose,
            language=language or payload.get("language", ""), reserved_usd=amount, payload=payload,
        )


def settle(record, status, spent, **fields):
    with transaction.atomic():
        current = AIBudget.objects.select_for_update().get(pk=budget().pk)
        current.reserved_usd = max(current.reserved_usd - record.reserved_usd, Decimal("0"))
        current.spent_usd += spent
        current.save(update_fields=["reserved_usd", "spent_usd", "updated_at"])
        record.status = status
        record.actual_usd = spent
        for key, value in fields.items():
            setattr(record, key, value)
        record.save()


# ---------------------------------------------------------------- cache

def cache_key_for(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def cached(purpose, organization, key):
    records = AIRequest.objects.filter(purpose=purpose.code, cache_key=key, status=AIRequest.Status.COMPLETED)
    if purpose.tenant_scoped:
        records = records.filter(organization=organization)
    return records.first()


# ---------------------------------------------------------------- provider

class DeepSeekProvider:
    name = "deepseek"

    def complete(self, system_prompt, payload, max_tokens, temperature):
        response = requests.post(
            f"{settings.DEEPSEEK_BASE_URL}/chat/completions",
            headers={"Authorization": f"Bearer {settings.DEEPSEEK_API_KEY}"},
            json={
                "model": settings.DEEPSEEK_MODEL,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": json.dumps(payload)},
                ],
                "response_format": {"type": "json_object"},
                "max_tokens": max_tokens,
                "temperature": temperature,
            },
            timeout=settings.DEEPSEEK_TIMEOUT_SECONDS,
        )
        return response


def provider():
    return DeepSeekProvider()


# ---------------------------------------------------------------- calls

def run(purpose_code, *, organization, user, payload, system_prompt=None):
    """Strict call: returns ``{..., "source": "live"|"cache"}`` or raises ``AIUnavailable``.

    Callers check product rules (opt-in, role, demo) before calling.
    """
    purpose = purpose_for(purpose_code)
    key = cache_key_for(payload)
    hit = cached(purpose, organization, key)
    if hit:
        return {**hit.response, "source": "cache"}
    if not provider_configured():
        raise AIUnavailable("not_configured")
    if organization is not None and organization.is_demo:
        raise AIUnavailable("demo")
    record = reserve(organization, user, payload, key, purpose=purpose.code)
    max_tokens = min(purpose.max_output_tokens, settings.DEEPSEEK_MAX_OUTPUT_TOKENS)
    try:
        response = provider().complete(system_prompt or purpose.system_prompt, payload, max_tokens,
                                       purpose.temperature)
    except requests.Timeout:
        settle(record, AIRequest.Status.AMBIGUOUS, record.reserved_usd, error_code="timeout")
        raise AIUnavailable("timeout")
    except requests.RequestException:
        settle(record, AIRequest.Status.FAILED, Decimal("0"), error_code="unreachable")
        raise AIUnavailable("unreachable")
    if response.status_code >= 400:
        settle(record, AIRequest.Status.FAILED, Decimal("0"), error_code=f"http_{response.status_code}")
        raise AIUnavailable("provider_error")
    try:
        body = response.json()
        usage = body.get("usage") or {}
        content = json.loads(body["choices"][0]["message"]["content"])
        result = validate(purpose.schema, content)
        for check in purpose.extra_checks:
            result = check(payload, result)
    except (ValueError, KeyError, IndexError, TypeError) as error:
        logger.warning("ai %s response rejected: %s", purpose.code, type(error).__name__)
        settle(record, AIRequest.Status.AMBIGUOUS, record.reserved_usd, error_code="bad_response")
        raise AIUnavailable("bad_response")
    input_tokens = int(usage.get("prompt_tokens") or settings.DEEPSEEK_MAX_INPUT_TOKENS)
    output_tokens = int(usage.get("completion_tokens") or max_tokens)
    settle(record, AIRequest.Status.COMPLETED, actual_usd(input_tokens, output_tokens),
           input_tokens=input_tokens, output_tokens=output_tokens, response=result)
    return {**result, "source": "live"}


def call(purpose_code, *, organization, user, payload, system_prompt=None):
    """Lenient call: on any AI problem returns the purpose's fallback, never raises."""
    purpose = purpose_for(purpose_code)
    try:
        return run(purpose_code, organization=organization, user=user, payload=payload,
                   system_prompt=system_prompt)
    except AIUnavailable as error:
        return {**purpose.fallback(payload), "source": "fallback", "fallback_reason": error.code}
