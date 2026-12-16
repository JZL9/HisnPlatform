from django.utils.translation import gettext_lazy as _

SIGNALS = {
    "payment_change": (
        _("Payment change request"),
        _("The message asks to pay to new or changed bank details. This is the most common invoice fraud pattern."),
    ),
    "vendor_domain_mismatch": (
        _("Sender differs from the known supplier"),
        _("The sender's domain is not the supplier domain you gave."),
    ),
    "vendor_lookalike": (
        _("Lookalike of the supplier domain"),
        _("The sender's domain looks very similar to the supplier domain but is different."),
    ),
    "account_suffix_mismatch": (
        _("Account number differs from what you expect"),
        _("No account number in the message ends with the digits you expected."),
    ),
    "reply_to_mismatch": (
        _("Replies go somewhere else"),
        _("The Reply-To address uses a different domain from the sender."),
    ),
    "display_name_mismatch": (
        _("Display name hides another address"),
        _("The visible sender name contains an email address from a different domain."),
    ),
    "misleading_link": (
        _("Link text does not match its destination"),
        _("A link shows one address but points to a different domain. HISN did not open it."),
    ),
    "urgency": (
        _("Pressure to act quickly"),
        _("The message pushes for immediate action, which discourages checking."),
    ),
    "secrecy": (
        _("Request for secrecy"),
        _("The message asks you not to tell or call anyone."),
    ),
    "free_mail_sender": (
        _("Free email service"),
        _("The sender uses a free email service, which is unusual for company invoices."),
    ),
}

UNKNOWNS = {
    "no_headers": _("No sender headers were included, so the sender could not be compared."),
    "headers_unverified": _("Pasted headers can be edited by anyone and were not verified."),
    "no_vendor_reference": _("No known supplier domain was given, so the sender could not be compared with it."),
    "no_account_number": _("No account number was found to compare with the expected digits."),
    "sender_unknown": _("The sender address could not be read."),
}

EVENT_KINDS = {
    "created": _("Created"),
    "assigned": _("Assigned"),
    "verified": _("Independent check recorded"),
    "close": _("Closed"),
    "escalate": _("Escalated"),
}

VERDICTS = {
    "suspicious": _("Suspicious"),
    "inconclusive": _("Inconclusive"),
    "no_signals": _("No warning signs found by the rules"),
}


def describe(signals):
    rows = []
    for signal in signals:
        if signal["code"] in SIGNALS:
            title, explanation = SIGNALS[signal["code"]]
        else:  # codes from reported emails (mailguard) carry one plain sentence each
            from mailguard.labels import REASONS

            title, explanation = REASONS.get(signal["code"], signal["code"]), ""
        rows.append({**signal, "title": title, "explanation": explanation})
    return rows
