from django import forms
from django.utils.translation import gettext_lazy as _

from consultants.forms import BootstrapFormMixin
from findings.models import Finding

from .models import Ticket, TicketMessage


class TicketForm(BootstrapFormMixin, forms.ModelForm):
    finding = forms.ModelChoiceField(
        label=_("Related finding"), queryset=Finding.objects.none(), required=False,
        help_text=_("The link is visible only to your workspace."),
    )
    body = forms.CharField(label=_("Describe your request"), max_length=5000, widget=forms.Textarea(attrs={"rows": 5}))

    class Meta:
        model = Ticket
        fields = ("title", "finding")

    def __init__(self, *args, organization, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["finding"].queryset = Finding.objects.filter(organization=organization).order_by("pk")


class MessageForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = TicketMessage
        fields = ("body",)
        widgets = {"body": forms.Textarea(attrs={"rows": 4})}
