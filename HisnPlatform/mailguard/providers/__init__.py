"""Mailbox providers for email protection.

Every provider gives the same small interface so the pipeline and the actions
never depend on Microsoft or Google details:

- ``consent_url(connection, access, state)``: where the customer's admin grants access
- ``finish_consent(connection, params)``: check the callback and return the tenant id
- ``fetch_new(connection)``: ``(messages, new_cursor)``; bodies are transient
- ``apply(connection, detection, action)``: flag, quarantine or block; returns a new message id or ""
- ``release(connection, detection)``: move a message back to the inbox; returns a new message id or ""
"""


class ProviderError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def provider_for(connection):
    from . import fixture, google, microsoft

    return {
        "microsoft365": microsoft.GraphProvider,
        "google": google.GmailProvider,
        "fixture": fixture.FixtureProvider,
    }[connection.provider]()
