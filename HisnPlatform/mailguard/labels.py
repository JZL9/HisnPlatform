from django.utils.translation import gettext_lazy as _

REASONS = {
    "blocklisted_sender": _("The sender is on your block list."),
    "allowlisted_sender": _("The sender is on your allow list."),
    "dmarc_fail": _("The sender's domain failed DMARC, so the From address may be forged."),
    "spf_fail": _("The sending server is not allowed by the domain's SPF record."),
    "dkim_fail": _("The DKIM signature did not verify."),
    "reply_to_mismatch": _("Replies would go to a different domain than the sender's."),
    "return_path_mismatch": _("The bounce address belongs to a different domain."),
    "first_time_sender": _("First message from this sender."),
    "display_name_impersonation": _("The display name matches someone in your team, but the address is outside your company."),
    "lookalike_domain": _("The domain looks like one of your own domains."),
    "misleading_link": _("A link shows one address but opens another."),
    "ip_link": _("A link points to a bare IP address."),
    "punycode_link": _("A link uses look-alike international characters."),
    "url_shortener": _("A link is hidden behind a URL shortener."),
    "risky_attachment": _("An attachment type that can run code."),
    "macro_attachment": _("An Office attachment that can contain macros."),
    "encrypted_archive": _("A password-protected archive, which scanners cannot open."),
    "payment_change": _("Asks to pay or change bank details."),
    "urgency": _("Pushes for urgent action."),
    "secrecy": _("Asks to keep it secret or not to call."),
    "ai_assessment": _("AI review of the signals above."),
    "reported_by_staff": _("An employee reported this message."),
}

MODE_HELP = {
    "monitor": _("Reads and scores messages and alerts you. Nothing changes in mailboxes."),
    "flag": _("Adds a “HISN: Suspicious” category or label to risky messages and alerts you."),
    "quarantine": _("Moves high-confidence phishing to a HISN quarantine folder that you can release from."),
    "block": _("Moves the most certain phishing to deleted items, where it can still be recovered. Nothing is permanently deleted."),
}

PERMISSIONS = {
    ("microsoft365", "read"): ["Mail.Read"],
    ("microsoft365", "write"): ["Mail.ReadWrite"],
    ("google", "read"): ["https://www.googleapis.com/auth/gmail.readonly"],
    ("google", "write"): ["https://www.googleapis.com/auth/gmail.modify"],
    ("fixture", "read"): [_("Sample data only")],
    ("fixture", "write"): [_("Sample data only")],
}
