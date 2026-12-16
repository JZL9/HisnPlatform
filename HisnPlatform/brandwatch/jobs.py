from django.utils import timezone

from core.jobs import enqueue, handler
from organizations.models import Organization


@handler("brandwatch_check")
def run_check(job):
    from .services import check_organization

    check_organization(job.organization)


def schedule_checks(now=None):
    """Daily: one check per workspace that has verified domains."""
    day = (now or timezone.now()).date().isoformat()
    count = 0
    for organization in Organization.objects.filter(domains__status="verified", is_demo=False).distinct():
        enqueue("brandwatch_check", organization, {}, dedupe_key=f"brandwatch:{organization.pk}:{day}", max_attempts=1)
        count += 1
    return count
