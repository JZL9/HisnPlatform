from django.core.management.base import BaseCommand

from core.scheduler import schedule_due


class Command(BaseCommand):
    help = "Enqueue scheduled checks, syncs, reminders and reports that are due."

    def handle(self, *args, **options):
        counts = schedule_due()
        self.stdout.write(" ".join(f"{key}={value}" for key, value in counts.items()))
