import csv
import io
from datetime import timedelta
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
        self.assertEqual(self.client.post(url, {"holder_name": "Expert", "bank_name": "Bank", "iban": iban,
                                                "mobile": "123", "city": "Riyadh"}).status_code, 400)
        self.assertEqual(self.client.post(url, {"holder_name": "Expert", "bank_name": "Bank", "iban": iban,
                                                "mobile": "+966 50 123 4567", "city": "Riyadh"}).status_code, 302)
        account = PayoutAccount.objects.get(user=self.consultant)
        self.assertNotIn(iban, account.encrypted_iban)
        self.assertEqual((account.iban(), account.iban_last4, account.mobile), (iban, iban[-4:], "0501234567"))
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
        self.assertIn("320.00", page)
        self.assertNotIn(iban, page)
        self.assertEqual(self.client.get(reverse("staff:payouts_export")).status_code, 405)
        response = self.client.post(reverse("staff:payouts_export"))
        self.assertEqual(response["Cache-Control"], "no-store")
        rows = list(csv.reader(io.StringIO(response.content.decode())))
        self.assertEqual(rows[1], ["'=Expert", "Bank", iban, "320.00", "2"])
        self.assertTrue(StaffAuditEvent.objects.filter(action="marketplace.payouts.exported", actor=admin).exists())
        self.client.post(reverse("staff:payouts"), {"consultant": self.consultant.pk, "bank_reference": ""})
        self.assertEqual(Payout.objects.filter(status=Payout.Status.PAID).count(), 0)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("staff:payouts"), {"consultant": self.consultant.pk, "bank_reference": "TRX-42"})
        for ticket in (first, second):
            ticket.payout.refresh_from_db()
            self.assertEqual((ticket.payout.status, ticket.payout.bank_reference, ticket.payout.paid_by),
                             (Payout.Status.PAID, "TRX-42", admin))
        self.assertIn("320.00", mail.outbox[-1].body)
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


PAYOUT_SETTINGS = dict(MOYASAR_SECRET_KEY="sk_test_placeholder", MOYASAR_PAYOUT_SOURCE_ID="src-uuid",
                       MOYASAR_PAYOUT_PURPOSE="government_dues", JOBS_RUN_INLINE=False)


@override_settings(CREDENTIALS_ENCRYPTION_KEY=TEST_KEY, **PAYOUT_SETTINGS)
class AutomaticPayoutTests(PayoutTests):
    def setUp(self):
        super().setUp()
        self.iban = test_iban()
        payouts.save_account(self.consultant, "Expert Name", "Al Rajhi", self.iban, "0501234567", "Riyadh")

    def run_jobs(self, kind):
        from core.jobs import run_job
        from core.models import Job

        for job in Job.objects.filter(kind=kind, status=Job.Status.QUEUED).order_by("pk"):
            run_job(job.pk)

    def close_with(self, response):
        with self.captureOnCommitCallbacks(execute=True):
            ticket = self.closed_ticket()
        with patch("billing.moyasar._request", **response) as request:
            self.run_jobs("consultant_payout_send")
        ticket.payout.refresh_from_db()
        return ticket.payout, request

    def test_fee_is_twenty_percent_and_the_rest_is_sent_automatically(self):
        def answer(method, path, json=None):
            return {"id": json["given_id"], "status": "paid", "sequence_number": "1234567890123456", "channel": "internal"}

        with self.captureOnCommitCallbacks(execute=True):
            payout, request = self.close_with({"side_effect": answer})
        self.assertEqual((payout.gross_halalas, payout.commission_halalas, payout.net_halalas), (20_000, 4_000, 16_000))
        method, path = request.call_args.args[:2]
        body = request.call_args.kwargs["json"]
        self.assertEqual((method, path), ("POST", "/payouts"))
        self.assertEqual((body["amount"], body["source_id"], body["purpose"], body["given_id"]),
                         (16_000, "src-uuid", "government_dues", str(payout.transfer_id)))
        self.assertEqual(body["destination"], {"type": "bank", "iban": self.iban, "name": "Expert Name",
                                               "mobile": "0501234567", "country": "SA", "city": "Riyadh"})
        self.assertEqual((payout.status, payout.bank_reference, payout.paid_by), (Payout.Status.PAID, "1234567890123456", None))
        self.assertIn("160.00", mail.outbox[-1].body)

    def test_in_flight_payout_is_checked_until_paid(self):
        payout, _request = self.close_with({"side_effect": lambda m, p, json=None: {"id": json["given_id"], "status": "initiated"}})
        self.assertEqual((payout.status, payout.transfer_status), (Payout.Status.SENDING, "initiated"))
        self.assertEqual(payouts.mark_paid(make_staff("adm", {"platform_admin": "lead"}, enrol=False),
                                           self.consultant.pk, "X"), 0)  # Never paid twice by hand.
        from core.models import Job

        Job.objects.filter(kind="consultant_payout_check").update(run_after=Job.objects.first().created_at)
        with patch("billing.moyasar._request", return_value={"id": str(payout.transfer_id), "status": "paid",
                                                               "sequence_number": "SEQ"}) as request:
            self.run_jobs("consultant_payout_check")
        request.assert_called_once_with("GET", f"/payout/{payout.transfer_id}")
        payout.refresh_from_db()
        self.assertEqual(payout.status, Payout.Status.PAID)

    def test_manual_payment_cannot_claim_a_payout_during_the_provider_request(self):
        admin = make_staff("in-flight-payout-admin", {"platform_admin": "lead"}, enrol=False)

        def answer(method, path, json=None):
            self.assertEqual(payouts.mark_paid(admin, self.consultant.pk, "MANUAL"), 0)
            self.assertEqual(len(list(csv.reader(io.StringIO(payouts.export_csv(admin))))), 1)
            return {"id": json["given_id"], "status": "paid", "sequence_number": "AUTOMATIC"}

        payout, request = self.close_with({"side_effect": answer})
        request.assert_called_once()
        self.assertEqual((payout.status, payout.bank_reference), (Payout.Status.PAID, "AUTOMATIC"))

    def test_export_reserves_payout_for_manual_payment(self):
        admin = make_staff("export-payout-admin", {"platform_admin": "lead"}, enrol=False)
        with self.captureOnCommitCallbacks(execute=True):
            ticket = self.closed_ticket()
        self.assertIn(self.iban, payouts.export_csv(admin))
        with patch("billing.moyasar._request") as request:
            self.run_jobs("consultant_payout_send")
        request.assert_not_called()
        ticket.payout.refresh_from_db()
        self.assertIsNotNone(ticket.payout.manual_exported_at)
        self.assertEqual(payouts.mark_paid(admin, self.consultant.pk, "MANUAL"), 1)

    def test_uncertain_transfer_is_held_until_provider_confirms_failure(self):
        admin = make_staff("uncertain-payout-admin", {"platform_admin": "lead"}, enrol=False)
        payout, _request = self.close_with({"side_effect": MoyasarError("unreachable", retryable=True)})
        self.assertEqual(payout.status, Payout.Status.SENDING)
        self.assertEqual(payouts.mark_paid(admin, self.consultant.pk, "MANUAL"), 0)

        with patch("billing.moyasar._request", side_effect=MoyasarError("auth_failed")):
            self.run_jobs("consultant_payout_send")
        payout.refresh_from_db()
        self.assertEqual(payout.status, Payout.Status.SENDING)
        with patch("billing.moyasar._request", return_value={
            "id": str(payout.transfer_id), "status": "failed", "failure_reason": "invalid_iban",
        }):
            self.run_jobs("consultant_payout_check")
        payout.refresh_from_db()
        self.assertEqual((payout.status, payout.transfer_id), (Payout.Status.OWED, None))
        self.assertEqual(payouts.mark_paid(admin, self.consultant.pk, "MANUAL"), 1)

    def queued(self, kind):
        from core.models import Job

        return list(Job.objects.filter(kind=kind, status=Job.Status.QUEUED).order_by("pk"))

    def test_transfer_moyasar_never_received_is_sent_again_with_the_same_id(self):
        payout, _request = self.close_with({"side_effect": MoyasarError("unreachable", retryable=True)})
        with patch("billing.moyasar._request", side_effect=MoyasarError("rejected")):
            self.run_jobs("consultant_payout_send")  # On a retry, a rejection may only mean the id was used.
        with patch("billing.moyasar._request", side_effect=MoyasarError("not_found")):
            self.run_jobs("consultant_payout_check")
        payout.refresh_from_db()
        self.assertEqual(payout.status, Payout.Status.SENDING)
        self.assertEqual([job.payload for job in self.queued("consultant_payout_send")],
                         [{"payout": payout.pk, "resend": True}])

        with patch("billing.moyasar._request", side_effect=lambda m, p, json=None: {
                "id": json["given_id"], "status": "paid", "sequence_number": "RESENT"}) as request:
            self.run_jobs("consultant_payout_send")
        self.assertEqual(request.call_args.kwargs["json"]["given_id"], str(payout.transfer_id))
        payout.refresh_from_db()
        self.assertEqual((payout.status, payout.bank_reference), (Payout.Status.PAID, "RESENT"))

    def test_transfer_still_missing_after_sending_again_goes_back_to_staff(self):
        admin = make_staff("missing-payout-admin", {"platform_admin": "lead"}, enrol=False)
        payout, _request = self.close_with({"side_effect": MoyasarError("unreachable", retryable=True)})
        for kind, code in (("consultant_payout_send", "rejected"), ("consultant_payout_check", "not_found"),
                           ("consultant_payout_send", "rejected"), ("consultant_payout_check", "not_found")):
            payout.refresh_from_db()
            self.assertEqual(payout.status, Payout.Status.SENDING)
            self.assertEqual(payouts.mark_paid(admin, self.consultant.pk, "MANUAL"), 0)
            with patch("billing.moyasar._request", side_effect=MoyasarError(code)):
                self.run_jobs(kind)
        payout.refresh_from_db()
        self.assertEqual((payout.status, payout.transfer_id, payout.transfer_error),
                         (Payout.Status.OWED, None, "not_created"))
        self.assertEqual((self.queued("consultant_payout_send"), self.queued("consultant_payout_check")), ([], []))
        self.assertEqual(payouts.mark_paid(admin, self.consultant.pk, "MANUAL"), 1)

    @patch("tickets.payout_jobs.CHECK_FAILURE_LIMIT", 3)
    def test_unconfirmed_transfer_is_held_until_staff_ask_again(self):
        from django.utils import timezone

        payout, _request = self.close_with({"side_effect": lambda m, p, json=None: {
            "id": json["given_id"], "status": "initiated"}})
        # Moyasar already confirmed this transfer, so a later 404 is a failed check, not proof it never existed.
        with patch("billing.moyasar._request", side_effect=MoyasarError("not_found")):
            self.run_jobs("consultant_payout_check")
        [retry] = self.queued("consultant_payout_check")
        self.assertEqual(retry.payload["failures"], 1)
        self.assertGreater(retry.run_after, timezone.now() + timedelta(minutes=9))
        self.assertEqual(self.queued("consultant_payout_send"), [])
        for error in (MoyasarError("unreachable", retryable=True), MoyasarError("auth_failed")):
            with patch("billing.moyasar._request", side_effect=error):
                self.run_jobs("consultant_payout_check")
        payout.refresh_from_db()
        self.assertEqual((payout.status, payout.transfer_error), (Payout.Status.SENDING, "auth_failed"))
        self.assertEqual(self.queued("consultant_payout_check"), [])

        admin = make_staff("held-payout-admin", {"platform_admin": "lead"}, enrol=False)
        sign_in(self.client, admin)
        self.assertContains(self.client.get(reverse("staff:payouts")), "data-transfer-held")
        self.client.post(reverse("staff:payouts"), {"recheck": payout.pk})
        payout.refresh_from_db()
        self.assertEqual(payout.transfer_error, "")
        self.assertTrue(StaffAuditEvent.objects.filter(action="marketplace.payout.recheck", actor=admin).exists())
        self.assertEqual(len(self.queued("consultant_payout_check")), 1)
        with patch("billing.moyasar._request", return_value={
                "id": str(payout.transfer_id), "status": "paid", "sequence_number": "LATE"}):
            self.run_jobs("consultant_payout_check")
        payout.refresh_from_db()
        self.assertEqual((payout.status, payout.bank_reference), (Payout.Status.PAID, "LATE"))

    def test_retry_without_payout_settings_still_checks_the_transfer(self):
        payout, _request = self.close_with({"side_effect": MoyasarError("unreachable", retryable=True)})
        with override_settings(MOYASAR_PAYOUT_SOURCE_ID=""), patch("billing.moyasar._request") as request:
            self.run_jobs("consultant_payout_send")
            self.run_jobs("consultant_payout_check")
        request.assert_not_called()
        payout.refresh_from_db()
        self.assertEqual(payout.status, Payout.Status.SENDING)
        [retry] = self.queued("consultant_payout_check")
        self.assertEqual(retry.payload["failures"], 1)

    def test_failure_returns_the_payout_to_the_staff_page(self):
        payout, _request = self.close_with({"side_effect": lambda m, p, json=None: {
            "id": json["given_id"], "status": "failed", "failure_reason": "invalid_iban"}})
        self.assertEqual((payout.status, payout.transfer_id, payout.transfer_error), (Payout.Status.OWED, None, "invalid_iban"))
        admin = make_staff("payout-admin2", {"platform_admin": "lead"}, enrol=False)
        sign_in(self.client, admin)
        self.assertContains(self.client.get(reverse("staff:payouts")), "data-transfer-error")

    def test_rejected_request_goes_back_and_retryable_errors_retry_with_the_same_id(self):
        payout, _request = self.close_with({"side_effect": MoyasarError("rejected")})
        self.assertEqual((payout.status, payout.transfer_error), (Payout.Status.OWED, "rejected: rejected"))
        payout2, _request = self.close_with({"side_effect": MoyasarError("unreachable", retryable=True)})
        first_id = payout2.transfer_id
        self.assertIsNotNone(first_id)
        from core.models import Job

        Job.objects.filter(kind="consultant_payout_send", status=Job.Status.QUEUED).update(run_after=payout2.created_at)
        with patch("billing.moyasar._request", side_effect=lambda m, p, json=None: {"id": json["given_id"], "status": "paid"}) as request:
            self.run_jobs("consultant_payout_send")
        self.assertEqual(request.call_args.kwargs["json"]["given_id"], str(first_id))

    @override_settings(MOYASAR_PAYOUT_SOURCE_ID="")
    def test_without_moyasar_payouts_nothing_is_sent(self):
        from core.models import Job

        with self.captureOnCommitCallbacks(execute=True):
            ticket = self.closed_ticket()
        self.assertFalse(Job.objects.filter(kind="consultant_payout_send").exists())
        self.assertEqual(ticket.payout.status, Payout.Status.OWED)


for _name in [n for n in dir(PayoutTests) if n.startswith("test_") and not hasattr(TicketTests, n)]:
    setattr(AutomaticPayoutTests, _name, None)
