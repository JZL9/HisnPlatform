import json
from unittest import mock

from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import translation

from core.models import AIRequest, Job
from core.testing import make_domain, make_user, make_workspace, use_workspace
from domains import ai_report
from domains.checks import failed, passed, unknown
from domains.guidance import guidance_for
from domains.models import CheckRun, RunReport
from domains.runner import execute_run
from organizations.models import Membership, Role

AI_ON = {"DEEPSEEK_ENABLED": True, "DEEPSEEK_API_KEY": "test-key-not-real", "DEEPSEEK_MODEL": "deepseek-flash",
         "DEEPSEEK_BUDGET_USD": "5.00"}

RESULTS = [
    passed("web.https", reachable=True),
    failed("email.dmarc", "high", record=None),
    failed("dns.dnssec", "low", ds_present=False),
    failed("web.hsts", "medium", max_age=0),
    unknown("email.dkim", "no_selector"),
]


def _answer(content):
    response = mock.Mock(status_code=200)
    response.json.return_value = {
        "choices": [{"message": {"content": json.dumps(content)}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 50},
    }
    return response


OVERVIEW = {"headline": "عنوان", "summary": "ملخص", "priorities": ["أضف DMARC"]}
EXPLAIN = {"problem": "شرح المشكلة", "effects": ["أثر"], "steps": ["خطوة"]}


def _provider(system_prompt, payload, max_tokens, temperature):
    return _answer(OVERVIEW if "issues" in payload else EXPLAIN)


class ReportTestCase(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace("Acme")
        self.domain = make_domain(self.organization, "shop.acme.example")

    def run_check(self):
        run = CheckRun.objects.create(organization=self.organization, domain=self.domain, requested_by=self.owner)
        with mock.patch("domains.runner.live_results", return_value=([*RESULTS], False)):
            execute_run(run.pk)
        run.refresh_from_db()
        return run


class PayloadTests(ReportTestCase):
    def test_payloads_never_contain_the_domain_name_or_evidence(self):
        run = self.run_check()
        texts = [json.dumps(ai_report.overview_payload(run, "ar"))]
        texts += [json.dumps(ai_report.explain_payload(obs, "ar")) for obs in ai_report.problems(run)]
        for text in texts:
            self.assertNotIn("acme", text)
            self.assertNotIn("record", text)

    def test_problems_are_sorted_most_severe_first(self):
        run = self.run_check()
        self.assertEqual([obs.control for obs in ai_report.problems(run)], ["email.dmarc", "web.hsts", "dns.dnssec"])

    def test_problem_explanations_are_shared_between_workspaces(self):
        from core import ai_gateway

        self.assertFalse(ai_gateway.purpose_for(ai_report.PROBLEM_EXPLAIN).tenant_scoped)


class GuidanceTests(SimpleTestCase):
    def test_every_scored_control_has_problem_effects_and_steps(self):
        from domains.controls import SCORED_CONTROLS

        for code in SCORED_CONTROLS:
            text = guidance_for(code)
            self.assertTrue(text["problem"], code)
            self.assertGreaterEqual(len(text["effects"]), 1, code)
            self.assertGreaterEqual(len(text["steps"]), 2, code)

    def test_guidance_is_shown_in_arabic(self):
        with translation.override("ar"):
            self.assertIn("DMARC", guidance_for("email.dmarc")["problem"])
            self.assertEqual(guidance_for("email.dmarc")["problem"][:5], "دومين")

    def test_controls_without_guidance_use_the_catalog(self):
        text = guidance_for("cloudflare.min_tls")
        self.assertEqual(text["effects"], [])
        self.assertEqual(len(text["steps"]), 1)


class BuiltinAnalysisTests(ReportTestCase):
    def setUp(self):
        super().setUp()
        translation.activate("en")
        self.addCleanup(translation.deactivate)

    def test_without_ai_no_job_and_the_catalog_fills_the_analysis(self):
        run = self.run_check()
        self.assertFalse(Job.objects.filter(kind="write_run_report").exists())
        with translation.override("ar"):
            analysis = ai_report.analysis_for(run, "ar")
        self.assertFalse(analysis["by_ai"])
        self.assertEqual(len(analysis["items"]), 3)
        self.assertEqual(analysis["items"][0]["severity"], "high")
        self.assertTrue(analysis["priorities"])

    def test_headline_follows_the_worst_severity(self):
        self.assertEqual(ai_report.builtin_overview(100, 100, [])["headline"],
                         "No configuration problems were found in this check.")
        self.assertEqual(ai_report.builtin_overview(80, 90, [{"control": "dns.dnssec", "severity": "low"}])["headline"],
                         "Only small improvements are left.")

    def test_withheld_score_is_explained(self):
        summary = ai_report.builtin_overview(None, 40, [])["summary"]
        self.assertIn("Not enough checks", summary)


@override_settings(**AI_ON)
class AIReportTests(ReportTestCase):
    def setUp(self):
        super().setUp()
        self.organization.ai_opt_in = True
        self.organization.save()

    def test_finished_run_queues_a_report_job(self):
        self.run_check()
        self.assertTrue(Job.objects.filter(kind="write_run_report").exists())

    def test_report_is_written_and_shown_with_severity_from_the_check(self):
        run = self.run_check()
        with mock.patch("core.ai_gateway.DeepSeekProvider.complete", side_effect=_provider) as complete:
            report = ai_report.write_report(run)
        self.assertEqual(complete.call_count, 4)
        self.assertEqual(report.headline, "عنوان")
        self.assertEqual(set(report.explanations), {"email.dmarc", "web.hsts", "dns.dnssec"})
        analysis = ai_report.analysis_for(run, "ar")
        self.assertTrue(analysis["by_ai"])
        self.assertEqual(analysis["items"][0]["problem"], "شرح المشكلة")
        self.assertEqual(analysis["items"][0]["effects"], ["أثر"])
        self.assertEqual(analysis["items"][0]["severity"], "high")

    def test_second_call_reuses_the_stored_report(self):
        run = self.run_check()
        with mock.patch("core.ai_gateway.DeepSeekProvider.complete", side_effect=_provider) as complete:
            first = ai_report.write_report(run)
            second = ai_report.write_report(run)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(complete.call_count, 4)

    def test_failed_overview_stores_nothing_and_page_falls_back(self):
        run = self.run_check()
        with mock.patch("core.ai_gateway.DeepSeekProvider.complete", return_value=_answer({"oops": 1})):
            self.assertIsNone(ai_report.write_report(run))
        self.assertFalse(RunReport.objects.exists())
        self.assertFalse(ai_report.analysis_for(run, "ar")["by_ai"])
        self.assertEqual(AIRequest.objects.get().error_code, "bad_response")

    def test_missing_explanation_uses_catalog_text_for_that_problem(self):
        run = self.run_check()
        report = RunReport.objects.create(run=run, organization=self.organization, language="ar",
                                          headline="h", summary="s", explanations={"email.dmarc": EXPLAIN})
        items = ai_report.analysis_for(run, "ar")["items"]
        self.assertTrue(items[0]["by_ai"])
        self.assertFalse(items[1]["by_ai"])
        self.assertTrue(report.pk)

    def test_demo_workspace_never_calls_the_provider(self):
        self.organization.is_demo = True
        self.organization.save()
        run = self.run_check()
        with mock.patch("core.ai_gateway.DeepSeekProvider.complete") as complete:
            self.assertIsNone(ai_report.write_report(run))
        complete.assert_not_called()


class DetailPageTests(ReportTestCase):
    def test_owner_sees_analysis_and_folded_technical_results(self):
        self.run_check()
        use_workspace(self.client, self.owner, self.organization)
        page = self.client.get(reverse("domains:detail", args=[self.domain.pk]))
        self.assertContains(page, 'id="analysisTitle"')
        self.assertContains(page, "<details")
        self.assertContains(page, 'aria-disabled="true"')

    def test_viewer_sees_analysis_but_not_technical_results(self):
        self.run_check()
        viewer = make_user("viewer")
        Membership.objects.create(organization=self.organization, user=viewer, role=Role.VIEWER)
        use_workspace(self.client, viewer, self.organization)
        page = self.client.get(reverse("domains:detail", args=[self.domain.pk]))
        self.assertContains(page, 'id="analysisTitle"')
        self.assertNotContains(page, "<details")


class IsolateLtrFilterTests(SimpleTestCase):
    def test_record_values_stay_in_one_left_to_right_piece(self):
        from domains.templatetags.analysis import isolate_ltr

        html = isolate_ltr("وقيمته v=DMARC1; p=none (حط إيميلك)")
        self.assertIn('<code class="text-body">v=DMARC1; p=none</code>', html)

    def test_html_from_ai_is_always_escaped(self):
        from domains.templatetags.analysis import isolate_ltr

        self.assertNotIn("<script>", isolate_ltr("عربي <script>alert(1)</script>"))
        self.assertNotIn("<b>", isolate_ltr("Plain <b>x</b>"))


class FindingPageTests(ReportTestCase):
    def finding_page(self):
        from findings.models import Finding

        finding = Finding.objects.get(organization=self.organization, control="email.dmarc")
        use_workspace(self.client, self.owner, self.organization)
        return self.client.get(reverse("findings:detail", args=[finding.pk]))

    def test_finding_page_shows_three_parts_and_no_explain_button(self):
        self.run_check()
        page = self.finding_page()
        self.assertContains(page, "_dmarc")
        self.assertNotContains(page, "/explain/")

    def test_finding_page_uses_the_ai_text_of_the_latest_run(self):
        run = self.run_check()
        RunReport.objects.create(run=run, organization=self.organization, language="ar",
                                 headline="h", summary="s", explanations={"email.dmarc": EXPLAIN})
        with translation.override("ar"):
            page = self.finding_page()
        self.assertContains(page, "شرح المشكلة")

    def test_edited_finding_keeps_its_own_text(self):
        from findings.models import Finding

        self.run_check()
        finding = Finding.objects.get(organization=self.organization, control="email.dmarc")
        finding.remediation_override = "Call Sara in IT."
        finding.save()
        self.assertIsNone(ai_report.explanation_for_finding(finding, "ar"))


class SmallFixTests(SimpleTestCase):
    def test_numbers_are_not_shown_as_code(self):
        from domains.templatetags.analysis import isolate_ltr

        self.assertNotIn("<code>", isolate_ltr("درجة إعداداتك 75% واكتمل 80%"))

    def test_builtin_first_steps_are_problem_names_in_order(self):
        issues = [{"control": "email.dmarc", "severity": "high"}, {"control": "dns.dnssec", "severity": "low"}]
        with translation.override("en"):
            self.assertEqual(ai_report.builtin_overview(70, 90, issues)["priorities"], ["DMARC policy", "DNSSEC signing"])
