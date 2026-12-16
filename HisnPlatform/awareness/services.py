from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from core.jobs import cancel_for, enqueue
from core.models import Job
from organizations.tenancy import audit

from .forms import on_verified_domain, verified_domains
from .models import Campaign

JOB_KIND = "awareness_send"


class CampaignError(Exception):
    pass


def campaign_is_authorized(campaign):
    return campaign.acknowledged and campaign.acknowledged_at is not None


def targets_are_verified(campaign):
    domains = verified_domains(campaign.organization)
    emails = list(campaign.targets.values_list("email", flat=True))
    return bool(emails) and all(on_verified_domain(email, domains) for email in emails)


@transaction.atomic
def schedule(campaign, actor):
    campaign = Campaign.objects.select_for_update().get(pk=campaign.pk)
    if campaign.status != Campaign.Status.DRAFT:
        raise CampaignError(_("Only a draft campaign can be started."))
    if not campaign_is_authorized(campaign):
        raise CampaignError(_("Employee notification must be acknowledged before sending."))
    if campaign.organization.is_demo:
        raise CampaignError(_("Demo workspaces cannot send simulation email."))
    if not targets_are_verified(campaign):
        raise CampaignError(_("Every target must use a currently verified workspace domain."))

    now = timezone.now()
    campaign.scheduled_at = campaign.scheduled_at or now
    campaign.status = Campaign.Status.SCHEDULED
    campaign.save(update_fields=["status", "scheduled_at"])
    audit(campaign.organization, actor, "awareness.scheduled", campaign.pk)
    job_fields = {
        "organization": campaign.organization,
        "payload": {"campaign_id": campaign.pk},
        "dedupe_key": f"awareness-send:{campaign.pk}",
        "run_after": campaign.scheduled_at,
    }
    if settings.JOBS_RUN_INLINE and campaign.scheduled_at > now:
        # Inline execution ignores run_after. Leave future jobs for the normal worker.
        Job.objects.create(kind=JOB_KIND, **job_fields)
    else:
        enqueue(JOB_KIND, **job_fields)


@transaction.atomic
def cancel(campaign, actor):
    campaign = Campaign.objects.select_for_update().get(pk=campaign.pk)
    if campaign.status not in (Campaign.Status.DRAFT, Campaign.Status.SCHEDULED, Campaign.Status.SENDING):
        raise CampaignError(_("This campaign has already ended."))
    campaign.status = Campaign.Status.CANCELLED
    campaign.save(update_fields=["status"])
    cancel_for(campaign.organization, [JOB_KIND], campaign_id=campaign.pk)
    audit(campaign.organization, actor, "awareness.cancelled", campaign.pk)
