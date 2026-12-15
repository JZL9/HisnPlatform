from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, override_settings

from billing.moyasar import MoyasarError


@override_settings(MOYASAR_ENVIRONMENT="test", MOYASAR_SECRET_KEY="sk_test_x")
class CreatePlansCommandTests(SimpleTestCase):
    def _run(self, responses):
        calls = []

        def fake(method, path, json=None):
            calls.append((method, path, json))
            return responses(method, path, json)

        out = StringIO()
        with mock.patch("billing.moyasar._request", side_effect=fake):
            call_command("moyasar_create_plans", stdout=out)
        return calls, out.getvalue()

    def test_creates_monthly_sar_plans_and_prints_env_lines(self):
        def responses(method, path, json):
            if method == "GET":
                return {"plans": []}
            return {"id": f"plan_{json['metadata']['hisn_plan']}"}

        calls, out = self._run(responses)
        posted = [c[2] for c in calls if c[0] == "POST"]
        self.assertEqual({p["metadata"]["hisn_plan"] for p in posted}, {"essential", "business"})
        self.assertTrue(all(p["currency"] == "SAR" and p["interval"] == "month" for p in posted))
        self.assertIn("MOYASAR_PLAN_ESSENTIAL_ID=plan_essential", out)
        self.assertIn("MOYASAR_PLAN_BUSINESS_ID=plan_business", out)

    def test_reuses_existing_plans_with_same_amount(self):
        def responses(method, path, json):
            if path.endswith("page=1"):
                return {"plans": [], "meta": {"next_page": 2}}
            if path.endswith("page=2"):
                return {"plans": [{
                    "id": "plan_old", "amount": 4900, "currency": "SAR",
                    "interval_count": 1, "trial_days": 0, "metadata": {"hisn_plan": "essential"},
                }]}
            self.assertEqual(method, "POST")
            return {"id": "plan_new"}

        calls, out = self._run(responses)
        self.assertEqual([c[2]["metadata"]["hisn_plan"] for c in calls if c[0] == "POST"], ["business"])
        self.assertIn("MOYASAR_PLAN_ESSENTIAL_ID=plan_old", out)

    @override_settings(MOYASAR_SECRET_KEY="")
    def test_needs_a_secret_key(self):
        with self.assertRaises(CommandError):
            call_command("moyasar_create_plans", stdout=StringIO())

    def test_stops_if_list_fails(self):
        with mock.patch("billing.moyasar._request", side_effect=MoyasarError("unreachable")) as request:
            with self.assertRaisesMessage(CommandError, "Could not list existing Moyasar plans"):
                call_command("moyasar_create_plans", stdout=StringIO())
        request.assert_called_once_with("GET", "/plans?status=active&interval=month&page=1")

    @override_settings(MOYASAR_SECRET_KEY="sk_live_x")
    def test_refuses_live_key_in_test_mode(self):
        with mock.patch("billing.moyasar._request") as request:
            with self.assertRaisesMessage(CommandError, "must use the same mode"):
                call_command("moyasar_create_plans", stdout=StringIO())
        request.assert_not_called()
