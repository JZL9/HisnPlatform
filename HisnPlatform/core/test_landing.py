import dataclasses
import re
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.test import TestCase, override_settings
from django.urls import reverse

from billing.plans import PLANS
from core.testing import make_workspace, use_workspace

LANDING_ON = override_settings(HISN_FLAGS_ON=["landing_v2"])


def _hero(html):
    start = html.index("data-hero")
    return html[start:html.index("</section>", start)]


def _words(text):
    return len(re.sub(r"<[^>]+>", " ", text).split())


@LANDING_ON
class LandingPageTests(TestCase):
    """UX1."""

    @override_settings(DEMO_MODE_ENABLED=False, HOSTED_DEMO_URL="https://demo.hisnplatform.site/")
    def test_direct_demo_url_redirects_to_hosted_demo(self):
        self.assertRedirects(
            self.client.get(reverse("core:demo")),
            settings.HOSTED_DEMO_URL,
            fetch_redirect_response=False,
        )

    def test_headline_is_short_in_both_languages_with_one_primary_action(self):
        for language in ("ar", "en"):
            with self.subTest(language=language):
                self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = language
                html = self.client.get(reverse("core:home")).content.decode()
                self.assertIn(f'lang="{language}"', html)
                h1 = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S).group(1)
                self.assertLessEqual(_words(h1), 10, h1)
                self.assertEqual(_hero(html).count("btn-primary"), 1)
                self.assertNotIn("modal", html)

    def test_plan_cards_come_from_the_catalog(self):
        html = self.client.get(reverse("core:home")).content.decode()
        for plan in PLANS:
            self.assertIn(f'data-plan="{plan.code}"', html)
            if plan.is_paid:
                self.assertIn(f'<span class="money-value">{plan.monthly_price_sar:.0f}</span>', html)
        self.assertEqual(html.count('class="badge-featured"'), 1)
        changed = tuple(dataclasses.replace(p, amount_halalas=12300) if p.code == "essential" else p
                        for p in PLANS)
        with mock.patch("core.views.PLANS", changed):
            html = self.client.get(reverse("core:home")).content.decode()
        self.assertIn('<span class="money-value">123</span>', html)

    def test_highlights_stay_within_five(self):
        for plan in PLANS:
            self.assertLessEqual(len(plan.highlights), 5, plan.code)
            self.assertTrue(plan.best_for, plan.code)
        self.assertEqual([p.code for p in PLANS if p.is_featured], ["essential"])

    def test_compare_table_is_in_the_page_and_opens_without_a_request(self):
        response = self.client.get(reverse("core:home"))
        self.assertContains(response, 'data-reveal="compareTable" aria-expanded="false"')
        self.assertContains(response, '<div id="compareTable" class="table-responsive" hidden>')
        self.assertEqual(len(response.context["compare_rows"]), 22)

    def test_hero_form_sends_the_domain_to_company_signup(self):
        html = _hero(self.client.get(reverse("core:home")).content.decode())
        self.assertIn(f'action="{reverse("accounts:signup")}"', html)
        self.assertIn('name="domain"', html)
        self.assertIn('name="path" value="company"', html)
        self.assertIn('<label class="visually-hidden" for="heroDomain">', html)

    def test_yearly_switch_hidden_while_no_yearly_prices(self):
        self.assertFalse(self.client.get(reverse("core:home")).context["show_yearly"])

    def test_consultant_band_links_to_consultant_signup(self):
        self.assertContains(self.client.get(reverse("core:home")), f'{reverse("accounts:signup")}?path=consultant')

    @override_settings(HISN_FLAGS_ON=[], HISN_FLAGS_OFF=[])
    def test_new_home_page_is_the_default(self):
        self.assertTemplateUsed(self.client.get(reverse("core:home")), "core/landing.html")

    @override_settings(HISN_FLAGS_OFF=["landing_v2"])
    def test_flag_off_keeps_the_old_home_page(self):
        self.assertTemplateUsed(self.client.get(reverse("core:home")), "core/home.html")

    def test_pricing_page_uses_the_same_partial(self):
        self.assertTemplateUsed(self.client.get(reverse("core:pricing")), "partials/_pricing.html")


class DesignSystemTests(TestCase):
    """F05-4 (CSS side) and C7 (no third-party font CDN)."""

    def test_tokens_focus_and_reduced_motion_exist(self):
        css = (Path(settings.BASE_DIR) / "static" / "css" / "hisn.css").read_text(encoding="utf-8")
        for needle in (":focus-visible", "prefers-reduced-motion", "--space-8", "--text-4xl", "--radius-pill",
                       "--dur-slow", "@font-face", ":lang(ar)"):
            self.assertIn(needle, css)

    def test_no_google_fonts(self):
        html = self.client.get(reverse("core:home")).content.decode()
        self.assertNotIn("fonts.googleapis.com", html)
        self.assertIn("plex-arabic-arabic-400.woff2", html)

    def test_html_lang_and_dir_follow_the_language(self):
        for language, direction in (("ar", "rtl"), ("en", "ltr")):
            with self.subTest(language=language):
                self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = language
                html = self.client.get(reverse("core:pricing")).content.decode()
                self.assertIn(f'<html lang="{language}" dir="{direction}"', html)


class StyleguideTests(TestCase):
    """F05-1: staff with 2FA only, 404 for everyone else."""

    def test_hidden_from_everyone_but_verified_staff(self):
        from staff.tests.helpers import TEST_KEY, make_staff, sign_in

        url = reverse("core:styleguide")
        self.assertEqual(self.client.get(url).status_code, 404)
        organization, owner = make_workspace("Acme")
        use_workspace(self.client, owner, organization)
        self.assertEqual(self.client.get(url).status_code, 404)
        with override_settings(CREDENTIALS_ENCRYPTION_KEY=TEST_KEY):
            agent = make_staff("agent", {"moderation": "agent"})
            sign_in(self.client, agent, verified=False)
            self.assertEqual(self.client.get(url).status_code, 404)
            sign_in(self.client, agent)
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "--hisn-emerald")
