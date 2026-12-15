from decimal import Decimal
from unittest import mock

import requests
from django.test import TestCase, override_settings
from django.urls import reverse

from core import ai
from core.jobs import HANDLERS, enqueue, handler, run_job, run_pending
from core.models import AIBudget, AIRequest, Job
from core.testing import add_member, make_domain, make_user, make_workspace, use_workspace
from domains.models import Observation
from findings.models import Finding


class PublicPagesTests(TestCase):
    def test_public_pages_render(self):
        for name in ["home", "how_it_works", "pricing", "privacy", "terms", "demo"]:
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(f"core:{name}")).status_code, 200)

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
        self.assertEqual([plan.amount_halalas for plan in response.context["plans"]], [0, 4900, 14900])


class OverviewTests(TestCase):
    def test_overview_requires_login(self):
        url = reverse("core:overview")
        self.assertRedirects(self.client.get(url), f"{reverse('accounts:login')}?next={url}")

    def test_user_without_workspace_is_sent_to_create_one(self):
        self.client.force_login(make_user("lonely"))
        self.assertRedirects(self.client.get(reverse("core:overview")), reverse("organizations:create"))

    def test_overview_counts_only_this_workspace(self):
        organization, owner = make_workspace("Acme")
        other, _owner = make_workspace("Other")
        Finding.objects.create(organization=other, control="email.dmarc", fingerprint="x", asset="other.example", severity="high")
        use_workspace(self.client, owner, organization)
        response = self.client.get(reverse("core:overview"))
        self.assertEqual(response.context["counts"]["total"], 0)


class DemoEntryTests(TestCase):
    @override_settings(DEMO_MODE_ENABLED=False)
    def test_demo_entry_is_closed_when_demo_mode_is_off(self):
        self.assertEqual(self.client.post(reverse("core:demo_login"), {"role": "owner"}).status_code, 404)

    @override_settings(DEMO_MODE_ENABLED=True)
    def test_demo_entry_signs_in_only_demo_users(self):
        organization, owner = make_workspace("Demo", is_demo=True)
        owner.username = "demo-owner"
        owner.save()
        response = self.client.post(reverse("core:demo_login"), {"role": "owner"})
        self.assertRedirects(response, reverse("core:overview"), fetch_redirect_response=False)
        response = self.client.post(reverse("core:demo_login"), {"role": "admin"})
        self.assertRedirects(response, reverse("core:demo"), fetch_redirect_response=False)


class JobTests(TestCase):
    def setUp(self):
        self.calls = []

        @handler("test_job")
        def test_job(job):
            self.calls.append(job.payload)
            if job.payload.get("fail"):
                raise RuntimeError("boom")

    def tearDown(self):
        HANDLERS.pop("test_job", None)

    def test_dedupe_key_returns_existing_active_job(self):
        first = enqueue("test_job", payload={"n": 1}, dedupe_key="same")
        second = enqueue("test_job", payload={"n": 2}, dedupe_key="same")
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(Job.objects.count(), 1)

    def test_failure_is_retried_then_marked_failed(self):
        job = enqueue("test_job", payload={"fail": True}, max_attempts=2)
        run_job(job.pk)
        job.refresh_from_db()
        self.assertEqual(job.status, Job.Status.QUEUED)
        Job.objects.filter(pk=job.pk).update(run_after=job.created_at)
        run_pending()
        job.refresh_from_db()
        self.assertEqual(job.status, Job.Status.FAILED)
        self.assertEqual(job.last_error, "RuntimeError")

    def test_unknown_kind_is_rejected(self):
        with self.assertRaises(ValueError):
            enqueue("does_not_exist")


@override_settings(DEEPSEEK_ENABLED=True, DEEPSEEK_API_KEY="test-key-not-real", DEEPSEEK_BUDGET_USD="5.00")
class AIBudgetTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace("Acme")
        self.organization.ai_opt_in = True
        self.organization.save()
        domain = make_domain(self.organization, "secret-client.example")
        observation = Observation.objects.create(organization=self.organization, domain=domain, control="email.dmarc",
                                                 result="fail", severity="high", observed={"record": None})
        self.finding = Finding.objects.create(organization=self.organization, domain=domain, control="email.dmarc",
                                              fingerprint="f", asset=domain.name, severity="high",
                                              first_observation=observation, latest_observation=observation)

    def _response(self, prompt_tokens=300, completion_tokens=120):
        response = mock.Mock(status_code=200)
        response.json.return_value = {
            "choices": [{"message": {"content": '{"summary": "Short.", "steps": ["Do this."]}'}}],
            "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens},
        }
        return response

    def test_payload_never_contains_the_domain_name(self):
        with mock.patch("core.ai.requests.post", return_value=self._response()) as post:
            ai.explain(self.finding, self.owner, "ar")
        sent = str(post.call_args)
        self.assertNotIn("secret-client", sent)
        self.assertIn("email.dmarc", sent)

    def test_successful_call_settles_actual_cost_and_releases_reservation(self):
        with mock.patch("core.ai.requests.post", return_value=self._response()):
            result = ai.explain(self.finding, self.owner, "ar")
        self.assertEqual(result["source"], "live")
        budget = AIBudget.objects.get()
        self.assertEqual(budget.reserved_usd, Decimal("0"))
        self.assertEqual(budget.spent_usd, ai.actual_usd(300, 120))

    def test_second_request_uses_cache_without_calling_provider(self):
        with mock.patch("core.ai.requests.post", return_value=self._response()):
            ai.explain(self.finding, self.owner, "ar")
        with mock.patch("core.ai.requests.post") as post:
            result = ai.explain(self.finding, self.owner, "ar")
        post.assert_not_called()
        self.assertEqual(result["source"], "cache")

    def test_timeout_counts_full_reservation_as_spent(self):
        with mock.patch("core.ai.requests.post", side_effect=requests.Timeout):
            with self.assertRaises(ai.AIUnavailable):
                ai.explain(self.finding, self.owner, "ar")
        budget = AIBudget.objects.get()
        self.assertEqual(budget.spent_usd, ai.reservation_usd())
        self.assertEqual(AIRequest.objects.get().status, AIRequest.Status.AMBIGUOUS)

    def test_exhausted_budget_blocks_calls(self):
        AIBudget.objects.create(pk=1, cap_usd=Decimal("0.0001"))
        with mock.patch("core.ai.requests.post") as post:
            with self.assertRaises(ai.AIUnavailable) as raised:
                ai.explain(self.finding, self.owner, "ar")
        post.assert_not_called()
        self.assertEqual(raised.exception.code, "budget")

    def test_reservations_never_exceed_cap(self):
        per_call = ai.reservation_usd()
        AIBudget.objects.create(pk=1, cap_usd=per_call * 3)
        reserved = 0
        for _attempt in range(10):
            try:
                ai._reserve(self.organization, self.owner, {"language": "Arabic"}, "k")
                reserved += 1
            except ai.AIUnavailable:
                pass
        self.assertEqual(reserved, 3)
        budget = AIBudget.objects.get()
        self.assertLessEqual(budget.reserved_usd + budget.spent_usd, budget.cap_usd)

    def test_demo_workspace_never_calls_provider(self):
        self.organization.is_demo = True
        self.organization.save()
        with mock.patch("core.ai.requests.post") as post:
            with self.assertRaises(ai.AIUnavailable):
                ai.explain(self.finding, self.owner, "ar")
        post.assert_not_called()

    def test_viewer_cannot_request_explanations(self):
        viewer = add_member(self.organization, "viewer", "viewer")
        use_workspace(self.client, viewer, self.organization)
        response = self.client.post(reverse("findings:explain", args=[self.finding.pk]))
        self.assertEqual(response.status_code, 403)
