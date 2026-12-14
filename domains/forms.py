import re

from django import forms
from django.utils.translation import gettext_lazy as _

from core.forms import BootstrapFormMixin

from .models import Domain

DOMAIN_PATTERN = re.compile(r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


class DomainForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Domain
        fields = ("name", "label")
        labels = {
            "name": _("Domain"),
            "label": _("Label (optional)"),
        }
        help_texts = {
            "name": _("For example: example.com"),
            "label": _("A name that helps you recognize it, like 'Online store'."),
        }

    def clean_name(self):
        name = self.cleaned_data["name"].strip().lower()
        name = name.removeprefix("https://").removeprefix("http://")
        name = name.split("/")[0]

        if not DOMAIN_PATTERN.match(name):
            raise forms.ValidationError(_("Enter a valid domain such as example.com."))

        duplicates = Domain.objects.filter(owner=self.instance.owner, name=name)
        if duplicates.exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(_("You have already added this domain."))

        return name