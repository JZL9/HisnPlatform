"""About and contact pages, the visitor menu and the footer."""
from unittest.mock import patch

from django.conf import settings
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import ContactMessage


@override_settings(CONTACT_INBOX="team@hisn.test")
class PublicPageTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"

    def test_about_page(self):
        page = self.client.get(reverse("core:about"))
        self.assertContains(page, "Why we built it")
        self.assertContains(page, 'aria-current="page"')

    def test_menu_and_footer_link_the_new_pages(self):
        page = self.client.get(reverse("core:pricing"))
        for name in ("home", "how_it_works", "pricing", "about", "contact"):
            self.assertContains(page, f'href="{reverse("core:" + name)}"')
        self.assertContains(page, "Send us a message")
        self.assertNotContains(page, f'class="nav-link" href="{reverse("core:how_it_works")}"')

    def test_interactive_parts_have_a_plain_fallback(self):
        about = self.client.get(reverse("core:about"))
        self.assertContains(about, 'role="tablist"')
        self.assertContains(about, "js/hisn-pages.js")
        contact = self.client.get(reverse("core:contact"))
        self.assertContains(contact, 'value="general"')
        self.assertContains(contact, "data-letter")
        self.assertNotContains(contact, 'style="')

    def test_contact_saves_and_emails_the_team(self):
        response = self.client.post(reverse("core:contact"), {
            "topic": "pricing", "name": "Sara", "email": "sara@example.com", "message": "Can HISN check two domains?"})
        self.assertRedirects(response, reverse("core:contact_sent"))
        saved = ContactMessage.objects.get()
        self.assertEqual((saved.name, saved.topic, saved.handled), ("Sara", "pricing", False))
        self.assertIn("Plans and pricing", mail.outbox[0].subject)
        self.assertEqual(mail.outbox[0].to, ["team@hisn.test"])
        self.assertEqual(mail.outbox[0].reply_to, ["sara@example.com"])
        self.assertContains(self.client.get(reverse("core:contact_sent")), "your message reached us")

    def test_invalid_message_shows_errors(self):
        page = self.client.post(reverse("core:contact"), {"name": "", "email": "not-an-email", "message": ""})
        self.assertEqual(page.status_code, 200)
        for name in ("topic", "name", "email", "message"):
            self.assertContains(page, f'aria-describedby="id_{name}_error"')
            self.assertContains(page, f'id="id_{name}_error"', count=1)
        self.assertFalse(ContactMessage.objects.exists())

    def test_hidden_field_drops_bots(self):
        response = self.client.post(reverse("core:contact"), {
            "topic": "general", "name": "Bot", "email": "bot@example.com", "message": "buy now", "website": "spam.example"})
        self.assertRedirects(response, reverse("core:contact_sent"))
        self.assertFalse(ContactMessage.objects.exists())
        self.assertEqual(mail.outbox, [])

    def test_rate_limit(self):
        data = {"topic": "pricing", "name": "Sara", "email": "sara@example.com", "message": "Hello"}
        for _ in range(5):
            self.client.post(reverse("core:contact"), data)
        page = self.client.post(reverse("core:contact"), data)
        self.assertContains(page, "Too many messages")
        self.assertEqual(ContactMessage.objects.count(), 5)

    def test_mail_outage_keeps_the_message(self):
        with patch("core.views.EmailMessage.send", side_effect=OSError), self.assertLogs("core.views", "ERROR"):
            response = self.client.post(reverse("core:contact"), {
                "topic": "account", "name": "Sara", "email": "sara@example.com", "message": "Hello"})
        self.assertRedirects(response, reverse("core:contact_sent"))
        self.assertTrue(ContactMessage.objects.exists())
