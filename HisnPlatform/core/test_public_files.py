from django.test import TestCase, override_settings
from django.urls import reverse


class RobotsAndSecurityTxtTests(TestCase):
    def test_robots_keeps_private_areas_out(self):
        response = self.client.get("/robots.txt")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/plain; charset=utf-8")
        body = response.content.decode()
        for path in ("/app/", "/accounts/", "/staff/", "/consultant/"):
            self.assertIn(f"Disallow: {path}", body)

    @override_settings(SECURITY_CONTACT="")
    def test_security_txt_hidden_without_contact(self):
        self.assertEqual(self.client.get("/.well-known/security.txt").status_code, 404)

    @override_settings(SECURITY_CONTACT="mailto:security@example.com")
    def test_security_txt_has_required_fields(self):
        body = self.client.get("/.well-known/security.txt").content.decode()
        self.assertIn("Contact: mailto:security@example.com", body)
        self.assertRegex(body, r"Expires: \d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")


@override_settings(DEBUG=False, LANGUAGE_CODE="en")
class ErrorPageTests(TestCase):
    def test_404_is_branded(self):
        response = self.client.get("/no-such-page/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, 'data-error="404"', status_code=404)
        self.assertContains(response, reverse("core:home"), status_code=404)

    def test_500_renders_without_context(self):
        from django.views.defaults import server_error
        from django.test import RequestFactory

        response = server_error(RequestFactory().get("/"))
        self.assertEqual(response.status_code, 500)
        self.assertIn(b'data-error="500"', response.content)

    def test_csrf_failure_is_branded(self):
        from django.test import Client

        client = Client(enforce_csrf_checks=True)
        response = client.post(reverse("accounts:login"), {"username": "x", "password": "y"})
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, 'data-error="csrf"', status_code=403)

    def test_403_template_renders(self):
        from django.core.exceptions import PermissionDenied
        from django.test import RequestFactory
        from django.contrib.auth.models import AnonymousUser
        from django.views.defaults import permission_denied

        request = RequestFactory().get("/")
        request.user = AnonymousUser()
        response = permission_denied(request, PermissionDenied())
        self.assertIn(b'data-error="403"', response.content)
