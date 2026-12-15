from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse

PASSWORD = "Najdi-Fort-2026!"


class SignUpTests(TestCase):
    def test_signup_creates_user_and_signs_in(self):
        response = self.client.post(
            reverse("accounts:signup_company"),
            {"email": "Sara@Example.com", "password": PASSWORD, "company_name": "Sara Trading"},
        )
        self.assertRedirects(response, reverse("core:overview"), fetch_redirect_response=False)
        user = get_user_model().objects.get(email="sara@example.com")
        self.assertEqual(user.username, "sara@example.com")
        self.assertIsNone(user.email_verified_at)
        self.assertEqual(user.memberships.get().organization.name, "Sara Trading")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/accounts/verify/", mail.outbox[0].body)

    def test_signup_rejects_duplicate_email_case_insensitively(self):
        get_user_model().objects.create_user(username="first", email="owner@example.com", password=PASSWORD)
        response = self.client.post(
            reverse("accounts:signup_company"),
            {"email": "OWNER@example.com", "password": PASSWORD, "company_name": "Second"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors["email"])
        self.assertEqual(get_user_model().objects.filter(email__iexact="owner@example.com").count(), 1)


class LoginLogoutTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="owner", email="owner@example.com", password=PASSWORD
        )

    def test_login_with_valid_credentials(self):
        response = self.client.post(reverse("accounts:login"), {"username": "owner", "password": PASSWORD})
        self.assertRedirects(response, reverse("core:overview"), fetch_redirect_response=False)

    def test_repeated_failures_lock_the_account_from_that_address(self):
        for _attempt in range(5):
            self.client.post(reverse("accounts:login"), {"username": "owner", "password": "wrong"})
        response = self.client.post(reverse("accounts:login"), {"username": "owner", "password": PASSWORD})
        self.assertEqual(response.status_code, 429)
        self.assertContains(response, "15", status_code=429)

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


class EmailVerificationTests(TestCase):
    def test_link_confirms_only_for_its_own_user(self):
        from accounts.verification import make_token

        owner = get_user_model().objects.create_user(username="owner", email="owner@example.com", password=PASSWORD)
        other = get_user_model().objects.create_user(username="other", email="other@example.com", password=PASSWORD)
        token = make_token(owner)
        self.client.force_login(other)
        self.client.get(reverse("accounts:verify_email", args=[token]))
        other.refresh_from_db()
        self.assertIsNone(other.email_verified_at)
        self.client.force_login(owner)
        self.client.get(reverse("accounts:verify_email", args=[token]))
        owner.refresh_from_db()
        self.assertIsNotNone(owner.email_verified_at)

    def test_changed_email_invalidates_old_link(self):
        from accounts.verification import make_token

        owner = get_user_model().objects.create_user(username="owner", email="owner@example.com", password=PASSWORD)
        token = make_token(owner)
        owner.email = "new@example.com"
        owner.save()
        self.client.force_login(owner)
        self.client.get(reverse("accounts:verify_email", args=[token]))
        owner.refresh_from_db()
        self.assertIsNone(owner.email_verified_at)
