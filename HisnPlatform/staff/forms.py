from django import forms
from django.utils.translation import gettext_lazy as _

from core.forms import BootstrapFormMixin

from .models import Level, StaffGroup


class AcceptInvitationForm(BootstrapFormMixin, forms.Form):
    display_name = forms.CharField(label=_("Your name"), max_length=120)
    password = forms.CharField(label=_("Password"), widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))


class TokenForm(BootstrapFormMixin, forms.Form):
    token = forms.CharField(label=_("Code"), max_length=40,
                            widget=forms.TextInput(attrs={"autocomplete": "one-time-code", "inputmode": "numeric"}))


class InviteStaffForm(BootstrapFormMixin, forms.Form):
    email = forms.EmailField(label=_("Email"))
    group = forms.ChoiceField(label=_("Group"), choices=StaffGroup.choices)
    level = forms.ChoiceField(label=_("Level"), choices=Level.choices)
    reason = forms.CharField(label=_("Reason"), max_length=500, required=False)


class MembershipForm(BootstrapFormMixin, forms.Form):
    group = forms.ChoiceField(label=_("Group"), choices=StaffGroup.choices)
    level = forms.ChoiceField(label=_("Level"), choices=Level.choices)
    reason = forms.CharField(label=_("Reason"), max_length=500, required=False)


class ReasonForm(BootstrapFormMixin, forms.Form):
    reason = forms.CharField(label=_("Reason"), max_length=500)


class NoteForm(BootstrapFormMixin, forms.Form):
    body = forms.CharField(label=_("Note"), max_length=2000, widget=forms.Textarea(attrs={"rows": 3}))


class AssignForm(BootstrapFormMixin, forms.Form):
    assignee = forms.IntegerField(widget=forms.HiddenInput)
    reason = forms.CharField(label=_("Reason"), max_length=500, required=False)


class SettingForm(BootstrapFormMixin, forms.Form):
    value = forms.CharField(label=_("Value"), max_length=20)
    reason = forms.CharField(label=_("Reason"), max_length=500)
