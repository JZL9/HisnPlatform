from django import forms
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    PasswordResetForm,
    SetPasswordForm,
)
from django.contrib.auth.password_validation import validate_password
from django.utils.translation import gettext_lazy as _

from core.forms import BootstrapFormMixin

from .models import User


class LoginForm(BootstrapFormMixin, AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = _("Email")
        self.fields["username"].widget.attrs.update({"autocomplete": "username", "inputmode": "email"})


def username_from_email(email):
    """New accounts sign in with their email; the username column is kept for older accounts (A-0.5-2)."""
    base = email[:150]
    candidate, suffix = base, 1
    while User.objects.filter(username__iexact=candidate).exists():
        suffix += 1
        tail = f"-{suffix}"
        candidate = f"{base[:150 - len(tail)]}{tail}"
    return candidate


class _PublicSignUpForm(BootstrapFormMixin, forms.Form):
    """Shared rules for the public sign-up forms. They list their fields explicitly, so posted
    extras such as ``account_type``, ``is_staff`` or ``role`` are never read (UX3)."""

    email = forms.EmailField(label=_("Work email"), max_length=254,
                             widget=forms.EmailInput(attrs={"autocomplete": "email"}))
    password = forms.CharField(label=_("Password"), strip=False,
                               widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(_("An account with this email already exists. Sign in instead."))
        return email

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get("password")
        if password:
            probe = User(username=cleaned.get("email", ""), email=cleaned.get("email", ""))
            try:
                validate_password(password, probe)
            except forms.ValidationError as error:
                self.add_error("password", error)
        return cleaned


class CompanySignUpForm(_PublicSignUpForm):
    company_name = forms.CharField(label=_("Company name"), max_length=120,
                                   widget=forms.TextInput(attrs={"autocomplete": "organization"}))
    plan = forms.CharField(required=False, widget=forms.HiddenInput)
    domain = forms.CharField(required=False, max_length=253, widget=forms.HiddenInput)

    field_order = ("email", "password", "company_name")

    def clean_company_name(self):
        name = " ".join(self.cleaned_data["company_name"].split())
        if not name:
            raise forms.ValidationError(_("Enter your company name."))
        return name


class ConsultantSignUpForm(_PublicSignUpForm):
    full_name = forms.CharField(label=_("Full name"), max_length=150,
                                widget=forms.TextInput(attrs={"autocomplete": "name"}))

    field_order = ("full_name", "email", "password")

    def clean_full_name(self):
        name = " ".join(self.cleaned_data["full_name"].split())
        if not name:
            raise forms.ValidationError(_("Enter your full name."))
        return name


class HisnPasswordResetForm(BootstrapFormMixin, PasswordResetForm):
    pass


class HisnSetPasswordForm(BootstrapFormMixin, SetPasswordForm):
    pass


class HisnPasswordChangeForm(BootstrapFormMixin, PasswordChangeForm):
    pass


class ProfileForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name")
