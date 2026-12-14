from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse

PASSWORD = "Najdi-Fort-2026!"


class SignUpTests(TestCase):
    def test_signup_creates_user_and_signs_in(self):
        response = self.client.post(
            reverse("accounts:signup"),
            {
                "username": "sara",
                "email": "Sara@Example.com",
                "password1": PASSWORD,
                "password2": PASSWORD,
            },
        )
        self.assertRedirects(response, reverse("core:overview"))
        user = get_user_model().objects.get(username="sara")
        self.assertEqual(user.email, "sara@example.com")

    def test_signup_rejects_duplicate_email_case_insensitively(self):
        get_user_model().objects.create_user(username="first", email="owner@example.com", password=PASSWORD)
        response = self.client.post(
            reverse("accounts:signup"),
            {
                "username": "second",
                "email": "OWNER@example.com",
                "password1": PASSWORD,
                "password2": PASSWORD,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors["email"])
        self.assertFalse(get_user_model().objects.filter(username="second").exists())


class LoginLogoutTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="owner", email="owner@example.com", password=PASSWORD
        )

    def test_login_with_valid_credentials(self):
        response = self.client.post(reverse("accounts:login"), {"username": "owner", "password": PASSWORD})
        self.assertRedirects(response, reverse("core:overview"))

    def test_login_with_wrong_password_shows_error(self):
        response = self.client.post(reverse("accounts:login"), {"username": "owner", "password": "wrong"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].non_field_errors())

    def test_logout_requires_post_and_signs_out(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(response, reverse("core:home"))
        response = self.client.get(reverse("core:overview"))
        self.assertEqual(response.status_code, 302)


class PasswordResetTests(TestCase):
    def test_reset_email_contains_namespaced_link(self):
        get_user_model().objects.create_user(username="owner", email="owner@example.com", password=PASSWORD)
        response = self.client.post(reverse("accounts:password_reset"), {"email": "owner@example.com"})
        self.assertRedirects(response, reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/accounts/password/reset/", mail.outbox[0].body)

    def test_reset_for_unknown_email_reveals_nothing(self):
        response = self.client.post(reverse("accounts:password_reset"), {"email": "nobody@example.com"})
        self.assertRedirects(response, reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 0)


class ProfileTests(TestCase):
    def test_profile_requires_login(self):
        url = reverse("accounts:profile")
        response = self.client.get(url)
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={url}")

    def test_profile_update(self):
        user = get_user_model().objects.create_user(username="owner", email="owner@example.com", password=PASSWORD)
        self.client.force_login(user)
        response = self.client.post(reverse("accounts:profile"), {"first_name": "Sara", "last_name": "Alharbi"})
        self.assertRedirects(response, reverse("accounts:profile"))
        user.refresh_from_db()
        self.assertEqual(user.first_name, "Sara")
