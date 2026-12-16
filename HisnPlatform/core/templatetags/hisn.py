from django import template
from django.utils.translation import gettext_lazy as _

from domains.controls import REASONS, SEVERITY_LABELS, control_for

register = template.Library()


@register.simple_tag(takes_context=True)
def has_feature(context, feature):
    from billing.entitlements import check_feature_name
    from billing.entitlements import has_feature as plan_has_feature

    check_feature_name(feature)
    organization = context.get("workspace")
    return bool(organization) and plan_has_feature(organization, feature)


@register.simple_tag
def flag(name):
    from core.flags import flag_enabled

    return flag_enabled(name)

RESULT_BADGES = {
    "pass": ("text-bg-success", "✓", _("Pass")),
    "fail": ("text-bg-danger", "✕", _("Needs attention")),
    "unknown": ("text-bg-secondary", "?", _("Unknown")),
    "not_applicable": ("text-bg-light border", "–", _("Not applicable")),
}
SEVERITY_BADGES = {
    "critical": "text-bg-danger",
    "high": "text-bg-danger",
    "medium": "text-bg-warning",
    "low": "text-bg-success",
    "info": "text-bg-secondary",
}
STATUS_BADGES = {
    "open": "text-bg-danger",
    "assigned": "text-bg-warning",
    "awaiting": "text-bg-info",
    "resolved": "text-bg-success",
    "accepted": "text-bg-secondary",
}


@register.filter
def control_title(code):
    return control_for(code).title


@register.filter
def control_remediation(code):
    return control_for(code).remediation


@register.filter
def control_proves(code):
    return control_for(code).proves


@register.filter
def reason_text(code):
    return REASONS.get(code, "")


@register.filter
def severity_label(code):
    return SEVERITY_LABELS.get(code, code)


@register.filter
def lookup(mapping, key):
    try:
        return mapping.get(key, "")
    except AttributeError:
        return ""


@register.inclusion_tag("partials/_result_badge.html")
def result_badge(result):
    css, icon, label = RESULT_BADGES.get(result, RESULT_BADGES["unknown"])
    return {"css": css, "icon": icon, "label": label}


@register.inclusion_tag("partials/_severity_badge.html")
def severity_badge(severity):
    return {"css": SEVERITY_BADGES.get(severity, "text-bg-secondary"), "label": SEVERITY_LABELS.get(severity, severity)}


@register.simple_tag
def status_class(status):
    return STATUS_BADGES.get(status, "text-bg-secondary")


@register.filter
def observed_items(observed):
    if not isinstance(observed, dict):
        return []
    return [(key, value) for key, value in observed.items() if value not in (None, "", [], {})]


@register.filter
def sar(halalas):
    """Whole halalas to a riyal amount with two decimals, e.g. 50000 -> 500.00."""
    try:
        value = int(halalas)
    except (TypeError, ValueError):
        return ""
    return f"{value // 100:,}.{value % 100:02d}"


@register.filter
def person(user):
    """How people are named on screen: their full name, else their sign-in name."""
    if not user:
        return ""
    return user.get_full_name() or user.get_username()
