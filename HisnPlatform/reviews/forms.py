import re

from django import forms
from django.contrib.auth import get_user_model
from django.utils.translation import gettext_lazy as _

from core.forms import BootstrapFormMixin

from .analyzer import MAX_BYTES
from .models import ReviewCase

DOMAIN = re.compile(r"^(?:[a-z0-9-]+\.)+[a-z]{2,63}$")
REDACT_PATTERNS = [
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[email]"),
    (re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){2,7}(?:\s?[A-Z0-9]{1,4})?\b"), "[iban]"),
    (re.compile(r"\+?\d[\d\s-]{7,}\d"), "[number]"),
]


def redact(text):
    for pattern, replacement in REDACT_PATTERNS:
        text = pattern.sub(replacement, text)
    return text[:500]


class ReviewForm(BootstrapFormMixin, forms.Form):
    kind = forms.ChoiceField(label=_("What are you checking?"), choices=ReviewCase.Kind.choices)
    message_text = forms.CharField(
        label=_("Paste the message or payment instructions"), required=False,
        widget=forms.Textarea(attrs={"rows": 10, "autocomplete": "off", "spellcheck": "false"}),
        help_text=_("Include the From and Reply-To lines if you have them. Remove personal information first. The text is analysed in memory and not stored."),
    )
    eml_file = forms.FileField(
        label=_("Or upload a saved email (.eml, up to 256 KB)"), required=False,
        widget=forms.ClearableFileInput(attrs={"accept": ".eml,message/rfc822"}),
    )
    vendor_domain = forms.CharField(label=_("Known supplier domain (optional)"), required=False, max_length=253,
                                    help_text=_("For example supplier.com.sa"))
    expected_account_suffix = forms.CharField(label=_("Last 4 digits of the account you expect (optional)"),
                                              required=False, max_length=4)
    confirm = forms.BooleanField(label=_("I removed personal information that is not needed for the review"))

    def clean_vendor_domain(self):
        value = self.cleaned_data["vendor_domain"].strip().lower().removeprefix("@")
        if value and not DOMAIN.match(value):
            raise forms.ValidationError(_("Enter a domain such as supplier.com."))
        return value

    def clean_expected_account_suffix(self):
        value = self.cleaned_data["expected_account_suffix"].strip()
        if value and not re.fullmatch(r"\d{4}", value):
            raise forms.ValidationError(_("Enter exactly four digits."))
        return value

    def clean_eml_file(self):
        upload = self.cleaned_data.get("eml_file")
        if not upload:
            return None
        if upload.size > MAX_BYTES:
            raise forms.ValidationError(_("The file is larger than 256 KB."))
        if not upload.name.lower().endswith(".eml"):
            raise forms.ValidationError(_("Only .eml files are accepted."))
        return upload

    def clean(self):
        data = super().clean()
        if not data.get("message_text", "").strip() and not data.get("eml_file"):
            raise forms.ValidationError(_("Paste the message text or upload an .eml file."))
        return data


class ReviewAssignForm(BootstrapFormMixin, forms.Form):
    assignee = forms.ModelChoiceField(label=_("Analyst"), queryset=get_user_model().objects.none())

    def __init__(self, *args, organization=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["assignee"].queryset = get_user_model().objects.filter(
            memberships__organization=organization, memberships__role__in=["owner", "analyst"]
        ).order_by("username")
        self.fields["assignee"].label_from_instance = lambda user: user.get_full_name() or user.get_username()


class VerificationForm(BootstrapFormMixin, forms.Form):
    method = forms.ChoiceField(label=_("How was it checked independently?"), choices=ReviewCase.Method.choices)
    outcome = forms.ChoiceField(label=_("Result"), choices=ReviewCase.Outcome.choices)
    note = forms.CharField(label=_("Note"), required=False, max_length=500, widget=forms.Textarea(attrs={"rows": 2}),
                           help_text=_("Email addresses, IBANs and phone numbers are removed automatically."))

    def clean_note(self):
        return redact(self.cleaned_data.get("note", ""))


class DecisionForm(BootstrapFormMixin, forms.Form):
    decision = forms.ChoiceField(choices=[("close", _("Close")), ("escalate", _("Escalate"))])
    reason = forms.CharField(label=_("Reason"), max_length=500, widget=forms.Textarea(attrs={"rows": 2}))

    def clean_reason(self):
        return redact(self.cleaned_data["reason"])
