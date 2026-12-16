"""Gmail provider tests with local signing and mocked HTTP."""
import base64
import json
from datetime import UTC, datetime
from unittest.mock import call, mock_open, patch

import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from django.test import SimpleTestCase, override_settings

from .models import Detection, MailConnection, Mode
from .providers import ProviderError
from .providers.google import ADMIN_URL, GMAIL, TOKEN_URL, GmailProvider, delegation_details

READ_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
WRITE_SCOPE = "https://www.googleapis.com/auth/gmail.modify"
ADMIN = "admin@example.com"
MAILBOX = "staff@example.com"
SERVICE_EMAIL = "hisn@example-project.iam.gserviceaccount.com"


def _response(data=None, status=200):
    response = requests.Response()
    response.status_code = status
    response._content = json.dumps(data).encode() if data is not None else b""
    return response


def _encode(text):
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def _decode(value):
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


@override_settings(GOOGLE_MAIL_READ_SERVICE_ACCOUNT_FILE="read.json",
                   GOOGLE_MAIL_WRITE_SERVICE_ACCOUNT_FILE="write.json")
class GmailProviderTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pem = cls.key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption()).decode()
        cls.key_json = json.dumps({"client_id": "123456789", "client_email": SERVICE_EMAIL, "private_key": pem})

    def setUp(self):
        self.provider = GmailProvider()
        self.connection = MailConnection(tenant=ADMIN, granted_access="read", covered_mailboxes=[MAILBOX])
        self.detection = Detection(mailbox=MAILBOX, message_id="msg")
        self.key_file = self.enterContext(patch("mailguard.providers.google.open", mock_open(read_data=self.key_json)))
        self.post = self.enterContext(patch("mailguard.providers.google.requests.post"))
        self.request = self.enterContext(patch("mailguard.providers.google.requests.request"))
        self.post.return_value = _response({"access_token": "test-token"})

    def _claims(self, request_call):
        self.assertEqual(request_call.args, (TOKEN_URL,))
        self.assertEqual(request_call.kwargs["timeout"], 15)
        data = request_call.kwargs["data"]
        self.assertEqual(data["grant_type"], "urn:ietf:params:oauth:grant-type:jwt-bearer")
        header, claims, signature = data["assertion"].split(".")
        self.assertEqual(json.loads(_decode(header))["alg"], "RS256")
        self.key.public_key().verify(_decode(signature), f"{header}.{claims}".encode(),
                                     padding.PKCS1v15(), hashes.SHA256())
        return json.loads(_decode(claims))

    def test_delegation_details_and_console_url(self):
        for access, scope in (("read", READ_SCOPE), ("write", WRITE_SCOPE)):
            with self.subTest(access=access):
                self.assertEqual(self.provider.consent_url(self.connection, access, "state"), ADMIN_URL)
                self.assertEqual(delegation_details(access), {"client_id": "123456789", "scopes": [scope]})
                self.key_file.assert_called_with(f"{access}.json", encoding="utf-8")
        self.post.assert_not_called()
        self.request.assert_not_called()

    @override_settings(GOOGLE_MAIL_WRITE_SERVICE_ACCOUNT_FILE="")
    def test_missing_key_configuration(self):
        with self.assertRaisesMessage(ProviderError, "not_configured"):
            self.provider.consent_url(self.connection, "write", "state")
        with self.assertRaisesMessage(ProviderError, "not_configured"):
            delegation_details("write")
        self.key_file.assert_not_called()

    def test_consent_signs_for_admin_and_pending_mode(self):
        self.connection.pending_mode = Mode.FLAG
        self.request.return_value = _response({"emailAddress": ADMIN})
        with patch("mailguard.providers.google.time.time", return_value=1700000000):
            self.assertEqual(self.provider.finish_consent(self.connection, {"admin_email": ADMIN}), ADMIN)
        self.key_file.assert_called_once_with("write.json", encoding="utf-8")
        self.assertEqual(self._claims(self.post.call_args), {
            "iss": SERVICE_EMAIL, "scope": WRITE_SCOPE, "aud": TOKEN_URL,
            "sub": ADMIN, "iat": 1700000000, "exp": 1700003600,
        })
        self.request.assert_called_once_with("GET", f"{GMAIL}/profile", timeout=15,
                                             headers={"Authorization": "Bearer test-token"})

    def test_invalid_admin_and_refused_delegation(self):
        for admin in (None, "missing-at.example.com", "a" * 250 + "@example.com"):
            with self.subTest(admin=admin), self.assertRaisesMessage(ProviderError, "bad_tenant"):
                self.provider.finish_consent(self.connection, {"admin_email": admin})
        self.post.assert_not_called()
        self.post.return_value = _response({"error": "unauthorized_client"}, status=400)
        with self.assertRaisesMessage(ProviderError, "consent_denied"):
            self.provider.finish_consent(self.connection, {"admin_email": ADMIN})
        self.request.assert_not_called()

    def test_fetch_requires_covered_mailboxes(self):
        self.connection.covered_mailboxes = []
        with self.assertRaisesMessage(ProviderError, "no_mailboxes"):
            self.provider.fetch_new(self.connection)
        self.post.assert_not_called()
        self.request.assert_not_called()

    def test_empty_poll_preserves_cursor(self):
        self.request.return_value = _response({})
        for cursor in ("", "1700000000"):
            with self.subTest(cursor=cursor):
                self.connection.cursor = cursor
                self.assertEqual(self.provider.fetch_new(self.connection), ([], cursor))
                query = self.request.call_args.kwargs["params"]["q"]
                self.assertEqual(query, f"in:inbox newer_than:1d after:{cursor}" if cursor else "in:inbox newer_than:1d")

    def test_fetch_builds_metadata_and_advances_cursor_across_mailboxes(self):
        second_mailbox = "second@example.com"
        self.connection.covered_mailboxes.append(second_mailbox)
        self.connection.cursor = "1700000000"
        headers = {
            "From": "Sender <sender@example.net>",
            "Reply-To": "reply@example.org",
            "Return-Path": "<bounce@example.net>",
            "Subject": "Invoice",
            "Message-ID": "<invoice@example.net>",
            "Authentication-Results": "mx.google.com; dmarc=fail",
            "Date": "Tue, 14 Nov 2023 22:13:21 +0000",
        }
        payload = {
            "headers": [{"name": name, "value": value} for name, value in headers.items()],
            "parts": [
                {"mimeType": "multipart/alternative", "parts": [
                    {"mimeType": "text/plain", "body": {"data": _encode("Plain text")}},
                    {"mimeType": "text/html", "body": {"data": _encode(
                        "<p>Review this <a href='https://example.net/?a=1&amp;b=2'><b>invoice</b></a>.</p>"
                    )}},
                ]},
                {"filename": "invoice.zip", "body": {"attachmentId": "zip-data"}},
            ],
        }
        self.request.side_effect = [
            _response({"messages": [{"id": "msg"}], "nextPageToken": "page-2"}),
            _response({"id": "msg", "internalDate": "1700000001999", "payload": payload}),
            _response({}),
            _response({"messages": [{"id": "second"}]}),
            _response({"id": "second", "internalDate": "1700000002500", "payload": {}}),
        ]
        messages, cursor = self.provider.fetch_new(self.connection)
        self.assertEqual(cursor, "1700000002")
        self.assertEqual([item.mailbox for item in messages], [MAILBOX, second_mailbox])
        claims = [self._claims(token_call) for token_call in self.post.call_args_list]
        self.assertEqual([claim["sub"] for claim in claims], [MAILBOX, second_mailbox])
        self.assertEqual([claim["scope"] for claim in claims], [READ_SCOPE, READ_SCOPE])
        message = messages[0]
        self.assertEqual(message.id, "msg")
        self.assertEqual(message.from_header, headers["From"])
        self.assertEqual(message.reply_to, headers["Reply-To"])
        self.assertEqual(message.return_path, headers["Return-Path"])
        self.assertEqual(message.subject, headers["Subject"])
        self.assertEqual(message.internet_message_id, headers["Message-ID"])
        self.assertEqual(message.auth_results, headers["Authentication-Results"])
        self.assertEqual(message.received_at, datetime(2023, 11, 14, 22, 13, 21, tzinfo=UTC))
        self.assertIn("Plain text", message.body_text)
        self.assertIn("Review this", message.body_text)
        self.assertEqual(message.links, [("https://example.net/?a=1&b=2", "invoice")])
        self.assertEqual(message.attachments, [{"name": "invoice.zip", "encrypted": False}])
        query = {"q": "in:inbox newer_than:1d after:1700000000", "maxResults": 50}
        auth = {"timeout": 15, "headers": {"Authorization": "Bearer test-token"}}
        self.assertEqual(self.request.call_args_list, [
            call("GET", f"{GMAIL}/messages", params=query, **auth),
            call("GET", f"{GMAIL}/messages/msg", params={"format": "full"}, **auth),
            call("GET", f"{GMAIL}/messages", params={**query, "pageToken": "page-2"}, **auth),
            call("GET", f"{GMAIL}/messages", params=query, **auth),
            call("GET", f"{GMAIL}/messages/second", params={"format": "full"}, **auth),
        ])

    def test_apply_flags_quarantines_and_trashes(self):
        self.connection.granted_access = "write"
        self.request.side_effect = [
            _response({}), _response({"id": "suspicious"}), _response({}),
            _response({"labels": [{"id": "quarantine", "name": "HISN/Quarantine"}]}), _response({}),
            _response({}),
        ]
        for action in ("flagged", "quarantined", "blocked"):
            self.assertEqual(self.provider.apply(self.connection, self.detection, action), "")

        auth = {"timeout": 15, "headers": {"Authorization": "Bearer test-token"}}
        self.assertEqual(self.request.call_args_list, [
            call("GET", f"{GMAIL}/labels", **auth),
            call("POST", f"{GMAIL}/labels", json={"name": "HISN/Suspicious"}, **auth),
            call("POST", f"{GMAIL}/messages/msg/modify",
                 json={"addLabelIds": ["suspicious"], "removeLabelIds": []}, **auth),
            call("GET", f"{GMAIL}/labels", **auth),
            call("POST", f"{GMAIL}/messages/msg/modify",
                 json={"addLabelIds": ["quarantine"], "removeLabelIds": ["INBOX"]}, **auth),
            call("POST", f"{GMAIL}/messages/msg/trash", **auth),
        ])
        claims = self._claims(self.post.call_args)
        self.assertEqual((claims["scope"], claims["sub"]), (WRITE_SCOPE, MAILBOX))

    def test_release_untrashes_only_when_needed_and_restores_inbox(self):
        self.connection.granted_access = "write"
        labels = {"labels": [
            {"name": "HISN/Suspicious", "id": "suspicious"},
            {"name": "HISN/Quarantine", "id": "quarantine"},
            {"name": "Other", "id": "other"},
        ]}
        auth = {"timeout": 15, "headers": {"Authorization": "Bearer test-token"}}
        for trashed in (True, False):
            with self.subTest(trashed=trashed):
                self.request.reset_mock()
                responses = [_response({"labelIds": ["TRASH"] if trashed else []}), _response(labels)]
                expected = [
                    call("GET", f"{GMAIL}/messages/msg", params={"format": "minimal"}, **auth),
                    call("GET", f"{GMAIL}/labels", **auth),
                ]
                if trashed:
                    responses.append(_response({}))
                    expected.append(call("POST", f"{GMAIL}/messages/msg/untrash", **auth))
                self.request.side_effect = responses + [_response({})]
                self.assertEqual(self.provider.release(self.connection, self.detection), "")
                self.assertEqual(self.request.call_args_list, expected + [
                    call("POST", f"{GMAIL}/messages/msg/modify",
                         json={"addLabelIds": ["INBOX"], "removeLabelIds": ["suspicious", "quarantine"]}, **auth),
                ])

    def test_http_and_transport_errors(self):
        for status, code in ((401, "permission"), (403, "permission"), (429, "http_429")):
            with self.subTest(status=status), self.assertRaisesMessage(ProviderError, code):
                self.request.return_value = _response({}, status=status)
                self.provider.fetch_new(self.connection)
        self.request.side_effect = requests.Timeout()
        with self.assertRaisesMessage(ProviderError, "unreachable"):
            self.provider.fetch_new(self.connection)
        self.post.side_effect = requests.ConnectionError()
        with self.assertRaisesMessage(ProviderError, "unreachable"):
            self.provider.finish_consent(self.connection, {"admin_email": ADMIN})

    def test_read_grant_rejects_mailbox_actions(self):
        with self.assertRaisesMessage(ProviderError, "permission"):
            self.provider.apply(self.connection, self.detection, "blocked")
        with self.assertRaisesMessage(ProviderError, "permission"):
            self.provider.release(self.connection, self.detection)
        self.post.assert_not_called()
        self.request.assert_not_called()
