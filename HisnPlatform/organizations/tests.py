from django.core import mail
from django.test import TestCase
from django.urls import reverse

from core.testing import add_member, make_domain, make_user, make_workspace, use_workspace
from findings.models import Finding
from integrations.models import ProviderConnection
from organizations.models import Invitation, Membership
from reports.views import create_report
from reviews.models import ReviewCase


class TenantIsolationTests(TestCase):
    def setUp(self):
        self.mine, self.owner = make_workspace("Mine")
        self.theirs, self.their_owner = make_workspace("Theirs")
        self.domain = make_domain(self.theirs, "theirs.example")
        self.finding = Finding.objects.create(organization=self.theirs, domain=self.domain, control="email.dmarc",
                                              fingerprint="t", asset="theirs.example")
        self.connection = ProviderConnection.objects.create(organization=self.theirs, provider="cloudflare",
                                                            mode="fixture", status="connected")
        self.report = create_report(self.theirs)
        self.case = ReviewCase.objects.create(organization=self.theirs, verdict="suspicious", reference="MR-1")
        use_workspace(self.client, self.owner, self.mine)

    def test_other_workspace_objects_are_not_found(self):
        urls = [
            reverse("domains:detail", args=[self.domain.pk]),
            reverse("findings:detail", args=[self.finding.pk]),
            reverse("integrations:detail", args=[self.connection.pk]),
            reverse("reports:detail", args=[self.report.pk]),
            reverse("reviews:detail", args=[self.case.pk]),
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)

    def test_other_workspace_objects_cannot_be_changed(self):
        self.client.post(reverse("findings:mark_fixed", args=[self.finding.pk]))
        self.client.post(reverse("integrations:revoke", args=[self.connection.pk]))
        self.client.post(reverse("domains:delete", args=[self.domain.pk]))
        self.finding.refresh_from_db()
        self.connection.refresh_from_db()
        self.assertEqual(self.finding.status, Finding.Status.OPEN)
        self.assertEqual(self.connection.status, "connected")
        self.assertTrue(self.theirs.domains.filter(pk=self.domain.pk).exists())

    def test_cannot_switch_into_a_workspace_without_membership(self):
        self.client.post(reverse("organizations:switch"), {"organization": self.theirs.pk})
        self.assertEqual(self.client.get(reverse("domains:detail", args=[self.domain.pk])).status_code, 404)

    def test_findings_list_and_export_only_show_own_data(self):
        response = self.client.get(reverse("findings:export"))
        self.assertNotIn(b"theirs.example", response.content)
        response = self.client.get(reverse("findings:index") + "?status=all")
        self.assertEqual(len(response.context["page"].object_list), 0)


class RoleTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace("Acme")
        self.analyst = add_member(self.organization, "analyst", "analyst")
        self.viewer = add_member(self.organization, "viewer", "viewer")
        self.domain = make_domain(self.organization)

    def test_viewer_cannot_run_checks_or_add_domains(self):
        use_workspace(self.client, self.viewer, self.organization)
        self.assertEqual(self.client.post(reverse("domains:run_check", args=[self.domain.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("domains:create")).status_code, 403)

    def test_analyst_can_check_but_not_manage_team_or_billing(self):
        use_workspace(self.client, self.analyst, self.organization)
        self.assertEqual(self.client.post(reverse("domains:run_check", args=[self.domain.pk])).status_code, 302)
        self.assertEqual(self.client.post(reverse("organizations:invite"), {"email": "x@example.com", "role": "viewer"}).status_code, 403)
        self.assertEqual(self.client.get(reverse("billing:checkout", args=["business"])).status_code, 403)
        self.assertEqual(self.client.get(reverse("organizations:settings")).status_code, 403)

    def test_last_owner_cannot_be_demoted_or_removed(self):
        use_workspace(self.client, self.owner, self.organization)
        membership = Membership.objects.get(organization=self.organization, user=self.owner)
        self.client.post(reverse("organizations:change_role", args=[membership.pk]), {"role": "viewer"})
        self.client.post(reverse("organizations:remove_member", args=[membership.pk]))
        membership.refresh_from_db()
        self.assertEqual(membership.role, "owner")

    def test_removing_a_member_unassigns_their_findings(self):
        finding = Finding.objects.create(organization=self.organization, control="email.dmarc", fingerprint="a",
                                         asset="acme.example", assignee=self.analyst, status="assigned")
        use_workspace(self.client, self.owner, self.organization)
        membership = Membership.objects.get(organization=self.organization, user=self.analyst)
        self.client.post(reverse("organizations:remove_member", args=[membership.pk]))
        finding.refresh_from_db()
        self.assertIsNone(finding.assignee)


class InvitationTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace("Acme", plan="essential")
        use_workspace(self.client, self.owner, self.organization)

    def test_unverified_owner_cannot_invite(self):
        self.owner.email_verified_at = None
        self.owner.save()
        self.client.post(reverse("organizations:invite"), {"email": "new@example.com", "role": "analyst"})
        self.assertFalse(Invitation.objects.exists())

    def test_invitation_respects_seat_limit(self):
        for address in ["a@example.com", "b@example.com", "c@example.com"]:
            self.client.post(reverse("organizations:invite"), {"email": address, "role": "analyst"})
        self.assertEqual(Invitation.objects.count(), 2)
        self.assertEqual(len(mail.outbox), 2)

    def test_invitation_only_works_for_the_invited_email(self):
        self.client.post(reverse("organizations:invite"), {"email": "guest@example.com", "role": "analyst"})
        invitation = Invitation.objects.get()
        stranger = make_user("stranger")
        self.client.force_login(stranger)
        self.client.post(reverse("organizations:accept", args=[invitation.token]))
        self.assertFalse(Membership.objects.filter(user=stranger).exists())
        guest = make_user("guest")
        self.client.force_login(guest)
        self.client.post(reverse("organizations:accept", args=[invitation.token]))
        self.assertEqual(Membership.objects.get(user=guest).role, "analyst")

    def test_workspace_delete_requires_typed_name(self):
        self.client.post(reverse("organizations:delete"), {"confirm_name": "wrong"})
        self.assertTrue(type(self.organization).objects.filter(pk=self.organization.pk).exists())
