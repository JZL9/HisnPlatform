from core.jobs import handler

from .models import ProviderConnection
from .services import sync


@handler("sync_connection")
def sync_connection(job):
    connection = ProviderConnection.objects.select_related("organization").filter(pk=job.payload["connection"]).first()
    if connection is None or connection.status == ProviderConnection.Status.REVOKED:
        return
    sync(connection)
