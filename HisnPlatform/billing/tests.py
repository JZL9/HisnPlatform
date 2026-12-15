import json
from unittest import mock

from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from billing import services
from billing.models import CheckoutOrder, PaymentRecord, Subscription, WebhookEvent
from billing.plans import PLANS_BY_CODE
from core.models import Job
from core.testing import add_member, make_workspace, use_workspace

LIVE_SETTINGS = dict(
    MOYASAR_ENVIRONMENT="test", MOYASAR_SECRET_KEY="sk_test_placeholder", MOYASAR_WEBHOOK_SECRET="hook-secret-for-tests",
    MOYASAR_PLAN_ESSENTIAL_ID="plan_ess", MOYASAR_PLAN_BUSINESS_ID="plan_bus",
)


class PlanAllowlistTests(SimpleTestCase):
    def test_paid_plan_amounts_in_halalas(self):
        self.assertEqual([PLANS_BY_CODE[c].amount_halalas for c in ("free", "essential", "business")], [0, 4900, 14900])

    def test_plan_limits(self):
        limits = {code: (plan.max_domains, plan.max_members) for code, plan in PLANS_BY_CODE.items()}
        self.assertEqual(limits, {"free": (1, 1), "essential": (3, 3), "business": (10, 10)})


class BillingPageTests(TestCase):
    def test_index_requires_login(self):
        url = reverse("billing:index")
        self.assertRedirects(self.client.get(url), f"{reverse('accounts:login')}?next={url}")

    def test_index_shows_free_plan_by_default(self):
        organization, owner = make_workspace("Acme")
        use_workspace(self.client, owner, organization)
        self.assertEqual(self.client.get(reverse("billing:index")).context["current_plan"].code, "free")

    @override_settings(MOYASAR_SECRET_KEY="")
    def test_checkout_without_configuration_creates_nothing(self):
        organization, owner = make_workspace("Acme")
        use_workspace(self.client, owner, organization)
        response = self.client.post(reverse("billing:checkout", args=["business"]),
                                    {"agree_renewal": "on", "agree_terms": "on"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(CheckoutOrder.objects.exists())

    @override_settings(**LIVE_SETTINGS)
    def test_checkout_requires_consent_and_uses_server_side_amount(self):
        organization, owner = make_workspace("Acme")
        use_workspace(self.client, owner, organization)
        with mock.patch("billing.moyasar.create_subscription") as create:
            self.client.post(reverse("billing:checkout", args=["business"]), {"amount": "1"})
            create.assert_not_called()
            create.return_value = {"id": "sub_123", "status": "initiated"}
            response = self.client.post(reverse("billing:checkout", args=["business"]),
                                        {"agree_renewal": "on", "agree_terms": "on", "amount": "1"})
        self.assertRedirects(response, "https://checkout.moyasar.com/subscriptions/sub_123", fetch_redirect_response=False)
        order = CheckoutOrder.objects.get()
        self.assertEqual(order.amount_halalas, 14900)
        organization.refresh_from_db()
        self.assertEqual(organization.plan_code, "free")

    @override_settings(**LIVE_SETTINGS)
    def test_return_url_never_grants_access_by_itself(self):
        organization, owner = make_workspace("Acme")
        subscription = Subscription.objects.create(organization=organization, plan_code="business", provider_id="sub_9")
        order = CheckoutOrder.objects.create(organization=organization, plan_code="business", amount_halalas=14900,
                                             terms_version="t", consented_at=subscription.created_at, subscription=subscription)
        use_workspace(self.client, owner, organization)
        with mock.patch("billing.moyasar.fetch_subscription", return_value={"id": "sub_9", "status": "initiated"}):
            self.client.get(reverse("billing:return") + f"?order={order.given_id}&status=paid")
        organization.refresh_from_db()
        self.assertEqual(organization.plan_code, "free")

    def test_simulation_is_refused_outside_demo(self):
        organization, owner = make_workspace("Acme")
        use_workspace(self.client, owner, organization)
        response = self.client.post(reverse("billing:simulate"), {"transition": "activate", "plan": "business"})
        self.assertEqual(response.status_code, 404)
        self.assertFalse(Subscription.objects.exists())

    def test_analyst_cannot_cancel(self):
        organization, _owner = make_workspace("Acme")
        analyst = add_member(organization, "analyst", "analyst")
        use_workspace(self.client, analyst, organization)
        self.assertEqual(self.client.post(reverse("billing:cancel")).status_code, 403)


@override_settings(**LIVE_SETTINGS)
class ReconcileTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace("Acme")
        self.subscription = Subscription.objects.create(organization=self.organization, plan_code="business",
                                                        provider_id="sub_1")

    def _reconcile(self, status, **extra):
        data = {"id": "sub_1", "status": status, "metadata": {"organization": str(self.organization.pk)}, **extra}
        with mock.patch("billing.moyasar.fetch_subscription", return_value=data):
            services.reconcile(self.subscription)
        self.organization.refresh_from_db()
        self.subscription.refresh_from_db()

    def test_only_active_or_trialing_grant_access(self):
        self._reconcile("active")
        self.assertEqual(self.organization.plan_code, "business")
        self._reconcile("past_due")
        self.assertEqual(self.organization.plan_code, "free")
        self._reconcile("trialing")
        self.assertEqual(self.organization.plan_code, "business")
        self._reconcile("canceled")
        self.assertEqual(self.organization.plan_code, "free")

    def test_unknown_status_changes_nothing(self):
        self._reconcile("active")
        self._reconcile("mystery")
        self.assertEqual(self.organization.plan_code, "business")
        self.assertEqual(self.subscription.status, "active")

    def test_subscription_for_another_workspace_is_rejected(self):
        with mock.patch("billing.moyasar.fetch_subscription",
                        return_value={"id": "sub_1", "status": "active", "metadata": {"organization": "999"}}):
            with self.assertRaises(services.moyasar.MoyasarError):
                services.reconcile(self.subscription)
        self.organization.refresh_from_db()
        self.assertEqual(self.organization.plan_code, "free")


@override_settings(**LIVE_SETTINGS)
class WebhookTests(TestCase):
    def _post(self, body):
        return self.client.post(reverse("billing:webhook"), data=json.dumps(body), content_type="application/json")

    def test_wrong_secret_is_rejected_and_not_stored(self):
        response = self._post({"id": "evt_1", "type": "payment_paid", "secret_token": "nope", "live": False, "data": {}})
        self.assertEqual(response.status_code, 401)
        self.assertFalse(WebhookEvent.objects.exists())

    def test_valid_event_is_stored_once_without_secret_and_triggers_refetch(self):
        body = {"id": "evt_2", "type": "payment_paid", "secret_token": "hook-secret-for-tests", "live": False,
                "data": {"id": "pay_1", "status": "paid"}}
        self.assertEqual(self._post(body).status_code, 200)
        self.assertEqual(self._post(body).status_code, 200)
        event = WebhookEvent.objects.get()
        self.assertNotIn("secret_token", event.payload)
        self.assertTrue(Job.objects.filter(kind="sync_payment").exists())
        self.assertTrue(Job.objects.filter(kind="reconcile_subscriptions").exists())
        self.assertFalse(PaymentRecord.objects.exists())

    def test_live_event_in_test_environment_is_ignored(self):
        body = {"id": "evt_3", "type": "payment_paid", "secret_token": "hook-secret-for-tests", "live": True, "data": {"id": "p"}}
        self._post(body)
        self.assertEqual(WebhookEvent.objects.get().result, WebhookEvent.Result.IGNORED)
        self.assertFalse(Job.objects.exists())

    def test_malformed_and_oversized_bodies_are_rejected(self):
        self.assertEqual(self.client.post(reverse("billing:webhook"), data="{not json", content_type="application/json").status_code, 400)
        big = {"id": "x", "secret_token": "hook-secret-for-tests", "data": {"pad": "a" * 70000}}
        self.assertEqual(self._post(big).status_code, 400)


class DemoBillingTests(TestCase):
    def test_simulated_failed_renewal_and_recovery(self):
        organization, owner = make_workspace("Demo", is_demo=True)
        services.simulate(organization, "business", "activate", owner)
        services.simulate(organization, "business", "payment_failed", owner)
        subscription = Subscription.objects.get()
        self.assertTrue(subscription.synthetic)
        self.assertEqual(subscription.status, "past_due")
        services.simulate(organization, "business", "recover", owner)
        subscription.refresh_from_db()
        self.assertEqual(subscription.status, "active")
        self.assertEqual(set(PaymentRecord.objects.values_list("amount_halalas", flat=True)), {0})
