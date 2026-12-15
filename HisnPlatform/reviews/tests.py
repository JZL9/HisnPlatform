from email.message import EmailMessage

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from core.testing import add_member, make_workspace, use_workspace
from reviews.analyzer import AnalysisRejected, analyze
from reviews.forms import redact
from reviews.models import ReviewCase

INVOICE = """From: "Gulf Supplies" <billing@gulf-supp1ies.example>
Reply-To: pay.gulf@gmail.com
Subject: Updated bank details

Please note our bank account has changed. Transfer today to our new IBAN SA44 2000 0001 2345 6789 1234.
"""


class AnalyzerTests(SimpleTestCase):
    def test_payment_change_from_lookalike_supplier_is_suspicious(self):
        analysis = analyze(text=INVOICE, vendor_domain="gulf-supplies.example", expected_account_suffix="5521")
        codes = {signal["code"] for signal in analysis.signals}
        self.assertEqual(analysis.verdict, "suspicious")
        self.assertTrue({"payment_change", "vendor_lookalike", "reply_to_mismatch", "account_suffix_mismatch"} <= codes)

    def test_arabic_payment_change_is_detected(self):
        text = "من: المحاسبة <accounts@supplier.example>\n\nنرجو تحويل المبلغ اليوم إلى حسابنا البنكي الجديد، عاجل."
        analysis = analyze(text=text)
        codes = {signal["code"] for signal in analysis.signals}
        self.assertIn("payment_change", codes)
        self.assertIn("urgency", codes)

    def test_plain_message_has_no_signals_but_lists_unknowns(self):
        analysis = analyze(text="Hello, the meeting moved to Sunday.")
        self.assertEqual(analysis.verdict, "no_signals")
        self.assertIn("no_headers", analysis.unknowns)

    def test_misleading_link_in_html_email(self):
        message = EmailMessage()
        message["From"] = "it@acme.example"
        message["Subject"] = "Password expiry"
        message.set_content("plain")
        message.add_alternative('<p><a href="https://login.evil.example/x">https://portal.acme.example</a></p>', subtype="html")
        analysis = analyze(eml_bytes=message.as_bytes())
        self.assertIn("misleading_link", {signal["code"] for signal in analysis.signals})

    def test_oversized_input_is_rejected(self):
        with self.assertRaises(AnalysisRejected):
            analyze(text="a" * (256 * 1024 + 1))

    def test_deeply_nested_email_is_rejected(self):
        body = "text"
        for depth in range(8):
            body = f'Content-Type: multipart/mixed; boundary="b{depth}"\n\n--b{depth}\n{body}\n--b{depth}--\n'
        raw = ("From: a@b.example\n" + body).encode()
        with self.assertRaises(AnalysisRejected) as raised:
            analyze(eml_bytes=raw)
        self.assertEqual(raised.exception.code, "too_nested")

    def test_garbage_bytes_do_not_crash(self):
        analysis = analyze(eml_bytes=b"\x00\xff\xfe garbage \r\n\r\n\x80\x81")
        self.assertIn(analysis.verdict, {"no_signals", "inconclusive", "suspicious"})

    def test_redaction_removes_contact_and_bank_details(self):
        cleaned = redact("Called +966 55 123 4567, emailed ali@x.example about SA44 2000 0001 2345 6789 1234")
        self.assertNotIn("ali@x.example", cleaned)
        self.assertNotIn("1234", cleaned)


class ReviewViewTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace("Acme")
        use_workspace(self.client, self.owner, self.organization)

    def test_original_text_is_not_stored(self):
        self.client.post(reverse("reviews:create"), {"kind": "invoice", "message_text": INVOICE,
                                                     "vendor_domain": "gulf-supplies.example", "confirm": "on"})
        case = ReviewCase.objects.get()
        stored = str([getattr(case, field.name) for field in ReviewCase._meta.fields])
        self.assertNotIn("SA44 2000", stored)
        self.assertNotIn("pay.gulf@gmail.com", stored)
        self.assertEqual(case.verdict, "suspicious")

    def test_monthly_quota_is_enforced(self):
        for _attempt in range(4):
            self.client.post(reverse("reviews:create"), {"kind": "email", "message_text": "Hello there", "confirm": "on"})
        self.assertEqual(ReviewCase.objects.count(), 3)

    def test_eml_upload_with_wrong_extension_is_refused(self):
        upload = SimpleUploadedFile("invoice.pdf", b"%PDF-1.7", content_type="application/pdf")
        self.client.post(reverse("reviews:create"), {"kind": "email", "eml_file": upload, "confirm": "on"})
        self.assertFalse(ReviewCase.objects.exists())

    def test_payment_change_cannot_close_without_independent_check(self):
        self.client.post(reverse("reviews:create"), {"kind": "invoice", "message_text": INVOICE, "confirm": "on"})
        case = ReviewCase.objects.get()
        self.client.post(reverse("reviews:decide", args=[case.pk]), {"decision": "close", "reason": "looks fine"})
        case.refresh_from_db()
        self.assertTrue(case.is_open)
        self.client.post(reverse("reviews:verify", args=[case.pk]), {"method": "known_phone", "outcome": "fraud", "note": ""})
        self.client.post(reverse("reviews:decide", args=[case.pk]), {"decision": "close", "reason": "confirmed fraud"})
        case.refresh_from_db()
        self.assertEqual(case.status, ReviewCase.Status.CLOSED)

    def test_viewer_cannot_create_reviews(self):
        viewer = add_member(self.organization, "viewer", "viewer")
        use_workspace(self.client, viewer, self.organization)
        self.assertEqual(self.client.get(reverse("reviews:create")).status_code, 403)
