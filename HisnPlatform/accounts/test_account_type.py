from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import AccountType
from core.testing import PASSWORD, make_user


class AccountTypeTests(TestCase):
    """F0-AT1, F0-AT2, F0-ADM1."""

    def test_new_and_existing_users_default_to_company(self):
        user = make_user("plain")
        self.assertEqual(user.account_type, AccountType.COMPANY)
        self.assertTrue(user.is_company)
        self.assertFalse(user.is_platform_staff)

    def test_signup_ignores_privileged_fields(self):
        response = self.client.post(reverse("accounts:signup_company"), {
            "email": "mallory@example.com", "password": PASSWORD, "company_name": "M Co",
            "account_type": "staff", "is_staff": "on", "is_superuser": "on",
        })
        self.assertEqual(response.status_code, 302)
        user = get_user_model().objects.get(email="mallory@example.com")
        self.assertEqual(user.account_type, AccountType.COMPANY)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_profile_cannot_change_account_type(self):
        user = make_user("profiled")
        self.client.force_login(user)
        self.client.post(reverse("accounts:profile"), {"first_name": "A", "last_name": "B", "account_type": "staff"})
        user.refresh_from_db()
        self.assertEqual(user.first_name, "A")
        self.assertEqual(user.account_type, AccountType.COMPANY)

    def test_staff_account_type_does_not_imply_django_is_staff(self):
        user = make_user("agent")
        user.account_type = AccountType.STAFF
        user.save()
        self.assertTrue(user.is_platform_staff)
        self.assertFalse(user.is_staff)


class AdminRestrictionTests(TestCase):
    def test_is_staff_without_superuser_is_refused(self):
        user = make_user("old-admin")
        user.is_staff = True
        user.save()
        self.client.force_login(user)
        response = self.client.get(reverse("admin:index"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("admin:login"), response["Location"])

    def test_superuser_still_gets_in(self):
        user = get_user_model().objects.create_superuser("root", "root@example.com", PASSWORD)
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)
