from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone, translation

from core.flags import flag_enabled
from core.jobs import handler
from notifications.services import notify
from organizations.tenancy import audit

from .catalog import CATALOG, DIFFICULTY_COPY
from .forms import on_verified_domain, verified_domains
from .models import Campaign
from .services import JOB_KIND, campaign_is_authorized, targets_are_verified


def send_target(campaign, target):
    language = campaign.language
    with translation.override(language):
        subject, body, action = CATALOG[campaign.template_code][language]
        subject_format, note = DIFFICULTY_COPY[campaign.difficulty][language]
        url = settings.SITE_URL + reverse("awareness_public:landing", args=[target.token])
        html = render_to_string("awareness/email.html", {
            "language": language, "rtl": language == "ar", "body": body, "note": note, "action": action,
            "url": url, "pixel_url": settings.SITE_URL + reverse("awareness_public:pixel", args=[target.token]),
        })
        message = EmailMultiAlternatives(
            subject_format % {"subject": subject},
            f"{body}\n\n{note}\n\n{action}: {url}",
            getattr(settings, "AWARENESS_FROM_EMAIL", settings.DEFAULT_FROM_EMAIL),
            [target.email],
        )
        message.attach_alternative(html, "text/html")
        if message.send() != 1:
            raise RuntimeError("The email backend did not accept the message")


def stop_sending(campaign, reason):
    campaign.status = Campaign.Status.CANCELLED
    campaign.save(update_fields=["status"])
    audit(campaign.organization, None, "awareness.cancelled", campaign.pk, reason=reason)


def send_campaign(campaigns):
    with transaction.atomic():
        campaign = campaigns.select_for_update().first()
        if campaign is None or campaign.status not in (Campaign.Status.SCHEDULED, Campaign.Status.SENDING):
            return
        if campaign.scheduled_at and campaign.scheduled_at > timezone.now():
            return
        if (
            not flag_enabled("awareness") or campaign.organization.is_demo
            or not campaign_is_authorized(campaign) or not targets_are_verified(campaign)
        ):
            stop_sending(campaign, "send_preconditions")
            return
        if campaign.status == Campaign.Status.SCHEDULED:
            campaign.status = Campaign.Status.SENDING
            campaign.save(update_fields=["status"])

    # Commit each accepted delivery so a retry can resume at the next target.
    while True:
        with transaction.atomic():
            campaign = campaigns.select_for_update().filter(status=Campaign.Status.SENDING).first()
            if campaign is None:
                return
            target = campaign.targets.filter(delivered_at__isnull=True).first()
            if target is None:
                campaign.status = Campaign.Status.DONE
                campaign.save(update_fields=["status"])
                audit(campaign.organization, None, "awareness.done", campaign.pk)
                notify(
                    campaign.organization, "simulation_done", {"reference": campaign.name},
                    reverse("awareness:results", args=[campaign.pk]), f"simulation:{campaign.pk}", roles=("owner",),
                )
                return
            if not flag_enabled("awareness") or not on_verified_domain(
                target.email, verified_domains(campaign.organization),
            ):
                stop_sending(campaign, "send_preconditions")
                return
            send_target(campaign, target)
            target.delivered_at = timezone.now()
            target.save(update_fields=["delivered_at"])


@handler(JOB_KIND)
def execute_send(job):
    campaigns = Campaign.objects.filter(pk=job.payload.get("campaign_id"), organization_id=job.organization_id)
    try:
        send_campaign(campaigns)
    except Exception:
        if job.attempts >= job.max_attempts:
            with transaction.atomic():
                campaign = campaigns.select_for_update().filter(status=Campaign.Status.SENDING).first()
                if campaign is not None:
                    stop_sending(campaign, "send_failed")
        raise
