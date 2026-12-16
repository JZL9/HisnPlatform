from django import forms
from django.utils.translation import gettext_lazy as _


class DecisionForm(forms.Form):
    decision = forms.ChoiceField(label=_("Decision"), choices=(
        ("publish", _("Publish")), ("hide", _("Hide")), ("delete", _("Delete")),
    ), widget=forms.RadioSelect)
    reason = forms.CharField(label=_("Reason"), required=False, max_length=500,
                             help_text=_("Required to hide or delete. The author sees it."),
                             widget=forms.Textarea(attrs={"rows": 3}))

    def clean(self):
        data = super().clean()
        if data.get("decision") in ("hide", "delete") and not (data.get("reason") or "").strip():
            self.add_error("reason", _("Give a reason to hide or delete."))
        return data


class AppealDecisionForm(forms.Form):
    outcome = forms.ChoiceField(label=_("Decision"), choices=(
        ("overturn", _("Restore the content")), ("uphold", _("Keep the decision")),
    ), widget=forms.RadioSelect)
    reason = forms.CharField(label=_("Reason"), max_length=500, widget=forms.Textarea(attrs={"rows": 3}))


class AppealForm(forms.Form):
    text = forms.CharField(label=_("Why should this be restored?"), max_length=1000,
                           widget=forms.Textarea(attrs={"rows": 4}))


class ReportForm(forms.Form):
    reason = forms.CharField(label=_("What is wrong with this content?"), max_length=500,
                             widget=forms.Textarea(attrs={"rows": 3}))
