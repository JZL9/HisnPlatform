import csv
import io
from unittest.mock import patch

from django.core import mail
from django.core.exceptions import ValidationError
from django.test import override_settings
from django.urls import reverse

from billing.moyasar import MoyasarError
from staff.models import StaffAuditEvent
from staff.tests.helpers import TEST_KEY, make_staff, sign_in

from . import payouts, refund_adapter
from .models import Payout, PayoutAccount, Ticket
from .tests import TicketTests


def test_iban(account_digits="0000000000001234567890"[:18], bank="80"):
    """Build a Saudi-format IBAN with correct check digits. Not a real account."""
    body = bank + account_digits
    numeric = int(body + "281000")  # S=28, A=10, check digits 00
    return f"SA{98 - numeric % 97:02d}{body}"


@override_settings(CREDENTIALS_ENCRYPTION_KEY=TEST_KEY)
class PayoutTests(TicketTests):
    def closed_ticket(self):
        ticket = self.paid_ticket()
        self.act(ticket, self.consultant, "resolve")
        self.act(ticket, self.owner, "confirm")
        self.assertEqual(ticket.status, Ticket.Status.CLOSED)
        return ticket

    def test_iban_validation(self):
        iban = test_iban()
        self.assertEqual(payouts.normalize_iban(f" {iban[:4].lower()} {iban[4:]} "), iban)
        for bad in ("", "GB" + iban[2:], iban[:-1], iban[:-1] + str((int(iban[-1]) + 1) % 10)):
            with self.assertRaises(ValidationError):
                payouts.normalize_iban(bad)

    def test_consultant_saves_bank_details_encrypted(self):
        iban = test_iban()
        self.client.force_login(self.consultant)
        url = reverse("consultants:payouts")
        self.assertEqual(self.client.post(url, {"holder_name": "A", "bank_name": "B", "iban": "SA00"}).status_code, 400)
        self.assertEqual(self.client.post(url, {"holder_name": "Expert", "bank_name": "Bank",
                                                "iban": iban}).status_code, 302)
        account = PayoutAccount.objects.get(user=self.consultant)
        self.assertNotIn(iban, account.encrypted_iban)
        self.assertEqual((account.iban(), account.iban_last4), (iban, iban[-4:]))
        page = self.client.get(url).content.decode()
        self.assertIn(iban[-4:], page)
        self.assertNotIn(iban, page)
        self.client.force_login(self.owner)
        self.assertNotEqual(self.client.get(url).status_code, 200)

    def test_admin_exports_and_marks_paid(self):
        iban = test_iban()
        first, second = self.closed_ticket(), self.closed_ticket()
        payouts.save_account(self.consultant, "=Expert", "Bank", iban)
        agent = make_staff("payout-agent", {"customer_service": "lead"}, enrol=False)
        admin = make_staff("payout-admin", {"platform_admin": "lead"}, enrol=False)
        sign_in(self.client, agent)
        self.assertEqual(self.client.get(reverse("staff:payouts")).status_code, 403)
        self.assertEqual(self.client.post(reverse("staff:payouts_export")).status_code, 403)
        sign_in(self.client, admin)
        page = self.client.get(reverse("staff:payouts")).content.decode()
        self.assertIn("340.00", page)
        self.assertNotIn(iban, page)
        self.assertEqual(self.client.get(reverse("staff:payouts_export")).status_code, 405)
        response = self.client.post(reverse("staff:payouts_export"))
        self.assertEqual(response["Cache-Control"], "no-store")
        rows = list(csv.reader(io.StringIO(response.content.decode())))
        self.assertEqual(rows[1], ["'=Expert", "Bank", iban, "340.00", "2"])
        self.assertTrue(StaffAuditEvent.objects.filter(action="marketplace.payouts.exported", actor=admin).exists())
        self.client.post(reverse("staff:payouts"), {"consultant": self.consultant.pk, "bank_reference": ""})
        self.assertEqual(Payout.objects.filter(status=Payout.Status.PAID).count(), 0)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("staff:payouts"), {"consultant": self.consultant.pk, "bank_reference": "TRX-42"})
        for ticket in (first, second):
            ticket.payout.refresh_from_db()
            self.assertEqual((ticket.payout.status, ticket.payout.bank_reference, ticket.payout.paid_by),
                             (Payout.Status.PAID, "TRX-42", admin))
        self.assertIn("340.00", mail.outbox[-1].body)
        self.assertEqual(payouts.mark_paid(admin, self.consultant.pk, "TRX-43"), 0)
        self.assertEqual(payouts.owed_by_consultant(), [])


class RefundAdapterTests(TicketTests):
    def setUp(self):
        pass

    def test_without_moyasar_keys_refund_is_recorded_only(self):
        with patch("billing.moyasar.is_configured", return_value=False), patch("billing.moyasar._request") as request:
            self.assertEqual(refund_adapter.refund_payment("pay_1", 500), "mocked")
            request.assert_not_called()

    def test_real_refund_and_mismatch(self):
        with patch("billing.moyasar.is_configured", return_value=True), \
                patch("billing.moyasar._request", return_value={"id": "pay_1", "refunded": 500}) as request:
            self.assertEqual(refund_adapter.refund_payment("pay_1", 500), "refunded")
            request.assert_called_once_with("POST", "/payments/pay_1/refund", json={"amount": 500})
        with patch("billing.moyasar.is_configured", return_value=True), \
                patch("billing.moyasar._request", return_value={"id": "pay_1", "refunded": 100}):
            with self.assertRaises(MoyasarError):
                refund_adapter.refund_payment("pay_1", 500)


for _name in [n for n in dir(TicketTests) if n.startswith("test_")]:
    setattr(PayoutTests, _name, None)
    setattr(RefundAdapterTests, _name, None)
