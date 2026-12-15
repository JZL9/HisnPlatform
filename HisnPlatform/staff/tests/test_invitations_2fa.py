from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import AccountType
from core.testing import PASSWORD, make_user
from staff import services
from staff.models import RecoveryCode, StaffAuditEvent, StaffInvitation, StaffTOTPDevice, hash_token

from .helpers import TEST_KEY, current_code, make_staff, sign_in


@override_settings(CREDENTIALS_ENCRYPTION_KEY=TEST_KEY)
class InvitationTests(TestCase):
    """ST1, F0-AT2."""

    def setUp(self):
        self.admin = make_staff("boss", {"platform_admin": "lead"})

    def test_admin_invites_and_only_hash_is_stored(self):
        invitation, raw = services.invite_staff(self.admin, "Agent@Example.com", "moderation", "agent")
        self.assertEqual(invitation.email, "agent@example.com")
        self.assertEqual(invitation.token_hash, hash_token(raw))
        self.assertFalse(StaffInvitation.objects.filter(token_hash=raw).exists())
        self.assertTrue(StaffAuditEvent.objects.filter(action="staff.invited").exists())

    def test_accept_fixes_group_and_level_and_account_type(self):
        _inv, raw = services.invite_staff(self.admin, "lead@example.com", "customer_service", "lead")
        response = self.client.post(reverse("staff:accept", args=[raw]), {
            "display_name": "Lina", "password": PASSWORD,
            # Anything a visitor adds is ignored: group and level come from the invitation.
            "group": "platform_admin", "level": "lead", "account_type": "company", "is_superuser": "on",
        })
        self.assertRedirects(response, reverse("staff:totp_setup"), fetch_redirect_response=False)
        user = get_user_model().objects.get(email="lead@example.com")
        self.assertEqual(user.account_type, AccountType.STAFF)
        self.assertFalse(user.is_staff or user.is_superuser)
        memberships = {(m.group.name, m.level) for m in user.staff_profile.memberships.all()}
        self.assertEqual(memberships, {("customer_service", "lead")})
        self.assertEqual(set(user.groups.values_list("name", flat=True)), {"customer_service"})

    def test_used_revoked_or_expired_tokens_are_refused(self):
        _inv, used = services.invite_staff(self.admin, "a@example.com", "moderation", "agent")
        services.accept_invitation(used, PASSWORD, "A")
        inv, revoked = services.invite_staff(self.admin, "b@example.com", "moderation", "agent")
        services.revoke_invitation(self.admin, inv)
        inv, expired = services.invite_staff(self.admin, "c@example.com", "moderation", "agent")
        StaffInvitation.objects.filter(pk=inv.pk).update(expires_at=inv.created_at)
        for raw in (used, revoked, expired, "made-up-token"):
            with self.subTest(raw=raw[:6]):
                self.assertEqual(self.client.get(reverse("staff:accept", args=[raw])).status_code, 404)
                with self.assertRaises(services.StaffError):
                    services.accept_invitation(raw, PASSWORD, "X")

    def test_customer_email_cannot_become_staff(self):
        make_user("customer")
        with self.assertRaises(services.StaffError):
            services.invite_staff(self.admin, "customer@example.com", "moderation", "agent")

    def test_non_admin_cannot_invite(self):
        lead = make_staff("lead", {"moderation": "lead"})
        sign_in(self.client, lead)
        self.assertEqual(self.client.get(reverse("staff:admin_staff")).status_code, 403)
        with self.assertRaises(services.PermissionDenied):
            services.invite_staff(lead, "x@example.com", "moderation", "agent")

    def test_invite_view_sends_email(self):
        sign_in(self.client, self.admin)
        response = self.client.post(reverse("staff:admin_staff"),
                                    {"email": "new@example.com", "group": "moderation", "level": "agent"})
        self.assertRedirects(response, reverse("staff:admin_staff"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/staff/join/", mail.outbox[0].body)

    def test_create_platform_admin_command(self):
        out = StringIO()
        call_command("create_platform_admin", "--email", "first@example.com", stdout=out)
        self.assertIn("/staff/join/", out.getvalue())
        self.assertEqual(StaffInvitation.objects.get(email="first@example.com").group.name, "platform_admin")


@override_settings(CREDENTIALS_ENCRYPTION_KEY=TEST_KEY)
class TwoFactorTests(TestCase):
    """ST1: 2FA before any staff page; codes work once; recovery codes; rate limit."""

    def setUp(self):
        cache.clear()

    def test_unenrolled_staff_are_sent_to_setup_from_every_page(self):
        user = make_staff("fresh", {"moderation": "agent"}, enrol=False)
        sign_in(self.client, user, verified=False)
        for name, args in [("staff:dashboard", []), ("staff:queue_list", ["moderation"]),
                           ("staff:admin_audit", [])]:
            with self.subTest(name=name):
                self.assertRedirects(self.client.get(reverse(name, args=args)), reverse("staff:totp_setup"),
                                     fetch_redirect_response=False)

    def test_enrolment_stores_encrypted_secret_and_returns_recovery_codes(self):
        user = make_staff("fresh", {"moderation": "agent"}, enrol=False)
        sign_in(self.client, user, verified=False)
        response = self.client.get(reverse("staff:totp_setup"))
        self.assertContains(response, "<svg")
        device = StaffTOTPDevice.objects.get(user=user)
        self.assertNotIn(device.bin_key.hex(), device.encrypted_key)
        response = self.client.post(reverse("staff:totp_setup"), {"token": current_code(user)})
        self.assertEqual(len(response.context["codes"]), 10)
        self.assertEqual(RecoveryCode.objects.filter(user=user).count(), 10)
        self.assertEqual(self.client.get(reverse("staff:dashboard")).status_code, 200)

    def test_enrolled_staff_must_verify_each_session(self):
        user = make_staff("agent", {"moderation": "agent"})
        sign_in(self.client, user, verified=False)
        response = self.client.get(reverse("staff:dashboard"))
        self.assertTrue(response["Location"].startswith(reverse("staff:totp_verify")))
        response = self.client.post(reverse("staff:totp_verify"), {"token": current_code(user), "next": "/staff/"})
        self.assertRedirects(response, reverse("staff:dashboard"))

    def test_code_works_only_once(self):
        user = make_staff("agent", {"moderation": "agent"})
        device = services.confirmed_device(user)
        code = current_code(user)
        self.assertTrue(device.verify_token(code))
        self.assertFalse(device.verify_token(code))

    def test_non_ascii_digits_rejected(self):
        user = make_staff("agent", {"moderation": "agent"})
        self.assertFalse(services.confirmed_device(user).verify_token("١٢٣٤٥٦"))

    def test_recovery_code_works_once(self):
        user = make_staff("agent", {"moderation": "agent"})
        codes = services.regenerate_recovery_codes(user)
        self.assertTrue(services.use_recovery_code(user, codes[0].lower()))
        self.assertFalse(services.use_recovery_code(user, codes[0]))

    def test_rate_limit_after_five_failures(self):
        user = make_staff("agent", {"moderation": "agent"})
        sign_in(self.client, user, verified=False)
        with mock.patch.object(StaffTOTPDevice, "verify_token", return_value=False):
            for _ in range(5):
                self.client.post(reverse("staff:totp_verify"), {"token": "000000"})
            response = self.client.post(reverse("staff:totp_verify"), {"token": "000000"})
        self.assertEqual(response.status_code, 429)

    def test_unsafe_next_is_ignored(self):
        user = make_staff("agent", {"moderation": "agent"})
        sign_in(self.client, user, verified=False)
        for target in ("https://evil.example/staff/", "/app/", "//evil.example"):
            with self.subTest(target=target):
                sign_in(self.client, user, verified=False)
                response = self.client.post(reverse("staff:totp_verify"),
                                            {"token": current_code(user), "next": target})
                self.assertEqual(response.status_code, 302)
                self.assertEqual(response["Location"], reverse("staff:dashboard"))
                StaffTOTPDevice.objects.filter(user=user).update(last_t=-1)

    @override_settings(CREDENTIALS_ENCRYPTION_KEY="")
    def test_enrolment_refused_without_encryption_key(self):
        user = make_staff("fresh", {"moderation": "agent"}, enrol=False)
        with self.assertRaises(Exception):
            services.start_enrolment(user)
