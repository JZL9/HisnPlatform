from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from contextvars import ContextVar

from notifications.services import notify as _send

# A quick scan of a domain nobody has verified records findings but sends no alerts.
_QUIET = ContextVar("hisn_quiet_findings", default=False)


def notify(*args, **kwargs):
    if _QUIET.get():
        return None
    return _send(*args, **kwargs)

from .models import Finding, FindingEvent, RiskException

SIGNIFICANT = {"critical", "high"}


def _event(finding, kind, actor=None, note="", observation=None, from_status=None):
    return FindingEvent.objects.create(
        finding=finding,
        organization_id=finding.organization_id,
        actor=actor,
        kind=kind,
        from_status=from_status if from_status is not None else finding.status,
        to_status=finding.status,
        note=note[:500],
        observation=observation,
    )


def _set_status(finding, status):
    previous = finding.status
    finding.status = status
    return previous


def _reopen_status(finding):
    return Finding.Status.ASSIGNED if finding.assignee_id else Finding.Status.OPEN


def _finding_url(finding):
    return reverse("findings:detail", args=[finding.pk])


def apply_observation(organization, fingerprint, observation, asset, source, domain=None, connection=None,
                      title_override=""):
    now = observation.checked_at
    finding = Finding.objects.select_for_update().filter(organization=organization, fingerprint=fingerprint).first()

    if observation.result == "fail":
        if finding is None:
            finding = Finding.objects.create(
                organization=organization,
                domain=domain,
                connection=connection,
                control=observation.control,
                fingerprint=fingerprint,
                asset=asset,
                title_override=title_override,
                severity=observation.severity,
                source=source,
                first_observation=observation,
                latest_observation=observation,
                last_result="fail",
                first_seen_at=now,
                last_seen_at=now,
                last_checked_at=now,
            )
            _event(finding, FindingEvent.Kind.CREATED, observation=observation, from_status="")
            _notify_new(finding, observation)
            return finding
        finding.latest_observation = observation
        finding.last_result = "fail"
        finding.last_seen_at = now
        finding.last_checked_at = now
        finding.severity = observation.severity
        if title_override:
            finding.title_override = title_override
        if finding.status == Finding.Status.RESOLVED:
            previous = _set_status(finding, _reopen_status(finding))
            finding.resolved_at = None
            finding.reopened_count += 1
            finding.save()
            _event(finding, FindingEvent.Kind.REOPENED, observation=observation, from_status=previous)
            notify(organization, "finding_reopened", {"asset": asset, "control": finding.control},
                   _finding_url(finding), f"reopened:{finding.pk}:{finding.reopened_count}", severity=finding.severity)
            return finding
        if finding.status == Finding.Status.AWAITING:
            previous = _set_status(finding, _reopen_status(finding))
            finding.save()
            _event(finding, FindingEvent.Kind.RECHECK_FAILED, observation=observation, from_status=previous)
            return finding
        if finding.status == Finding.Status.ACCEPTED and finding.active_exception is None:
            previous = _set_status(finding, _reopen_status(finding))
            finding.save()
            _event(finding, FindingEvent.Kind.EXCEPTION_ENDED, observation=observation, from_status=previous)
            return finding
        finding.save()
        _notify_expiry(finding, observation)
        return finding

    if finding is None:
        return None

    finding.last_checked_at = now
    finding.last_result = observation.result
    finding.latest_observation = observation
    if observation.result == "pass" and finding.status != Finding.Status.RESOLVED:
        previous = _set_status(finding, Finding.Status.RESOLVED)
        finding.resolved_at = now
        finding.save()
        _event(finding, FindingEvent.Kind.VERIFIED, observation=observation, from_status=previous)
        if finding.control == "web.https":
            notify(organization, "recovered", {"asset": asset}, _finding_url(finding),
                   f"recovered:{finding.pk}:{finding.reopened_count}", severity="info")
        else:
            notify(organization, "finding_resolved", {"asset": asset, "control": finding.control},
                   _finding_url(finding), f"resolved:{finding.pk}:{finding.reopened_count}", severity="info",
                   roles=("owner",))
        return finding
    if observation.result in ("unknown", "not_applicable") and finding.status == Finding.Status.AWAITING:
        finding.save()
        _event(finding, FindingEvent.Kind.INCONCLUSIVE, observation=observation)
        return finding
    finding.save()
    return finding


def _notify_new(finding, observation):
    if finding.control == "web.https":
        notify(finding.organization, "downtime", {"asset": finding.asset}, _finding_url(finding),
               f"downtime:{finding.pk}:{finding.reopened_count}", severity="high")
    elif finding.severity in SIGNIFICANT:
        notify(finding.organization, "finding_new", {"asset": finding.asset, "control": finding.control},
               _finding_url(finding), f"new:{finding.pk}", severity=finding.severity)
    _notify_expiry(finding, observation)


def _notify_expiry(finding, observation):
    days_left = observation.observed.get("days_left") if observation.observed else None
    if finding.control in ("web.tls_expiry", "domain.expiry") and isinstance(days_left, int):
        notify(finding.organization, "expiry", {"asset": finding.asset, "control": finding.control,
                                                "days_left": days_left, "expires_on": observation.observed.get("expires_on")},
               _finding_url(finding), f"expiry:{finding.pk}:{observation.observed.get('expires_on')}",
               severity=finding.severity, days_left=days_left)


@transaction.atomic
def process_domain_observations(run, observations):
    results = []
    quiet = _QUIET.set(run.trigger == "quick")
    try:
        for observation in observations:
            results.append(apply_observation(
                run.organization,
                f"domain:{run.domain_id}:{observation.control}",
                observation,
                asset=run.domain.name,
                source=Finding.Source.CHECK,
                domain=run.domain,
            ))
    finally:
        _QUIET.reset(quiet)
    return results


@transaction.atomic
def process_provider_observations(connection, observations):
    results = []
    for observation in observations:
        key = observation.observed.get("key", "")
        results.append(apply_observation(
            connection.organization,
            f"conn:{connection.pk}:{observation.control}:{key}"[:160],
            observation,
            asset=connection.asset_label,
            source=Finding.Source.PROVIDER,
            connection=connection,
            title_override=observation.observed.get("title", "")[:200],
        ))
    return results


@transaction.atomic
def assign(finding, assignee, due_date, actor):
    previous = finding.status
    finding.assignee = assignee
    finding.due_date = due_date
    if finding.status == Finding.Status.OPEN:
        finding.status = Finding.Status.ASSIGNED
    finding.save()
    note = assignee.get_username() if assignee else ""
    _event(finding, FindingEvent.Kind.ASSIGNED, actor=actor, note=note, from_status=previous)
    if assignee and assignee != actor:
        notify(finding.organization, "assigned", {"asset": finding.asset, "control": finding.control},
               _finding_url(finding), f"assigned:{finding.pk}:{assignee.pk}:{timezone.now():%Y%m%d%H%M}",
               recipients=[assignee])
    return finding


@transaction.atomic
def mark_fixed(finding, actor, note=""):
    previous = _set_status(finding, Finding.Status.AWAITING)
    finding.save()
    _event(finding, FindingEvent.Kind.MARKED_FIXED, actor=actor, note=note, from_status=previous)
    return finding


@transaction.atomic
def comment(finding, actor, note):
    return _event(finding, FindingEvent.Kind.COMMENT, actor=actor, note=note)


@transaction.atomic
def accept_risk(finding, actor, reason, expires_at):
    RiskException.objects.create(finding=finding, reason=reason, expires_at=expires_at, created_by=actor)
    previous = _set_status(finding, Finding.Status.ACCEPTED)
    finding.save()
    _event(finding, FindingEvent.Kind.EXCEPTION_ADDED, actor=actor, note=reason, from_status=previous)
    return finding


@transaction.atomic
def close_imported(finding, actor, note):
    previous = _set_status(finding, Finding.Status.RESOLVED)
    finding.resolved_at = timezone.now()
    finding.save()
    _event(finding, FindingEvent.Kind.CLOSED, actor=actor, note=note, from_status=previous)
    return finding


def expire_exceptions(now=None):
    now = now or timezone.now()
    ended = 0
    for exception in RiskException.objects.filter(ended_at__isnull=True, expires_at__lte=now).select_related("finding"):
        with transaction.atomic():
            exception.ended_at = now
            exception.save(update_fields=["ended_at"])
            finding = exception.finding
            if finding.status == Finding.Status.ACCEPTED:
                previous = _set_status(finding, _reopen_status(finding))
                finding.save()
                _event(finding, FindingEvent.Kind.EXCEPTION_ENDED, from_status=previous)
            ended += 1
    return ended
