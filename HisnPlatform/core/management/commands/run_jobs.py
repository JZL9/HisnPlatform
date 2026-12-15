from django.core.management.base import BaseCommand

from core.jobs import recover_stale, run_pending


class Command(BaseCommand):
    help = "Run queued jobs once and exit."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, *args, **options):
        recovered = recover_stale()
        processed = run_pending(options["limit"])
        self.stdout.write(f"recovered={recovered} processed={processed}")
