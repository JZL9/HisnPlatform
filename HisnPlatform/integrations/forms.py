from django import forms
from django.utils.translation import gettext_lazy as _

from core.forms import BootstrapFormMixin
from domains.models import Domain

from .connectors.cloudflare import ZONE_ID_PATTERN


class CloudflareConnectForm(BootstrapFormMixin, forms.Form):
    domain = forms.ModelChoiceField(label=_("Verified domain"), queryset=Domain.objects.none())
    zone_id = forms.CharField(label=_("Zone ID"), max_length=32,
                              help_text=_("Found on the zone overview page in Cloudflare."))
    token = forms.CharField(
        label=_("Read-only API token"), widget=forms.PasswordInput(render_value=False), max_length=200,
        help_text=_("Create a token limited to this zone with Zone Settings Read and Zone Read only."),
    )

    def __init__(self, *args, organization=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["domain"].queryset = Domain.objects.filter(organization=organization, status=Domain.Status.VERIFIED)
        self.fields["zone_id"].widget.attrs["dir"] = "ltr"
        self.fields["token"].widget.attrs.update({"dir": "ltr", "autocomplete": "off"})

    def clean_zone_id(self):
        value = self.cleaned_data["zone_id"].strip().lower()
        if not ZONE_ID_PATTERN.match(value):
            raise forms.ValidationError(_("A zone ID is 32 letters and digits."))
        return value
