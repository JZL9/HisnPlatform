from unittest import mock

from django.db.utils import OperationalError
from django.test import TestCase, override_settings
from django.urls import reverse


class HealthzTests(TestCase):
    def test_ok_without_session_or_cookies(self):
        response = self.client.get(reverse("core:healthz"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        self.assertNotIn("sessionid", response.cookies)

    def test_database_down_returns_503(self):
        with mock.patch("django.db.backends.utils.CursorWrapper.execute", side_effect=OperationalError):
            response = self.client.get(reverse("core:healthz"))
        self.assertEqual(response.status_code, 503)

    @override_settings(SECURE_SSL_REDIRECT=True, SECURE_REDIRECT_EXEMPT=[r"^healthz/$"])
    def test_not_redirected_to_https(self):
        self.assertEqual(self.client.get(reverse("core:healthz")).status_code, 200)
        self.assertEqual(self.client.get(reverse("core:pricing")).status_code, 301)
