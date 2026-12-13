from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from .plans import PLANS_BY_CODE


class PlanAllowlistTests(SimpleTestCase):
    def test_paid_plan_amounts_in_halalas(self):
        self.assertEqual(PLANS_BY_CODE["free"].amount_halalas, 0)
        self.assertEqual(PLANS_BY_CODE["essential"].amount_halalas, 4900)
        self.assertEqual(PLANS_BY_CODE["business"].amount_halalas, 14900)

    def test_plan_limits(self):
        limits = {code: (plan.max_domains, plan.max_members) for code, plan in PLANS_BY_CODE.items()}
        self.assertEqual(limits, {"free": (1, 1), "essential": (3, 3), "business": (10, 10)})


class BillingViewTests(TestCase):
    def test_index_requires_login(self):
        url = reverse("billing:index")
        response = self.client.get(url)
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={url}")

    def test_index_shows_free_plan_by_default(self):
        user = get_user_model().objects.create_user(
            username="owner", email="owner@example.com", password="unused-Pass-2026"
        )
        self.client.force_login(user)
        response = self.client.get(reverse("billing:index"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["current_plan"].code, "free")
