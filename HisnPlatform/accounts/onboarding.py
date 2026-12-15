"""Values a visitor brings from the landing page into sign-up (UX2). Kept in the session only."""

from django import forms

from billing.plans import DEFAULT_PLAN_CODE, PLANS_BY_CODE
from domains.forms import normalize_domain

PENDING_DOMAIN = "pending_domain"
PENDING_PLAN = "pending_plan"

# Names that never belong to a public website: dropped without a message.
RESERVED_SUFFIXES = (".local", ".localhost", ".internal", ".intranet", ".lan", ".home.arpa", ".corp",
                     ".test", ".example", ".invalid", ".onion")


def clean_domain(value):
    """A normalized public domain name, or ``None`` for anything invalid, private or an IP address."""
    if not value or len(value) > 253:
        return None
    try:
        name = normalize_domain(value)
    except forms.ValidationError:
        return None
    if name.endswith(RESERVED_SUFFIXES) or name in {"localhost"}:
        return None
    return name


def clean_plan(value):
    return value if value in PLANS_BY_CODE else DEFAULT_PLAN_CODE


def remember(request, domain=None, plan=None):
    name = clean_domain(domain)
    if name:
        request.session[PENDING_DOMAIN] = name
    if plan is not None:
        code = clean_plan(plan)
        if PLANS_BY_CODE[code].is_paid:
            request.session[PENDING_PLAN] = code
        else:
            request.session.pop(PENDING_PLAN, None)


def pending_domain(request):
    return request.session.get(PENDING_DOMAIN)


def pending_plan(request):
    code = request.session.get(PENDING_PLAN)
    return PLANS_BY_CODE.get(code) if code else None
