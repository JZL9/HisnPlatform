import ipaddress
import logging
import socket
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from .checks import run_all_checks
from .models import CheckResult, Domain, Scan

logger = logging.getLogger(__name__)

SCAN_COOLDOWN = timedelta(minutes=5)

Outcome = CheckResult.Outcome
Severity = CheckResult.Severity
PENALTIES = {
    (Outcome.FAIL, Severity.HIGH): 30,
    (Outcome.FAIL, Severity.MEDIUM): 15,
    (Outcome.FAIL, Severity.LOW): 8,
    (Outcome.WARN, Severity.HIGH): 15,
    (Outcome.WARN, Severity.MEDIUM): 8,
    (Outcome.WARN, Severity.LOW): 4,
}


class ScanNotAllowed(Exception):
    """The scan was refused, and the message says why."""


def seconds_until_next_scan(domain):
    if domain.last_scanned_at is None:
        return 0
    remaining = domain.last_scanned_at + SCAN_COOLDOWN - timezone.now()
    return max(0, int(remaining.total_seconds()))


def calculate_score(results):
    checked = [result for result in results if result.outcome != Outcome.ERROR]
    if not checked:
        return None
    penalty = sum(PENALTIES.get((result.outcome, result.severity), 0) for result in checked)
    return max(0, 100 - penalty)


def is_public_host(name):
    try:
        addresses = socket.getaddrinfo(name, 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        return True
    return all(ipaddress.ip_address(info[4][0]).is_global for info in addresses)


def claim_scan_slot(domain):
    now = timezone.now()
    updated = (
        Domain.objects.filter(pk=domain.pk)
        .filter(Q(last_scanned_at__isnull=True) | Q(last_scanned_at__lte=now - SCAN_COOLDOWN))
        .update(last_scanned_at=now)
    )
    return updated == 1


def run_scan(domain):
    if not domain.is_verified:
        raise ScanNotAllowed(_("Prove that you own this domain before scanning it."))
    if not is_public_host(domain.name):
        raise ScanNotAllowed(_("This domain points to a private network address, so it cannot be scanned."))
    if not claim_scan_slot(domain):
        raise ScanNotAllowed(_("This domain was scanned less than 5 minutes ago. Please wait a moment."))

    scan = Scan.objects.create(domain=domain)
    try:
        results = run_all_checks(domain.name)
    except Exception:
        logger.exception("Scan %s for %s stopped unexpectedly", scan.pk, domain.name)
        scan.status = Scan.Status.FAILED
        scan.error_message = _("The scan stopped because of an unexpected error. Please try again later.")
        scan.finished_at = timezone.now()
        scan.save()
        return scan

    with transaction.atomic():
        CheckResult.objects.bulk_create([
            CheckResult(
                scan=scan,
                code=result.code,
                title=result.title,
                outcome=result.outcome,
                severity=result.severity,
                detail=result.detail[:255],
                recommendation=result.recommendation,
            )
            for result in results
        ])
        scan.score = calculate_score(results)
        if scan.score is None:
            scan.status = Scan.Status.FAILED
            scan.error_message = _("None of the checks could run. Please try again later.")
        else:
            scan.status = Scan.Status.COMPLETED
        scan.finished_at = timezone.now()
        scan.save()

    return scan