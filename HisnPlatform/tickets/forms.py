from decimal import Decimal

from django import forms
from django.utils.translation import gettext_lazy as _, ngettext

from consultants.forms import BootstrapFormMixin
from findings.models import Finding

from .models import MAX_QUOTE_HALALAS, MIN_QUOTE_HALALAS, Rating, RatingReply, Ticket, TicketMessage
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


def to_halalas(riyals):
    return int((riyals * 100).to_integral_value())


class QuoteForm(BootstrapFormMixin, forms.Form):
    """Consultants type riyals; HISN stores whole halalas."""

    quote_sar = forms.DecimalField(
        label=_("Fixed price (SAR)"), max_digits=9, decimal_places=2,
        min_value=Decimal(MIN_QUOTE_HALALAS) / 100, max_value=Decimal(MAX_QUOTE_HALALAS) / 100,
    )

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("quote_sar") is not None:
            cleaned["quote_halalas"] = to_halalas(cleaned["quote_sar"])
        return cleaned


class DisputeForm(BootstrapFormMixin, forms.Form):
    dispute_reason = forms.CharField(label=_("Dispute reason"), max_length=500, widget=forms.Textarea(attrs={"rows": 3}))


class StarRating(forms.RadioSelect):
    """Five Material star icons over plain radio buttons: keyboard and screen readers get a normal radio group."""
    template_name = "widgets/star_rating.html"

    def __init__(self, attrs=None):
        super().__init__(attrs, [(n, n) for n in range(1, 6)])

    def build_attrs(self, base_attrs, extra_attrs=None):
        attrs = super().build_attrs(base_attrs, extra_attrs)
        attrs.pop("class", None)  # the inputs are hidden behind their star labels
        return attrs

    def create_option(self, name, value, label, *args, **kwargs):
        # Translated while rendering, so each visitor gets their own language.
        label = ngettext("%(count)s star", "%(count)s stars", value) % {"count": value}
        return super().create_option(name, value, label, *args, **kwargs)


class RatingForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Rating
        fields = ("stars", "expertise", "communication", "timeliness", "comment")
        widgets = {"stars": StarRating(), "expertise": StarRating(), "communication": StarRating(),
                   "timeliness": StarRating(), "comment": forms.Textarea(attrs={"rows": 3})}


class ReplyForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = RatingReply
        fields = ("body",)
        widgets = {"body": forms.Textarea(attrs={"rows": 3})}


class OutcomeForm(BootstrapFormMixin, forms.Form):
    outcome = forms.ChoiceField(label=_("Outcome"), choices=OUTCOMES)
    amount_sar = forms.DecimalField(label=_("Partial refund (SAR)"), max_digits=9, decimal_places=2,
                                    min_value=Decimal("0.01"), required=False)
    reason = forms.CharField(label=_("Reason"), max_length=500, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, quote_halalas, **kwargs):
        super().__init__(*args, **kwargs)
        self.quote_halalas = quote_halalas

    def clean(self):
        cleaned = super().clean()
        amount = to_halalas(cleaned["amount_sar"]) if cleaned.get("amount_sar") is not None else None
        cleaned["amount_halalas"] = amount
        if cleaned.get("outcome") == "partial_refund" and (amount is None or amount >= self.quote_halalas):
            self.add_error("amount_sar", _("Enter an amount greater than zero and below the quote."))
        return cleaned
