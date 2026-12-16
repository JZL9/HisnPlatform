import re

from django.test import TestCase, override_settings
from django.urls import reverse

from core.testing import make_workspace, use_workspace


def _primary_items(html):
    block = re.search(r'data-nav="primary">(.*?)</ul>', html, re.S).group(1)
    return block.count('<li class="nav-item')


@override_settings(LANGUAGE_CODE="en")
class CompanyShellTests(TestCase):
    """UX5 and the six-item shell rule."""

    def test_primary_nav_has_at_most_six_items_even_with_every_flag_on(self):
        organization, owner = make_workspace("Acme", plan="business")
        use_workspace(self.client, owner, organization)
        for flags in ([], ["mailguard", "marketplace"]):
            with self.subTest(flags=flags), override_settings(HISN_FLAGS_ON=flags):
                html = self.client.get(reverse("core:overview")).content.decode()
                self.assertLessEqual(_primary_items(html), 6)

    @override_settings(HISN_FLAGS_ON=["mailguard"])
    def test_free_plan_sees_locked_email_protection_with_upgrade(self):
        organization, owner = make_workspace("Acme", plan="free")
        use_workspace(self.client, owner, organization)
        html = self.client.get(reverse("core:overview")).content.decode()
        self.assertIn('data-locked-feature="mail_flag"', html)
        self.assertIn(reverse("billing:index"), html)
        self.assertNotIn('class="modal', html)

    @override_settings(HISN_FLAGS_ON=["mailguard"])
    def test_paid_plan_sees_email_protection_unlocked(self):
        organization, owner = make_workspace("Acme", plan="essential")
        use_workspace(self.client, owner, organization)
        html = self.client.get(reverse("core:overview")).content.decode()
        self.assertNotIn('data-locked-feature="mail_flag"', html)
        self.assertIn("Email protection", html)

    @override_settings(HISN_FLAGS_ON=[])  # independent of a developer's local .env
    def test_flag_off_hides_future_items(self):
        organization, owner = make_workspace("Acme", plan="free")
        use_workspace(self.client, owner, organization)
        html = self.client.get(reverse("core:overview")).content.decode()
        self.assertNotIn("Email protection", html)
        self.assertNotIn("Experts", html)

    def test_plan_badge_in_sidebar(self):
        organization, owner = make_workspace("Acme", plan="free")
        use_workspace(self.client, owner, organization)
        self.assertContains(self.client.get(reverse("core:overview")), "data-plan-badge", count=2)
