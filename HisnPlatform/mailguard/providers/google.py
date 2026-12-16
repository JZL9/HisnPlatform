"""Google Workspace mail through the Gmail API with domain-wide delegation."""
import base64
import binascii
import json
import time
from datetime import UTC, datetime
from email.message import Message
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import quote, urlsplit

import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email

from . import ProviderError

GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ADMIN_URL = "https://admin.google.com/ac/owl/domainwidedelegation"
TIMEOUT = 15
SCOPES = {
    "read": "https://www.googleapis.com/auth/gmail.readonly",
    "write": "https://www.googleapis.com/auth/gmail.modify",
}
ACTION_LABELS = {"flagged": "HISN/Suspicious", "quarantined": "HISN/Quarantine"}


def _key_path(access):
    return getattr(settings, f"GOOGLE_MAIL_{access.upper()}_SERVICE_ACCOUNT_FILE", "")


def _key_data(access):
    path = _key_path(access)
    if path:
        try:
            with open(path, encoding="utf-8") as key_file:
                return json.load(key_file)
        except (OSError, ValueError):
            pass
    raise ProviderError("not_configured")


def delegation_details(access):
    try:
        client_id = _key_data(access)["client_id"]
    except (KeyError, TypeError):
        raise ProviderError("not_configured") from None
    if not client_id:
        raise ProviderError("not_configured")
    return {"client_id": str(client_id), "scopes": [SCOPES[access]]}


def _base64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=")


def _assertion(access, subject):
    data = _key_data(access)
    try:
        issuer = data["client_email"]
        key = serialization.load_pem_private_key(data["private_key"].encode(), password=None)
    except (KeyError, AttributeError, TypeError, ValueError):
        raise ProviderError("not_configured") from None
    if not issuer or not isinstance(key, rsa.RSAPrivateKey):
        raise ProviderError("not_configured")

    now = int(time.time())
    header = {"alg": "RS256", "typ": "JWT"}
    claims = {
        "iss": issuer, "scope": SCOPES[access], "aud": TOKEN_URL,
        "sub": subject, "iat": now, "exp": now + 3600,
    }
    unsigned = b".".join(_base64url(json.dumps(part).encode()) for part in (header, claims))
    signature = key.sign(unsigned, padding.PKCS1v15(), hashes.SHA256())
    return (unsigned + b"." + _base64url(signature)).decode("ascii")


def _check_status(response, *, consent=False):
    code = response.status_code
    if consent and code in (400, 401, 403):
        raise ProviderError("consent_denied")
    if code in (401, 403):
        raise ProviderError("permission")
    if code >= 400:
        raise ProviderError(f"http_{code}")


def _token(access, subject, *, consent=False):
    assertion = _assertion(access, subject)
    try:
        response = requests.post(TOKEN_URL, timeout=TIMEOUT, data={
            "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
            "assertion": assertion,
        })
    except requests.RequestException:
        raise ProviderError("unreachable") from None
    _check_status(response, consent=consent)
    return response.json()["access_token"]


def _call(method, path, token, **kwargs):
    try:
        response = requests.request(method, f"{GMAIL}{path}", timeout=TIMEOUT,
                                    headers={"Authorization": f"Bearer {token}"}, **kwargs)
    except requests.RequestException:
        raise ProviderError("unreachable") from None
    _check_status(response)
    return response.json() if response.content else {}


class GmailProvider:
    delegation_details = staticmethod(delegation_details)

    def consent_url(self, connection, access, state):
        if not _key_path(access):
            raise ProviderError("not_configured")
        return ADMIN_URL

    def finish_consent(self, connection, params):
        from ..models import ACCESS_FOR_MODE

        admin = params.get("admin_email")
        if not isinstance(admin, str) or len(admin) > 254:
            raise ProviderError("bad_tenant")
        admin = admin.strip()
        try:
            validate_email(admin)
        except ValidationError:
            raise ProviderError("bad_tenant") from None

        access = ACCESS_FOR_MODE[connection.pending_mode or connection.mode]
        token = _token(access, admin, consent=True)
        _call("GET", "/profile", token)
        return admin

    def fetch_new(self, connection):
        if not connection.covered_mailboxes:
            raise ProviderError("no_mailboxes")
        cursor = connection.cursor or ""
        newest = int(cursor) if cursor else None
        query = "in:inbox newer_than:1d"
        if cursor:
            query += f" after:{cursor}"

        messages = []
        for mailbox in connection.covered_mailboxes:
            token = _token(connection.granted_access or "read", mailbox)
            params = {"q": query, "maxResults": 50}
            while True:
                page = _call("GET", "/messages", token, params=params)
                for entry in page.get("messages", []):
                    path = f"/messages/{quote(entry['id'], safe='')}"
                    item = _call("GET", path, token, params={"format": "full"})
                    internal_ms = int(item["internalDate"]) if item.get("internalDate") else None
                    messages.append(_message_meta(item, mailbox, internal_ms, path, token))
                    if internal_ms is not None:
                        epoch = internal_ms // 1000
                        newest = epoch if newest is None else max(newest, epoch)
                if not page.get("nextPageToken"):
                    break
                params = {**params, "pageToken": page["nextPageToken"]}
        return messages, str(newest) if newest is not None else ""

    def apply(self, connection, detection, action):
        if connection.granted_access != "write":
            raise ProviderError("permission")
        token = _token(connection.granted_access, detection.mailbox)
        path = f"/messages/{quote(detection.message_id, safe='')}"
        if action == "blocked":
            _call("POST", f"{path}/trash", token)
        else:
            label_id = _ensure_label(ACTION_LABELS[action], token)
            _call("POST", f"{path}/modify", token, json={
                "addLabelIds": [label_id],
                "removeLabelIds": ["INBOX"] if action == "quarantined" else [],
            })
        return ""

    def find_copies(self, connection, internet_message_id, sender, subject):
        """Other mailboxes holding the same message: by Message-ID, else sender plus subject (F2c)."""
        if internet_message_id:
            query = "rfc822msgid:" + internet_message_id.strip("<>")
        elif sender and subject:
            query = 'from:%s subject:"%s"' % (sender, subject.replace('"', " "))
        else:
            return []
        found = []
        for mailbox in connection.covered_mailboxes[:200]:
            token = _token(connection.granted_access or "read", mailbox)
            data = _call("GET", "/messages", token, params={"q": query, "maxResults": 10})
            found.extend((mailbox, item["id"]) for item in data.get("messages", []) if item.get("id"))
        return found

    def release(self, connection, detection):
        if connection.granted_access != "write":
            raise ProviderError("permission")
        token = _token(connection.granted_access, detection.mailbox)
        path = f"/messages/{quote(detection.message_id, safe='')}"
        item = _call("GET", path, token, params={"format": "minimal"})
        labels = _labels(token)
        remove_ids = [labels[name] for name in ACTION_LABELS.values() if name in labels]
        if "TRASH" in item.get("labelIds", []):
            _call("POST", f"{path}/untrash", token)
        _call("POST", f"{path}/modify", token, json={"addLabelIds": ["INBOX"], "removeLabelIds": remove_ids})
        return ""


def _labels(token):
    return {label["name"]: label["id"] for label in _call("GET", "/labels", token).get("labels", [])}


def _ensure_label(name, token):
    label_id = _labels(token).get(name)
    if label_id:
        return label_id
    try:
        return _call("POST", "/labels", token, json={"name": name})["id"]
    except ProviderError as error:
        # Another poll may have created the label after our list request.
        if error.code == "http_409":
            label_id = _labels(token).get(name)
            if label_id:
                return label_id
        raise


class _HTMLBody(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text = []
        self.links = []
        self.href = None
        self.anchor = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.handle_endtag("a")
            self.href = dict(attrs).get("href")

    def handle_endtag(self, tag):
        if tag == "a" and self.href:
            try:
                urlsplit(self.href)
            except ValueError:
                pass
            else:
                self.links.append((self.href, "".join(self.anchor).strip()))
            self.href = None
            self.anchor.clear()

    def handle_data(self, data):
        self.text.append(data)
        if self.href:
            self.anchor.append(data)


def _headers(part):
    return {header["name"].lower(): header["value"] for header in reversed(part.get("headers", []))}


def _parts(part):
    yield part
    for child in part.get("parts", []):
        yield from _parts(child)


def _body(part, path, token):
    body = part.get("body") or {}
    data = body.get("data")
    if data is None and body.get("attachmentId"):
        attachment = quote(body["attachmentId"], safe="")
        data = _call("GET", f"{path}/attachments/{attachment}", token).get("data")
    if not data:
        return ""
    content_type = Message()
    content_type["Content-Type"] = _headers(part).get("content-type", "")
    charset = content_type.get_content_charset() or "utf-8"
    try:
        decoded = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
    except (binascii.Error, ValueError):
        return ""
    try:
        return decoded.decode(charset, errors="replace")
    except LookupError:
        return decoded.decode("utf-8", errors="replace")


def _received_at(header, internal_ms):
    try:
        date = parsedate_to_datetime(header)
    except (ValueError, OverflowError):
        return datetime.fromtimestamp(internal_ms / 1000, UTC) if internal_ms is not None else None
    return date if date.tzinfo else date.replace(tzinfo=UTC)


def _message_meta(item, mailbox, internal_ms, path, token):
    from ..detect import MessageMeta

    payload = item.get("payload") or {}
    headers = _headers(payload)
    bodies, links, attachments = [], [], []
    for part in _parts(payload):
        mime_type = part.get("mimeType")
        if filename := part.get("filename"):
            attachments.append({"name": filename, "encrypted": False})
        elif mime_type == "text/plain":
            bodies.append(_body(part, path, token))
        elif mime_type == "text/html":
            html = _HTMLBody()
            html.feed(_body(part, path, token))
            html.close()
            html.handle_endtag("a")
            bodies.append(" ".join(html.text))
            links.extend(html.links)
    return MessageMeta(
        id=item["id"], mailbox=mailbox, from_header=headers.get("from", ""),
        reply_to=headers.get("reply-to", ""), return_path=headers.get("return-path", ""),
        subject=headers.get("subject", ""), internet_message_id=headers.get("message-id", ""),
        auth_results=headers.get("authentication-results", ""),
        received_at=_received_at(headers.get("date", ""), internal_ms),
        body_text="\n".join(bodies), links=links, attachments=attachments,
    )
