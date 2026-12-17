from datetime import timedelta

from django.conf import settings
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from billing.models import Subscription
from billing.plans import PLANS, PLANS_BY_CODE
from core.templatetags.hisn import plan_change
from core.testing import add_member, make_domain, make_workspace, use_workspace
from organizations.models import Role

from .tests import LIVE_SETTINGS

NOT_SET_UP = dict(MOYASAR_SECRET_KEY="", MOYASAR_WEBHOOK_SECRET="")


class PlanChangeTagTests(SimpleTestCase):
    def test_lists_each_limit_with_its_direction(self):
        change = plan_change(PLANS_BY_CODE["essential"], PLANS_BY_CODE["free"], {"domains": 2, "members": 1})
        self.assertEqual(change["direction"], "down")
        self.assertEqual([row["trend"] for row in change["rows"]], ["down"] * 4)
        self.assertEqual(change["over"], [{"key": "domains", "used": 2, "limit": 1, "extra": 1}])

    def test_upgrade_has_nothing_over_the_limit(self):
        change = plan_change(PLANS_BY_CODE["free"], PLANS_BY_CODE["business"], {"domains": 1, "members": 1})
        self.assertEqual(change["direction"], "up")
        self.assertEqual(change["over"], [])

    def test_no_plan_lists_the_same_benefit_twice(self):
        for plan in PLANS:
            self.assertEqual(len(plan.benefits), len(set(plan.benefits)), plan.code)


class PlanPopupTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace("Acme")
        use_workspace(self.client, self.owner, self.organization)
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"

    def page(self):
        return self.client.get(reverse("billing:index"))

    @override_settings(**NOT_SET_UP)
    def test_each_other_plan_opens_a_popup_from_its_card(self):
        response = self.page()
        self.assertContains(response, 'commandfor="planDialog-essential" command="show-modal"')
        self.assertContains(response, 'commandfor="planDialog-business" command="show-modal"')
        self.assertContains(response, 'id="planDialog-essential"')
        self.assertNotContains(response, 'id="planDialog-free"')
        page = response.content.decode()
        self.assertRegex(page, r"\s1 domain ·\s+1 member\s")  # the Free card, not "1 domains · 1 members"
        self.assertNotRegex(page, r"\s1 domains ·")

    @override_settings(**NOT_SET_UP)
    def test_without_moyasar_the_popup_says_so_and_offers_no_payment(self):
        response = self.page()
        self.assertContains(response, "Online payment is not set up on this server yet")
        self.assertNotContains(response, reverse("billing:checkout", args=["business"]))
        self.assertNotContains(response, "Test mode: use Moyasar test cards only")

    @override_settings(**LIVE_SETTINGS)
    def test_with_moyasar_the_popup_takes_consent_and_goes_to_checkout(self):
        response = self.page()
        self.assertContains(response, f'action="{reverse("billing:checkout", args=["business"])}"')
        self.assertContains(response, 'name="agree_renewal" id="agreeRenewal-business" required')
        self.assertContains(response, 'name="agree_terms" id="agreeTerms-business" required')
        self.assertContains(response, "with Moyasar")
        self.assertContains(response, "Test mode: use Moyasar test cards only")

    @override_settings(**LIVE_SETTINGS)
    def test_a_member_who_is_not_the_owner_gets_no_popup(self):
        member = add_member(self.organization, "reader", Role.ANALYST)
        use_workspace(self.client, member, self.organization)
        response = self.page()
        self.assertContains(response, "Only the workspace owner can change the plan.")
        self.assertNotContains(response, "planDialog-")


@override_settings(**LIVE_SETTINGS)
class PlanPopupWithSubscriptionTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace("Acme", plan="essential")
        make_domain(self.organization, "one.example")
        make_domain(self.organization, "two.example")
        self.subscription = Subscription.objects.create(
            organization=self.organization, plan_code="essential", provider_id="sub_1", status="active",
            current_period_end=timezone.now() + timedelta(days=12))
        use_workspace(self.client, self.owner, self.organization)
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"

    def test_upgrade_waits_for_the_renewal_and_posts_the_plan_change(self):
        response = self.client.get(reverse("billing:index"))
        self.assertContains(response, "Business starts at your next renewal on")
        self.assertContains(response, f'action="{reverse("billing:change_plan")}"')
        self.assertNotContains(response, reverse("billing:checkout", args=["business"]))

    def test_moving_to_free_warns_about_domains_over_the_limit(self):
        response = self.client.get(reverse("billing:index"))
        self.assertContains(response, "You have 2 domains and Free allows 1.")
        self.assertContains(response, "Move to Free at the end of the period")

    def test_a_queued_change_can_be_taken_back_from_its_popup(self):
        self.subscription.next_plan_code = "business"
        self.subscription.save(update_fields=["next_plan_code"])
        response = self.client.get(reverse("billing:index"))
        self.assertContains(response, "Review the change")
        self.assertContains(response, "Keep my current plan")
        self.assertContains(response, '<input type="hidden" name="plan" value="essential">')
