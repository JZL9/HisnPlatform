import logging

from django.db import transaction
from django.utils import timezone

from core.jobs import cancel_for
from domains.models import Observation
from findings.services import process_provider_observations
from notifications.services import notify

from . import crypto
from .connectors import ConnectorError
from .connectors.cloudflare import CloudflareConnector
from .connectors.fixtures import FixtureConnector
from .connectors.microsoft import MicrosoftConnector
from .models import ProviderConnection, ProviderSnapshot

logger = logging.getLogger(__name__)

UNAVAILABLE_CODES = {"token_rejected", "token_inactive", "forbidden", "no_secure_score", "invalid_zone_id",
                     "provider_error", "personal_account"}


def connector_for(connection):
    if connection.mode == ProviderConnection.Mode.FIXTURE:
        return FixtureConnector(connection.provider, connection.fixture_state)
    credentials = crypto.decrypt(connection.encrypted_credentials)
    if connection.provider == ProviderConnection.Provider.CLOUDFLARE:
        return CloudflareConnector(credentials["token"], connection.external_id)
    return MicrosoftConnector(credentials, connection.external_id)


def sync(connection):
    if connection.status in (ProviderConnection.Status.REVOKED, ProviderConnection.Status.CONSENT_DENIED):
        return None
    connection.last_attempt_at = timezone.now()
    try:
        connector = connector_for(connection)
        result = connector.fetch()
    except crypto.CredentialsUnavailable:
        return _mark_unavailable(connection, "credentials_unavailable")
    except ConnectorError as error:
        if error.retryable:
            connection.last_error_code = error.code
            connection.save(update_fields=["last_attempt_at", "last_error_code"])
            raise
        return _mark_unavailable(connection, error.code)

    if connection.mode == ProviderConnection.Mode.LIVE and connection.provider == ProviderConnection.Provider.MICROSOFT365:
        connection.encrypted_credentials = crypto.encrypt(connector.credentials)

    now = timezone.now()
    with transaction.atomic():
        ProviderSnapshot.objects.create(
            connection=connection, organization=connection.organization, source=connection.mode,
            settings_data=result.settings, score=result.score, fetched_at=now,
        )
        observations = []
        for item in result.observations:
            observation = Observation(
                organization=connection.organization, connection=connection, domain=connection.domain,
                control=item.control, result=item.result, severity=item.severity, reason=item.reason,
                observed=item.observed, source=connection.mode, checked_at=now,
            )
            observation.save()
            observations.append(observation)
        process_provider_observations(connection, observations)
        connection.status = ProviderConnection.Status.CONNECTED
        connection.last_success_at = now
        connection.last_error_code = ""
        connection.save()
    return connection


def _mark_unavailable(connection, code):
    connection.status = ProviderConnection.Status.UNAVAILABLE
    connection.last_error_code = code
    connection.save(update_fields=["status", "last_error_code", "last_attempt_at"])
    notify(connection.organization, "provider_attention", {"asset": connection.get_provider_display()},
           f"/app/services/{connection.pk}/", f"provider:{connection.pk}:{code}:{timezone.now():%Y%m%d}",
           severity="medium", roles=("owner",))
    return connection


def check_permissions(connection):
    try:
        return connector_for(connection).verify(), None
    except crypto.CredentialsUnavailable:
        return None, "credentials_unavailable"
    except ConnectorError as error:
        return None, error.code


def revoke(connection):
    with transaction.atomic():
        connection.encrypted_credentials = ""
        connection.status = ProviderConnection.Status.REVOKED
        connection.revoked_at = timezone.now()
        connection.save(update_fields=["encrypted_credentials", "status", "revoked_at"])
        cancel_for(connection.organization, ["sync_connection"], connection=connection.pk)
    return connection
