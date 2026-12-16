"""Microsoft 365 through Microsoft Graph with application permissions.

Two Entra app registrations keep access to the minimum for each mode:
the read app has only ``Mail.Read``; the write app has ``Mail.ReadWrite``.
The customer's admin consents to one of them. Covered mailboxes can be limited
in Exchange with an application access policy (shown in the setup guide).
"""
import requests
from django.conf import settings

from . import ProviderError

GRAPH = "https://graph.microsoft.com/v1.0"
LOGIN = "https://login.microsoftonline.com"
TIMEOUT = 15
SCOPES = {"read": ["Mail.Read"], "write": ["Mail.ReadWrite"]}
CATEGORY = "HISN: Suspicious"
QUARANTINE_FOLDER = "HISN Quarantine"
SELECT = "id,internetMessageId,subject,from,replyTo,receivedDateTime,internetMessageHeaders,body,hasAttachments"


def _app(access):
    prefix = "MICROSOFT_MAIL_WRITE" if access == "write" else "MICROSOFT_MAIL_READ"
    return getattr(settings, f"{prefix}_CLIENT_ID", ""), getattr(settings, f"{prefix}_CLIENT_SECRET", "")


def is_configured(access="read"):
    client_id, secret = _app(access)
    return bool(client_id and secret)


class GraphProvider:
    def consent_url(self, connection, access, state):
        client_id, _ = _app(access)
        if not client_id:
            raise ProviderError("not_configured")
        return (f"{LOGIN}/organizations/v2.0/adminconsent?client_id={client_id}"
                f"&scope=https://graph.microsoft.com/.default&redirect_uri={settings.MICROSOFT_MAIL_REDIRECT_URI}"
                f"&state={state}")

    def finish_consent(self, connection, params):
        if params.get("error") or params.get("admin_consent", "").lower() != "true":
            raise ProviderError("consent_denied")
        tenant = params.get("tenant", "")
        if not tenant or len(tenant) > 64:
            raise ProviderError("bad_tenant")
        return tenant

    # ------------------------------------------------------------------ http
    def _token(self, connection):
        client_id, secret = _app(connection.granted_access or "read")
        if not client_id:
            raise ProviderError("not_configured")
        try:
            response = requests.post(f"{LOGIN}/{connection.tenant}/oauth2/v2.0/token", timeout=TIMEOUT, data={
                "client_id": client_id, "client_secret": secret, "grant_type": "client_credentials",
                "scope": "https://graph.microsoft.com/.default",
            })
        except requests.RequestException:
            raise ProviderError("unreachable") from None
        if response.status_code != 200:
            raise ProviderError("token_refused")
        return response.json()["access_token"]

    def _call(self, connection, method, path, token=None, **kwargs):
        token = token or self._token(connection)
        try:
            response = requests.request(method, f"{GRAPH}{path}", timeout=TIMEOUT,
                                        headers={"Authorization": f"Bearer {token}"}, **kwargs)
        except requests.RequestException:
            raise ProviderError("unreachable") from None
        if response.status_code == 403:
            raise ProviderError("permission")
        if response.status_code >= 400:
            raise ProviderError(f"http_{response.status_code}")
        return response.json() if response.content else {}

    def _mailboxes(self, connection, token):
        if connection.covered_mailboxes:
            return connection.covered_mailboxes[:200]
        data = self._call(connection, "GET", "/users?$select=mail&$filter=accountEnabled eq true&$top=200",
                          token=token)
        return [user["mail"] for user in data.get("value", []) if user.get("mail")]

    def fetch_new(self, connection):
        from ..detect import MessageMeta

        token = self._token(connection)
        since = connection.cursor or ""
        newest = since
        messages = []
        for mailbox in self._mailboxes(connection, token):
            query = f"/users/{mailbox}/mailFolders/inbox/messages?$select={SELECT}&$top=50&$orderby=receivedDateTime desc"
            if since:
                query += f"&$filter=receivedDateTime gt {since}"
            data = self._call(connection, "GET", query, token=token)
            for item in data.get("value", []):
                headers = {h["name"].lower(): h["value"] for h in item.get("internetMessageHeaders") or []}
                body = (item.get("body") or {}).get("content", "")
                attachments = []
                if item.get("hasAttachments"):
                    found = self._call(connection, "GET", f"/users/{mailbox}/messages/{item['id']}/attachments"
                                                          "?$select=name", token=token)
                    attachments = [{"name": a.get("name", "")} for a in found.get("value", [])]
                sender = (item.get("from") or {}).get("emailAddress") or {}
                reply = ((item.get("replyTo") or [{}])[0].get("emailAddress") or {}) if item.get("replyTo") else {}
                messages.append(MessageMeta(
                    id=item["id"], mailbox=mailbox, internet_message_id=item.get("internetMessageId", ""),
                    from_header=f'"{sender.get("name", "")}" <{sender.get("address", "")}>',
                    reply_to=reply.get("address", ""), return_path=headers.get("return-path", ""),
                    subject=item.get("subject") or "", auth_results=headers.get("authentication-results", ""),
                    body_text=body, links=_links(body), attachments=attachments,
                ))
                newest = max(newest, item.get("receivedDateTime", ""))
        return messages, newest

    def _folder_id(self, connection, mailbox, token):
        data = self._call(connection, "GET", f"/users/{mailbox}/mailFolders?$filter=displayName eq '{QUARANTINE_FOLDER}'",
                          token=token)
        if data.get("value"):
            return data["value"][0]["id"]
        return self._call(connection, "POST", f"/users/{mailbox}/mailFolders", token=token,
                          json={"displayName": QUARANTINE_FOLDER})["id"]

    def apply(self, connection, detection, action):
        token = self._token(connection)
        base = f"/users/{detection.mailbox}/messages/{detection.message_id}"
        if action == "flagged":
            self._call(connection, "PATCH", base, token=token, json={"categories": [CATEGORY]})
            return ""
        destination = "deleteditems" if action == "blocked" else self._folder_id(connection, detection.mailbox, token)
        moved = self._call(connection, "POST", f"{base}/move", token=token, json={"destinationId": destination})
        return moved.get("id", "")

    def find_copies(self, connection, internet_message_id, sender, subject):
        """Other mailboxes holding the same message: by Message-ID, else sender plus subject (F2c)."""
        token = self._token(connection)

        def quoted(value):
            return "'" + value.replace("'", "''") + "'"

        if internet_message_id:
            query = f"internetMessageId eq {quoted(internet_message_id)}"
        elif sender and subject:
            query = f"from/emailAddress/address eq {quoted(sender)} and subject eq {quoted(subject)}"
        else:
            return []
        found = []
        for mailbox in self._mailboxes(connection, token):
            data = self._call(connection, "GET", f"/users/{mailbox}/messages", token=token,
                              params={"$filter": query, "$select": "id", "$top": "10"})
            found.extend((mailbox, item["id"]) for item in data.get("value", []) if item.get("id"))
        return found

    def release(self, connection, detection):
        token = self._token(connection)
        moved = self._call(connection, "POST", f"/users/{detection.mailbox}/messages/{detection.message_id}/move",
                           token=token, json={"destinationId": "inbox"})
        return moved.get("id", "")


def _links(html):
    import re

    return re.findall(r"""<a\b[^>]*href=["']([^"']+)["'][^>]*>(.*?)</a>""", html or "", re.I | re.S)[:200]
