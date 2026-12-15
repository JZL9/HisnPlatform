from core.jobs import handler

from .services import reconcile_open, sync_payment


@handler("reconcile_subscriptions")
def reconcile_subscriptions(job):
    reconcile_open()


@handler("sync_payment")
def sync_payment_job(job):
    sync_payment(job.payload["payment"])
