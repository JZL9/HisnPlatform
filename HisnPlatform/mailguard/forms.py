import re

from django import forms
from django.utils.translation import gettext_lazy as _

from .models import Mode, SenderRule

VALUE = re.compile(r"^(?:[\w.+-]+@)?[a-z0-9-]+(?:\.[a-z0-9-]+)+$", re.I)


class ModeForm(forms.Form):
    mode = forms.ChoiceField(label=_("What HISN may do"), choices=Mode.choices, widget=forms.RadioSelect)
    confirm = forms.BooleanField(label=_("I am the owner and I approve this level of access."), required=True)


class ThresholdForm(forms.Form):
    flag = forms.IntegerField(label=_("Flag from confidence"), min_value=1, max_value=100)
    quarantine = forms.IntegerField(label=_("Quarantine from confidence"), min_value=1, max_value=100)
    block = forms.IntegerField(label=_("Block from confidence"), min_value=1, max_value=100)
    covered = forms.CharField(label=_("Covered mailboxes"), required=False,
                              help_text=_("One address per line. Empty means every mailbox the access allows."),
                              widget=forms.Textarea(attrs={"rows": 3}))

    def clean(self):
        data = super().clean()
        if all(k in data for k in ("flag", "quarantine", "block")) and not data["flag"] <= data["quarantine"] <= data["block"]:
            raise forms.ValidationError(_("Thresholds must rise: flag, then quarantine, then block."))
        return data

    def clean_covered(self):
        lines = [line.strip().lower() for line in self.cleaned_data["covered"].splitlines() if line.strip()]
        for line in lines:
            if not re.fullmatch(r"[\w.+-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+", line) or len(line) > 254:
                raise forms.ValidationError(_("%(value)s is not an email address.") % {"value": line[:60]})
        return lines[:200]


class SenderRuleForm(forms.Form):
    kind = forms.ChoiceField(label=_("List"), choices=[(SenderRule.Kind.ALLOW, _("Allow")),
                                                       (SenderRule.Kind.BLOCK, _("Block"))])
    value = forms.CharField(label=_("Address or domain"), max_length=254)

    def clean_value(self):
        value = self.cleaned_data["value"].strip().lower()
        if not VALUE.match(value):
            raise forms.ValidationError(_("Enter an email address or a domain."))
        return value


class ReleaseForm(forms.Form):
    learn = forms.BooleanField(label=_("Trust this sender from now on"), required=False)


class GoogleConsentForm(forms.Form):
    admin_email = forms.EmailField(label=_("Google Workspace admin address"))
