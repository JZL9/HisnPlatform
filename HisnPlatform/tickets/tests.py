from datetime import timedelta

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import AccountType
from consultants.models import ConsultantProfile
from core.testing import add_member, make_user, make_workspace, use_workspace
from findings.models import Finding
from organizations.models import Role
from staff.models import QueueItem
from staff.tests.helpers import make_staff, sign_in

from .models import Ticket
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

    def test_tk2_consultant_resolution_then_company_confirmation(self):
        ticket = self.open_ticket(self.analyst)
        self.act(ticket, self.owner, "accept", 409)
        self.act(ticket, self.consultant, "resolve", 409)
        self.act(ticket, self.owner, "confirm", 409)
        self.act(ticket, self.consultant, "accept")
        self.assertEqual(ticket.status, Ticket.Status.IN_PROGRESS)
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
        self.act(ticket, self.owner, "reopen", 409)
        self.act(ticket, self.consultant, "message", 409, body="Closed")
        self.assertEqual(ticket.messages.count(), 2)

    def test_tk2_decline_is_terminal(self):
        ticket = self.open_ticket()
        self.act(ticket, self.consultant, "decline")
        self.assertEqual(ticket.status, Ticket.Status.DECLINED)
        self.act(ticket, self.consultant, "accept", 409)
        self.act(ticket, self.owner, "confirm", 409)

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
        self.act(ticket, self.consultant, "accept")
        self.act(ticket, self.consultant, "message", body="Could you send more context?")
        start = ticket.waiting_since
        self.act(ticket, self.consultant, "message", body="Following up")
        self.assertEqual(ticket.waiting_since, start)
        self.assertEqual(escalate_stuck_tickets(now=start + timedelta(days=7)), 1)
        ticket.refresh_from_db()
        self.assertEqual(ticket.stuck_reason, Ticket.StuckReason.COMPANY)
        self.act(ticket, self.owner, "message", body="Here is the context.")
        self.act(ticket, self.consultant, "resolve")
        self.assertEqual(escalate_stuck_tickets(now=ticket.waiting_since + timedelta(days=8)), 1)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, Ticket.Status.RESOLVED)
        self.assertEqual(ticket.stuck_reason, Ticket.StuckReason.CONFIRMATION)

    @override_settings(HISN_FLAGS_OFF={"marketplace"})
    def test_marketplace_off_blocks_routes_and_escalation(self):
        self.assertEqual(self.client.get(reverse("tickets:index")).status_code, 404)
        self.assertEqual(escalate_stuck_tickets(), 0)
