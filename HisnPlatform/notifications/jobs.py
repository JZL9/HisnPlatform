from core.jobs import handler

from .services import deliver


@handler("deliver_notification")
def deliver_notification(job):
    deliver(job.payload["delivery"])


@handler("weekly_summary")
def weekly_summary(job):
    from organizations.models import Organization

    from . import weekly

    organization = Organization.objects.filter(pk=job.organization_id).first()
    if organization is not None:
        weekly.send(organization)
