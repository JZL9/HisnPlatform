import signal
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from core.jobs import recover_stale, run_pending
from core.scheduler import schedule_due


class Command(BaseCommand):
    help = "Process jobs continuously and enqueue scheduled work."

    def add_arguments(self, parser):
        parser.add_argument("--sleep", type=float, default=5.0)
        parser.add_argument("--schedule-every", type=int, default=300)

    def handle(self, *args, **options):
        running = {"value": True}

        def stop(*_args):
            running["value"] = False

        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        last_schedule = 0.0
        self.stdout.write("worker started")
        while running["value"]:
            close_old_connections()
            if time.monotonic() - last_schedule >= options["schedule_every"]:
                recover_stale()
                schedule_due()
                last_schedule = time.monotonic()
            if run_pending(20) == 0:
                time.sleep(options["sleep"])
        self.stdout.write("worker stopped")
