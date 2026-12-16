from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import AccountType
from core.testing import PASSWORD, make_user, make_workspace
from organizations.models import Membership, Organization, Role

PRIVILEGED = {"account_type": "staff", "is_staff": "1", "is_superuser": "1", "role": "owner",
              "group": "platform_admin", "level": "lead", "username": "root"}


class ChooserTests(TestCase):
    """UX3 (chooser), UX2 (domain carry-over)."""

    def setUp(self):
        cache.clear()

    def test_chooser_shows_two_paths(self):
        response = self.client.get(reverse("accounts:signup"))
        self.assertContains(response, 'data-choice="company"')
        self.assertContains(response, 'data-choice="consultant"')
        self.assertContains(response, reverse("accounts:signup_company"))
        self.assertContains(response, reverse("accounts:signup_consultant"))

    def test_path_jumps_to_the_form(self):
        response = self.client.get(reverse("accounts:signup"), {"path": "consultant"})
        self.assertRedirects(response, reverse("accounts:signup_consultant"))

    def test_company_form_has_three_visible_fields(self):
        form = self.client.get(reverse("accounts:signup_company")).context["form"]
        self.assertEqual([f.name for f in form.visible_fields()], ["email", "password", "company_name"])
        self.assertEqual({f.name for f in form.hidden_fields()}, {"plan", "domain"})

    def test_hero_domain_reaches_domain_form(self):
        self.client.get(reverse("accounts:signup"), {"domain": "HTTPS://Shop.Example.SA/path", "path": "company"})
        self.assertEqual(self.client.session["pending_domain"], "shop.example.sa")
        self.client.post(reverse("accounts:signup_company"),
                         {"email": "sara@example.com", "password": PASSWORD, "company_name": "Sara"})
        overview = self.client.get(reverse("core:overview"))
        self.assertContains(overview, "shop.example.sa")
        form = self.client.get(reverse("domains:create")).context["form"]
        self.assertEqual(form.initial["name"], "shop.example.sa")

    def test_invalid_private_and_ip_domains_are_dropped(self):
        for value in ("not a domain", "192.168.1.10", "intranet.local", "localhost", "x" * 300, "printer.lan"):
            with self.subTest(value=value):
                self.client.get(reverse("accounts:signup"), {"domain": value})
                self.assertNotIn("pending_domain", self.client.session)

    def test_plan_is_preselected_and_unknown_plan_falls_back_to_free(self):
        self.client.get(reverse("accounts:signup"), {"plan": "business", "path": "company"})
        response = self.client.get(reverse("accounts:signup_company"))
        self.assertEqual(response.context["form"].initial["plan"], "business")
        self.assertEqual(response.context["plan"].code, "business")
        self.client.get(reverse("accounts:signup"), {"plan": "platinum"})
        self.assertNotIn("pending_plan", self.client.session)


@override_settings(LANGUAGE_CODE="en")
class CompanySignUpTests(TestCase):
    """UX3: privileged fields are ignored; the user owns only their new workspace."""

    def setUp(self):
        cache.clear()

    def test_privileged_fields_are_ignored(self):
        other, _owner = make_workspace("Victim Co")
        response = self.client.post(reverse("accounts:signup_company"), {
            "email": "eve@example.com", "password": PASSWORD, "company_name": "Eve LLC",
            "organization": other.pk, **PRIVILEGED,
        })
        self.assertRedirects(response, reverse("core:overview"), fetch_redirect_response=False)
        user = get_user_model().objects.get(email="eve@example.com")
        self.assertEqual(user.account_type, AccountType.COMPANY)
        self.assertFalse(user.is_staff or user.is_superuser)
        self.assertNotEqual(user.username, "root")
        membership = Membership.objects.get(user=user)
        self.assertEqual((membership.role, membership.organization.name), (Role.OWNER, "Eve LLC"))
        self.assertEqual(membership.organization.plan_code, "free")
        self.assertFalse(Membership.objects.filter(user=user, organization=other).exists())

    def test_paid_plan_starts_free_with_finish_upgrade(self):
        self.client.get(reverse("accounts:signup"), {"plan": "essential", "path": "company"})
        self.client.post(reverse("accounts:signup_company"),
                         {"email": "p@example.com", "password": PASSWORD, "company_name": "P", "plan": "essential"})
        self.assertEqual(Organization.objects.get(name="P").plan_code, "free")
        self.assertContains(self.client.get(reverse("core:overview")), 'data-action="upgrade"')

    def test_weak_password_is_refused(self):
        response = self.client.post(reverse("accounts:signup_company"),
                                    {"email": "w@example.com", "password": "123", "company_name": "W"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("password", response.context["form"].errors)

    def test_rate_limited_after_ten_attempts_per_hour(self):
        for _ in range(10):
            self.client.post(reverse("accounts:signup_company"), {"email": "bad"})
        response = self.client.post(reverse("accounts:signup_company"),
                                    {"email": "late@example.com", "password": PASSWORD, "company_name": "L"})
        self.assertEqual(response.status_code, 429)
        self.assertFalse(get_user_model().objects.filter(email="late@example.com").exists())

    def test_forms_use_csrf(self):
        from django.test import Client

        client = Client(enforce_csrf_checks=True)
        response = client.post(reverse("accounts:signup_company"),
                               {"email": "c@example.com", "password": PASSWORD, "company_name": "C"})
        self.assertEqual(response.status_code, 403)


@override_settings(LANGUAGE_CODE="en")
class ConsultantSignUpTests(TestCase):
    def setUp(self):
        cache.clear()

    @override_settings(HISN_FLAGS_ON=[])  # independent of a developer's local .env
    def test_consultant_gets_no_workspace(self):
        response = self.client.post(reverse("accounts:signup_consultant"), {
            "full_name": "Huda Al-Harbi", "email": "huda@example.com", "password": PASSWORD, **PRIVILEGED,
        })
        self.assertRedirects(response, reverse("consultants:home"))
        user = get_user_model().objects.get(email="huda@example.com")
        self.assertEqual(user.account_type, AccountType.CONSULTANT)
        self.assertEqual((user.first_name, user.last_name), ("Huda", "Al-Harbi"))
        self.assertFalse(user.is_staff or user.is_superuser)
        self.assertFalse(Membership.objects.filter(user=user).exists())
        self.assertContains(self.client.get(reverse("consultants:home")), "Complete your profile")

    def test_consultant_cannot_use_company_area_and_company_cannot_use_consultant_area(self):
        self.client.post(reverse("accounts:signup_consultant"),
                         {"full_name": "C", "email": "c@example.com", "password": PASSWORD})
        self.assertEqual(self.client.get(reverse("core:overview")).status_code, 403)
        self.assertEqual(self.client.get(reverse("organizations:create")).status_code, 403)
        organization, owner = make_workspace("Acme")
        self.client.force_login(owner)
        self.assertEqual(self.client.get(reverse("consultants:home")).status_code, 403)


@override_settings(CREDENTIALS_ENCRYPTION_KEY=None)
class RoutingTests(TestCase):
    """UX4: one sign-in page; each account type lands in its own area."""

    def setUp(self):
        cache.clear()

    def _login(self, identifier, next_url=None):
        data = {"username": identifier, "password": PASSWORD}
        url = reverse("accounts:login") + (f"?next={next_url}" if next_url else "")
        return self.client.post(url, data)

    def test_company_by_email_or_username(self):
        make_workspace("Acme")
        user = get_user_model().objects.get(memberships__organization__name="Acme")
        for identifier in (user.email.upper(), user.username):
            with self.subTest(identifier=identifier):
                self.client.logout()
                response = self._login(identifier)
                self.assertRedirects(response, reverse("core:overview"), fetch_redirect_response=False)

    def test_consultant_lands_on_consultant_home(self):
        user = make_user("expert")
        user.account_type = AccountType.CONSULTANT
        user.save()
        self.assertRedirects(self._login("expert@example.com"), reverse("consultants:home"))

    def test_staff_go_to_2fa(self):
        from staff.tests.helpers import TEST_KEY, make_staff

        with self.settings(CREDENTIALS_ENCRYPTION_KEY=TEST_KEY):
            make_staff("enrolled", {"moderation": "agent"})
            make_staff("fresh", {"moderation": "agent"}, enrol=False)
            response = self._login("enrolled@example.com")
            self.assertEqual(response["Location"], reverse("staff:dashboard"))
            self.assertTrue(self.client.get(response["Location"])["Location"].startswith(reverse("staff:totp_verify")))
            self.client.logout()
            response = self._login("fresh@example.com")
            self.assertRedirects(self.client.get(response["Location"]), reverse("staff:totp_setup"),
                                 fetch_redirect_response=False)

    def test_next_is_kept_only_inside_the_account_area(self):
        organization, owner = make_workspace("Acme")
        cases = [
            ("/app/findings/", "/app/findings/"),
            ("/staff/", reverse("core:overview")),
            ("/consultant/", reverse("core:overview")),
            ("https://evil.example/app/", reverse("core:overview")),
            ("//evil.example/app/", reverse("core:overview")),
        ]
        for target, expected in cases:
            with self.subTest(target=target):
                self.client.logout()
                response = self._login(owner.email, target)
                self.assertEqual(response["Location"], expected)

    def test_staff_cannot_be_sent_into_the_company_area(self):
        from staff.tests.helpers import TEST_KEY, make_staff

        with self.settings(CREDENTIALS_ENCRYPTION_KEY=TEST_KEY):
            make_staff("agent", {"moderation": "agent"})
            response = self._login("agent@example.com", "/app/")
        self.assertEqual(response["Location"], reverse("staff:dashboard"))

    def test_after_login_routes_signed_in_users(self):
        organization, owner = make_workspace("Acme")
        self.client.force_login(owner)
        self.assertRedirects(self.client.get(reverse("accounts:after_login")), reverse("core:overview"),
                             fetch_redirect_response=False)

    def test_unknown_email_fails_like_a_wrong_password(self):
        response = self._login("nobody@example.com")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].non_field_errors())
