from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.urls import reverse

from staff import services
from staff.models import Level, StaffGroup, StaffMembership


class Command(BaseCommand):
    help = "Issue a one-time Platform Admin invitation (the only way to create the first staff account)."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--force", action="store_true",
                            help="Allow in production even when an active Platform Admin exists.")

    def handle(self, *args, **options):
        exists = StaffMembership.objects.filter(
            group__name=StaffGroup.PLATFORM_ADMIN, profile__deactivated_at__isnull=True,
        ).exists()
        if exists and settings.HISN_ENV == "production" and not options["force"]:
            raise CommandError("An active Platform Admin exists. Ask them to invite you, or pass --force.")
        try:
            invitation, raw = services.invite_staff(None, options["email"], StaffGroup.PLATFORM_ADMIN,
                                                    Level.LEAD, reason="create_platform_admin command",
                                                    bootstrap=True)
        except services.StaffError as error:
            raise CommandError(f"Refused: {error.code}") from None
        link = f"{settings.SITE_URL}{reverse('staff:accept', args=[raw])}"
        self.stdout.write(f"Invitation for {invitation.email}, valid 72 hours. Shown once:\n{link}")
