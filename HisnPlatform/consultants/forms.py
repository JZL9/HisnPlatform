from django import forms
from django.utils.translation import gettext_lazy as _

from django.utils import timezone

from . import photos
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

    photo_upload = forms.FileField(
        label=_("Photo"), required=False,
        help_text=_("A clear photo of your face helps companies trust you. JPEG, PNG or WebP, up to 5 MB. "
                    "We crop it to a square."),
        widget=forms.FileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}),
    )
    remove_photo = forms.BooleanField(label=_("Remove my photo"), required=False)

    field_order = ["photo_upload", "remove_photo"]

    def __init__(self, *args, demo_profile=False, **kwargs):
        super().__init__(*args, **kwargs)
        if demo_profile:
            for field in ("photo_upload", "remove_photo", "portfolio_url", "website_url"):
                del self.fields[field]
        elif not (self.instance and self.instance.has_photo):
            del self.fields["remove_photo"]
        else:
            self.fields["remove_photo"].widget.attrs["class"] = "form-check-input"

    def clean_photo_upload(self):
        upload = self.cleaned_data.get("photo_upload")
        if upload:
            self._new_photo = photos.process(upload)
        return upload

    def save(self, commit=True):
        profile = super().save(commit=False)
        if getattr(self, "_new_photo", None):
            profile.photo = self._new_photo
            profile.photo_updated_at = timezone.now()
        elif self.cleaned_data.get("remove_photo"):
            profile.photo = None
            profile.photo_updated_at = None
        if commit:
            profile.save()
        return profile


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
