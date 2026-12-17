from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from core.testing import add_member, make_domain, make_workspace, use_workspace
from domains.models import CheckRun
from staff.tests.helpers import TEST_KEY


def step(response, key):
    return next(item for item in response.context["setup"]["steps"] if item["key"] == key)


@override_settings(CREDENTIALS_ENCRYPTION_KEY=TEST_KEY)
class SetupChecklistTests(TestCase):
    def setUp(self):
        cache.clear()  # two-step attempt counters are keyed by user id, which tests reuse
        self.organization, self.owner = make_workspace("Nakheel")

    def overview(self, user=None):
        use_workspace(self.client, user or self.owner, self.organization)
        return self.client.get(reverse("core:overview"))

    def test_a_new_workspace_starts_at_adding_a_domain(self):
        response = self.overview()
        self.assertContains(response, "data-setup-checklist")
        setup = response.context["setup"]
        self.assertEqual((setup["done"], setup["total"]), (2, 7))  # workspace and confirmed email
        self.assertTrue(step(response, "domain").get("current"))
        self.assertContains(response, 'aria-current="step"', count=1)

    def test_steps_tick_off_from_the_real_state(self):
        domain = make_domain(self.organization, "daralnakheel.example")
        CheckRun.objects.create(domain=domain, organization=self.organization, status=CheckRun.Status.COMPLETE, score=80)
        add_member(self.organization, "lama", "analyst")
        response = self.overview()
        for key in ("domain", "verify", "check", "team"):
            self.assertTrue(step(response, key)["done"], key)
        self.assertTrue(step(response, "two_step").get("current"))

    def test_setup_steps_are_not_repeated_in_next_actions(self):
        response = self.overview()
        kinds = {action["kind"] for action in response.context["next_actions"]}
        self.assertFalse(kinds & {"domain", "verify", "email"})

    def test_it_disappears_when_everything_is_done(self):
        from accounts.test_two_factor import code_for

        domain = make_domain(self.organization, "daralnakheel.example")
        CheckRun.objects.create(domain=domain, organization=self.organization, status=CheckRun.Status.COMPLETE, score=80)
        add_member(self.organization, "lama", "analyst")
        self.client.force_login(self.owner)
        self.client.get(reverse("accounts:two_factor_setup"))
        self.client.post(reverse("accounts:two_factor_setup"), {"code": code_for(self.owner)})
        response = self.overview()
        self.assertIsNone(response.context["setup"])
        self.assertNotContains(response, "data-setup-checklist")

    def test_owner_can_hide_it(self):
        use_workspace(self.client, self.owner, self.organization)
        self.client.post(reverse("core:hide_setup"))
        self.organization.refresh_from_db()
        self.assertIsNotNone(self.organization.setup_hidden_at)
        self.assertIsNone(self.overview().context["setup"])

    def test_only_owners_see_or_hide_it(self):
        analyst = add_member(self.organization, "lama", "analyst")
        self.assertIsNone(self.overview(analyst).context["setup"])
        self.assertEqual(self.client.post(reverse("core:hide_setup")).status_code, 403)

    def test_demo_workspaces_never_show_it(self):
        self.organization.is_demo = True
        self.organization.save()
        self.assertIsNone(self.overview().context["setup"])

    @override_settings(CREDENTIALS_ENCRYPTION_KEY="")
    def test_two_step_is_left_out_when_the_server_cannot_store_it(self):
        response = self.overview()
        self.assertEqual(response.context["setup"]["total"], 6)

    def test_hidden_lists_stay_hidden(self):
        self.organization.setup_hidden_at = timezone.now()
        self.organization.save()
        self.assertNotContains(self.overview(), "data-setup-checklist")

    def test_a_failing_list_never_breaks_the_dashboard(self):
        from unittest import mock

        with mock.patch("core.setup_checklist.steps", side_effect=RuntimeError("boom")):
            response = self.overview()
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.context["setup"])

