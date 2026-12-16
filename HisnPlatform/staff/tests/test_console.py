import time
from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import PermissionDenied
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from core.testing import make_workspace, use_workspace
from staff import services
from staff.middleware import SESSION_SEEN, SESSION_STARTED
from staff.models import QueueItem, StaffAuditEvent
from staff.settings_registry import InvalidSetting, get_setting

from .helpers import TEST_KEY, make_staff, sign_in

QUEUE_URLS = {
    "consultant_verification": reverse("staff:queue_list", args=["consultant_verification"]),
    "customer_service": reverse("staff:queue_list", args=["customer_service"]),
    "moderation": reverse("staff:queue_list", args=["moderation"]),
}
ADMIN_URLS = [reverse("staff:admin_staff"), reverse("staff:admin_settings"), reverse("staff:admin_audit")]


@override_settings(CREDENTIALS_ENCRYPTION_KEY=TEST_KEY)
class PermissionMatrixTests(TestCase):
    """ST1 (only own queues), F0-SA4 (no cross-over between org roles and staff groups)."""

    def test_each_group_sees_only_its_queues(self):
        cases = {
            "admin": ({"platform_admin": "lead"}, set(QUEUE_URLS), True),
            "cs-agent": ({"customer_service": "agent"}, {"customer_service"}, False),
            "mod-lead": ({"moderation": "lead"}, {"moderation"}, False),
            "both": ({"moderation": "lead", "consultant_verification": "agent"},
                     {"moderation", "consultant_verification"}, False),
            "none": ({}, set(), False),
        }
        for username, (groups, allowed, admin) in cases.items():
            user = make_staff(username, groups)
            sign_in(self.client, user)
            for queue, url in QUEUE_URLS.items():
                with self.subTest(user=username, queue=queue):
                    self.assertEqual(self.client.get(url).status_code, 200 if queue in allowed else 403)
            for url in ADMIN_URLS:
                with self.subTest(user=username, url=url):
                    self.assertEqual(self.client.get(url).status_code, 200 if admin else 403)

    def test_customer_cannot_open_staff_console(self):
        organization, owner = make_workspace("Acme", plan="business")
        use_workspace(self.client, owner, organization)
        for url in [reverse("staff:dashboard"), *QUEUE_URLS.values(), *ADMIN_URLS]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_staff_cannot_open_customer_app(self):
        user = make_staff("admin", {"platform_admin": "lead"})
        sign_in(self.client, user)
        for url in [reverse("core:overview"), reverse("findings:index"), reverse("organizations:create"),
                    reverse("organizations:accept", args=["any-token"])]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_anonymous_is_sent_to_sign_in(self):
        response = self.client.get(reverse("staff:dashboard"))
        self.assertTrue(response["Location"].startswith(reverse("accounts:login")))

    @override_settings(HISN_FLAGS_OFF=["staff_console"])
    def test_console_flag_off_hides_everything(self):
        user = make_staff("admin", {"platform_admin": "lead"})
        sign_in(self.client, user)
        self.assertEqual(self.client.get(reverse("staff:dashboard")).status_code, 404)


@override_settings(CREDENTIALS_ENCRYPTION_KEY=TEST_KEY)
class QueueTests(TestCase):
    """ST4, F0-QU1."""

    def setUp(self):
        self.lead = make_staff("lead", {"customer_service": "lead", "moderation": "agent"})
        self.agent = make_staff("agent", {"customer_service": "agent"})
        self.other = make_staff("other", {"moderation": "agent"})
        self.item = services.create_item("test_case", "Stuck ticket #1")

    def test_lead_assigns_within_group(self):
        services.assign(self.lead, self.item, self.agent, "fair split")
        self.item.refresh_from_db()
        self.assertEqual((self.item.assignee, self.item.status), (self.agent, QueueItem.Status.CLAIMED))
        event = StaffAuditEvent.objects.get(action="queue.assigned")
        self.assertEqual((event.before["assignee"], event.after["assignee"], event.reason),
                         (None, self.agent.pk, "fair split"))

    def test_lead_cannot_assign_to_non_member(self):
        with self.assertRaises(PermissionDenied):
            services.assign(self.lead, self.item, self.other)

    def test_lead_of_one_group_cannot_assign_in_another(self):
        review = services.create_item("test_review", "Held review")
        with self.assertRaises(PermissionDenied):
            services.assign(self.lead, review, self.other)

    def test_agent_claims_but_cannot_assign(self):
        services.claim(self.agent, self.item)
        self.item.refresh_from_db()
        self.assertEqual(self.item.assignee, self.agent)
        fresh = services.create_item("test_case", "Another")
        with self.assertRaises(PermissionDenied):
            services.assign(self.agent, fresh, self.lead)
        sign_in(self.client, self.agent)
        response = self.client.post(reverse("staff:assign", args=["customer_service", fresh.pk]),
                                    {"assignee": self.lead.pk})
        self.assertEqual(response.status_code, 403)

    def test_second_claim_conflicts(self):
        services.claim(self.agent, self.item)
        with self.assertRaises(services.QueueConflict):
            services.claim(self.lead, self.item)

    def test_list_is_oldest_first_with_sla_flag(self):
        older = services.create_item("test_case", "Older")
        QueueItem.objects.filter(pk=older.pk).update(created_at=timezone.now() - timedelta(days=2),
                                                     due_at=timezone.now() - timedelta(hours=1))
        sign_in(self.client, self.agent)
        response = self.client.get(QUEUE_URLS["customer_service"])
        titles = [item.title for item in response.context["page"].object_list]
        self.assertEqual(titles[0], "Older")
        self.assertContains(response, "data-sla-breached", count=1)
        response = self.client.get(QUEUE_URLS["customer_service"], {"status": "active"}, headers={"HX-Request": "1"})
        self.assertTemplateUsed(response, "staff/_queue_rows.html")

    def test_dashboard_counts_visible_queues_only(self):
        sign_in(self.client, self.agent)
        queues = {q["code"]: q for q in self.client.get(reverse("staff:dashboard")).context["queues"]}
        self.assertEqual(set(queues), {"customer_service"})
        self.assertEqual(queues["customer_service"]["total"], 1)

    def test_customer_data_view_is_granted_by_item_and_audited(self):
        organization, _owner = make_workspace("Client Co")
        item = services.create_item("test_case", "Dispute", organization=organization)
        self.assertEqual(services.grant_customer_view(self.agent, item), organization)
        self.assertTrue(StaffAuditEvent.objects.filter(action="staff.view_customer_data",
                                                       organization=organization).exists())
        with self.assertRaises(PermissionDenied):
            services.grant_customer_view(self.other, item)

    def test_notes_are_audited(self):
        sign_in(self.client, self.agent)
        self.client.post(reverse("staff:note", args=["customer_service", self.item.pk]), {"body": "Called both."})
        self.assertEqual(self.item.notes.get().body, "Called both.")
        self.assertTrue(StaffAuditEvent.objects.filter(action="queue.note_added").exists())


@override_settings(CREDENTIALS_ENCRYPTION_KEY=TEST_KEY)
class AuditAndSettingsTests(TestCase):
    """F0-SA2, F0-PS1."""

    def setUp(self):
        self.admin = make_staff("boss", {"platform_admin": "lead"})

    def test_audit_events_cannot_change_or_be_deleted(self):
        event = services.audit_staff(self.admin, "test.action")
        event.reason = "edited"
        with self.assertRaises(PermissionError):
            event.save()
        with self.assertRaises(PermissionError):
            event.delete()

    def test_settings_defaults_validation_and_audit(self):
        self.assertEqual(get_setting("commission_percent"), Decimal("20"))
        self.assertEqual(get_setting("stuck_consultant_reply_hours"), 48)
        services.set_setting(self.admin, "commission_percent", "12.5", "Launch promo")
        self.assertEqual(get_setting("commission_percent"), Decimal("12.5"))
        event = StaffAuditEvent.objects.get(action="settings.changed")
        self.assertEqual((event.before, event.after), ({"commission_percent": "20"}, {"commission_percent": "12.5"}))
        for key, bad in [("commission_percent", "51"), ("commission_percent", "-1"),
                         ("stuck_company_confirm_days", "0"), ("refund_admin_threshold_sar", "abc")]:
            with self.subTest(key=key, bad=bad), self.assertRaises(InvalidSetting):
                services.set_setting(self.admin, key, bad, "x")

    def test_only_admin_changes_settings(self):
        lead = make_staff("lead", {"customer_service": "lead"})
        with self.assertRaises(PermissionDenied):
            services.set_setting(lead, "commission_percent", "10", "x")
        sign_in(self.client, self.admin)
        response = self.client.post(reverse("staff:admin_settings"),
                                    {"key": "stuck_company_confirm_days", "value": "5", "reason": "Faster CS"})
        self.assertRedirects(response, reverse("staff:admin_settings"))
        self.assertEqual(get_setting("stuck_company_confirm_days"), 5)

    def test_membership_change_is_audited_and_synced(self):
        agent = make_staff("agent", {"moderation": "agent"})
        services.set_membership(self.admin, agent.staff_profile, "moderation", "lead", "promoted")
        event = StaffAuditEvent.objects.get(action="staff.membership_set")
        self.assertEqual((event.before, event.after), ({"moderation": "agent"}, {"moderation": "lead"}))
        services.remove_membership(self.admin, agent.staff_profile, "moderation", "moved")
        self.assertFalse(agent.groups.filter(name="moderation").exists())


@override_settings(CREDENTIALS_ENCRYPTION_KEY=TEST_KEY, STAFF_SESSION_IDLE_SECONDS=1800,
                   STAFF_SESSION_MAX_SECONDS=8 * 3600)
class SessionTests(TestCase):
    """F0-SA1, F0-SA5."""

    def _age_session(self, started_ago, seen_ago):
        session = self.client.session
        now = int(time.time())
        session[SESSION_STARTED] = now - started_ago
        session[SESSION_SEEN] = now - seen_ago
        session.save()

    def test_idle_staff_session_expires(self):
        user = make_staff("agent", {"moderation": "agent"})
        sign_in(self.client, user)
        self._age_session(60, 31 * 60)
        response = self.client.get(reverse("staff:dashboard"))
        self.assertTrue(response["Location"].startswith(reverse("accounts:login")))

    def test_absolute_staff_session_expires(self):
        user = make_staff("agent", {"moderation": "agent"})
        sign_in(self.client, user)
        self._age_session(9 * 3600, 10)
        response = self.client.get(reverse("staff:dashboard"))
        self.assertTrue(response["Location"].startswith(reverse("accounts:login")))

    def test_active_staff_session_continues(self):
        user = make_staff("agent", {"moderation": "agent"})
        sign_in(self.client, user)
        self._age_session(3600, 60)
        self.assertEqual(self.client.get(reverse("staff:dashboard")).status_code, 200)

    def test_customer_sessions_are_not_shortened(self):
        organization, owner = make_workspace("Acme")
        use_workspace(self.client, owner, organization)
        self._age_session(9 * 3600, 31 * 60)
        self.assertEqual(self.client.get(reverse("core:overview")).status_code, 200)

    def test_deactivated_staff_is_signed_out(self):
        admin = make_staff("boss", {"platform_admin": "lead"})
        agent = make_staff("agent", {"moderation": "agent"})
        sign_in(self.client, agent)
        services.deactivate_staff(admin, agent.staff_profile, "left the company")
        response = self.client.get(reverse("staff:dashboard"))
        self.assertTrue(response["Location"].startswith(reverse("accounts:login")))
        self.assertTrue(StaffAuditEvent.objects.filter(action="staff.deactivated").exists())

    def test_admin_cannot_deactivate_self(self):
        admin = make_staff("boss", {"platform_admin": "lead"})
        with self.assertRaises(services.StaffError):
            services.deactivate_staff(admin, admin.staff_profile, "oops")
