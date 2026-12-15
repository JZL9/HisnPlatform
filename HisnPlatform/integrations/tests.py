import base64
from unittest import mock

from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from core.models import Job
from core.testing import make_domain, make_workspace, use_workspace
from findings.models import Finding
from integrations import crypto
from integrations.connectors.cloudflare import evaluate
from integrations.connectors.microsoft import build_result, safe_action_url
from integrations.models import ProviderConnection
from integrations.services import revoke, sync

KEY = base64.urlsafe_b64encode(b"k" * 32).decode()


@override_settings(CREDENTIALS_ENCRYPTION_KEY=KEY)
class CryptoTests(SimpleTestCase):
    def test_round_trip_and_ciphertext_hides_secret(self):
        token = crypto.encrypt({"token": "cf-secret-value"})
        self.assertNotIn("cf-secret-value", token)
        self.assertEqual(crypto.decrypt(token), {"token": "cf-secret-value"})

    def test_tampering_is_detected(self):
        token = crypto.encrypt({"token": "x"})
        tampered = token[:-4] + ("AAAA" if not token.endswith("AAAA") else "BBBB")
        with self.assertRaises(crypto.CredentialsUnavailable):
            crypto.decrypt(tampered)

    @override_settings(CREDENTIALS_ENCRYPTION_KEY="")
    def test_missing_key_refuses_to_encrypt(self):
        with self.assertRaises(crypto.CredentialsUnavailable):
            crypto.encrypt({"token": "x"})

    @override_settings(CREDENTIALS_ENCRYPTION_KEY=base64.urlsafe_b64encode(b"short").decode())
    def test_short_key_is_rejected(self):
        self.assertFalse(crypto.is_configured())


class ConnectorRuleTests(SimpleTestCase):
    def test_cloudflare_flexible_ssl_and_old_tls_fail(self):
        results = {o.control: o for o in evaluate({"ssl": "flexible", "always_use_https": "on", "min_tls_version": "1.0"})}
        self.assertEqual(results["cloudflare.ssl_mode"].result, "fail")
        self.assertEqual(results["cloudflare.always_https"].result, "pass")
        self.assertEqual(results["cloudflare.min_tls"].result, "fail")

    def test_missing_setting_is_unknown_not_pass(self):
        results = {o.control: o for o in evaluate({"ssl": None, "always_use_https": None, "min_tls_version": None})}
        self.assertEqual({o.result for o in results.values()}, {"unknown"})

    def test_secure_score_controls_join_profiles(self):
        result = build_result(
            {"currentScore": 5, "maxScore": 20, "controlScores": [{"controlName": "MFA", "score": 0}, {"controlName": "Gone", "score": 0}]},
            [{"id": "MFA", "title": "Require MFA", "maxScore": 9, "actionUrl": "https://evil.example/phish"}],
        )
        self.assertEqual(len(result.observations), 1)
        self.assertEqual(result.observations[0].result, "fail")
        self.assertEqual(result.observations[0].observed["action_url"], "")
        self.assertEqual(result.score["current"], 5)

    def test_action_links_only_to_microsoft_portals(self):
        self.assertEqual(safe_action_url("https://entra.microsoft.com/#view"), "https://entra.microsoft.com/#view")
        self.assertEqual(safe_action_url("javascript:alert(1)"), "")
        self.assertEqual(safe_action_url("https://entra.microsoft.com.evil.example/"), "")


@override_settings(CREDENTIALS_ENCRYPTION_KEY=KEY)
class ConnectionFlowTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace("Acme", plan="essential")
        self.domain = make_domain(self.organization, "acme.example")
        use_workspace(self.client, self.owner, self.organization)

    def test_sample_connection_creates_labeled_findings_and_verifies_fix(self):
        self.client.post(reverse("integrations:connect_sample", args=["cloudflare"]))
        connection = ProviderConnection.objects.get()
        self.assertEqual(connection.mode, "fixture")
        finding = Finding.objects.get(connection=connection, control="cloudflare.always_https")
        self.assertEqual(finding.latest_observation.source, "fixture")
        connection.fixture_state = "corrected"
        connection.save()
        sync(connection)
        finding.refresh_from_db()
        self.assertEqual(finding.status, Finding.Status.RESOLVED)

    def test_cloudflare_zone_must_match_verified_domain(self):
        with mock.patch("integrations.views.CloudflareConnector.verify",
                        return_value={"zone_name": "someone-else.example", "zone_status": "active"}):
            self.client.post(reverse("integrations:connect_cloudflare"),
                             {"domain": self.domain.pk, "zone_id": "a" * 32, "token": "cf-token-value"})
        self.assertFalse(ProviderConnection.objects.exists())

    def test_cloudflare_connect_stores_only_encrypted_token(self):
        with mock.patch("integrations.views.CloudflareConnector.verify",
                        return_value={"zone_name": "acme.example", "zone_status": "active"}):
            self.client.post(reverse("integrations:connect_cloudflare"),
                             {"domain": self.domain.pk, "zone_id": "a" * 32, "token": "cf-token-value"})
        connection = ProviderConnection.objects.get()
        self.assertNotIn("cf-token-value", connection.encrypted_credentials)
        self.assertEqual(crypto.decrypt(connection.encrypted_credentials)["token"], "cf-token-value")
        self.assertTrue(Job.objects.filter(kind="sync_connection").exists())

    def test_free_plan_cannot_connect_live_cloudflare(self):
        self.organization.plan_code = "free"
        self.organization.save()
        with mock.patch("integrations.views.CloudflareConnector.verify") as verify:
            self.client.post(reverse("integrations:connect_cloudflare"),
                             {"domain": self.domain.pk, "zone_id": "a" * 32, "token": "t"})
        verify.assert_not_called()

    def test_revoke_deletes_credentials_and_cancels_syncs(self):
        connection = ProviderConnection.objects.create(organization=self.organization, provider="cloudflare",
                                                       status="connected", encrypted_credentials=crypto.encrypt({"token": "t"}),
                                                       external_id="a" * 32)
        Job.objects.create(kind="sync_connection", organization=self.organization, payload={"connection": connection.pk})
        revoke(connection)
        connection.refresh_from_db()
        self.assertEqual(connection.encrypted_credentials, "")
        self.assertEqual(connection.status, "revoked")
        self.assertEqual(Job.objects.get().status, Job.Status.CANCELED)

    def test_rejected_token_marks_connection_unavailable_without_findings(self):
        connection = ProviderConnection.objects.create(organization=self.organization, provider="cloudflare",
                                                       status="connected", encrypted_credentials=crypto.encrypt({"token": "t"}),
                                                       external_id="a" * 32, domain=self.domain)
        from integrations.connectors import ConnectorError

        with mock.patch("integrations.connectors.cloudflare.CloudflareConnector.fetch", side_effect=ConnectorError("token_rejected")):
            sync(connection)
        connection.refresh_from_db()
        self.assertEqual(connection.status, "unavailable")
        self.assertFalse(Finding.objects.exists())

    def test_customer_infrastructure_is_only_read(self):
        from integrations.connectors.cloudflare import CloudflareConnector

        connector = CloudflareConnector("t", "a" * 32)
        with mock.patch("integrations.connectors.cloudflare.urllib.request.urlopen") as urlopen:
            urlopen.return_value.__enter__.return_value.read.return_value = b'{"result": {"status": "active", "value": "on", "name": "acme.example"}}'
            connector.fetch()
        methods = {call.args[0].get_method() for call in urlopen.call_args_list}
        self.assertEqual(methods, {"GET"})
