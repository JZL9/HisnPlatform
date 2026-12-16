import logging

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from core.flags import flag_enabled
from core.jobs import enqueue, handler
from core.models import Job
from domains.models import Domain
from notifications.services import notify
from organizations.models import Organization

from .models import Breach, BreachExposure
from .providers import BreachProviderError, get_provider

logger = logging.getLogger(__name__)
JOB_KIND = "breach_check"
FLAG = "brandwatch"


def record_exposure(organization, domain, record):
    mailbox, _, email_domain = record.email.rpartition("@")
    if email_domain.lower() != domain or len(record.email) > 254:
        return
    email = f"{mailbox}@{domain}"
    try:
        validate_email(email)
    except ValidationError:
        return

    data_classes = [
        label for label in record.data_classes
        if "password" not in label.casefold() and "hash" not in label.casefold()
    ]
    breach, created = Breach.objects.get_or_create(
        organization=organization, name=record.breach_name,
        defaults={"breach_date": record.breach_date},
    )
    BreachExposure.objects.update_or_create(
        breach=breach, email=email, defaults={"data_classes": data_classes},
    )
    if created:
        notify(
            organization, "breach", {"reference": breach.name}, reverse("breaches:index"),
            f"breach:{organization.pk}:{breach.name}", severity="high",
        )


@handler(JOB_KIND)
def breach_check(job):
    if not flag_enabled(FLAG) or not job.organization_id:
        return

    provider = get_provider(job.organization)
    organization = job.organization
    domains = organization.domains.filter(status=Domain.Status.VERIFIED)
    for domain_id, domain in domains.values_list("pk", "name"):
        try:
            records = provider.search_domain(domain)
        except BreachProviderError as error:
            logger.warning("Breach check failed for domain %s (%s)", domain_id, error.code)
            continue
        with transaction.atomic():
            # Verification can lapse while a provider request is in flight.
            if domains.select_for_update().filter(pk=domain_id, name=domain).first() is None:
                continue
            for record in records:
                record_exposure(organization, domain, record)


def schedule_breach_checks(now=None):
    """Queue one check per day for each workspace with a verified domain."""
    if not flag_enabled(FLAG):
        return 0

    day = (now or timezone.now()).strftime("%Y%m%d")
    organizations = Organization.objects.filter(domains__status=Domain.Status.VERIFIED).distinct()
    count = 0
    for organization in organizations:
        key = f"breach_check:{organization.pk}:{day}"
        if Job.objects.filter(kind=JOB_KIND, dedupe_key=key).exists():
            continue
        enqueue(JOB_KIND, organization, dedupe_key=key)
        count += 1
    return count
