from datetime import timedelta

from django.utils import timezone

from billing.entitlements import has_feature
from domains.jobs import revalidation_due
from domains.models import Domain
from domains.services import CheckRefused, request_check
from findings.services import expire_exceptions
from integrations.models import ProviderConnection
from organizations.models import Organization

from .flags import flag_enabled
from .jobs import enqueue


def schedule_due(now=None):
    now = now or timezone.now()
    day = now.strftime("%Y%m%d")
    counts = {"checks": 0, "revalidations": 0, "syncs": 0, "reports": 0, "exceptions": 0}
    for domain in Domain.objects.filter(status=Domain.Status.VERIFIED, monitoring_enabled=True).select_related("organization"):
        organization = domain.organization
        if organization.is_demo or not has_feature(organization, "daily_checks"):
            continue
        recent = domain.runs.filter(created_at__gte=now - timedelta(hours=23)).exists()
        if recent:
            continue
        try:
            _run, created = request_check(domain, trigger="scheduled")
        except CheckRefused:
            continue
        counts["checks"] += int(created)
    for domain in revalidation_due(now):
        enqueue("revalidate_domain", domain.organization, {"domain": domain.pk}, dedupe_key=f"revalidate:{domain.pk}:{day}")
        counts["revalidations"] += 1
    stale_before = now - timedelta(hours=20)
    for connection in ProviderConnection.objects.filter(status=ProviderConnection.Status.CONNECTED,
                                                        mode=ProviderConnection.Mode.LIVE).select_related("organization"):
        if connection.last_attempt_at and connection.last_attempt_at > stale_before:
            continue
        enqueue("sync_connection", connection.organization, {"connection": connection.pk}, dedupe_key=f"sync:{connection.pk}")
        counts["syncs"] += 1
    if now.weekday() == 6:
        counts["weekly_summaries"] = 0
        for organization in Organization.objects.filter(is_demo=False):
            if has_feature(organization, "scheduled_reports"):
                enqueue("scheduled_report", organization, {}, dedupe_key=f"report:{organization.pk}:{day}")
                counts["reports"] += 1
            # Every plan gets the Sunday summary; it is how owners keep up without signing in.
            enqueue("weekly_summary", organization, {}, dedupe_key=f"weekly:{organization.pk}:{day}")
            counts["weekly_summaries"] += 1
    counts["exceptions"] = expire_exceptions(now) or 0
    enqueue("staff_expire_invitations", None, {}, dedupe_key=f"staff-invitations:{day}")
    if flag_enabled("mailguard"):
        from mailguard.jobs import schedule_polls

        counts["mail_polls"] = schedule_polls(now)
    if flag_enabled("brandwatch"):
        from brandwatch.jobs import schedule_checks

        counts["lookalike_checks"] = schedule_checks(now)

        from breaches.jobs import schedule_breach_checks

        counts["breach_checks"] = schedule_breach_checks(now)
    return counts
