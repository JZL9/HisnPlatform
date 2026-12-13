from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class NotificationsViewTests(TestCase):
    def test_index_requires_login(self):
        url = reverse("notifications:index")
        response = self.client.get(url)
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={url}")

    def test_index_renders_for_signed_in_user(self):
        user = get_user_model().objects.create_user(
            username="owner", email="owner@example.com", password="unused-Pass-2026"
        )
        self.client.force_login(user)
        response = self.client.get(reverse("notifications:index"))
        self.assertEqual(response.status_code, 200)
