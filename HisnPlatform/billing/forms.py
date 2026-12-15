from django import forms
from django.utils.translation import gettext_lazy as _

from core.forms import BootstrapFormMixin


class ConsentForm(BootstrapFormMixin, forms.Form):
    agree_renewal = forms.BooleanField(label=_("I understand the plan renews every month until I cancel"))
    agree_terms = forms.BooleanField(label=_("I accept the subscription terms shown above"))
