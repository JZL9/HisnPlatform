from django import forms
from django.utils.translation import gettext_lazy as _

from .models import ConsultantProfile


class BootstrapFormMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-select" if isinstance(field.widget, forms.Select) else "form-control"


class ProfileForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = ConsultantProfile
        fields = (
            "display_name", "bio", "bio_ar", "specialties", "languages", "years_experience",
            "certifications", "portfolio", "portfolio_url", "website_url", "availability",
        )
        help_texts = {
            "specialties": _("Separate specialties with commas."),
            "languages": _("Separate languages with commas."),
            "certifications": _("Include the issuer, credential ID, verification link and expiry where available."),
        }
        widgets = {field: forms.Textarea(attrs={"rows": 4}) for field in ("bio", "bio_ar", "certifications", "portfolio")}


class DirectoryForm(BootstrapFormMixin, forms.Form):
    specialty = forms.CharField(label=_("Specialty"), max_length=100, required=False)
    language = forms.CharField(label=_("Language"), max_length=100, required=False)
    min_rating = forms.DecimalField(label=_("Minimum weighted rating"), min_value=0, max_value=5, required=False)
    sort = forms.ChoiceField(
        label=_("Sort by"), required=False, choices=[("rating", _("Rating")), ("experience", _("Experience"))],
    )


class DecisionForm(BootstrapFormMixin, forms.Form):
    decision = forms.ChoiceField(
        label=_("Decision"),
        choices=[(ConsultantProfile.Status.VERIFIED, _("Approve")), (ConsultantProfile.Status.REJECTED, _("Reject"))],
    )
    reason = forms.CharField(label=_("Reason"), max_length=500, widget=forms.Textarea(attrs={"rows": 3}))
