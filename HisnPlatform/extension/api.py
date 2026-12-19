"""JSON API for the browser extension. Authenticated by the device token, never by cookies."""
import json
from functools import wraps

from django.contrib.auth.decorators import login_not_required
from django.core.cache import cache
from django.http import JsonResponse
from django.utils import translation
from django.utils.translation import gettext_noop
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from core.flags import flag_enabled

from . import services
from .risk import LEVEL_LABELS, rate

MESSAGES = {
    "invalid_key": gettext_noop("This activation key is not valid. Ask your HISN workspace owner for the current key."),
    "no_seats": gettext_noop("All extension seats on your plan are in use. Ask your owner to remove a device or upgrade."),
    "not_included": gettext_noop("Your HISN plan does not include the browser extension."),
    "subscription_ended": gettext_noop("Your HISN subscription has ended, so the extension is switched off."),
    "revoked": gettext_noop("This browser was removed from HISN. Activate it again with your key."),
}


def _body(request):
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _token(request):
    header = request.headers.get("Authorization", "")
    return header[7:].strip() if header.startswith("Bearer ") else ""


def _language(data):
    return "ar" if str(data.get("lang", "")).startswith("ar") else "en"


def _error(code, status, language):
    with translation.override(language):
        return JsonResponse({"active": False, "error": code, "message": translation.gettext(MESSAGES[code])},
                            status=status)


def _throttled(request, bucket, limit):
    address = request.META.get("REMOTE_ADDR", "")
    key = f"ext:{bucket}:{address}"
    cache.add(key, 0, 60)
    try:
        return cache.incr(key) > limit
    except ValueError:
        return False


def _api(view):
    """Cookie-free JSON endpoint: no login and no CSRF (the device token is the credential)."""
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not flag_enabled("extension"):
            return JsonResponse({"error": "unavailable"}, status=404)
        response = view(request, *args, **kwargs)
        response["Cache-Control"] = "no-store"
        return response
    # Applied to the outermost function: middleware only sees the view the URL resolves to.
    return csrf_exempt(login_not_required(require_POST(wrapped)))


@_api
def activate(request):
    data = _body(request)
    language = _language(data)
    if _throttled(request, "activate", 10):
        return JsonResponse({"error": "slow_down"}, status=429)
    device_id = str(data.get("device_id", ""))
    if not 8 <= len(device_id) <= 64:
        return JsonResponse({"error": "bad_request"}, status=400)
    try:
        device, token = services.activate(str(data.get("key", ""))[:40], device_id, str(data.get("label", "")))
    except services.ActivationError as error:
        return _error(error.code, 403 if error.code != "invalid_key" else 401, language)
    return JsonResponse({"active": True, "token": token, "expires_at": device.expires_at.isoformat(),
                         "workspace": device.organization.name, "policy": services.policy_for(device.organization)})


@_api
def status(request):
    data = _body(request)
    try:
        device = services.device_for(_token(request))
    except services.ActivationError as error:
        return _error(error.code, 403, _language(data))
    return JsonResponse({"active": True, "expires_at": device.expires_at.isoformat(),
                         "workspace": device.organization.name, "policy": services.policy_for(device.organization)})


@_api
def check(request):
    data = _body(request)
    language = _language(data)
    try:
        device = services.device_for(_token(request))
    except services.ActivationError as error:
        return _error(error.code, 403, language)
    if not services.count_check(device):
        return JsonResponse({"error": "daily_limit"}, status=429)
    organization = device.organization
    domains = list(organization.domains.filter(status="verified").values_list("name", flat=True))
    watched = set(organization.lookalikes.filter(status="active").values_list("name", flat=True))
    with translation.override(language):
        verdict = rate(str(data.get("url", ""))[:2048], domains, watched, services.trusted_hosts(organization))
        if verdict is None:
            return JsonResponse({"error": "not_a_website"}, status=400)
        return JsonResponse({
            "host": verdict.host, "level": verdict.level, "label": str(LEVEL_LABELS[verdict.level]),
            "reasons": [{"code": r["code"], "text": r["text"]} for r in verdict.reasons],
            "expires_at": device.expires_at.isoformat(), "cache_seconds": 3600,
            "policy": services.policy_for(organization),
        })
