from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .plans import DEFAULT_PLAN_CODE, PLANS_BY_CODE

_CURRENT = {
    "free": {"cloudflare_live": False, "microsoft_live": False, "daily_checks": False, "pdf": True,
             "email_alerts": True, "telegram": False, "scheduled_reports": False},
    "essential": {"cloudflare_live": True, "microsoft_live": False, "daily_checks": True, "pdf": True,
                  "email_alerts": True, "telegram": False, "scheduled_reports": False},
    "business": {"cloudflare_live": True, "microsoft_live": True, "daily_checks": True, "pdf": True,
                 "email_alerts": True, "telegram": True, "scheduled_reports": True},
}

# HISN 2.0 gating, master-prompt section 8 (decision D8 default until confirmed).
# The pentest agent is a paid add-on on Business; the add-on purchase itself comes in Phase 7.
_V2 = {
    "free": {"scan_ai_report": True, "pentest_addon": False, "mail_monitor": False, "mail_flag": False,
             "mail_quarantine": False, "mail_block": False, "awareness": False, "lookalike": False,
             "report_phish": False, "breach": False, "marketplace_tickets": True, "extension_custom": False},
    "essential": {"scan_ai_report": True, "pentest_addon": False, "mail_monitor": True, "mail_flag": True,
                  "mail_quarantine": False, "mail_block": False, "awareness": False, "lookalike": True,
                  "report_phish": True, "breach": False, "marketplace_tickets": True, "extension_custom": False},
    "business": {"scan_ai_report": True, "pentest_addon": True, "mail_monitor": True, "mail_flag": True,
                 "mail_quarantine": True, "mail_block": True, "awareness": True, "lookalike": True,
                 "report_phish": True, "breach": True, "marketplace_tickets": True, "extension_custom": True},
}

FEATURES = {code: {**_CURRENT[code], **_V2[code]} for code in _CURRENT}

# Quick scans of domains not yet verified, per workspace per day. None = no daily limit.
QUICK_SCANS_PER_DAY = {"free": 1, "essential": 5, "business": None}


class UnknownFeature(KeyError):
    pass


def plan_for(organization):
    if organization.is_demo:
        return PLANS_BY_CODE["business"]
    return PLANS_BY_CODE.get(organization.plan_code) or PLANS_BY_CODE[DEFAULT_PLAN_CODE]


def has_feature(organization, feature):
    return FEATURES[plan_for(organization).code].get(feature, False)


def check_feature_name(feature):
    if feature not in FEATURES["business"]:
        raise UnknownFeature(feature)
    return feature


def quick_scan_limit(organization):
    return QUICK_SCANS_PER_DAY.get(plan_for(organization).code, 1)


def domain_limit(organization):
    return plan_for(organization).max_domains


def member_limit(organization):
    return plan_for(organization).max_members


def seats_used(organization):
    open_invites = organization.invitations.filter(
        accepted_at__isnull=True, revoked_at__isnull=True, expires_at__gt=timezone.now()
    ).count()
    return organization.memberships.count() + open_invites


def can_add_member(organization):
    return seats_used(organization) < member_limit(organization)


def active_domain_count(organization):
    return organization.domains.filter(monitoring_enabled=True).count()


def can_add_domain(organization):
    return active_domain_count(organization) < domain_limit(organization)


def reviews_used_this_month(organization):
    now = timezone.localtime()
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return organization.review_cases.filter(created_at__gte=start).count()


def reviews_remaining(organization):
    return max(plan_for(organization).monthly_message_reviews - reviews_used_this_month(organization), 0)


# Rows of the "Compare all features" table. Values come from PLANS and FEATURES,
# so the table and server-side gating cannot drift apart.
COMPARE_ROWS = (
    (_("Domains"), "limit", "max_domains"),
    (_("Team members"), "limit", "max_members"),
    (_("Message reviews per month"), "limit", "monthly_message_reviews"),
    (_("Browser extension seats"), "limit", "extension_seats"),
    (_("Branded browser warnings and site blocking"), "feature", "extension_custom"),
    (_("Quick scans per day, without proving ownership"), "quick", "quick_scans"),
    (_("Website scan and AI report"), "feature", "scan_ai_report"),
    (_("Daily checks"), "feature", "daily_checks"),
    (_("Email alerts"), "feature", "email_alerts"),
    (_("PDF reports"), "feature", "pdf"),
    (_("Live Cloudflare connection"), "feature", "cloudflare_live"),
    (_("Microsoft 365 connection"), "feature", "microsoft_live"),
    (_("Email protection: monitor and flag"), "feature", "mail_flag"),
    (_("Email protection: quarantine and block"), "feature", "mail_block"),
    (_("Lookalike domain watch"), "feature", "lookalike"),
    (_("Report-phish button"), "feature", "report_phish"),
    (_("Phishing simulation and training"), "feature", "awareness"),
    (_("Breach alerts"), "feature", "breach"),
    (_("Telegram alerts"), "feature", "telegram"),
    (_("Scheduled reports"), "feature", "scheduled_reports"),
    (_("Pentest on domains proven by DNS"), "feature", "pentest_addon"),
    (_("Hire a verified expert"), "feature", "marketplace_tickets"),
)


def compare_table():
    from .plans import PLANS

    rows = []
    for label, kind, key in COMPARE_ROWS:
        if kind == "limit":
            values = [getattr(plan, key) for plan in PLANS]
        elif kind == "quick":
            kind = "limit"
            values = [QUICK_SCANS_PER_DAY.get(plan.code) or _("Unlimited") for plan in PLANS]
        else:
            values = [FEATURES[plan.code][key] for plan in PLANS]
        rows.append({"label": label, "kind": kind, "values": values})
    return rows
