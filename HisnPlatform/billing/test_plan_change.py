from datetime import timedelta
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from billing import services
from billing.models import Subscription
from core.testing import add_member, make_workspace, use_workspace
from organizations.models import Role

from .tests import LIVE_SETTINGS


@override_settings(**LIVE_SETTINGS, LANGUAGE_CODE="en")
class PlanChangeTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace("Acme", plan="essential")
        self.subscription = Subscription.objects.create(
            organization=self.organization, plan_code="essential", provider_id="sub_1", status="active",
            current_period_end=timezone.now() + timedelta(days=12))
        use_workspace(self.client, self.owner, self.organization)

    def post(self, plan):
        return self.client.post(reverse("billing:change_plan"), {"plan": plan}, follow=True)

    def test_upgrade_is_queued_for_the_next_renewal_and_charges_nothing_now(self):
        with mock.patch("billing.moyasar._request", return_value={"id": "sub_1", "plan_id": "plan_ess",
                                                                   "next_plan_id": "plan_bus"}) as request:
            response = self.post("business")
        request.assert_called_once_with("PUT", "/subscriptions/sub_1/plan", json={"plan_id": "plan_bus"})
        self.subscription.refresh_from_db()
        self.organization.refresh_from_db()
        self.assertEqual((self.subscription.plan_code, self.subscription.next_plan_code), ("essential", "business"))
        self.assertEqual(self.organization.plan_code, "essential")
        self.assertContains(response, "nothing is charged now")
        self.assertContains(response, "data-next-plan")
        self.assertContains(response, "Keep my current plan")

    def test_keeping_the_current_plan_clears_the_queued_change(self):
        self.subscription.next_plan_code = "business"
        self.subscription.save()
        with mock.patch("billing.moyasar._request", return_value={"id": "sub_1", "plan_id": "plan_ess",
                                                                   "next_plan_id": None}) as request:
            self.post("essential")
        request.assert_called_once_with("PUT", "/subscriptions/sub_1/plan", json={"plan_id": "plan_ess"})
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.next_plan_code, "")

    def test_downgrade_to_free_cancels_at_period_end(self):
        with mock.patch("billing.moyasar._request", return_value={"id": "sub_1", "status": "active",
                                                                   "cancel_at_period_end": True}) as request:
            self.post("free")
        request.assert_called_once_with("PUT", "/subscriptions/sub_1/cancel", json={"at_period_end": True})
        self.subscription.refresh_from_db()
        self.assertTrue(self.subscription.cancel_at_period_end)

    def test_changing_plan_while_cancelling_reactivates_first(self):
        self.subscription.cancel_at_period_end = True
        self.subscription.save()
        with mock.patch("billing.moyasar._request", return_value={"id": "sub_1", "plan_id": "plan_ess"}) as request:
            self.post("business")
        self.assertEqual([call.args[1] for call in request.call_args_list],
                         ["/subscriptions/sub_1/reactivate", "/subscriptions/sub_1/plan"])
        self.subscription.refresh_from_db()
        self.assertFalse(self.subscription.cancel_at_period_end)

    def test_reactivation_clears_cancellation_even_with_an_unknown_status(self):
        self.subscription.cancel_at_period_end = True
        self.subscription.save(update_fields=["cancel_at_period_end"])
        with mock.patch("billing.moyasar._request", side_effect=[
            {"status": "mystery", "plan_id": "plan_ess"}, {"id": "sub_1", "plan_id": "plan_ess", "next_plan_id": "plan_bus"},
        ]):
            response = self.post("business")
        self.assertContains(response, "nothing is charged now")
        self.subscription.refresh_from_db()
        self.assertFalse(self.subscription.cancel_at_period_end)
        self.assertEqual((self.subscription.status, self.subscription.next_plan_code), ("active", "business"))

    def test_reactivation_is_saved_when_plan_change_is_rejected(self):
        from billing.moyasar import MoyasarError

        self.subscription.cancel_at_period_end = True
        self.subscription.save(update_fields=["cancel_at_period_end"])
        with mock.patch("billing.moyasar._request", side_effect=[
            {"status": "active", "plan_id": "plan_ess", "cancel_at_period_end": False}, MoyasarError("rejected"),
        ]):
            response = self.post("business")
        self.assertContains(response, "Your subscription is set to renew.")
        self.assertNotContains(response, "Nothing changed.")
        self.subscription.refresh_from_db()
        self.assertFalse(self.subscription.cancel_at_period_end)
        self.assertEqual((self.subscription.plan_code, self.subscription.next_plan_code), ("essential", ""))

    def test_renewal_moves_the_queued_plan_into_effect(self):
        self.subscription.next_plan_code = "business"
        self.subscription.save()
        with mock.patch("billing.moyasar.fetch_subscription", return_value={
                "id": "sub_1", "status": "active", "plan_id": "plan_bus", "next_plan_id": None,
                "metadata": {"organization": str(self.organization.pk)}}):
            services.reconcile(self.subscription)
        self.subscription.refresh_from_db()
        self.organization.refresh_from_db()
        self.assertEqual((self.subscription.plan_code, self.subscription.next_plan_code), ("business", ""))
        self.assertEqual(self.organization.plan_code, "business")

    def test_provider_refusal_changes_nothing_and_only_owners_may_change(self):
        from billing.moyasar import MoyasarError

        with mock.patch("billing.moyasar._request", side_effect=MoyasarError("rejected")):
            response = self.post("business")
        self.assertContains(response, "Nothing changed")
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.next_plan_code, "")
        self.assertEqual(self.client.get(reverse("billing:change_plan")).status_code, 405)
        analyst = add_member(self.organization, "plan-analyst", Role.ANALYST)
        use_workspace(self.client, analyst, self.organization)
        self.assertEqual(self.client.post(reverse("billing:change_plan"), {"plan": "business"}).status_code, 403)
