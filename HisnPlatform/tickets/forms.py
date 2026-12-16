from django import forms
from django.utils.translation import gettext_lazy as _

from consultants.forms import BootstrapFormMixin
from findings.models import Finding

from .models import Rating, RatingReply, Ticket, TicketMessage
from .resolutions import OUTCOMES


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


class QuoteForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Ticket
        fields = ("quote_halalas",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["quote_halalas"].required = True


class DisputeForm(BootstrapFormMixin, forms.Form):
    dispute_reason = forms.CharField(label=_("Dispute reason"), max_length=500, widget=forms.Textarea(attrs={"rows": 3}))


class RatingForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Rating
        fields = ("stars", "expertise", "communication", "timeliness", "comment")
        widgets = {"comment": forms.Textarea(attrs={"rows": 3})}


class ReplyForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = RatingReply
        fields = ("body",)
        widgets = {"body": forms.Textarea(attrs={"rows": 3})}


class OutcomeForm(BootstrapFormMixin, forms.Form):
    outcome = forms.ChoiceField(label=_("Outcome"), choices=OUTCOMES)
    amount_halalas = forms.IntegerField(label=_("Partial refund (halalas)"), min_value=1, required=False)
    reason = forms.CharField(label=_("Reason"), max_length=500, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, quote_halalas, **kwargs):
        super().__init__(*args, **kwargs)
        self.quote_halalas = quote_halalas

    def clean(self):
        cleaned = super().clean()
        amount = cleaned.get("amount_halalas")
        if cleaned.get("outcome") == "partial_refund" and (amount is None or amount >= self.quote_halalas):
            self.add_error("amount_halalas", _("Enter an amount greater than zero and below the quote."))
        return cleaned
