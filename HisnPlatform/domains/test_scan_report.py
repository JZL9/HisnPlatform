import json
from unittest import mock

from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from core import ai_gateway as gateway
from core.models import AIBudget
from core.testing import make_domain, make_user, make_workspace, use_workspace
from domains import report
from domains.models import CheckRun, Observation, ScanReport
from findings.models import Finding
from organizations.models import Membership, Role


def _response(content):
    response = mock.Mock(status_code=200)
    response.json.return_value = {
        "choices": [{"message": {"content": json.dumps(content)}}],
        "usage": {"prompt_tokens": 400, "completion_tokens": 300},
    }
    return response


def make_run(organization, domain):
    run = CheckRun.objects.create(organization=organization, domain=domain, status=CheckRun.Status.COMPLETE,
                                  score=60, coverage=90, finished_at=timezone.now())
    now = timezone.now()
    rows = [
        ("email.dmarc", "fail", "high", {"record": None}),
        ("web.cookies", "fail", "medium", {"cookies": [{"name": "PHPSESSID", "secure": True,
                                                         "httponly": False, "samesite": ""}]}),
        ("web.hsts", "fail", "low", {"max_age": 0}),
        ("web.https", "pass", "info", {"reachable": True}),
    ]
    for control, result, severity, observed in rows:
        Observation.objects.create(organization=organization, run=run, domain=domain, control=control,
                                   result=result, severity=severity, observed=observed, checked_at=now)
    return run


class CitationValidatorTests(SimpleTestCase):
    payload = {"observations": [{"id": 1}, {"id": 2}]}

    def _risk(self, ids):
        return {"title": "t", "why_it_matters": "w", "fix_steps": [], "observation_ids": ids}

    def test_claim_without_observation_id_is_rejected(self):
        with self.assertRaises(gateway.SchemaError):
            report.check_citations(self.payload, {"summary": "s", "risks": [self._risk([])]})

    def test_claim_citing_an_unknown_observation_is_rejected(self):
        with self.assertRaises(gateway.SchemaError):
            report.check_citations(self.payload, {"summary": "s", "risks": [self._risk([1, 99])]})

    def test_uncited_quick_win_is_rejected(self):
        with self.assertRaises(gateway.SchemaError):
            report.check_citations(self.payload, {"summary": "s", "risks": [self._risk([1])],
                                                  "quick_wins": [{"text": "x", "observation_ids": []}]})

    def test_cited_claims_pass(self):
        result = report.check_citations(self.payload, {"summary": "s", "risks": [self._risk([1, 2])]})
        self.assertEqual(result["quick_wins"], [])


class PayloadTests(TestCase):
    def test_payload_holds_failing_observations_only_without_cookie_names(self):
        organization, _ = make_workspace("Acme")
        run = make_run(organization, make_domain(organization))
        payload = report.build_payload(run, "ar")
        self.assertEqual(payload["language"], "Arabic")
        self.assertEqual([o["control"] for o in payload["observations"]],
                         ["email.dmarc", "web.cookies", "web.hsts"])
        self.assertNotIn("PHPSESSID", json.dumps(payload))


@override_settings(DEEPSEEK_ENABLED=True, DEEPSEEK_API_KEY="test-key-not-real", DEEPSEEK_BUDGET_USD="5.00",
                   LANGUAGE_CODE="en")
class ScanReportTests(TestCase):
    def setUp(self):
        AIBudget.objects.all().delete()
        self.organization, self.owner = make_workspace("Acme", plan="business")
        self.organization.ai_opt_in = True
        self.organization.save()
        self.domain = make_domain(self.organization)
        self.run = make_run(self.organization, self.domain)
        self.ids = list(self.run.observations.filter(result="fail").order_by("pk").values_list("pk", flat=True))
        use_workspace(self.client, self.owner, self.organization)
        self.url = reverse("domains:run_report", args=[self.domain.pk, self.run.pk])

    def _good(self):
        return {
            "summary": "Your email can be spoofed.",
            "risks": [{"title": "Fake email in your name", "why_it_matters": "Criminals can send invoices.",
                       "fix_steps": ["Publish DMARC"], "observation_ids": [self.ids[0]]}],
            "quick_wins": [{"text": "Turn on HSTS", "observation_ids": [self.ids[2]]}],
        }

    def test_live_report_is_stored_and_links_every_risk_to_its_evidence(self):
        with mock.patch("core.ai_gateway.requests.post", return_value=_response(self._good())):
            response = self.client.get(self.url)
        self.assertContains(response, "Fake email in your name")
        self.assertContains(response, f'href="#obs-{self.ids[0]}"')
        self.assertContains(response, "Written by AI")
        stored = ScanReport.objects.get(run=self.run, language="en")
        self.assertEqual(stored.source, "live")
        with mock.patch("core.ai_gateway.requests.post") as post:
            self.client.get(self.url)
        post.assert_not_called()

    def test_saved_report_and_finding_show_the_same_three_part_explanation(self):
        ai_response = self._good()
        ai_response["risks"][0]["problem"] = "DMARC is missing."
        observation = self.run.observations.get(pk=self.ids[0])
        finding = Finding.objects.create(
            organization=self.organization, domain=self.domain, asset=self.domain.name,
            control=observation.control, fingerprint="test-dmarc", latest_observation=observation,
        )
        with mock.patch("core.ai_gateway.requests.post", return_value=_response(ai_response)) as post:
            report_response = self.client.get(self.url)
            finding_response = self.client.get(reverse("findings:detail", args=[finding.pk]))
        self.assertEqual(post.call_count, 1)
        for response in (report_response, finding_response):
            for text in ("What is the problem?", "DMARC is missing.", "What can go wrong?",
                         "Criminals can send invoices.", "How to solve it", "Publish DMARC"):
                self.assertContains(response, text)

        finding.description_override = "Analyst's assessment"
        finding.save(update_fields=["description_override"])
        edited_response = self.client.get(reverse("findings:detail", args=[finding.pk]))
        self.assertContains(edited_response, "Analyst&#x27;s assessment")
        self.assertNotContains(edited_response, "DMARC is missing.")

    @override_settings(DEEPSEEK_ENABLED=False)
    def test_viewer_can_read_report_without_seeing_raw_evidence(self):
        viewer = make_user("viewer-acme")
        Membership.objects.create(organization=self.organization, user=viewer, role=Role.VIEWER)
        use_workspace(self.client, viewer, self.organization)
        domain_url = reverse("domains:detail", args=[self.domain.pk])
        history_url = reverse("domains:run_detail", args=[self.domain.pk, self.run.pk])
        domain_response = self.client.get(domain_url)
        self.assertContains(domain_response, "data-scan-report")
        self.assertNotContains(domain_response, "Show technical results")
        self.assertNotContains(domain_response, "PHPSESSID")
        report_response = self.client.get(self.url, {"evidence": "page"})
        self.assertContains(report_response, f'href="{history_url}#obs-{self.ids[0]}"')
        self.assertContains(report_response, "What is the problem?")
        self.assertNotContains(self.client.get(history_url), "PHPSESSID")

    def test_uncited_ai_answer_falls_back_to_built_in_text(self):
        bad = self._good()
        bad["risks"][0]["observation_ids"] = []
        with mock.patch("core.ai_gateway.requests.post", return_value=_response(bad)):
            response = self.client.get(self.url)
        self.assertContains(response, "Built-in text")
        self.assertNotContains(response, "Fake email in your name")
        self.assertContains(response, "DMARC policy")
        self.assertFalse(ScanReport.objects.exists())

    def test_ai_off_for_workspace_uses_fallback_and_says_so(self):
        self.organization.ai_opt_in = False
        self.organization.save()
        with mock.patch("core.ai_gateway.requests.post") as post:
            response = self.client.get(self.url)
        post.assert_not_called()
        self.assertContains(response, 'data-fallback-reason="not_opted_in"')
        self.assertContains(response, "This scan found 3 issues to fix")

    @override_settings(DEEPSEEK_ENABLED=False)
    def test_ai_disabled_still_renders_report(self):
        response = self.client.get(self.url)
        self.assertContains(response, 'data-report-source="fallback"')
        self.assertContains(response, f'href="#obs-{self.ids[0]}"')

    def test_other_workspace_cannot_read_the_report(self):
        stranger = make_user("stranger")
        other, _ = make_workspace("Other", owner=stranger)
        use_workspace(self.client, stranger, other)
        self.assertEqual(self.client.get(self.url).status_code, 404)


class VerificationStartsScanTests(TestCase):
    def test_verifying_a_domain_queues_the_first_full_scan(self):
        organization, owner = make_workspace("Acme")
        use_workspace(self.client, owner, organization)
        domain = make_domain(organization, verified=False)
        with mock.patch("domains.verification.has_verification_record", return_value=True):
            self.client.post(reverse("domains:verify", args=[domain.pk]))
        run = CheckRun.objects.get(domain=domain)
        self.assertEqual((run.trigger, run.status), ("verification", CheckRun.Status.QUEUED))
