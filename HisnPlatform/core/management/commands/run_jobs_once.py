from django.core.management.base import BaseCommand
from django.db import close_old_connections

from core.jobs import recover_stale, run_pending
from core.scheduler import schedule_due


class Command(BaseCommand):
    help = "Schedule due work and process a bounded batch of queued jobs."

    def handle(self, *args, **options):
        close_old_connections()
        recover_stale()
        schedule_due()
        count = run_pending(20)
        self.stdout.write(f"Processed {count} jobs")
