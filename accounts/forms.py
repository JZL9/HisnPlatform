from django import forms
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    PasswordResetForm,
    SetPasswordForm,
    UserCreationForm,
)
from django.utils.translation import gettext_lazy as _

from core.forms import BootstrapFormMixin

from .models import User


class SignUpForm(BootstrapFormMixin, UserCreationForm):
    email = forms.EmailField(label=_("Work email"))

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(_("An account with this email already exists."))
        return email


class LoginForm(BootstrapFormMixin, AuthenticationForm):
    pass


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
