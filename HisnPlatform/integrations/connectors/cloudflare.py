import json
import re
import urllib.error
import urllib.request

from domains.checks import failed, passed, unknown

from . import ConnectorError, ProviderResult

API_BASE = "https://api.cloudflare.com/client/v4"
ZONE_ID_PATTERN = re.compile(r"^[a-f0-9]{32}$")
MAX_BYTES = 256 * 1024


class CloudflareConnector:
    def __init__(self, token, zone_id):
        if not ZONE_ID_PATTERN.match(zone_id or ""):
            raise ConnectorError("invalid_zone_id")
        self.token = token
        self.zone_id = zone_id

    def _get(self, path):
        request = urllib.request.Request(
            f"{API_BASE}{path}",
            headers={"Authorization": f"Bearer {self.token}", "Accept": "application/json"},
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return json.loads(response.read(MAX_BYTES))
        except urllib.error.HTTPError as error:
            if error.code in (401,):
                raise ConnectorError("token_rejected") from error
            if error.code == 403:
                raise ConnectorError("forbidden") from error
            if error.code == 429:
                raise ConnectorError("throttled", retryable=True) from error
            if error.code >= 500:
                raise ConnectorError("provider_error", retryable=True) from error
            raise ConnectorError("provider_error") from error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise ConnectorError("unreachable", retryable=True) from error

    def verify(self):
        result = self._get("/user/tokens/verify").get("result") or {}
        if result.get("status") != "active":
            raise ConnectorError("token_inactive")
        zone = self._get(f"/zones/{self.zone_id}").get("result") or {}
        return {"zone_name": (zone.get("name") or "").lower(), "zone_status": zone.get("status", "")}

    def _setting(self, setting_id):
        try:
            data = self._get(f"/zones/{self.zone_id}/settings/{setting_id}")
        except ConnectorError as error:
            if error.code in ("forbidden", "provider_error"):
                return None
            raise
        return (data.get("result") or {}).get("value")

    def fetch(self):
        zone = self.verify()
        values = {
            "ssl": self._setting("ssl"),
            "always_use_https": self._setting("always_use_https"),
            "min_tls_version": self._setting("min_tls_version"),
        }
        return ProviderResult(settings={**zone, **values}, observations=evaluate(values))


def evaluate(values):
    observations = []
    ssl_mode = values.get("ssl")
    if ssl_mode is None:
        observations.append(unknown("cloudflare.ssl_mode", "permission_or_plan"))
    elif ssl_mode in ("full", "strict"):
        observations.append(passed("cloudflare.ssl_mode", value=ssl_mode))
    else:
        observations.append(failed("cloudflare.ssl_mode", "high" if ssl_mode in ("off", "flexible") else "medium", value=ssl_mode))
    always = values.get("always_use_https")
    if always is None:
        observations.append(unknown("cloudflare.always_https", "permission_or_plan"))
    elif always == "on":
        observations.append(passed("cloudflare.always_https", value=always))
    else:
        observations.append(failed("cloudflare.always_https", "medium", value=always))
    minimum = values.get("min_tls_version")
    if minimum is None:
        observations.append(unknown("cloudflare.min_tls", "permission_or_plan"))
    elif minimum in ("1.2", "1.3"):
        observations.append(passed("cloudflare.min_tls", value=minimum))
    else:
        observations.append(failed("cloudflare.min_tls", "medium", value=minimum))
    return observations
