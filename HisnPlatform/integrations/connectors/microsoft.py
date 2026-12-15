import msal
import requests
from django.conf import settings

from domains.checks import failed, passed

from . import ConnectorError, ProviderResult

AUTHORITY = "https://login.microsoftonline.com/organizations"
SCOPES = ["https://graph.microsoft.com/SecurityEvents.Read.All"]
GRAPH = "https://graph.microsoft.com/v1.0"
PERSONAL_TENANT = "9188040d-6c67-4c5b-b112-36a304b66dad"
SAFE_ACTION_HOSTS = ("security.microsoft.com", "admin.microsoft.com", "entra.microsoft.com", "portal.azure.com",
                     "compliance.microsoft.com", "admin.exchange.microsoft.com")


def is_configured():
    return bool(settings.MICROSOFT_CLIENT_ID and settings.MICROSOFT_CLIENT_SECRET and settings.MICROSOFT_REDIRECT_URI)


def _app(cache=None):
    return msal.ConfidentialClientApplication(
        settings.MICROSOFT_CLIENT_ID,
        authority=AUTHORITY,
        client_credential=settings.MICROSOFT_CLIENT_SECRET,
        token_cache=cache,
    )


def start_flow():
    return _app().initiate_auth_code_flow(SCOPES, redirect_uri=settings.MICROSOFT_REDIRECT_URI, prompt="select_account")


def finish_flow(flow, query):
    cache = msal.SerializableTokenCache()
    try:
        result = _app(cache).acquire_token_by_auth_code_flow(flow, query)
    except ValueError as error:
        raise ConnectorError("state_mismatch") from error
    if "error" in result:
        code = "consent_denied" if result.get("error") in ("access_denied", "consent_required") else "sign_in_failed"
        raise ConnectorError(code)
    claims = result.get("id_token_claims") or {}
    tenant_id = claims.get("tid", "")
    if not tenant_id or tenant_id == PERSONAL_TENANT:
        raise ConnectorError("personal_account")
    if claims.get("aud") != settings.MICROSOFT_CLIENT_ID:
        raise ConnectorError("audience_mismatch")
    if claims.get("iss") != f"https://login.microsoftonline.com/{tenant_id}/v2.0":
        raise ConnectorError("issuer_mismatch")
    return {"tenant_id": tenant_id, "cache": cache.serialize()}


class MicrosoftConnector:
    def __init__(self, credentials, tenant_id):
        self.credentials = credentials
        self.tenant_id = tenant_id

    def _token(self):
        cache = msal.SerializableTokenCache()
        cache.deserialize(self.credentials["cache"])
        app = _app(cache)
        accounts = [a for a in app.get_accounts() if a.get("realm") == self.tenant_id] or app.get_accounts()
        if not accounts:
            raise ConnectorError("token_rejected")
        result = app.acquire_token_silent(SCOPES, account=accounts[0])
        if not result or "access_token" not in result:
            raise ConnectorError("token_rejected")
        if cache.has_state_changed:
            self.credentials["cache"] = cache.serialize()
        return result["access_token"]

    def _get(self, token, path):
        try:
            response = requests.get(f"{GRAPH}{path}", headers={"Authorization": f"Bearer {token}"}, timeout=15)
        except requests.RequestException as error:
            raise ConnectorError("unreachable", retryable=True) from error
        if response.status_code == 429:
            raise ConnectorError("throttled", retryable=True)
        if response.status_code in (401, 403):
            raise ConnectorError("forbidden")
        if response.status_code >= 400:
            raise ConnectorError("provider_error", retryable=response.status_code >= 500)
        return response.json()

    def verify(self):
        self._token()
        return {"tenant_id": self.tenant_id}

    def fetch(self):
        token = self._token()
        scores = self._get(token, "/security/secureScores?$top=1").get("value", [])
        if not scores:
            raise ConnectorError("no_secure_score")
        profiles = self._get(token, "/security/secureScoreControlProfiles?$top=300").get("value", [])
        return build_result(scores[0], profiles)


def safe_action_url(url):
    if isinstance(url, str) and url.startswith("https://"):
        host = url[8:].split("/")[0].lower()
        if host in SAFE_ACTION_HOSTS:
            return url[:300]
    return ""


def build_result(score, profiles):
    by_id = {profile.get("id"): profile for profile in profiles if not profile.get("deprecated")}
    observations = []
    for control in score.get("controlScores", [])[:300]:
        name = control.get("controlName")
        profile = by_id.get(name)
        if not profile or not profile.get("maxScore"):
            continue
        current = float(control.get("score") or 0)
        maximum = float(profile["maxScore"])
        observed = {
            "key": name,
            "title": (profile.get("title") or name)[:200],
            "score": current,
            "max_score": maximum,
            "category": control.get("controlCategory", ""),
            "action_url": safe_action_url(profile.get("actionUrl")),
        }
        if current >= maximum:
            observations.append(passed("m365.control", **observed))
        else:
            severity = "high" if maximum - current >= 8 else "medium" if maximum - current >= 3 else "low"
            observations.append(failed("m365.control", severity, **observed))
    return ProviderResult(
        settings={"controls_returned": len(observations)},
        observations=observations,
        score={
            "current": score.get("currentScore"),
            "max": score.get("maxScore"),
            "created": score.get("createdDateTime"),
        },
    )
