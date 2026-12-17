from django.template.loader import render_to_string
from django.test import SimpleTestCase
from django.utils import translation

from domains import report
from domains.controls import CONTROLS
from domains.guidance import GUIDANCE, guidance_for
from domains.templatetags.analysis import isolate_ltr

# Controls that come from a connected service, the pentest scanner or an import keep the catalog text.
NOT_SCANNED = {"cloudflare.ssl_mode", "cloudflare.always_https", "cloudflare.min_tls", "m365.control",
               "web.scanner", "imported"}


def _codes():
    controls = CONTROLS.values() if isinstance(CONTROLS, dict) else CONTROLS
    return [control.code for control in controls]


class GuidanceTests(SimpleTestCase):
    def test_every_passive_check_has_problem_effects_and_steps(self):
        for code in _codes():
            if code in NOT_SCANNED:
                continue
            self.assertIn(code, GUIDANCE, code)
            text = guidance_for(code)
            self.assertTrue(text["problem"], code)
            self.assertGreaterEqual(len(text["effects"]), 1, code)
            self.assertGreaterEqual(len(text["steps"]), 2, code)

    def test_guidance_has_no_unknown_controls(self):
        self.assertFalse(set(GUIDANCE) - set(_codes()))

    def test_guidance_is_arabic_when_arabic_is_active(self):
        with translation.override("ar"):
            self.assertTrue(guidance_for("email.dmarc")["problem"].startswith("دومين"))


class BuiltinReportTests(SimpleTestCase):
    def payload(self, *items):
        return {"observations": [
            {"id": index, "control": code, "result": "fail", "severity": severity}
            for index, (code, severity) in enumerate(items, start=1)
        ]}

    def test_builtin_risks_use_the_three_part_guidance(self):
        with translation.override("en"):
            risk = report.fallback(self.payload(("email.dmarc", "high")))["risks"][0]
            text = guidance_for("email.dmarc")
        self.assertEqual(risk["problem"], text["problem"])
        self.assertEqual(risk["effects"], text["effects"])
        self.assertEqual(risk["fix_steps"], text["steps"])
        self.assertEqual(risk["observation_ids"], [1])

    def test_quick_win_is_the_first_step(self):
        with translation.override("en"):
            win = report.fallback(self.payload(("dns.dnssec", "low")))["quick_wins"][0]
            self.assertEqual(win["text"], guidance_for("dns.dnssec")["steps"][0])

    def test_controls_without_guidance_keep_the_catalog_text(self):
        with translation.override("en"):
            risk = report.fallback(self.payload(("web.scanner", "medium")))["risks"][0]
        self.assertNotIn("effects", risk)
        self.assertEqual(len(risk["fix_steps"]), 1)


class ExplanationTemplateTests(SimpleTestCase):
    explanation = {"problem": "p", "effects": ["e1", "e2"], "why_it_matters": "e1 e2", "fix_steps": ["s1"]}

    def test_effects_show_as_a_list(self):
        html = render_to_string("domains/_explanation.html", {"explanation": self.explanation})
        self.assertIn("<li>e1</li>", html)
        self.assertIn("s1", html)

    def test_steps_are_hidden_when_the_page_shows_a_fix_guide(self):
        html = render_to_string("domains/_explanation.html", {"explanation": self.explanation, "hide_steps": True})
        self.assertNotIn("s1", html)

    def test_ai_steps_stay_next_to_a_fix_guide(self):
        explanation = {**self.explanation, "by_ai": True}
        html = render_to_string("domains/_explanation.html", {"explanation": explanation, "hide_steps": True})
        self.assertIn("s1", html)

    def test_ai_answers_without_effects_still_show_why_it_matters(self):
        html = render_to_string("domains/_explanation.html", {"explanation": {"problem": "p", "why_it_matters": "w"}})
        self.assertIn("w", html)


class IsolateLtrFilterTests(SimpleTestCase):
    def test_record_values_stay_in_one_left_to_right_piece(self):
        self.assertIn('<code class="text-body">v=DMARC1; p=none</code>', isolate_ltr("وقيمته v=DMARC1; p=none (حط إيميلك)"))

    def test_numbers_are_not_shown_as_code(self):
        self.assertNotIn("<code", isolate_ltr("درجة إعداداتك 75% واكتمل 80%"))

    def test_html_from_ai_is_always_escaped(self):
        self.assertNotIn("<script>", isolate_ltr("عربي <script>alert(1)</script>"))
        self.assertNotIn("<b>", isolate_ltr("Plain <b>x</b>"))
