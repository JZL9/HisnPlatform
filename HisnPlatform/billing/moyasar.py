import requests
from django.conf import settings


class MoyasarError(Exception):
    def __init__(self, code, retryable=False):
        super().__init__(code)
        self.code = code
        self.retryable = retryable


PLAN_SETTINGS = {"essential": "MOYASAR_PLAN_ESSENTIAL_ID", "business": "MOYASAR_PLAN_BUSINESS_ID"}


def provider_plan_id(plan_code):
    return getattr(settings, PLAN_SETTINGS.get(plan_code, ""), "") if plan_code in PLAN_SETTINGS else ""


def plan_code_for(provider_id):
    """The HISN plan code for a Moyasar plan id, or "" when unknown."""
    for code in PLAN_SETTINGS:
        if provider_id and provider_plan_id(code) == str(provider_id):
            return code
    return ""


def is_configured(plan_code=None):
    key = settings.MOYASAR_SECRET_KEY
    if not key or not key.startswith(("sk_test_", "sk_live_")):
        return False
    if settings.MOYASAR_ENVIRONMENT == "test" and not key.startswith("sk_test_"):
        return False
    if not settings.MOYASAR_WEBHOOK_SECRET:
        return False
    return bool(provider_plan_id(plan_code)) if plan_code else True


def _request(method, path, json=None):
    try:
        response = requests.request(
            method, f"{settings.MOYASAR_API_BASE}{path}", json=json,
            auth=(settings.MOYASAR_SECRET_KEY, ""), timeout=15,
            headers={"Accept": "application/json"},
        )
    except requests.RequestException as error:
        raise MoyasarError("unreachable", retryable=True) from error
    if response.status_code in (401, 403):
        raise MoyasarError("auth_failed")
    if response.status_code == 404:
        raise MoyasarError("not_found")
    if response.status_code == 429 or response.status_code >= 500:
        raise MoyasarError("provider_error", retryable=True)
    if response.status_code >= 400:
        raise MoyasarError("rejected")
    try:
        return response.json()
    except requests.exceptions.JSONDecodeError as error:
        raise MoyasarError("invalid_response", retryable=True) from error


def create_subscription(order, user, success_url, back_url, callback_url):
    payload = {
        "plan_id": provider_plan_id(order.plan_code),
        "given_id": str(order.given_id),
        "customer_name": (user.get_full_name() or user.get_username())[:100],
        "customer_email": user.email,
        "success_url": success_url,
        "back_url": back_url,
        "callback_url": callback_url,
        "metadata": {"organization": str(order.organization_id), "order": str(order.given_id)},
    }
    return _request("POST", "/subscriptions", json=payload)


def fetch_subscription(provider_id):
    return _request("GET", f"/subscriptions/{provider_id}")


def cancel_subscription(provider_id):
    return _request("PUT", f"/subscriptions/{provider_id}/cancel", json={"at_period_end": True})


def change_subscription_plan(provider_id, plan_code):
    """Queue a plan change for the next renewal. Sending the current plan clears a queued change."""
    return _request("PUT", f"/subscriptions/{provider_id}/plan", json={"plan_id": provider_plan_id(plan_code)})


def reactivate_subscription(provider_id):
    return _request("PUT", f"/subscriptions/{provider_id}/reactivate", json={})


def fetch_payment(provider_id):
    return _request("GET", f"/payments/{provider_id}")


def refund_payment(provider_id, amount_halalas):
    """Refund part or all of a captured payment. Moyasar returns the payment with its refunded total."""
    return _request("POST", f"/payments/{provider_id}/refund", json={"amount": int(amount_halalas)})


def payouts_configured():
    """Automatic consultant payouts need the secret key and HISN's Moyasar payout account."""
    key = settings.MOYASAR_SECRET_KEY
    return bool(key and key.startswith(("sk_test_", "sk_live_")) and settings.MOYASAR_PAYOUT_SOURCE_ID)


def create_payout(*, given_id, amount_halalas, iban, name, mobile, city, comment, metadata):
    return _request("POST", "/payouts", json={
        "source_id": settings.MOYASAR_PAYOUT_SOURCE_ID, "given_id": str(given_id), "amount": int(amount_halalas),
        "purpose": settings.MOYASAR_PAYOUT_PURPOSE, "comment": comment[:200],
        "destination": {"type": "bank", "iban": iban, "name": name[:140], "mobile": mobile, "country": "SA",
                        "city": city[:60]},
        "metadata": {key: str(value) for key, value in metadata.items()},
    })


def fetch_payout(provider_id):
    return _request("GET", f"/payout/{provider_id}")


def hosted_checkout(method, checkout_id=None, *, payload=None, cancel=False):
    path = "/checkouts" if checkout_id is None else f"/checkouts/{checkout_id}"
    if cancel:
        path += "/cancel"
    try:
        data = _request(method, path, json=payload)
    except ValueError as error:
        raise MoyasarError("invalid_response") from error
    if not isinstance(data, dict):
        raise MoyasarError("invalid_response")
    return data


def checkout_url_for(data):
    for key in ("url", "checkout_url", "transaction_url"):
        value = data.get(key)
        if isinstance(value, str) and value.startswith("https://"):
            return value
    return f"https://checkout.moyasar.com/subscriptions/{data['id']}"
