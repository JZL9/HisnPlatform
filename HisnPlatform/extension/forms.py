import re
from urllib.parse import urlsplit

from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator, validate_email
from django.utils.translation import gettext_lazy as _

from .models import WarningSettings

MAX_TRUSTED = 100
COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
HOST_LABEL = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)$")


def normalize_host(value):
    """A bare host name from what an owner typed: an address, a URL or *.example.com."""
    text = value.strip().lower()
    if "://" in text:
        text = urlsplit(text).hostname or ""
    text = text.split("/")[0].removeprefix("*.").rstrip(".")
    try:
        text = text.encode("idna").decode("ascii")
    except UnicodeError:
        return None
    labels = text.split(".")
    if len(text) > 253 or len(labels) < 2 or not all(HOST_LABEL.match(label) for label in labels):
        return None
    return text


class WarningSettingsForm(forms.ModelForm):
    class Meta:
        model = WarningSettings
        fields = ["accent_color", "report_contact", "message", "block_dangerous", "trusted_sites"]
        widgets = {
            "accent_color": forms.TextInput(attrs={"type": "color", "class": "form-control form-control-color"}),
            "message": forms.Textarea(attrs={"rows": 2, "class": "form-control", "maxlength": 280, "dir": "auto"}),
            "report_contact": forms.TextInput(attrs={"class": "form-control", "dir": "ltr",
                                                     "placeholder": "it@example.com"}),
            "block_dangerous": forms.CheckboxInput(attrs={"class": "form-check-input", "role": "switch"}),
            "trusted_sites": forms.Textarea(attrs={"rows": 3, "class": "form-control", "dir": "ltr",
                                                   "placeholder": "intranet.example.com"}),
        }
        help_texts = {
            "accent_color": _("Used for your company's mark on the warning. Danger colours stay the same."),
            "message": _("Shown on every warning, for example who to call. Up to 280 characters."),
            "report_contact": _("An email address or an https:// page. The warning gets a Report to IT button."),
            "block_dangerous": _("Dangerous sites are covered by a full-page block with no way to continue. "
                                 "Suspicious sites still show a warning people can dismiss."),
            "trusted_sites": _("One address per line. These sites and their subdomains never get a warning."),
        }

    def clean_accent_color(self):
        value = self.cleaned_data["accent_color"].strip()
        if value and not COLOR.match(value):
            raise ValidationError(_("Choose a colour such as #0f766e."))
        return value.lower()

    def clean_message(self):
        return " ".join(self.cleaned_data["message"].split())

    def clean_report_contact(self):
        value = self.cleaned_data["report_contact"].strip()
        if not value:
            return ""
        try:
            if value.lower().startswith("https://"):
                URLValidator(schemes=["https"])(value)
            else:
                validate_email(value)
        except ValidationError:
            raise ValidationError(_("Enter an email address or an address that starts with https://.")) from None
        return value

    def clean_trusted_sites(self):
        hosts, bad = [], []
        for entry in re.split(r"[\s,]+", self.cleaned_data["trusted_sites"]):
            if not entry:
                continue
            host = normalize_host(entry)
            if host is None:
                bad.append(entry)
            elif host not in hosts:
                hosts.append(host)
        if bad:
            raise ValidationError(_("Check these addresses: %(sites)s"), params={"sites": ", ".join(bad[:5])})
        if len(hosts) > MAX_TRUSTED:
            raise ValidationError(_("Add at most 100 trusted sites."))
        return "\n".join(hosts)
