from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import AccountType
from consultants.models import ConsultantProfile
from core.demo_extras import DEMO_CONSULTANT
from core.testing import add_member, make_user, make_workspace, use_workspace
from findings.models import Finding
from organizations.models import AuditEvent, Role
from staff.models import PlatformSetting, QueueItem
from staff.tests.helpers import make_staff, sign_in

from .models import Payout, Rating, Refund, Ticket, TicketPayment
from .services import escalate_stuck_tickets


@override_settings(HISN_FLAGS_ON={"marketplace", "staff_console"}, HISN_FLAGS_OFF=set(), LANGUAGE_CODE="en")
class TicketTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.organization, cls.owner = make_workspace()
        cls.foreign_org, cls.foreign_owner = make_workspace("Other")
        cls.analyst = add_member(cls.organization, "analyst", Role.ANALYST)
        cls.viewer = add_member(cls.organization, "viewer", Role.VIEWER)
        cls.consultant = cls.make_consultant("consultant")
        cls.other_consultant = cls.make_consultant("different")
        cls.profile = ConsultantProfile.objects.create(
            user=cls.consultant, status=ConsultantProfile.Status.VERIFIED,
            display_name="Security expert", years_experience=10,
        )

    @staticmethod
    def make_consultant(name):
        user = make_user(name)
        user.account_type = AccountType.CONSULTANT
        user.save(update_fields=["account_type"])
        return user

    def open_ticket(self, user=None, **fields):
        use_workspace(self.client, user or self.owner, self.organization)
        response = self.client.post(reverse("tickets:open", args=[self.profile.pk]), {
            "title": "Advice on a finding", "body": "Please review our options.", **fields,
        })
        self.assertEqual(response.status_code, 302)
        return Ticket.objects.latest("pk")

    def act(self, ticket, user, action, expected=302, **data):
        self.client.force_login(user)
        response = self.client.post(reverse("tickets:detail", args=[ticket.pk]), {"action": action, **data})
        self.assertEqual(response.status_code, expected)
        ticket.refresh_from_db()

    def setUp(self):
        self.enterContext(patch("billing.moyasar._request", side_effect=AssertionError("Unexpected Moyasar request")))

    def quote(self, ticket, amount=20_000):
        self.act(ticket, self.consultant, "accept", quote_sar=f"{amount / 100:.2f}")
        self.assertEqual(ticket.status, Ticket.Status.QUOTED)

    def checkout(self, ticket):
        checkout_id = uuid4()
        data = {
            "id": str(checkout_id), "status": "open", "url": f"https://checkout.moyasar.com/c/{checkout_id}",
            "amount": ticket.quote_halalas, "currency": "SAR", "metadata": {"ticket_id": str(ticket.pk)},
        }
        with patch("billing.moyasar.is_configured", return_value=True), patch(
            "billing.moyasar.hosted_checkout", return_value=data,
        ) as hosted:
            self.act(ticket, self.owner, "pay", quote_halalas=1, amount=1, currency="USD")
            sent = hosted.call_args.kwargs["payload"]
            self.assertEqual(sent["amount"], ticket.quote_halalas)
            self.assertEqual(sent["currency"], "SAR")
            self.assertEqual(sent["metadata"], {"ticket_id": str(ticket.pk)})
        return data

    def confirm_payment(self, ticket, checkout, **overrides):
        payment_id = uuid4()
        completed = {**checkout, "status": "completed", "payment_id": str(payment_id)}
        data = {**checkout, "id": str(payment_id), "status": "paid", **overrides}
        use_workspace(self.client, self.owner, self.organization)
        url = reverse("tickets:payment_return", args=[ticket.pk])
        with patch("billing.moyasar.hosted_checkout", return_value=completed), patch(
            "billing.moyasar.fetch_payment", return_value=data,
        ) as fetch:
            self.assertEqual(self.client.get(url, {"checkout_id": uuid4(), "status": "paid"}).status_code, 302)
            self.assertEqual(self.client.get(url).status_code, 302)
            self.assertEqual(fetch.call_count, 2 if overrides else 1)
        ticket.refresh_from_db()

    def paid_ticket(self, ticket=None, amount=20_000):
        ticket = ticket or self.open_ticket()
        self.quote(ticket, amount)
        self.confirm_payment(ticket, self.checkout(ticket))
        self.assertEqual(ticket.status, Ticket.Status.IN_PROGRESS)
        return ticket

    def test_tk2_consultant_resolution_then_company_confirmation(self):
        ticket = self.open_ticket(self.analyst)
        self.act(ticket, self.owner, "accept", 409)
        self.act(ticket, self.consultant, "resolve", 409)
        self.act(ticket, self.owner, "confirm", 409)
        self.paid_ticket(ticket)
        self.act(ticket, self.consultant, "accept", 409)
        self.act(ticket, self.owner, "resolve", 409)
        self.act(ticket, self.consultant, "message", body="Here is the remediation.")
        self.act(ticket, self.consultant, "resolve")
        self.assertEqual(ticket.status, Ticket.Status.RESOLVED)
        self.act(ticket, self.consultant, "confirm", 409)
        self.act(ticket, self.viewer, "confirm", 403)
        self.act(ticket, self.owner, "reopen")
        self.assertEqual(ticket.status, Ticket.Status.IN_PROGRESS)
        self.act(ticket, self.owner, "confirm", 409)
        self.act(ticket, self.consultant, "resolve")
        self.act(ticket, self.analyst, "confirm")
        self.assertEqual(ticket.status, Ticket.Status.CLOSED)
        payout = Payout.objects.get(ticket=ticket)
        self.assertEqual((payout.gross_halalas, payout.commission_halalas, payout.net_halalas, payout.status),
                         (20_000, 4_000, 16_000, "recorded"))
        self.act(ticket, self.owner, "reopen", 409)
        self.act(ticket, self.consultant, "message", 409, body="Closed")
        self.assertEqual(ticket.messages.count(), 2)

    def test_tk2_decline_is_terminal(self):
        ticket = self.open_ticket()
        self.act(ticket, self.consultant, "decline")
        self.assertEqual(ticket.status, Ticket.Status.DECLINED)
        self.act(ticket, self.consultant, "accept", 409)
        self.act(ticket, self.owner, "confirm", 409)

    @override_settings(DEMO_MODE_ENABLED=True)
    def test_demo_quote_closes_with_simulated_payout(self):
        self.consultant.username = DEMO_CONSULTANT
        self.consultant.save(update_fields=["username"])
        real_ticket = self.open_ticket()
        self.quote(real_ticket)
        self.act(real_ticket, self.owner, "simulate_payment", 403)
        self.assertFalse(real_ticket.is_paid)

        self.organization.is_demo = True
        self.organization.save(update_fields=["is_demo"])
        ticket = self.open_ticket()
        self.quote(ticket)
        self.act(ticket, self.viewer, "simulate_payment", 403)
        self.act(ticket, self.owner, "simulate_payment")
        self.assertEqual(ticket.status, Ticket.Status.IN_PROGRESS)
        self.assertTrue(ticket.is_paid)
        self.act(ticket, self.owner, "simulate_payment", 403)
        self.act(ticket, self.consultant, "resolve")
        with patch("tickets.payout_jobs.queue_send") as queue_send:
            self.act(ticket, self.owner, "confirm")
        queue_send.assert_not_called()
        self.assertEqual(ticket.payout.status, Payout.Status.PAID)
        self.assertEqual(ticket.payout.net_halalas, 16_000)
        self.client.force_login(self.consultant)
        payouts_url = reverse("consultants:payouts")
        self.assertContains(self.client.get(payouts_url), f"DEMO-{ticket.pk}")
        self.assertEqual(self.client.post(payouts_url).status_code, 403)

    def test_tenancy_applies_to_lists_threads_actions_and_finding_selection(self):
        foreign_finding = Finding.objects.create(organization=self.foreign_org, fingerprint="foreign")
        own_finding = Finding.objects.create(organization=self.organization, fingerprint="own")
        use_workspace(self.client, self.owner, self.organization)
        open_url = reverse("tickets:open", args=[self.profile.pk])
        response = self.client.post(open_url, {"title": "Forbidden", "body": "Example", "finding": foreign_finding.pk})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Ticket.objects.exists())
        ticket = self.open_ticket(finding=own_finding.pk)
        detail_url = reverse("tickets:detail", args=[ticket.pk])
        self.assertContains(self.client.get(detail_url), reverse("findings:detail", args=[own_finding.pk]))
        for outsider in (self.foreign_owner, self.other_consultant):
            self.act(ticket, outsider, "accept", 404)
            self.assertEqual(self.client.get(detail_url).status_code, 404)
            self.assertNotContains(self.client.get(reverse("tickets:index")), ticket.title)
        self.client.force_login(self.consultant)
        self.assertContains(self.client.get(detail_url), "Please review our options.")
        self.assertNotContains(self.client.get(detail_url), reverse("findings:detail", args=[own_finding.pk]))
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(open_url).status_code, 403)
        self.assertContains(self.client.get(detail_url), ticket.title)

    def test_tk4_overdue_ticket_queued_once_and_both_sides_notified(self):
        ticket = self.open_ticket()
        Ticket.objects.filter(pk=ticket.pk).update(waiting_since=timezone.now() - timedelta(hours=49))
        with self.captureOnCommitCallbacks(execute=True):
            call_command("escalate_stuck_tickets")
            self.assertEqual(escalate_stuck_tickets(), 0)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, Ticket.Status.REQUESTED)
        self.assertEqual(ticket.stuck_reason, Ticket.StuckReason.CONSULTANT)
        self.assertEqual(ticket.support_item.subject, ticket)
        self.assertEqual(ticket.support_item.queue, "customer_service")
        self.assertEqual(ticket.support_item.organization, self.organization)
        self.assertEqual(QueueItem.objects.filter(kind="stalled_consultation").count(), 1)
        self.assertEqual({message.to[0] for message in mail.outbox}, {self.consultant.email, self.owner.email, self.analyst.email})
        self.assertIn("consultant reply deadline", mail.outbox[0].body)
        staff = make_staff("support", {"customer_service": "agent"}, enrol=False)
        sign_in(self.client, staff)
        self.assertContains(self.client.get(reverse("staff:queue_item", args=[
            ticket.support_item.queue, ticket.support_item_id,
        ])), ticket.title)

    def test_tk4_tracks_confirmation_and_followups_do_not_extend_deadline(self):
        ticket = self.open_ticket()
        self.assertEqual(escalate_stuck_tickets(), 0)
        self.paid_ticket(ticket)
        self.act(ticket, self.consultant, "message", body="Could you send more context?")
        start = ticket.waiting_since
        self.act(ticket, self.consultant, "message", body="Following up")
        self.assertEqual(ticket.waiting_since, start)
        self.act(ticket, self.owner, "message", body="Here is the context.")
        self.act(ticket, self.consultant, "resolve")
        self.assertEqual(escalate_stuck_tickets(now=ticket.waiting_since + timedelta(days=8)), 1)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, Ticket.Status.ESCALATED)
        self.assertEqual(ticket.stuck_reason, Ticket.StuckReason.CONFIRMATION)

    def test_tk1_provider_verification_is_required_and_idempotent(self):
        ticket = self.open_ticket()
        for amount in ("0", "100000.01", "12.345"):
            self.act(ticket, self.consultant, "accept", 400, quote_sar=amount)
        self.quote(ticket)
        self.act(ticket, self.consultant, "resolve", 409)
        self.act(ticket, self.viewer, "pay", 403)
        self.act(ticket, self.foreign_owner, "pay", 404)
        self.assertEqual(self.client.get(reverse("tickets:payment_return", args=[ticket.pk])).status_code, 404)
        checkout = self.checkout(ticket)
        for mismatch in (
            {"status": "authorized"}, {"currency": "USD"}, {"amount": 1}, {"metadata": {}},
            {"metadata": {"ticket_id": str(ticket.pk + 1)}}, {"id": str(uuid4())},
        ):
            self.confirm_payment(ticket, checkout, **mismatch)
            self.assertEqual(ticket.status, Ticket.Status.QUOTED)
            self.assertFalse(ticket.is_paid)
        self.confirm_payment(ticket, checkout)
        self.assertTrue(ticket.is_paid)
        self.assertEqual(ticket.status, Ticket.Status.IN_PROGRESS)
        self.assertEqual(AuditEvent.objects.filter(action="marketplace.ticket.paid", target=str(ticket.pk)).count(), 1)
        self.act(ticket, self.owner, "cancel", 409)

    def test_checkout_is_reused_and_cancel_waits_for_moyasar(self):
        ticket = self.open_ticket()
        self.quote(ticket)
        checkout = self.checkout(ticket)
        with patch("billing.moyasar.is_configured", return_value=True), patch(
            "billing.moyasar.hosted_checkout", return_value=checkout,
        ) as hosted:
            self.act(ticket, self.owner, "pay")
            hosted.assert_called_once_with("GET", ticket.payment.checkout_id)
        with patch("billing.moyasar.hosted_checkout", side_effect=[checkout, {**checkout, "status": "completed"}]):
            self.act(ticket, self.owner, "cancel")
            self.assertEqual(ticket.status, Ticket.Status.QUOTED)
        with patch("billing.moyasar.hosted_checkout", side_effect=[checkout, {**checkout, "status": "canceled"}]):
            self.act(ticket, self.owner, "cancel")
        self.assertEqual(ticket.status, Ticket.Status.CANCELLED)
        self.act(ticket, self.owner, "pay", 409)

    def test_demo_workspace_cannot_start_or_reconcile_checkout(self):
        ticket = self.open_ticket()
        self.quote(ticket)
        self.organization.is_demo = True
        self.organization.save(update_fields=["is_demo"])
        self.act(ticket, self.owner, "pay", 403)
        self.assertEqual(self.client.get(reverse("tickets:payment_return", args=[ticket.pk])).status_code, 403)
        self.assertFalse(TicketPayment.objects.exists())

    def test_tk3_one_moderated_rating_and_one_moderated_reply(self):
        ticket = self.paid_ticket()
        fields = {"stars": 5, "expertise": 4, "communication": 5, "timeliness": 3, "comment": "Clear guidance"}
        self.act(ticket, self.owner, "rate", 409, **fields)
        self.act(ticket, self.consultant, "resolve")
        self.act(ticket, self.owner, "confirm")
        self.act(ticket, self.viewer, "rate", 403, **fields)
        self.act(ticket, self.foreign_owner, "rate", 404, **fields)
        self.act(ticket, self.analyst, "rate", 400, **{**fields, "stars": 6})
        with patch("tickets.ratings.submit_for_moderation") as submit:
            self.act(ticket, self.analyst, "rate", **fields)
            rating = Rating.objects.get(ticket=ticket)
            submit.assert_called_once_with(rating)
        self.act(ticket, self.analyst, "rate", 409, **fields)
        directory = reverse("consultants:directory")
        self.assertNotContains(self.client.get(directory), "Clear guidance")
        self.act(ticket, self.consultant, "reply", 409, body="Thank you")
        rating.make_public()
        with patch("tickets.ratings.submit_for_moderation") as submit:
            self.act(ticket, self.consultant, "reply", body="Thank you")
            submit.assert_called_once_with(rating.reply)
        self.act(ticket, self.consultant, "reply", 409, body="Second reply")
        self.assertNotContains(self.client.get(directory), "Thank you")
        rating.reply.make_public()
        self.assertContains(self.client.get(directory), "Thank you")
        self.assertContains(self.client.get(directory), "3.18")
        rating.visibility = Rating.Visibility.HIDDEN
        rating.save(update_fields=["visibility"])
        self.assertNotContains(self.client.get(directory), "Thank you")
        self.assertNotContains(self.client.get(directory), "Clear guidance")
        unpaid = Ticket.objects.create(
            consultant=self.profile, organization=self.organization, status=Ticket.Status.CLOSED, title="Legacy",
        )
        self.act(unpaid, self.owner, "rate", 409, **fields)

    def test_st3_large_partial_refund_requires_platform_admin_and_runs_once(self):
        ticket = self.paid_ticket(amount=200_000)
        self.act(ticket, self.owner, "dispute", dispute_reason="Scope disagreement")
        self.assertEqual(ticket.status, Ticket.Status.ESCALATED)
        self.assertEqual(ticket.support_item.queue, "customer_service")
        self.act(ticket, self.consultant, "resolve", 409)
        agent = make_staff("case-agent", {"customer_service": "agent"}, enrol=False)
        admin = make_staff("case-admin", {"platform_admin": "lead"}, enrol=False)
        sign_in(self.client, agent)
        url = reverse("tickets:resolution", args=[ticket.support_item_id])
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(reverse("staff:claim", args=["customer_service", ticket.support_item_id])).status_code, 302)
        fields = {"action": "resolve", "outcome": "partial_refund", "reason": "Agreed adjustment"}
        with patch("tickets.refund_adapter.refund_payment", return_value="mocked") as adapter:
            self.assertEqual(self.client.post(url, {**fields, "amount_sar": "2000"}).status_code, 400)
            self.assertEqual(self.client.post(url, {**fields, "amount_sar": "1500.00"}).status_code, 302)
            adapter.assert_not_called()
            self.assertEqual(Refund.objects.get(ticket=ticket).status, Refund.Status.PENDING)
            self.assertEqual(self.client.post(url, {"action": "approve"}).status_code, 403)
            sign_in(self.client, admin)
            self.assertEqual(self.client.post(url, {"action": "approve"}).status_code, 302)
            self.assertEqual(self.client.post(url, {"action": "approve"}).status_code, 409)
            adapter.assert_called_once_with(ticket.payment.provider_payment_id, 150_000)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, Ticket.Status.CLOSED)
        self.assertEqual(ticket.refund.approved_by, admin)
        self.assertEqual(ticket.refund.status, Refund.Status.MOCKED)
        self.assertEqual(ticket.payout.net_halalas, 40_000)

    def test_st3_full_refund_at_threshold_and_release(self):
        PlatformSetting.objects.create(key="refund_admin_threshold_sar", value=200)
        PlatformSetting.objects.create(key="commission_percent", value="12.5")
        lead = make_staff("case-lead", {"customer_service": "lead"}, enrol=False)
        for outcome in ("full_refund", "release"):
            ticket = self.paid_ticket()
            self.act(ticket, self.consultant, "dispute", dispute_reason="Scope disagreement")
            sign_in(self.client, lead)
            url = reverse("tickets:resolution", args=[ticket.support_item_id])
            with patch("tickets.refund_adapter.refund_payment", return_value="mocked") as adapter:
                self.assertEqual(self.client.post(url, {"action": "resolve", "outcome": outcome, "reason": "Agreed"}).status_code, 302)
                self.assertEqual(adapter.call_count, int(outcome == "full_refund"))
            ticket.refresh_from_db()
            if outcome == "full_refund":
                self.assertEqual(ticket.status, Ticket.Status.REFUNDED)
                self.assertFalse(Payout.objects.filter(ticket=ticket).exists())
            else:
                self.assertEqual(ticket.status, Ticket.Status.CLOSED)
                self.assertEqual(ticket.payout.net_halalas, 17_500)

    @override_settings(HISN_FLAGS_OFF={"marketplace"})
    def test_marketplace_off_blocks_routes_and_escalation(self):
        self.assertEqual(self.client.get(reverse("tickets:index")).status_code, 404)
        self.assertEqual(escalate_stuck_tickets(), 0)


@override_settings(DEEPSEEK_ENABLED=True, DEEPSEEK_API_KEY="test-key-not-real", DEEPSEEK_BUDGET_USD="5.00",
                   HISN_FLAGS_ON=("marketplace", "moderation"))
class RatingModerationTests(TicketTests):
    """MD2 with real ratings: abusive Arabic is held out of the directory; a clean review is published."""

    def _rate(self, comment, categories, score):
        import json as _json
        from unittest.mock import Mock

        from core.models import AIBudget

        AIBudget.objects.all().delete()
        ticket = self.paid_ticket()
        self.act(ticket, self.consultant, "resolve")
        self.act(ticket, self.owner, "confirm")
        reply = Mock(status_code=200)
        reply.json.return_value = {"choices": [{"message": {"content": _json.dumps(
            {"categories": categories, "score": score})}}], "usage": {"prompt_tokens": 9, "completion_tokens": 9}}
        with patch("core.ai_gateway.requests.post", return_value=reply):
            self.act(ticket, self.analyst, "rate", stars=1, expertise=1, communication=1, timeliness=1, comment=comment)
        return Rating.objects.get(ticket=ticket)

    def test_abusive_arabic_rating_is_held(self):
        rating = self._rate("يا نصاب يا حرامي الله ياخذك", ["insult"], 0.7)
        self.assertEqual(rating.visibility, Rating.Visibility.PENDING)
        self.assertNotContains(self.client.get(reverse("consultants:directory")), "حرامي")

    def test_clean_rating_is_published(self):
        rating = self._rate("خدمة ممتازة وشرح واضح", [], 0.02)
        self.assertEqual(rating.visibility, Rating.Visibility.PUBLIC)


# Reuse TicketTests' fixtures and helpers without running its tests a second time.
for _name in [name for name in vars(TicketTests) if name.startswith("test_")]:
    setattr(RatingModerationTests, _name, None)
