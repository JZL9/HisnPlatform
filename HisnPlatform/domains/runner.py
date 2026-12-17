import logging

from django.db import transaction
from django.utils import timezone

from findings import scoring
from findings.services import process_domain_observations

from .checks import not_applicable, unknown
from .checks.dns_checks import check_caa, check_dnssec, email_results
from .checks.fixtures import fixture_results
from .checks.registry import check_domain_expiry
from .checks.surface_checks import surface_results
from .checks.web_checks import web_results
from .models import CheckRun, Observation

logger = logging.getLogger(__name__)

SECTIONS = {
    "email": ("email.spf", "email.dmarc", "email.dkim", "email.mta_sts"),
    "dnssec": ("dns.dnssec",),
    "caa": ("dns.caa",),
    "web": ("web.https", "web.redirect", "web.tls_trust", "web.tls_expiry", "web.hsts", "web.headers",
            "web.cookies", "web.tech_banner", "web.mixed_content"),
    "surface": ("web.exposure", "web.security_txt", "web.tls_versions"),
    "registry": ("domain.expiry",),
}


# Probes for private files (/.env, /.git): only after the owner proved the domain is theirs.
NEEDS_OWNERSHIP = ("web.exposure",)


def live_results(domain, quick=False):
    collectors = {
        "email": lambda: email_results(domain.name, domain.dkim_selector),
        "dnssec": lambda: [check_dnssec(domain.name)],
        "caa": lambda: [check_caa(domain.name)],
        "web": lambda: web_results(domain.name),
        "surface": lambda: surface_results(domain.name, include_exposure=not quick),
        "registry": lambda: [check_domain_expiry(domain.name)],
    }
    results = []
    partial = False
    for section, collect in collectors.items():
        try:
            results.extend(collect())
        except Exception:
            logger.exception("check section %s failed", section)
            partial = True
            results.extend(unknown(control, "dns_temporary") for control in SECTIONS[section])
    if quick:
        results = [not_applicable(result.control, "needs_ownership") if result.control in NEEDS_OWNERSHIP
                   else result for result in results]
    return results, partial


def execute_run(run_id):
    with transaction.atomic():
        run = CheckRun.objects.select_for_update().select_related("domain", "organization").get(pk=run_id)
        if run.status != CheckRun.Status.QUEUED:
            return run
        run.status = CheckRun.Status.RUNNING
        run.started_at = timezone.now()
        run.save(update_fields=["status", "started_at"])

    domain = run.domain
    organization = run.organization
    if organization.is_demo:
        run.source = CheckRun.Source.FIXTURE
        results, partial = fixture_results(domain.fixture_state), False
    elif not domain.can_be_checked and run.trigger != "quick":
        run.status = CheckRun.Status.FAILED
        run.error_code = "not_verified"
        run.finished_at = timezone.now()
        run.save(update_fields=["status", "error_code", "finished_at", "source"])
        return run
    else:
        try:
            results, partial = live_results(domain, quick=run.trigger == "quick")
        except Exception:
            logger.exception("run %s failed", run.pk)
            run.status = CheckRun.Status.FAILED
            run.error_code = "unexpected"
            run.finished_at = timezone.now()
            run.save(update_fields=["status", "error_code", "finished_at"])
            return run

    checked_at = timezone.now()
    with transaction.atomic():
        observations = []
        for result in results:
            observation = Observation(
                organization=organization,
                run=run,
                domain=domain,
                control=result.control,
                result=result.result,
                severity=result.severity,
                reason=result.reason,
                observed=result.observed,
                source=run.source,
                checked_at=checked_at,
            )
            observation.save()
            observations.append(observation)
        summary = scoring.compute(observations)
        run.score = summary["score"]
        run.coverage = summary["coverage"]
        run.score_version = summary["version"]
        run.status = CheckRun.Status.PARTIAL if partial else CheckRun.Status.COMPLETE
        run.finished_at = timezone.now()
        run.save()
        domain.last_scanned_at = run.finished_at
        domain.save(update_fields=["last_scanned_at"])
        process_domain_observations(run, observations)
    return run
