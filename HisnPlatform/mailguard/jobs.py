from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from core.jobs import enqueue, handler

from .models import MailConnection


@handler("mailguard_poll")
def poll_connection(job):
    from .services import poll

    connection = MailConnection.objects.filter(pk=job.payload.get("connection"),
                                               status=MailConnection.Status.CONNECTED).first()
    if connection is not None:
        poll(connection)


def schedule_polls(now=None):
    """Called by the scheduler: queue a poll for each connected mailbox that is due."""
    now = now or timezone.now()
    due_before = now - timedelta(minutes=settings.MAILGUARD_POLL_MINUTES)
    count = 0
    for connection in MailConnection.objects.filter(status=MailConnection.Status.CONNECTED).exclude(
            provider=MailConnection.Provider.FIXTURE).select_related("organization"):
        if connection.last_polled_at and connection.last_polled_at > due_before:
            continue
        slot = now.strftime("%Y%m%d%H%M")[:-1]
        enqueue("mailguard_poll", connection.organization, {"connection": connection.pk},
                dedupe_key=f"mailguard:{connection.pk}:{slot}", max_attempts=1)
        count += 1
    return count
