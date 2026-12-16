from datetime import datetime, timezone
from unittest import mock

from django.test import SimpleTestCase

from domains.checks import dns_checks, surface_checks
from domains.checks.netguard import TargetUnavailable, UnsafeTarget, fetch
from domains.checks.surface_checks import (
    cookie_result,
    exposure_result,
    mixed_content_result,
    security_txt_result,
    surface_results,
    tech_result,
    tls_versions_result,
)

ADDRESSES = ["93.184.216.34"]


def response(status=200, body=b"", content_type="text/plain"):
    return {"status": status, "headers": {"content-type": content_type}, "cookies": [], "body": body,
            "certificate": None, "tls_version": None, "address": ADDRESSES[0]}


class CookieTests(SimpleTestCase):
    def test_no_cookies_is_not_applicable(self):
        self.assertEqual(cookie_result([]).result, "not_applicable")

    def test_session_cookie_without_httponly_fails_medium_and_values_are_not_kept(self):
        result = cookie_result(["PHPSESSID=secretvalue; Path=/; Secure; SameSite=Lax"])
        self.assertEqual((result.result, result.severity), ("fail", "medium"))
        self.assertNotIn("secretvalue", str(result.observed))

    def test_missing_samesite_is_low(self):
        result = cookie_result(["theme=dark; Secure"])
        self.assertEqual((result.result, result.severity), ("fail", "low"))

    def test_csrf_cookie_can_be_readable_by_scripts(self):
        result = cookie_result(["csrftoken=x; Secure; SameSite=Lax"])
        self.assertEqual(result.result, "pass")

    def test_non_session_cookie_without_secure_is_low(self):
        result = cookie_result(["theme=dark; SameSite=Lax"])
        self.assertEqual((result.result, result.severity), ("fail", "low"))

    def test_well_set_cookie_passes(self):
        self.assertEqual(cookie_result(["sid=x; Secure; HttpOnly; SameSite=Strict"]).result, "pass")


class TechBannerTests(SimpleTestCase):
    def test_outdated_php_is_medium(self):
        result = tech_result({"server": "Apache/2.4.58", "x-powered-by": "PHP/7.4.33"}, b"")
        self.assertEqual((result.result, result.severity), ("fail", "medium"))
        self.assertEqual(result.observed["outdated"], ["php"])

    def test_announced_current_version_is_low(self):
        result = tech_result({"server": "nginx/1.27.3"}, b"")
        self.assertEqual((result.result, result.severity), ("fail", "low"))

    def test_generator_meta_tag_is_read(self):
        body = b'<html><head><meta name="generator" content="WordPress 5.8.1"></head></html>'
        result = tech_result({}, body)
        self.assertEqual(result.observed["outdated"], ["wordpress"])

    def test_aspnet_mvc_version_is_detected(self):
        result = tech_result({"x-aspnetmvc-version": "5.2"}, b"")
        self.assertEqual((result.result, result.severity), ("fail", "low"))

    def test_banner_without_version_passes(self):
        self.assertEqual(tech_result({"server": "cloudflare"}, b"").result, "pass")


class MixedContentTests(SimpleTestCase):
    def test_http_script_is_active_mixed_content(self):
        body = b'<html><script src="http://cdn.example/app.js"></script><img src="https://x/a.png"></html>'
        result = mixed_content_result({"content-type": "text/html"}, body)
        self.assertEqual((result.result, result.severity, result.observed["active"]), ("fail", "medium", 1))

    def test_http_image_only_is_low(self):
        result = mixed_content_result({"content-type": "text/html"}, b'<img src="http://x/a.png">')
        self.assertEqual(result.severity, "low")

    def test_plain_links_are_not_mixed_content(self):
        body = b'<a href="http://other.example/">x</a>'
        self.assertEqual(mixed_content_result({"content-type": "text/html"}, body).result, "pass")

    def test_non_html_is_not_applicable(self):
        self.assertEqual(mixed_content_result({"content-type": "application/json"}, b"{}").result, "not_applicable")


class ExposureTests(SimpleTestCase):
    def _run(self, pages):
        def fake(hostname, scheme, path, max_body=0, addresses=None):
            return pages.get(path, response(404))
        with mock.patch.object(surface_checks, "fetch", side_effect=fake) as patched:
            result = exposure_result("example.sa", ADDRESSES, sleep=lambda seconds: None)
        return result, patched

    def test_real_env_file_is_critical_and_content_is_not_kept(self):
        result, _ = self._run({"/.env": response(body=b"DB_PASSWORD=hunter2\nSECRET_KEY=abc\n")})
        self.assertEqual((result.result, result.severity), ("fail", "critical"))
        self.assertEqual(result.observed["exposed"], [{"path": "/.env", "severity": "critical"}])
        self.assertNotIn("hunter2", str(result.observed))

    def test_catch_all_html_page_is_not_reported(self):
        page = response(body=b"<html><body>Not found, but 200</body></html>", content_type="text/html")
        result, _ = self._run({path: page for path, *_ in surface_checks.EXPOSURE_PATHS})
        self.assertEqual(result.result, "pass")

    def test_git_head_is_detected(self):
        result, _ = self._run({"/.git/HEAD": response(body=b"ref: refs/heads/main\n")})
        self.assertEqual(result.severity, "high")

    def test_only_the_fixed_list_is_requested_with_get(self):
        _, patched = self._run({})
        paths = [call.args[2] for call in patched.call_args_list]
        self.assertEqual(paths, [path for path, *_ in surface_checks.EXPOSURE_PATHS])

    def test_unreachable_site_is_unknown(self):
        with mock.patch.object(surface_checks, "fetch", side_effect=TargetUnavailable("connect")):
            result = exposure_result("example.sa", ADDRESSES, sleep=lambda seconds: None)
        self.assertEqual(result.result, "unknown")


class SecurityTxtTests(SimpleTestCase):
    def _run(self, page):
        with mock.patch.object(surface_checks, "fetch", return_value=page):
            return security_txt_result("example.sa", ADDRESSES, now=datetime(2026, 12, 1, tzinfo=timezone.utc))

    def test_valid_file_passes(self):
        page = response(body=b"Contact: mailto:security@example.sa\nExpires: 2027-06-01T00:00:00Z\n")
        self.assertEqual(self._run(page).result, "pass")

    def test_expired_file_fails(self):
        page = response(body=b"Contact: mailto:security@example.sa\nExpires: 2026-01-01T00:00:00Z\n")
        self.assertTrue(self._run(page).observed["expired"])

    def test_missing_file_fails_low(self):
        result = self._run(response(404))
        self.assertEqual((result.result, result.severity), ("fail", "low"))


class TlsVersionTests(SimpleTestCase):
    def test_legacy_version_accepted_fails(self):
        with mock.patch.object(surface_checks, "legacy_tls_accepted", return_value=["TLSv1"]):
            self.assertEqual(tls_versions_result("example.sa", ADDRESSES).result, "fail")

    def test_client_without_legacy_support_is_unknown_not_pass(self):
        with mock.patch.object(surface_checks, "legacy_tls_accepted", return_value=None):
            result = tls_versions_result("example.sa", ADDRESSES)
        self.assertEqual((result.result, result.reason), ("unknown", "client_unsupported"))


class SurfaceSafetyTests(SimpleTestCase):
    def test_private_target_is_never_contacted(self):
        with mock.patch("domains.checks.netguard.resolve_public_addresses", side_effect=UnsafeTarget("x")), \
                mock.patch.object(surface_checks, "fetch") as fetch_mock:
            results = surface_results("internal.example")
        fetch_mock.assert_not_called()
        self.assertTrue(all(r.reason == "unsafe_target" for r in results))

    def test_fetch_refuses_header_injection_in_path(self):
        with self.assertRaises(UnsafeTarget):
            fetch("example.sa", "https", "/x\r\nHost: evil", addresses=ADDRESSES)


class MtaStsTests(SimpleTestCase):
    def test_no_mail_servers_is_not_applicable(self):
        self.assertEqual(dns_checks.check_mta_sts("example.sa", []).result, "not_applicable")

    def test_record_passes(self):
        with mock.patch.object(dns_checks, "txt_records", return_value=["v=STSv1; id=20261201"]):
            self.assertEqual(dns_checks.check_mta_sts("example.sa", ["mx.example.sa"]).result, "pass")

    def test_missing_record_fails_low(self):
        with mock.patch.object(dns_checks, "txt_records", return_value=[]):
            self.assertEqual(dns_checks.check_mta_sts("example.sa", ["mx.example.sa"]).severity, "low")


class CertificateCaptureTests(SimpleTestCase):
    """The certificate must be read before http.client drops a 'Connection: close' socket."""

    def test_certificate_is_kept_when_the_socket_closes_on_response(self):
        from domains.checks import netguard

        class FakeSocket:
            def getpeercert(self):
                return {"notAfter": "Feb 22 00:00:00 2027 GMT"}

            def version(self):
                return "TLSv1.3"

        class FakeResponse:
            status = 200

            def getheaders(self):
                return [("Server", "x")]

            def read(self, size):
                return b""

        class FakeConnection:
            def __init__(self, *args):
                self.sock = None

            def request(self, *args, **kwargs):
                self.sock = FakeSocket()

            def getresponse(self):
                self.sock = None
                return FakeResponse()

            def close(self):
                pass

        with mock.patch.object(netguard, "_PinnedHTTPSConnection", FakeConnection):
            result = netguard.fetch("example.sa", "https", "/", addresses=ADDRESSES)
        self.assertEqual(result["certificate"]["notAfter"], "Feb 22 00:00:00 2027 GMT")
        self.assertEqual(result["tls_version"], "TLSv1.3")
