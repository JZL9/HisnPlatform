from datetime import timedelta
from unittest import mock

from django import forms
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from core.testing import make_domain, make_workspace, use_workspace
from domains.checks import netguard
from domains.checks.dns_checks import check_caa, check_dmarc, check_spf
from domains.checks.web_checks import check_cookies, check_disclosure, parse_cookie
from domains.forms import normalize_domain
from domains.models import CheckRun, Domain, Observation
from domains.runner import execute_run
from domains.services import CheckRefused, request_check
from findings import scoring
from findings.models import Finding


class NetworkGuardTests(SimpleTestCase):
    def test_private_reserved_and_metadata_addresses_are_blocked(self):
        for address in ["127.0.0.1", "10.0.0.5", "172.16.3.4", "192.168.1.1", "169.254.169.254", "100.64.0.1",
                        "0.0.0.0", "::1", "fe80::1", "fc00::1", "::ffff:127.0.0.1", "224.0.0.1"]:
            with self.subTest(address=address):
                self.assertFalse(netguard.is_public_address(address))

    def test_public_addresses_are_allowed(self):
        for address in ["8.8.8.8", "1.1.1.1", "2606:4700:4700::1111"]:
            with self.subTest(address=address):
                self.assertTrue(netguard.is_public_address(address))

    def test_hostname_resolving_to_any_private_address_is_refused(self):
        answer = [mock.Mock(to_text=mock.Mock(return_value="93.184.216.34")),
                  mock.Mock(to_text=mock.Mock(return_value="10.1.1.1"))]
        with mock.patch("domains.checks.netguard.dns.resolver.Resolver") as resolver:
            resolver.return_value.resolve.side_effect = [answer, netguard.dns.resolver.NoAnswer()]
            with self.assertRaises(netguard.UnsafeTarget):
                netguard.resolve_public_addresses("rebind.example")

    def test_fetch_refuses_before_connecting_to_a_private_target(self):
        answer = [mock.Mock(to_text=mock.Mock(return_value="127.0.0.1"))]
        with mock.patch("domains.checks.netguard.dns.resolver.Resolver") as resolver, \
                mock.patch("domains.checks.netguard.socket.create_connection") as connect:
            resolver.return_value.resolve.side_effect = [answer, netguard.dns.resolver.NoAnswer()]
            with self.assertRaises(netguard.UnsafeTarget):
                netguard.fetch_root("internal.example", "https")
        connect.assert_not_called()


class CertificateCaptureTests(SimpleTestCase):
    def test_certificate_is_read_before_the_socket_closes(self):
        secure_socket = mock.Mock(getpeercert=mock.Mock(return_value={"notAfter": "Jan  1 00:00:00 2030 GMT"}),
                                  version=mock.Mock(return_value="TLSv1.3"))
        connection = mock.Mock(sock=secure_socket)
        response = mock.Mock(status=200, getheaders=mock.Mock(return_value=[("Set-Cookie", "a=1"), ("Set-Cookie", "b=2")]))

        def getresponse():
            connection.sock = None  # what http.client does after "Connection: close"
            return response

        connection.getresponse.side_effect = getresponse
        with mock.patch.object(netguard, "resolve_public_addresses", return_value=["93.184.216.34"]), \
                mock.patch.object(netguard, "_PinnedHTTPSConnection", return_value=connection):
            result = netguard.fetch_root("acme.example", "https")
        self.assertEqual(result["tls_version"], "TLSv1.3")
        self.assertIn("notAfter", result["certificate"])
        self.assertEqual(result["cookies"], ["a=1", "b=2"])


class NormalizeDomainTests(SimpleTestCase):
    def test_scheme_path_and_port_are_removed(self):
        self.assertEqual(normalize_domain("HTTPS://Shop.Example.com:8443/path?q=1"), "shop.example.com")

    def test_arabic_domain_is_converted_to_punycode(self):
        self.assertTrue(normalize_domain("مثال.السعودية").startswith("xn--"))

    def test_invalid_names_are_rejected(self):
        for value in ["", "localhost", "-bad-.com", "a" * 300 + ".com", "exa mple.com"]:
            with self.subTest(value=value):
                with self.assertRaises(forms.ValidationError):
                    normalize_domain(value)


class DnsRuleTests(SimpleTestCase):
    def _txt(self, records):
        return mock.patch("domains.checks.dns_checks.txt_records", return_value=records)

    def test_multiple_spf_records_fail(self):
        with self._txt(["v=spf1 include:a.example -all", "v=spf1 include:b.example -all"]):
            self.assertEqual(check_spf("acme.example").result, "fail")

    def test_dmarc_none_policy_fails_and_reject_passes(self):
        with self._txt(["v=DMARC1; p=none"]):
            self.assertEqual(check_dmarc("acme.example").result, "fail")
        with self._txt(["v=DMARC1; p=reject"]):
            self.assertEqual(check_dmarc("acme.example").result, "pass")


class CookieCheckTests(SimpleTestCase):
    def test_cookie_value_is_never_kept(self):
        name, attributes = parse_cookie("sessionid=secret-value; Path=/; Secure; HttpOnly; SameSite=Lax")
        self.assertEqual(name, "sessionid")
        self.assertNotIn("secret-value", str(attributes))
        self.assertEqual(attributes["samesite"], "lax")

    def test_no_cookies_is_not_applicable(self):
        self.assertEqual(check_cookies([]).result, "not_applicable")

    def test_well_flagged_cookies_pass(self):
        result = check_cookies(["sessionid=x; Secure; HttpOnly; SameSite=Lax", "csrftoken=y; Secure; SameSite=Lax"])
        self.assertEqual(result.result, "pass")

    def test_session_cookie_without_httponly_is_medium(self):
        result = check_cookies(["sessionid=x; Secure; SameSite=Lax"])
        self.assertEqual((result.result, result.severity), ("fail", "medium"))
        self.assertEqual(result.observed["missing_httponly"], ["sessionid"])

    def test_csrf_cookie_may_be_readable_by_scripts(self):
        self.assertEqual(check_cookies(["csrftoken=y; Secure; SameSite=Lax"]).result, "pass")

    def test_ordinary_cookie_without_secure_is_low(self):
        result = check_cookies(["theme=dark; SameSite=Lax"])
        self.assertEqual((result.result, result.severity), ("fail", "low"))


class DisclosureCheckTests(SimpleTestCase):
    def test_version_number_fails(self):
        result = check_disclosure({"server": "Apache/2.4.41 (Ubuntu)", "x-powered-by": "PHP/7.4.3"})
        self.assertEqual(result.result, "fail")
        self.assertEqual(set(result.observed["exposed"]), {"server", "x-powered-by"})

    def test_product_name_without_version_passes(self):
        self.assertEqual(check_disclosure({"server": "nginx"}).result, "pass")
        self.assertEqual(check_disclosure({"server": "cloudflare"}).result, "pass")


class CaaCheckTests(SimpleTestCase):
    def _caa(self, tag, value):
        return mock.Mock(tag=tag, value=value)

    def _resolver(self, side_effect):
        patcher = mock.patch("domains.checks.dns_checks.dns.resolver.Resolver")
        resolver = patcher.start()
        self.addCleanup(patcher.stop)
        resolver.return_value.resolve.side_effect = side_effect
        return resolver.return_value.resolve

    def test_record_on_the_domain_passes(self):
        self._resolver([[self._caa(b"issue", b"letsencrypt.org")]])
        result = check_caa("acme.example")
        self.assertEqual(result.result, "pass")
        self.assertEqual(result.observed["issuers"], ["letsencrypt.org"])

    def test_parent_record_also_counts(self):
        resolve = self._resolver([dns_no_answer(), [self._caa(b"issue", b"digicert.com; cansignhttpexchanges=yes")]])
        result = check_caa("shop.acme.example")
        self.assertEqual((result.result, result.observed["found_at"]), ("pass", "acme.example"))
        self.assertEqual(result.observed["issuers"], ["digicert.com"])
        self.assertEqual(resolve.call_count, 2)

    def test_no_record_anywhere_fails_low(self):
        self._resolver([dns_no_answer(), dns_no_answer()])
        result = check_caa("shop.acme.example")
        self.assertEqual((result.result, result.severity), ("fail", "low"))

    def test_record_without_issue_tag_fails(self):
        self._resolver([[self._caa(b"iodef", b"mailto:security@acme.example")]])
        self.assertEqual(check_caa("acme.example").result, "fail")

    def test_dns_timeout_is_unknown(self):
        self._resolver([dns_timeout()])
        self.assertEqual(check_caa("acme.example").result, "unknown")


def dns_no_answer():
    from domains.checks.dns_checks import dns
    return dns.resolver.NoAnswer()


def dns_timeout():
    from domains.checks.dns_checks import dns
    return dns.exception.Timeout()


class ScoringTests(SimpleTestCase):
    def _obs(self, control, result):
        return Observation(control=control, result=result)

    def test_score_is_withheld_below_sixty_percent_coverage(self):
        summary = scoring.compute([self._obs("email.spf", "pass"), self._obs("email.dmarc", "fail")])
        self.assertTrue(summary["withheld"])
        self.assertIsNone(summary["score"])

    def test_unknown_lowers_coverage_not_score(self):
        controls = ["email.spf", "email.dmarc", "web.https", "web.redirect", "web.tls_trust", "web.tls_expiry",
                    "web.hsts", "web.headers", "web.cookies", "web.disclosure", "dns.dnssec", "dns.caa"]
        observations = [self._obs(code, "pass") for code in controls] + [self._obs("email.dkim", "unknown")]
        summary = scoring.compute(observations)
        self.assertEqual(summary["score"], 100)
        self.assertEqual(summary["coverage"], 91)

    def test_not_applicable_is_removed_from_the_denominator(self):
        controls = ["email.spf", "email.dmarc", "web.https", "web.redirect", "web.tls_trust", "web.tls_expiry",
                    "web.hsts", "web.headers", "web.cookies", "web.disclosure", "dns.dnssec", "dns.caa"]
        observations = [self._obs(code, "pass") for code in controls] + [self._obs("email.dkim", "not_applicable")]
        self.assertEqual(scoring.compute(observations)["coverage"], 100)


class CheckRequestTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace("Acme")

    def test_unverified_domain_cannot_be_checked(self):
        domain = make_domain(self.organization, verified=False)
        with self.assertRaises(CheckRefused):
            request_check(domain, self.owner)
        self.assertFalse(CheckRun.objects.exists())

    def test_lapsed_domain_cannot_be_checked(self):
        domain = make_domain(self.organization)
        domain.mark_lapsed()
        domain.save()
        with self.assertRaises(CheckRefused):
            request_check(domain, self.owner)

    def test_only_one_active_run_and_manual_cooldown(self):
        domain = make_domain(self.organization)
        run, created = request_check(domain, self.owner)
        again, created_again = request_check(domain, self.owner)
        self.assertTrue(created)
        self.assertFalse(created_again)
        self.assertEqual(run.pk, again.pk)
        run.status = CheckRun.Status.COMPLETE
        run.save()
        with self.assertRaises(CheckRefused) as raised:
            request_check(domain, self.owner)
        self.assertEqual(raised.exception.code, "cooldown")

    def test_demo_runs_use_fixtures_and_never_touch_the_network(self):
        organization, owner = make_workspace("Demo", is_demo=True)
        domain = make_domain(organization, "najd.example")
        run = CheckRun.objects.create(organization=organization, domain=domain)
        with mock.patch("domains.runner.live_results") as live:
            execute_run(run.pk)
        live.assert_not_called()
        run.refresh_from_db()
        self.assertEqual(run.source, CheckRun.Source.FIXTURE)
        self.assertTrue(run.observations.filter(source="fixture").exists())
        self.assertTrue(Finding.objects.filter(organization=organization, control="email.dmarc").exists())

    def test_section_error_produces_unknown_and_partial_run(self):
        domain = make_domain(self.organization)
        run = CheckRun.objects.create(organization=self.organization, domain=domain)
        with mock.patch("domains.runner.email_results", side_effect=RuntimeError), \
                mock.patch("domains.runner.check_dnssec", side_effect=RuntimeError), \
                mock.patch("domains.runner.check_caa", side_effect=RuntimeError), \
                mock.patch("domains.runner.web_results", side_effect=RuntimeError), \
                mock.patch("domains.runner.check_domain_expiry", side_effect=RuntimeError):
            execute_run(run.pk)
        run.refresh_from_db()
        self.assertEqual(run.status, CheckRun.Status.PARTIAL)
        self.assertFalse(run.observations.exclude(result="unknown").exists())
        self.assertFalse(Finding.objects.exists())


class VerificationViewTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace("Acme")
        use_workspace(self.client, self.owner, self.organization)

    def test_record_found_verifies_domain(self):
        domain = make_domain(self.organization, verified=False)
        with mock.patch("domains.views.has_verification_record", return_value=True):
            self.client.post(reverse("domains:verify", args=[domain.pk]))
        domain.refresh_from_db()
        self.assertEqual(domain.status, Domain.Status.VERIFIED)

    def test_expired_challenge_is_refused(self):
        domain = make_domain(self.organization, verified=False)
        Domain.objects.filter(pk=domain.pk).update(verification_expires_at=timezone.now() - timedelta(minutes=1))
        with mock.patch("domains.views.has_verification_record", return_value=True) as lookup:
            self.client.post(reverse("domains:verify", args=[domain.pk]))
        lookup.assert_not_called()
        domain.refresh_from_db()
        self.assertEqual(domain.status, Domain.Status.PENDING)

    def test_free_plan_allows_one_monitored_domain(self):
        make_domain(self.organization, "one.example")
        response = self.client.post(reverse("domains:create"), {"name": "two.example"})
        self.assertRedirects(response, reverse("domains:index"))
        self.assertEqual(self.organization.domains.count(), 1)

    def test_changing_the_name_requires_new_proof(self):
        domain = make_domain(self.organization)
        self.client.post(reverse("domains:update", args=[domain.pk]), {"name": "renamed.example", "label": ""})
        domain.refresh_from_db()
        self.assertEqual(domain.status, Domain.Status.PENDING)
