"""The visitor's address behind Cloudflare and other trusted proxies (sign-in limits, contact limits, audit)."""
from django.test import RequestFactory, SimpleTestCase, override_settings

from .ratelimit import trusted_proxy_client_ip

VISITOR = "203.0.113.9"


def request(peer, **headers):
    return RequestFactory().get("/", REMOTE_ADDR=peer, **headers)


@override_settings(HISN_TRUSTED_PROXY_HEADER="X-Real-IP")
class ClientIpTests(SimpleTestCase):
    @override_settings(HISN_TRUSTED_PROXY_IPS=["172.18.0.0/28"], HISN_TRUSTED_PROXY_HEADER="CF-Connecting-IP")
    def test_cloudflare_header_from_a_trusted_tunnel(self):
        self.assertEqual(trusted_proxy_client_ip(request("172.18.0.7", HTTP_CF_CONNECTING_IP=VISITOR)), VISITOR)

    @override_settings(HISN_TRUSTED_PROXY_IPS=["10.0.0.1"])
    def test_x_real_ip_still_works(self):
        self.assertEqual(trusted_proxy_client_ip(request("10.0.0.1", HTTP_X_REAL_IP=VISITOR)), VISITOR)

    @override_settings(HISN_TRUSTED_PROXY_IPS=["10.0.0.1"])
    def test_an_x_real_ip_proxy_only_uses_its_configured_header(self):
        got = trusted_proxy_client_ip(request("10.0.0.1", HTTP_CF_CONNECTING_IP="198.51.100.1", HTTP_X_REAL_IP=VISITOR))
        self.assertEqual(got, VISITOR)

    @override_settings(HISN_TRUSTED_PROXY_IPS=["10.0.0.1"], HISN_TRUSTED_PROXY_HEADER="CF-Connecting-IP")
    def test_untrusted_peer_cannot_choose_its_address(self):
        self.assertEqual(trusted_proxy_client_ip(request("198.51.100.15", HTTP_CF_CONNECTING_IP=VISITOR)),
                         "198.51.100.15")

    @override_settings(HISN_TRUSTED_PROXY_IPS=[])
    def test_no_trusted_proxies_means_the_peer(self):
        self.assertEqual(trusted_proxy_client_ip(request("10.0.0.1", HTTP_CF_CONNECTING_IP=VISITOR)), "10.0.0.1")

    @override_settings(HISN_TRUSTED_PROXY_IPS=["10.0.0.1", "not-an-address"], HISN_TRUSTED_PROXY_HEADER="CF-Connecting-IP")
    def test_bad_header_or_setting_falls_back(self):
        got = trusted_proxy_client_ip(request("10.0.0.1", HTTP_CF_CONNECTING_IP="nonsense", HTTP_X_REAL_IP=VISITOR))
        self.assertEqual(got, "10.0.0.1")

    @override_settings(HISN_TRUSTED_PROXY_IPS=["172.18.0.7/28"], HISN_TRUSTED_PROXY_HEADER="CF-Connecting-IP")
    def test_noncanonical_cidr_does_not_widen_trust(self):
        self.assertEqual(trusted_proxy_client_ip(request("172.18.0.8", HTTP_CF_CONNECTING_IP=VISITOR)), "172.18.0.8")
