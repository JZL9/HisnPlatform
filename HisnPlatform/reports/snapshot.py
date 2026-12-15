from datetime import timedelta

from django.utils import timezone

from domains.models import CheckRun
from findings import scoring
from findings.models import Finding, FindingEvent
from integrations.models import ProviderConnection

LIMITATIONS = [
    "read_only",
    "point_in_time",
    "score_not_certification",
    "published_key_not_signing",
    "provider_reported",
]


def _iso(value):
    return value.isoformat() if value else None


def _observation(obs):
    if obs is None:
        return None
    return {"control": obs.control, "result": obs.result, "severity": obs.severity, "reason": obs.reason,
            "observed": obs.observed, "checked_at": _iso(obs.checked_at), "source": obs.source}


def build(organization, now=None):
    now = now or timezone.now()
    domains = []
    for domain in organization.domains.all():
        run = domain.runs.filter(status__in=[CheckRun.Status.COMPLETE, CheckRun.Status.PARTIAL]).first()
        observations = list(run.observations.all()) if run else []
        summary = scoring.compute(observations) if run else None
        domains.append({
            "name": domain.name,
            "display_name": domain.display_name,
            "status": domain.status,
            "monitoring": domain.monitoring_enabled,
            "run_at": _iso(run.finished_at) if run else None,
            "run_source": run.source if run else None,
            "score": summary["score"] if summary else None,
            "coverage": summary["coverage"] if summary else None,
            "score_version": summary["version"] if summary else scoring.SCORE_VERSION,
            "breakdown": [{"control": row["control"], "weight": row["weight"], "result": row["result"]}
                          for row in summary["breakdown"]] if summary else [],
            "observations": [_observation(obs) for obs in observations],
        })
    providers = []
    for connection in organization.connections.exclude(status=ProviderConnection.Status.REVOKED):
        snapshot = connection.latest_snapshot
        providers.append({
            "provider": connection.provider, "name": connection.external_name, "mode": connection.mode,
            "status": connection.status, "stale": connection.is_stale,
            "last_success": _iso(connection.last_success_at),
            "score": snapshot.score if snapshot else {},
        })
    findings = Finding.objects.filter(organization=organization).select_related(
        "assignee", "first_observation", "latest_observation"
    )
    recent = now - timedelta(days=30)

    def finding_row(finding):
        return {
            "id": finding.pk, "control": finding.control, "title_override": finding.title_override,
            "asset": finding.asset, "severity": finding.severity, "status": finding.status,
            "source": finding.source, "assignee": finding.assignee.get_username() if finding.assignee else "",
            "due_date": _iso(finding.due_date), "first_seen": _iso(finding.first_seen_at),
            "resolved_at": _iso(finding.resolved_at), "overdue": finding.is_overdue,
            "before": _observation(finding.first_observation), "after": _observation(finding.latest_observation),
        }

    open_rows = sorted((finding_row(f) for f in findings if f.is_open),
                       key=lambda row: (["critical", "high", "medium", "low", "info"].index(row["severity"])
                                        if row["severity"] in ["critical", "high", "medium", "low", "info"] else 9))
    resolved_rows = [finding_row(f) for f in findings if f.status == Finding.Status.RESOLVED and f.resolved_at and f.resolved_at >= recent]
    accepted_rows = [finding_row(f) for f in findings if f.status == Finding.Status.ACCEPTED]
    changes = [
        {"kind": event.kind, "asset": event.finding.asset, "control": event.finding.control,
         "title_override": event.finding.title_override, "at": _iso(event.created_at)}
        for event in FindingEvent.objects.filter(organization=organization, created_at__gte=recent)
        .select_related("finding").order_by("-created_at")[:40]
    ]
    reviews = organization.review_cases.filter(created_at__gte=recent)
    evidence_dates = [d["run_at"] for d in domains if d["run_at"]] + [p["last_success"] for p in providers if p["last_success"]]
    return {
        "generated_at": _iso(now),
        "organization": organization.name,
        "is_demo": organization.is_demo,
        "domains": domains,
        "providers": providers,
        "open_findings": open_rows,
        "resolved_findings": resolved_rows,
        "accepted_findings": accepted_rows,
        "changes": changes,
        "reviews": {
            "total": reviews.count(),
            "suspicious": reviews.filter(verdict="suspicious").count(),
            "escalated": reviews.filter(status="escalated").count(),
        },
        "evidence_from": min(evidence_dates) if evidence_dates else None,
        "evidence_to": max(evidence_dates) if evidence_dates else None,
        "limitations": LIMITATIONS,
    }
