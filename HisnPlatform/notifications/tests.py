from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse

from core.testing import add_member, make_workspace, use_workspace
from notifications.models import Delivery, Notification
from notifications.services import deliver, notify, preference_for


class NotifyTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace("Acme", plan="business")

    def test_dedupe_key_prevents_repeats(self):
        notify(self.organization, "finding_new", {"asset": "acme.example"}, "/app/", "same-key")
        notify(self.organization, "finding_new", {"asset": "acme.example"}, "/app/", "same-key")
        self.assertEqual(Notification.objects.count(), 1)

    def test_only_allowed_parameters_are_kept(self):
        notify(self.organization, "finding_new", {"asset": "acme.example", "raw_email": "secret"}, "/app/", "k1")
        self.assertNotIn("raw_email", Notification.objects.get().params)

    def test_demo_workspace_never_sends_externally(self):
        demo, owner = make_workspace("Demo", is_demo=True)
        notify(demo, "test", {}, "/app/", "k2")
        self.assertEqual(set(Delivery.objects.values_list("status", flat=True)), {"skipped"})

    def test_role_targeting(self):
        viewer = add_member(self.organization, "viewer", "viewer")
        notify(self.organization, "billing", {}, "/app/billing/", "k3", roles=("owner",))
        self.assertFalse(Notification.objects.filter(recipient=viewer).exists())

    @override_settings(TELEGRAM_BOT_TOKEN="123:test")
    def test_telegram_message_contains_no_customer_details(self):
        membership = self.owner.memberships.get()
        preference = preference_for(membership)
        preference.email_enabled = False
        preference.telegram_enabled = True
        preference.telegram_chat_id = "123456"
        preference.telegram_verified_at = preference.membership.created_at
        preference.save()
        notify(self.organization, "finding_new", {"asset": "secret-client.example", "control": "email.dmarc"}, "/app/findings/1/", "k4")
        delivery = Delivery.objects.get(channel="telegram")
        with mock.patch("notifications.services.telegram_send") as send:
            deliver(delivery.pk)
        text = send.call_args.args[1]
        self.assertNotIn("secret-client", text)
        self.assertNotIn("DMARC", text)


class NotificationViewTests(TestCase):
    def test_open_marks_read_and_only_redirects_locally(self):
        organization, owner = make_workspace("Acme")
        notification = Notification.objects.create(organization=organization, recipient=owner, kind="test",
                                                    url="https://evil.example/", dedupe_key="x")
        use_workspace(self.client, owner, organization)
        response = self.client.post(reverse("notifications:open", args=[notification.pk]))
        self.assertEqual(response["Location"], "/app/notifications/")
        notification.refresh_from_db()
        self.assertIsNotNone(notification.read_at)

    def test_cannot_open_someone_elses_notification(self):
        organization, owner = make_workspace("Acme")
        other = add_member(organization, "other", "analyst")
        notification = Notification.objects.create(organization=organization, recipient=other, kind="test", dedupe_key="y")
        use_workspace(self.client, owner, organization)
        self.assertEqual(self.client.post(reverse("notifications:open", args=[notification.pk])).status_code, 404)
