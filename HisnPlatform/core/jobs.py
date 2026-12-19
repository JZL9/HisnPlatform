import logging
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import Job

logger = logging.getLogger(__name__)

HANDLERS = {}


def handler(kind):
    def register(function):
        HANDLERS[kind] = function
        return function

    return register


def enqueue(kind, organization=None, payload=None, dedupe_key="", run_after=None, max_attempts=3, *, run_inline=True):
    if kind not in HANDLERS:
        raise ValueError(f"Unknown job kind: {kind}")
    try:
        with transaction.atomic():
            job = Job.objects.create(
                kind=kind,
                organization=organization,
                payload=payload or {},
                dedupe_key=dedupe_key,
                run_after=run_after or timezone.now(),
                max_attempts=max_attempts,
            )
    except IntegrityError:
        return Job.objects.filter(dedupe_key=dedupe_key, status__in=[Job.Status.QUEUED, Job.Status.RUNNING]).first()
    if run_inline and settings.JOBS_RUN_INLINE:
        transaction.on_commit(lambda: run_job(job.pk))
    return job


def claim_next():
    with transaction.atomic():
        job = (
            Job.objects.select_for_update(skip_locked=True)
            .filter(status=Job.Status.QUEUED, run_after__lte=timezone.now())
            .order_by("run_after", "pk")
            .first()
        )
        if job is None:
            return None
        job.status = Job.Status.RUNNING
        job.locked_at = timezone.now()
        job.attempts += 1
        job.save(update_fields=["status", "locked_at", "attempts"])
        return job


def run_job(pk):
    with transaction.atomic():
        job = Job.objects.select_for_update().filter(pk=pk).first()
        if job is None or job.status != Job.Status.QUEUED:
            return job
        job.status = Job.Status.RUNNING
        job.locked_at = timezone.now()
        job.attempts += 1
        job.save(update_fields=["status", "locked_at", "attempts"])
    return _execute(job)


def _execute(job):
    function = HANDLERS.get(job.kind)
    try:
        if function is None:
            raise LookupError("no handler")
        function(job)
    except Exception as error:
        logger.exception("job %s failed", job.pk)
        job.last_error = type(error).__name__[:200]
        if job.attempts < job.max_attempts:
            job.status = Job.Status.QUEUED
            job.run_after = timezone.now() + timedelta(minutes=2 ** job.attempts)
        else:
            job.status = Job.Status.FAILED
            job.finished_at = timezone.now()
        job.save(update_fields=["status", "run_after", "last_error", "finished_at"])
        return job
    job.status = Job.Status.DONE
    job.finished_at = timezone.now()
    job.save(update_fields=["status", "finished_at"])
    return job


def run_pending(limit=50):
    processed = 0
    while processed < limit:
        job = claim_next()
        if job is None:
            break
        _execute(job)
        processed += 1
    return processed


def recover_stale(minutes=15):
    cutoff = timezone.now() - timedelta(minutes=minutes)
    return Job.objects.filter(status=Job.Status.RUNNING, locked_at__lt=cutoff).update(
        status=Job.Status.QUEUED, last_error="recovered after stall"
    )


def cancel_for(organization, kinds, **payload_match):
    jobs = Job.objects.filter(organization=organization, kind__in=kinds, status=Job.Status.QUEUED)
    for key, value in payload_match.items():
        jobs = jobs.filter(**{f"payload__{key}": value})
    return jobs.update(status=Job.Status.CANCELED, finished_at=timezone.now())
