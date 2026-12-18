"""Hisn Noir is a visual layer: the files load, and the hero keeps its translated text."""
from django.conf import settings
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import translation

from core.templatetags.hisn import two_lines


class TwoLinesTests(SimpleTestCase):
    def test_splits_after_the_first_sentence(self):
        self.assertEqual(two_lines("Find your security gaps. Close them with confidence."),
                         ("Find your security gaps.", "Close them with confidence."))
        self.assertEqual(two_lines("اعرف ثغراتك، وأغلقها بثقة."), ("اعرف ثغراتك،", "وأغلقها بثقة."))

    def test_one_sentence_stays_whole(self):
        self.assertEqual(two_lines("Pricing"), ("Pricing", ""))


@override_settings(HISN_FLAGS_ON=["landing_v2"], HISN_FLAGS_OFF=[])
class NoirPageTests(TestCase):
    def test_landing_loads_the_layer_and_keeps_the_hero_text(self):
        for language, first, second in (("en", "Find your security gaps.", "Close them with confidence."),
                                        ("ar", "اعرف ثغراتك،", "وأغلقها بثقة.")):
            with self.subTest(language=language), translation.override(language):
                self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = language
                page = self.client.get(reverse("core:home"))
                self.assertContains(page, "css/hisn-noir.css")
                self.assertContains(page, "js/hisn-sky.js")
                self.assertContains(page, f'{first} <span class="light">{second}</span>')


@override_settings(HISN_FLAGS_ON=["landing_v2"], HISN_FLAGS_OFF=[])
class WallTests(TestCase):
    def test_wall_has_a_text_twin_and_the_eye_switch_uses_the_theme_toggle(self):
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
        page = self.client.get(reverse("core:home"))
        self.assertContains(page, "js/hisn-wall.js")
        self.assertContains(page, 'class="eye-switch" data-theme-toggle')
        for label in ("Email can be faked (no DMARC)", "Login page without HTTPS redirect", "Old TLS version allowed"):
            self.assertContains(page, f'aria-label="{label}"')
        self.assertContains(page, "data-wall-say")
        self.assertNotContains(page, 'style="')

    def test_navbar_logo_follows_the_theme(self):
        page = self.client.get(reverse("core:home"))
        self.assertContains(page, "img/hisn-mark-light.svg")
        self.assertContains(page, "img/hisn-mark-dark.svg")
