import re

from django import forms
from django.utils.translation import gettext_lazy as _

from core.forms import BootstrapFormMixin

from .checks.dns_checks import SELECTOR_PATTERN
from .models import Domain

LABEL_PATTERN = re.compile(r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$|^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+xn--[a-z0-9-]{1,59}$")


def normalize_domain(value):
    name = value.strip().lower()
    name = name.removeprefix("https://").removeprefix("http://")
    name = name.split("/")[0].split(":")[0].rstrip(".")
    try:
        name = name.encode("idna").decode("ascii")
    except UnicodeError as error:
        raise forms.ValidationError(_("Enter a valid domain such as example.com.")) from error
    if len(name) > 253 or not LABEL_PATTERN.match(name):
        raise forms.ValidationError(_("Enter a valid domain such as example.com."))
    return name


class DomainForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Domain
        fields = ("name", "label", "dkim_selector")
        labels = {
            "name": _("Domain"),
            "label": _("Label (optional)"),
            "dkim_selector": _("DKIM selector (optional)"),
        }
        help_texts = {
            "name": _("For example: example.com or an Arabic domain name. Only the name itself is checked."),
            "label": _("A name that helps you recognize it, like 'Online store'."),
            "dkim_selector": _("Your mail service shows this, for example selector1 or google. Without it the DKIM result stays unknown."),
        }

    def clean_name(self):
        name = normalize_domain(self.cleaned_data["name"])
        duplicates = Domain.objects.filter(organization=self.instance.organization, name=name)
        if duplicates.exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(_("You have already added this domain."))
        return name

    def clean_dkim_selector(self):
        selector = self.cleaned_data["dkim_selector"].strip().lower()
        if selector and not SELECTOR_PATTERN.match(selector):
            raise forms.ValidationError(_("Use letters, digits, dots, dashes or underscores only."))
        return selector


class ImportFindingsForm(BootstrapFormMixin, forms.Form):
    data = forms.CharField(
        label=_("Sanitized findings (JSON)"),
        widget=forms.Textarea(attrs={"rows": 8, "dir": "ltr"}),
        max_length=20000,
        help_text=_('A list like [{"title": "...", "severity": "high", "description": "...", "remediation": "..."}]. Remove personal data first.'),
    )
    confirm = forms.BooleanField(label=_("I am authorized to share this assessment and it contains no personal data"))
