from uuid import uuid4

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import AccountType
from consultants.models import ConsultantProfile
from core.testing import add_member, make_user, make_workspace, use_workspace
from organizations.models import Role

from .models import Payout, Rating, Ticket, TicketMessage, TicketPayment

S = Ticket.Status


@override_settings(HISN_FLAGS_ON={"marketplace"}, HISN_FLAGS_OFF=set(), LANGUAGE_CODE="en")
class ConsultantWorkspaceTests(TestCase):
    """The consultant overview, the ticket tabs and the conversations inbox."""

    @classmethod
    def setUpTestData(cls):
        cls.organization, cls.owner = make_workspace()
        cls.viewer = add_member(cls.organization, "viewer", Role.VIEWER)
        cls.consultant = cls.make_consultant("consultant")
        cls.other = cls.make_consultant("other")
        cls.profile = ConsultantProfile.objects.create(
            user=cls.consultant, status=ConsultantProfile.Status.VERIFIED, display_name="Expert", years_experience=5)
        other_profile = ConsultantProfile.objects.create(
            user=cls.other, status=ConsultantProfile.Status.VERIFIED, display_name="Someone else", years_experience=5)
        cls.new = cls.ticket("New request", S.REQUESTED)
        cls.quoted = cls.ticket("Quoted", S.QUOTED, quote_halalas=50_000)
        cls.active = cls.ticket("Paid work", S.IN_PROGRESS, quote_halalas=80_000, paid=True)
        cls.closed = cls.ticket("Finished", S.CLOSED, quote_halalas=100_000, paid=True)
        cls.foreign = cls.ticket("Not yours", S.IN_PROGRESS, profile=other_profile, paid=True)
        Payout.objects.create(ticket=cls.closed, gross_halalas=100_000, commission_halalas=20_000, net_halalas=80_000)
        TicketMessage.objects.create(ticket=cls.active, author=cls.owner, by_consultant=False, body="Where are we?")

    @staticmethod
    def make_consultant(name):
        user = make_user(name)
        user.account_type = AccountType.CONSULTANT
        user.save(update_fields=["account_type"])
        return user

    @classmethod
    def ticket(cls, title, status, profile=None, paid=False, **fields):
        ticket = Ticket.objects.create(organization=cls.organization, consultant=profile or cls.profile,
                                       opened_by=cls.owner, title=title, status=status,
                                       waiting_for_consultant=status in (S.REQUESTED, S.IN_PROGRESS), **fields)
        TicketMessage.objects.create(ticket=ticket, author=cls.owner, by_consultant=False, body=f"About {title}")
        if paid:
            TicketPayment.objects.create(ticket=ticket, checkout_id=uuid4(), checkout_url="https://checkout.example/",
                                         provider_payment_id=uuid4(), paid_at=timezone.now())
        return ticket

    def conversation(self, ticket, prefix="consultants:consultant_tickets"):
        return reverse(f"{prefix}:conversation", args=[ticket.pk])

    def test_verified_consultant_lands_on_overview_with_counts(self):
        self.client.force_login(self.consultant)
        response = self.client.get(reverse("consultants:overview"))
        self.assertEqual(response.status_code, 200)
        counts = response.context["counts"]
        self.assertEqual((counts["new"], counts["quoted"], counts["active"], counts["closed"]), (1, 1, 1, 1))
        self.assertEqual(response.context["solved"], 1)
        self.assertEqual(response.context["open_count"], 3)
        self.assertEqual(response.context["payouts"], {"owed": 80_000, "paid": 0})
        self.assertEqual({t.pk for t in response.context["needs_reply"]}, {self.new.pk, self.active.pk})
        self.assertNotContains(response, "Not yours")
        self.assertContains(response, 'data-nav-waiting>2<')

    def test_overview_shows_public_ratings_only(self):
        self.client.force_login(self.consultant)
        self.assertContains(self.client.get(reverse("consultants:overview")), "Clients can rate you")
        rating = Rating.objects.create(ticket=self.closed, author=self.owner, stars=4, expertise=4, communication=4,
                                       timeliness=4, comment="Good work.")
        self.assertEqual(self.client.get(reverse("consultants:overview")).context["rating"]["count"], 0)
        rating.make_public()
        response = self.client.get(reverse("consultants:overview"))
        self.assertEqual(response.context["rating"]["count"], 1)
        self.assertContains(response, "4.0")
        self.assertContains(response, "1 rating")

    def test_unverified_consultant_is_sent_to_the_profile(self):
        self.client.force_login(self.other)
        ConsultantProfile.objects.filter(user=self.other).update(status=ConsultantProfile.Status.PENDING)
        self.assertRedirects(self.client.get(reverse("consultants:overview")), reverse("consultants:home"))

    def test_company_cannot_open_consultant_overview(self):
        use_workspace(self.client, self.owner, self.organization)
        self.assertEqual(self.client.get(reverse("consultants:overview")).status_code, 403)

    def test_ticket_tabs_filter_by_status(self):
        self.client.force_login(self.consultant)
        url = reverse("consultants:consultant_tickets:index")
        response = self.client.get(url, {"tab": "new"})
        self.assertEqual([t.pk for t in response.context["page"]], [self.new.pk])
        self.assertContains(response, "Review and quote")
        everything = self.client.get(url, {"tab": "nonsense"})
        self.assertEqual(everything.context["total"], 4)
        self.assertEqual(len(everything.context["page"]), 4)

    def test_inbox_opens_the_latest_conversation_and_lists_only_own_tickets(self):
        self.client.force_login(self.consultant)
        response = self.client.get(reverse("consultants:consultant_tickets:conversations"))
        self.assertEqual(response.status_code, 302)
        response = self.client.get(response.url)
        listed = {item.pk for item in response.context["items"]}
        self.assertEqual(listed, {self.new.pk, self.quoted.pk, self.active.pk, self.closed.pk})
        self.assertEqual(self.client.get(self.conversation(self.foreign)).status_code, 404)

    def test_consultant_accepts_a_request_with_a_quote(self):
        self.client.force_login(self.consultant)
        page = self.client.get(self.conversation(self.new))
        self.assertContains(page, "Accept and send quote")
        response = self.client.post(self.conversation(self.new), {"action": "accept", "quote_sar": "750.00"})
        self.assertRedirects(response, self.conversation(self.new))
        self.new.refresh_from_db()
        self.assertEqual((self.new.status, self.new.quote_halalas), (S.QUOTED, 75_000))

    def test_consultant_can_decline_from_the_inbox(self):
        self.client.force_login(self.consultant)
        self.client.post(self.conversation(self.new), {"action": "decline"})
        self.new.refresh_from_db()
        self.assertEqual(self.new.status, S.DECLINED)

    def test_chat_only_opens_after_payment(self):
        self.client.force_login(self.consultant)
        page = self.client.get(self.conversation(self.quoted))
        self.assertIsNone(page.context["message_form"])
        self.assertContains(page, "The conversation opens once the client pays.")
        refused = self.client.post(self.conversation(self.quoted), {"action": "message", "body": "Hello"})
        self.assertEqual(refused.status_code, 409)
        self.assertFalse(self.quoted.messages.filter(body="Hello").exists())

    def test_both_sides_chat_on_a_paid_ticket(self):
        self.client.force_login(self.consultant)
        self.client.post(self.conversation(self.active), {"action": "message", "body": "Fix is ready to test."})
        self.active.refresh_from_db()
        self.assertFalse(self.active.waiting_for_consultant)
        use_workspace(self.client, self.owner, self.organization)
        page = self.client.get(self.conversation(self.active, "tickets"))
        self.assertContains(page, "Fix is ready to test.")
        self.client.post(self.conversation(self.active, "tickets"), {"action": "message", "body": "Testing now."})
        self.assertEqual(self.active.messages.filter(by_consultant=False, body="Testing now.").count(), 1)

    def test_thread_partial_for_polling(self):
        self.client.force_login(self.consultant)
        response = self.client.get(self.conversation(self.active), {"part": "thread"}, HTTP_HX_REQUEST="true")
        self.assertTemplateUsed(response, "tickets/_thread.html")
        self.assertTemplateNotUsed(response, "tickets/conversations.html")
        self.assertContains(response, "Where are we?")

    def test_viewer_reads_but_cannot_write(self):
        use_workspace(self.client, self.viewer, self.organization)
        page = self.client.get(self.conversation(self.active, "tickets"))
        self.assertEqual(page.status_code, 200)
        self.assertIsNone(page.context["message_form"])
        refused = self.client.post(self.conversation(self.active, "tickets"), {"action": "message", "body": "x"})
        self.assertEqual(refused.status_code, 403)

    def test_payment_actions_stay_on_the_ticket_page(self):
        use_workspace(self.client, self.owner, self.organization)
        refused = self.client.post(self.conversation(self.quoted, "tickets"), {"action": "pay"})
        self.assertEqual(refused.status_code, 409)
