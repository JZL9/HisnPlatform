from core.jobs import handler

from .services import deliver


@handler("deliver_notification")
def deliver_notification(job):
    deliver(job.payload["delivery"])
