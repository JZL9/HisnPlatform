from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings

from awareness.models import Target
from core.demo_story import CLINIC, COMPANY
from domains.models import CheckRun, Domain
from findings.models import Finding
from integrations.crypto import generate_key
from organizations.models import Organization
from tickets.models import Ticket


@override_settings(DEMO_MODE_ENABLED=True, HISN_ENV="development", CREDENTIALS_ENCRYPTION_KEY=generate_key(),
                   HISN_FLAGS_ON=["marketplace", "mailguard", "brandwatch", "awareness", "extension"])
class DemoStoryTests(TestCase):
    def setUp(self):
        call_command("seed_demo", stdout=StringIO())

    def test_story_is_seeded_with_invented_names_only(self):
        company = Organization.objects.get(name=COMPANY, is_demo=True)
        self.assertTrue(Organization.objects.filter(name=CLINIC, is_demo=True).exists())
        self.assertTrue(all(name.endswith(".example") for name in Domain.objects.values_list("name", flat=True)))
        owner = company.memberships.get(role="owner").user
        self.assertEqual(owner.get_full_name(), "Abdulrahman Al-Ghamdi")

    def test_story_has_a_history_and_a_present(self):
        company = Organization.objects.get(name=COMPANY)
        main = company.domains.get(name="dncgroup.example")
        scores = list(main.runs.filter(score__isnull=False).order_by("created_at").values_list("score", flat=True))
        self.assertGreaterEqual(len(scores), 10)
        self.assertLess(scores[0], 40)
        self.assertEqual(scores, sorted(scores))
        dmarc = Finding.objects.get(domain=main, control="email.dmarc")
        self.assertEqual(dmarc.status, Finding.Status.RESOLVED)
        self.assertTrue(dmarc.events.filter(kind="marked_fixed").exists())
        self.assertTrue(Finding.objects.filter(domain=main, status=Finding.Status.ACCEPTED).exists())
        self.assertTrue(Finding.objects.filter(organization=company, status=Finding.Status.ASSIGNED).exists())

    def test_story_includes_the_team_work(self):
        company = Organization.objects.get(name=COMPANY)
        targets = Target.objects.filter(campaign__organization=company)
        self.assertEqual(targets.count(), 14)
        self.assertEqual(targets.filter(clicked_at__isnull=False).count(), 3)
        ticket = Ticket.objects.get(organization=company, status=Ticket.Status.CLOSED)
        self.assertEqual(ticket.status, Ticket.Status.CLOSED)
        self.assertEqual(ticket.payout.commission_halalas, ticket.quote_halalas // 5)
        self.assertEqual(ticket.rating.stars, 5)
        self.assertEqual(company.extension_devices.count(), 11)

    def test_seeding_again_resets_cleanly(self):
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(Organization.objects.filter(name=COMPANY).count(), 1)
        self.assertEqual(Ticket.objects.count(), 5)
        self.assertGreater(CheckRun.objects.count(), 0)
