from django.core.management.base import BaseCommand
from django.utils.translation import gettext_lazy as _

from tickets.services import escalate_stuck_tickets


class Command(BaseCommand):
    help = _("Send overdue marketplace tickets to the customer-service queue.")

    def handle(self, *args, **options):
        self.stdout.write(str(escalate_stuck_tickets()))
