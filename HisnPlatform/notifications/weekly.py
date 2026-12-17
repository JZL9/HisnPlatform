"""The Sunday summary: one short email per owner and analyst about the week that ended.

It says where the score stands against last week, what was fixed, what is new and the three things most
worth doing next, so owners keep up without signing in. Demo workspaces never send it; the in-app
preview shows the same content.
"""
import logging
from datetime import date, timedelta

from django.conf import settings
from django.db.models import Count, Q
from django.urls import reverse
from django.utils import timezone, translation

from domains.controls import SEVERITY_LABELS
from domains.models import CheckRun
from findings.models import Finding

from .email import send_templated_email
from .services import preference_for

logger = logging.getLogger(__name__)

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
SCORED = (CheckRun.Status.COMPLETE, CheckRun.Status.PARTIAL)
RESEND_AFTER = timedelta(days=6)


def _score_at(domains, moment):
    scores = []
    for domain in domains:
        run = (CheckRun.objects.filter(domain=domain, status__in=SCORED, score__isnull=False, created_at__lte=moment)
               .order_by("-created_at").first())
        if run is not None:
            scores.append(run.score)
    return round(sum(scores) / len(scores)) if scores else None


def build(organization, now=None):
    """The week's numbers, or None when the workspace has nothing scored to talk about yet."""
    now = now or timezone.now()
    week_ago = now - timedelta(days=7)
    domains = list(organization.domains.all())
    score = _score_at(domains, now)
    if score is None:
        return None
    before = _score_at(domains, week_ago)
    findings = Finding.objects.filter(organization=organization)
    open_findings = findings.filter(status__in=Finding.OPEN_STATES)
    counts = open_findings.aggregate(
        total=Count("pk"),
        urgent=Count("pk", filter=Q(severity__in=["critical", "high"])),
        overdue=Count("pk", filter=Q(due_date__lt=timezone.localdate(now))),
    )
    top = sorted(open_findings[:200], key=lambda f: (SEVERITY_ORDER.get(f.severity, 9), f.due_date or date.max))[:3]
    return {
        "organization": organization,
        "score": score,
        "before": before,
        "change": None if before is None else score - before,
        "drop": None if before is None else max(before - score, 0),
        "fixed": findings.filter(status=Finding.Status.RESOLVED, resolved_at__gte=week_ago).count(),
        "new": findings.filter(first_seen_at__gte=week_ago).count(),
        "open": counts["total"],
        "urgent": counts["urgent"],
        "overdue": counts["overdue"],
        "next": [{"title": f.title, "severity": str(SEVERITY_LABELS.get(f.severity, f.severity)), "path": reverse("findings:detail", args=[f.pk])}
                 for f in top],
        "week_start": timezone.localdate(week_ago),
        "week_end": timezone.localdate(now),
    }


def recipients(organization):
    from organizations.models import Membership, Role

    return (Membership.objects.filter(organization=organization, role__in=[Role.OWNER, Role.ANALYST],
                                      user__is_active=True)
            .select_related("user"))


def send(organization, now=None):
    """Email the summary to everyone who wants it. Returns how many were sent."""
    if organization.is_demo:
        return 0
    now = now or timezone.now()
    with translation.override(settings.LANGUAGE_CODE):
        summary = build(organization, now)
    if summary is None:
        return 0
    sent = failed = 0
    for membership in recipients(organization):
        preference = preference_for(membership)
        if not preference.weekly_summary:
            continue
        if preference.weekly_summary_sent_at and now - preference.weekly_summary_sent_at < RESEND_AFTER:
            continue  # a retried job never sends the same week twice
        user = membership.user
        try:
            send_templated_email(user.email, "weekly_summary", {
                **summary,
                "name": user.first_name or user.get_full_name() or user.get_username(),
                "app_url": settings.SITE_URL + reverse("core:overview"),
                "settings_url": settings.SITE_URL + reverse("notifications:preferences"),
            })
        except Exception:
            logger.warning("weekly summary email to membership %s failed", membership.pk, exc_info=True)
            failed += 1
            continue
        preference.weekly_summary_sent_at = now
        preference.save(update_fields=["weekly_summary_sent_at"])
        sent += 1
    if failed:
        # Fail the job so the worker retries; people already emailed this week are skipped.
        raise WeeklySummaryIncomplete(f"{failed} of {sent + failed} weekly summaries failed")
    return sent


class WeeklySummaryIncomplete(Exception):
    pass
