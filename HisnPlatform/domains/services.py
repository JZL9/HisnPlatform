import json
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from billing.entitlements import quick_scan_limit
from core.jobs import cancel_for, enqueue
from findings.models import Finding, FindingEvent
from findings.services import _event
from organizations.models import Organization

from .models import CheckRun, Observation


class CheckRefused(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


QUICK = "quick"


def request_check(domain, user=None, trigger="manual"):
    if not domain.organization.is_demo and not domain.can_be_checked:
        if trigger != "manual" or domain.is_verified:
            raise CheckRefused("not_verified")
        trigger = QUICK
    try:
        with transaction.atomic():
            if trigger == QUICK:
                # Serialize the quota check and the new run across all domains in this workspace.
                organization = Organization.objects.select_for_update().get(pk=domain.organization_id)
            active = domain.runs.filter(status__in=CheckRun.ACTIVE).first()
            if active:
                return active, False
            if trigger == QUICK:
                limit = quick_scan_limit(organization)
                if limit is not None:
                    since = timezone.now() - timedelta(hours=settings.QUICK_SCAN_EVERY_HOURS)
                    used = CheckRun.objects.filter(organization=organization, trigger=QUICK, created_at__gte=since)
                    if used.count() >= limit:
                        raise CheckRefused("quick_limit")
            if trigger in ("manual", QUICK) and not domain.organization.is_demo:
                cooldown = timezone.now() - timedelta(seconds=settings.MANUAL_RECHECK_COOLDOWN_SECONDS)
                if domain.runs.filter(created_at__gte=cooldown, trigger__in=("manual", QUICK)).exists():
                    raise CheckRefused("cooldown")
            run = CheckRun.objects.create(
                organization=domain.organization, domain=domain, requested_by=user, trigger=trigger,
                source=CheckRun.Source.FIXTURE if domain.organization.is_demo else CheckRun.Source.LIVE,
            )
    except IntegrityError:
        return domain.runs.filter(status__in=CheckRun.ACTIVE).first(), False
    enqueue("run_domain_check", domain.organization, {"run": run.pk}, dedupe_key=f"run:{run.pk}", max_attempts=1)
    return run, True


def stop_monitoring(domain):
    cancel_for(domain.organization, ["run_domain_check"])
    domain.runs.filter(status=CheckRun.Status.QUEUED).update(
        status=CheckRun.Status.FAILED, error_code="stopped", finished_at=timezone.now()
    )


def import_findings(organization, domain, raw, actor):
    try:
        items = json.loads(raw)
    except json.JSONDecodeError as error:
        raise ValueError("invalid_json") from error
    if not isinstance(items, list) or not items or len(items) > 50:
        raise ValueError("invalid_shape")
    created = []
    with transaction.atomic():
        for index, item in enumerate(items):
            if not isinstance(item, dict) or not str(item.get("title", "")).strip():
                raise ValueError("invalid_item")
            severity = str(item.get("severity", "medium")).lower()
            if severity not in {"critical", "high", "medium", "low", "info"}:
                severity = "medium"
            now = timezone.now()
            observation = Observation(
                organization=organization, domain=domain, control="imported", result="fail",
                severity=severity, source="imported", observed={"imported": True}, checked_at=now,
            )
            observation.save()
            stamp = now.strftime("%Y%m%d%H%M%S%f")
            finding = Finding.objects.create(
                organization=organization, domain=domain, control="imported",
                fingerprint=f"import:{domain.pk}:{stamp}:{index}", asset=domain.name,
                title_override=str(item["title"]).strip()[:200],
                description_override=str(item.get("description", ""))[:2000],
                remediation_override=str(item.get("remediation", ""))[:2000],
                severity=severity, source=Finding.Source.IMPORTED,
                first_observation=observation, latest_observation=observation, last_result="fail",
            )
            _event(finding, FindingEvent.Kind.CREATED, actor=actor, note="imported", observation=observation,
                   from_status="")
            created.append(finding)
    return created
