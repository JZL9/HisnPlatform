from billing import moyasar


def refund_payment(provider_payment_id, amount_halalas):
    """Refund through Moyasar when it is configured; otherwise (demo, tests, no keys) record only.

    Returns "refunded" or "mocked". Raises moyasar.MoyasarError when Moyasar refuses.
    """
    if not moyasar.is_configured() or not provider_payment_id:
        return "mocked"
    data = moyasar.refund_payment(provider_payment_id, amount_halalas)
    if str(data.get("id")) != str(provider_payment_id) or int(data.get("refunded") or 0) < amount_halalas:
        raise moyasar.MoyasarError("refund_mismatch")
    return "refunded"
