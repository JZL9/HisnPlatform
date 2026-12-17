import time
from unittest import mock

from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import translation
from django_otp.oath import totp

from accounts import two_factor
from integrations.crypto import generate_key
from core.testing import PASSWORD, make_workspace
from staff.models import RecoveryCode, StaffTOTPDevice
from staff.tests.helpers import TEST_KEY


def code_for(user):
    device = StaffTOTPDevice.objects.filter(user=user).first()
    return f"{totp(device.bin_key):06d}"


def advance_step(user):
    """A code works once per time step; let the next one be accepted in the same test."""
    StaffTOTPDevice.objects.filter(user=user).update(last_t=-1, throttling_failure_count=0,
                                                     throttling_failure_timestamp=None)


@override_settings(CREDENTIALS_ENCRYPTION_KEY=TEST_KEY)
class TwoStepSignInTests(TestCase):
    def setUp(self):
        cache.clear()
        self.organization, self.owner = make_workspace("Nakheel")

    def turn_on(self):
        self.client.force_login(self.owner)
        self.client.get(reverse("accounts:two_factor_setup"))
        response = self.client.post(reverse("accounts:two_factor_setup"), {"code": code_for(self.owner)})
        self.client.logout()
        advance_step(self.owner)
        return response

    def sign_in_with_password(self):
        return self.client.post(reverse("accounts:login"), {"username": self.owner.username, "password": PASSWORD})

    def test_setup_shows_a_qr_code_and_confirms_with_a_first_code(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("accounts:two_factor_setup"))
        self.assertContains(response, "<svg")
        self.assertFalse(two_factor.is_on(self.owner))
        response = self.client.post(reverse("accounts:two_factor_setup"), {"code": code_for(self.owner)})
        self.assertTrue(two_factor.is_on(self.owner))
        self.assertEqual(len(response.context["codes"]), 10)
        self.assertEqual(RecoveryCode.objects.filter(user=self.owner).count(), 10)
        self.assertEqual(len(mail.outbox), 1)

    def test_a_wrong_first_code_does_not_turn_it_on(self):
        self.client.force_login(self.owner)
        self.client.get(reverse("accounts:two_factor_setup"))
        self.client.post(reverse("accounts:two_factor_setup"), {"code": "000000"})
        self.assertFalse(two_factor.is_on(self.owner))

    def test_password_alone_does_not_sign_in_once_it_is_on(self):
        self.turn_on()
        response = self.sign_in_with_password()
        self.assertRedirects(response, reverse("accounts:login_verify"), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(self.client.get(reverse("core:overview")).status_code, 302)

    def test_the_code_completes_sign_in(self):
        self.turn_on()
        self.sign_in_with_password()
        response = self.client.post(reverse("accounts:login_verify"), {"code": code_for(self.owner)})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.owner.pk)
        self.assertNotIn(two_factor.PENDING, self.client.session)

    def test_a_recovery_code_works_once(self):
        codes = self.turn_on().context["codes"]
        self.sign_in_with_password()
        self.client.post(reverse("accounts:login_verify"), {"code": codes[0].lower()})
        self.assertIn("_auth_user_id", self.client.session)
        self.client.logout()
        self.sign_in_with_password()
        self.client.post(reverse("accounts:login_verify"), {"code": codes[0]})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_wrong_codes_are_limited(self):
        self.turn_on()
        self.sign_in_with_password()
        for _ in range(two_factor.VERIFY_LIMIT):
            self.client.post(reverse("accounts:login_verify"), {"code": "000000"})
        with mock.patch.object(two_factor, "check", return_value="totp") as check:
            response = self.client.post(reverse("accounts:login_verify"), {"code": code_for(self.owner)})
        self.assertEqual(response.status_code, 429)
        check.assert_not_called()
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_the_waiting_sign_in_expires(self):
        self.turn_on()
        self.sign_in_with_password()
        later = time.time() + two_factor.PENDING_SECONDS + 1
        with mock.patch("accounts.two_factor.time.time", return_value=later):
            response = self.client.post(reverse("accounts:login_verify"), {"code": code_for(self.owner)})
        self.assertRedirects(response, reverse("accounts:login"), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_the_step_page_without_a_password_sends_you_to_sign_in(self):
        response = self.client.get(reverse("accounts:login_verify"))
        self.assertRedirects(response, reverse("accounts:login"), fetch_redirect_response=False)

    def test_turning_it_off_needs_a_current_code(self):
        self.turn_on()
        self.client.force_login(self.owner)
        self.client.post(reverse("accounts:two_factor_off"), {"code": "000000"})
        self.assertTrue(two_factor.is_on(self.owner))
        advance_step(self.owner)  # a wrong code makes the device wait a moment before the next try
        self.client.post(reverse("accounts:two_factor_off"), {"code": code_for(self.owner)})
        self.assertFalse(two_factor.is_on(self.owner))
        self.assertFalse(RecoveryCode.objects.filter(user=self.owner).exists())
        self.assertEqual(len(mail.outbox), 2)

    def test_new_recovery_codes_replace_the_old_ones(self):
        old = self.turn_on().context["codes"]
        self.client.force_login(self.owner)
        response = self.client.post(reverse("accounts:two_factor_recovery_codes"), {"code": code_for(self.owner)})
        new = response.context["codes"]
        self.assertNotEqual(set(old), set(new))
        self.assertFalse(two_factor.check(self.owner, old[1]))

    def test_profile_offers_it_and_shows_its_state(self):
        self.client.force_login(self.owner)
        with translation.override("en"):
            response = self.client.get(reverse("accounts:profile"), HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(response, reverse("accounts:two_factor_setup"))
        self.turn_on()
        self.client.force_login(self.owner)
        response = self.client.get(reverse("accounts:profile"))
        self.assertContains(response, reverse("accounts:two_factor_off"))

    def test_shared_demo_accounts_cannot_turn_it_on(self):
        _demo, demo_owner = make_workspace("Demo", is_demo=True)
        self.client.force_login(demo_owner)
        response = self.client.get(reverse("accounts:two_factor_setup"))
        self.assertRedirects(response, reverse("accounts:profile"), fetch_redirect_response=False)
        self.assertFalse(StaffTOTPDevice.objects.filter(user=demo_owner).exists())


class TwoStepWithoutKeyTests(TestCase):
    @override_settings(CREDENTIALS_ENCRYPTION_KEY="")
    def test_setup_explains_it_is_not_available(self):
        _organization, owner = make_workspace("Nokey")
        self.client.force_login(owner)
        response = self.client.get(reverse("accounts:two_factor_setup"))
        self.assertRedirects(response, reverse("accounts:profile"), fetch_redirect_response=False)
        self.assertFalse(StaffTOTPDevice.objects.exists())


@override_settings(CREDENTIALS_ENCRYPTION_KEY=TEST_KEY)
class TwoStepKeyChangeTests(TestCase):
    """If the encryption key changes after people turn two-step on, sign-in must not crash or lock them out."""

    def setUp(self):
        cache.clear()
        self.organization, self.owner = make_workspace("Nakheel")
        self.client.force_login(self.owner)
        self.client.get(reverse("accounts:two_factor_setup"))
        self.codes = self.client.post(reverse("accounts:two_factor_setup"),
                                      {"code": code_for(self.owner)}).context["codes"]
        self.client.logout()

    def sign_in_with_password(self):
        self.client.post(reverse("accounts:login"), {"username": self.owner.username, "password": PASSWORD})

    def test_a_recovery_code_still_signs_in(self):
        with self.settings(CREDENTIALS_ENCRYPTION_KEY=generate_key()):
            self.sign_in_with_password()
            self.client.post(reverse("accounts:login_verify"), {"code": self.codes[0]})
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.owner.pk)

    def test_an_authenticator_code_gets_a_clear_message_not_a_crash(self):
        from django.conf import settings

        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
        with self.settings(CREDENTIALS_ENCRYPTION_KEY=generate_key()):
            self.sign_in_with_password()
            response = self.client.post(reverse("accounts:login_verify"), {"code": "123456"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "recovery codes")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_setup_replaces_a_pending_device_sealed_with_an_old_key(self):
        two_factor.turn_off(self.owner)
        self.client.force_login(self.owner)
        self.client.get(reverse("accounts:two_factor_setup"))
        with self.settings(CREDENTIALS_ENCRYPTION_KEY=generate_key()):
            response = self.client.get(reverse("accounts:two_factor_setup"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(StaffTOTPDevice.objects.filter(user=self.owner).count(), 1)
