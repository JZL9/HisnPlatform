from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.demo_extras import seed_consultant
from core.demo_story import CLINIC, COMPANY, build
from organizations.models import Organization
from tickets.models import Payout, Rating, Ticket, TicketPayment

DEMO_ORGS = [COMPANY, CLINIC]
EARLIER_DEMO_ORGS = ["Najd Trading (demo)", "Al-Waha Clinic (demo)", "Dar Al-Nakheel Trading"]


class Command(BaseCommand):
    help = "Create or reset the demo workspaces with the DNC Group story. Refused in production."

    def add_arguments(self, parser):
        parser.add_argument("--if-empty", action="store_true", help="Keep an existing demo workspace.")

    def handle(self, *args, **options):
        if settings.HISN_ENV == "production" or not settings.DEMO_MODE_ENABLED:
            raise CommandError("Demo data is only allowed when HISN_DEMO_MODE is on outside production.")
        with transaction.atomic():
            demo = Organization.objects.filter(is_demo=True, name__in=DEMO_ORGS + EARLIER_DEMO_ORGS)
            if options["if_empty"] and demo.exists():
                return
            # Marketplace money records are protected from cascades; demo ones go first, explicitly.
            tickets = Ticket.objects.filter(organization__in=demo)
            for model in (Rating, Payout, TicketPayment):
                model.objects.filter(ticket__in=tickets).delete()
            tickets.delete()
            demo.delete()
            consultant = seed_consultant(settings.DEMO_PASSWORD)
            build(consultant)

        self.stdout.write(self.style.SUCCESS(
            "Demo ready: %s and %s; users demo-owner, demo-analyst, demo-viewer, demo-consultant. Enter from /demo/."
            % (COMPANY, CLINIC)
        ))
