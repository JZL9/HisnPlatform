from django import template
from django.templatetags.static import static
from django.utils.html import format_html
from django.utils.translation import gettext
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

@register.simple_tag(takes_context=True)
def consultant_waiting(context):
    """How many of the signed-in consultant's tickets are waiting on them (sidebar badge)."""
    request = context.get("request")
    if request is None or not request.user.is_authenticated or not request.user.is_consultant:
        return 0
    from tickets.models import Ticket
    from tickets.views import waiting_on_me

    return Ticket.objects.filter(waiting_on_me(True), consultant__user=request.user).count()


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


@register.filter
def star_icons(value):
    """Five icon names for a 0-5 rating, rounded to the nearest half star."""
    try:
        halves = round(float(value) * 2)
    except (TypeError, ValueError):
        halves = 0
    halves = max(0, min(10, halves))
    return ["star"] * (halves // 2) + ["star-half"] * (halves % 2) + ["star-empty"] * (5 - halves // 2 - halves % 2)


@register.simple_tag
def riyal(amount):
    """An amount with the official Saudi riyal symbol, laid out as SAMA's guideline asks.

    The symbol sits to the left of the number (and of any minus sign) in Arabic and English, with a space between
    them, at the height of the text and in its colour, never mirrored. Screen readers hear the number, then "SAR".
    """
    return format_html(
        '<span class="money" dir="ltr"><svg class="riyal" aria-hidden="true" focusable="false">'
        '<use href="{}#riyal"></use></svg>\u00a0<span class="money-value">{}</span>'
        '<span class="visually-hidden"> {}</span></span>',
        static("img/icons.svg"), amount, gettext("SAR"))


PLAN_LIMITS = (
    ("max_domains", _("Domains")),
    ("max_members", _("Team members")),
    ("monthly_message_reviews", _("Message reviews a month")),
    ("extension_seats", _("Browser extension seats")),
)


@register.simple_tag
def plan_change(current, target, usage=None):
    """What moving from ``current`` to ``target`` changes, for the plan popup on the billing page."""
    usage = usage or {}
    rows = []
    for attr, label in PLAN_LIMITS:
        before, after = getattr(current, attr), getattr(target, attr)
        rows.append({"label": label, "before": before, "after": after,
                     "trend": "up" if after > before else "down" if after < before else "same"})
    over = []
    for key, attr in (("domains", "max_domains"), ("members", "max_members")):
        used = usage.get(key)
        if used is not None and used > getattr(target, attr):
            over.append({"key": key, "used": used, "limit": getattr(target, attr), "extra": used - getattr(target, attr)})
    return {"rows": rows, "over": over,
            "direction": "up" if target.amount_halalas > current.amount_halalas else "down"}


@register.simple_tag
def billing_test_mode():
    from django.conf import settings

    return getattr(settings, "MOYASAR_ENVIRONMENT", "test") != "live"


@register.filter
def two_lines(text):
    """Split an already translated heading after its first sentence ("." or the Arabic comma).

    Visual only: the translated text is not changed, the second part just gets a lighter weight.
    """
    text = str(text)
    for mark in (". ", "، ", "; "):
        head, sep, rest = text.partition(mark)
        if sep and rest:
            return head + sep.rstrip(), rest
    return text, ""
