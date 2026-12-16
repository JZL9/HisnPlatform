import logging
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from core.jobs import handler
from notifications.services import notify

from .ai_report import write_report
from .models import CheckRun, Domain
from .runner import execute_run
from .services import stop_monitoring
from .verification import VerificationError, has_verification_record

logger = logging.getLogger(__name__)


@handler("run_domain_check")
def run_domain_check(job):
    execute_run(job.payload["run"])


@handler("write_run_report")
def write_run_report(job):
    run = CheckRun.objects.select_related("organization").filter(pk=job.payload["run"]).first()
    if run is not None:
        write_report(run)


@handler("revalidate_domain")
def revalidate_domain(job):
    domain = Domain.objects.select_related("organization").filter(pk=job.payload["domain"]).first()
    if domain is None or not domain.is_verified or domain.organization.is_demo:
        return
    try:
        found = has_verification_record(domain)
    except VerificationError:
        return
    if found:
        domain.verification_checked_at = timezone.now()
        domain.save(update_fields=["verification_checked_at"])
        return
    domain.mark_lapsed()
    domain.save(update_fields=["status", "verification_checked_at"])
    stop_monitoring(domain)
    notify(domain.organization, "domain_lapsed", {"asset": domain.name}, f"/app/domains/{domain.pk}/",
           f"lapsed:{domain.pk}:{timezone.now():%Y%m%d}", severity="high", roles=("owner",))


def revalidation_due(now=None):
    now = now or timezone.now()
    cutoff = now - timedelta(days=settings.DOMAIN_REVALIDATE_DAYS)
    return Domain.objects.filter(status=Domain.Status.VERIFIED, organization__is_demo=False,
                                 verification_checked_at__lt=cutoff)
