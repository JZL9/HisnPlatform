from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class PublicPagesTests(TestCase):
    def test_public_pages_render(self):
        for name in ["home", "how_it_works", "pricing", "privacy", "terms", "demo"]:
            with self.subTest(page=name):
                response = self.client.get(reverse(f"core:{name}"))
                self.assertEqual(response.status_code, 200)

    def test_default_language_is_arabic_rtl(self):
        response = self.client.get(reverse("core:home"))
        self.assertContains(response, 'lang="ar"')
        self.assertContains(response, 'dir="rtl"')

    def test_browser_language_header_does_not_override_arabic_default(self):
        response = self.client.get(reverse("core:home"), headers={"accept-language": "en-US,en;q=0.9"})
        self.assertContains(response, 'lang="ar"')

    def test_switching_to_english_renders_ltr(self):
        self.client.post(reverse("set_language"), {"language": "en", "next": reverse("core:home")})
        response = self.client.get(reverse("core:home"))
        self.assertContains(response, 'lang="en"')
        self.assertContains(response, 'dir="ltr"')

    def test_pricing_uses_server_side_plan_amounts(self):
        response = self.client.get(reverse("core:pricing"))
        amounts = [plan.amount_halalas for plan in response.context["plans"]]
        self.assertEqual(amounts, [0, 4900, 14900])


class OverviewTests(TestCase):
    def test_overview_requires_login(self):
        url = reverse("core:overview")
        response = self.client.get(url)
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={url}")

    def test_overview_renders_for_signed_in_user(self):
        user = get_user_model().objects.create_user(
            username="owner", email="owner@example.com", password="unused-Pass-2026"
        )
        self.client.force_login(user)
        response = self.client.get(reverse("core:overview"))
        self.assertEqual(response.status_code, 200)
