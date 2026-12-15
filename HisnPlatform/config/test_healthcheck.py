from unittest import mock

from django.test import SimpleTestCase

from config import healthcheck


class HealthcheckHostTests(SimpleTestCase):
    def _host(self, value):
        with mock.patch.dict("os.environ", {"DJANGO_ALLOWED_HOSTS": value}):
            return healthcheck.host_header()

    def test_uses_first_allowed_host(self):
        self.assertEqual(self._host("hisn.example.com,www.hisn.example.com"), "hisn.example.com")

    def test_wildcard_subdomain_becomes_a_name(self):
        self.assertEqual(self._host(".hisn.example.com"), "health.hisn.example.com")

    def test_star_and_empty_fall_back_to_localhost(self):
        self.assertEqual(self._host("*"), "localhost")
        self.assertEqual(self._host(""), "localhost")
