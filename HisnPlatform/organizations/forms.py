from django import forms
from django.utils.translation import gettext_lazy as _

from core.forms import BootstrapFormMixin

from .models import Invitation, Membership, Organization, Role


class OrganizationForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Organization
        fields = ("name",)


class OrganizationSettingsForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Organization
        fields = ("name", "ai_opt_in")
        help_texts = {
            "ai_opt_in": _(
                "When on, owners and analysts may ask DeepSeek for a short explanation. "
                "Only the generic control name, severity and reason are sent, never domain names or customer data."
            ),
        }


class InvitationForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Invitation
        fields = ("email", "role")
        labels = {"role": _("Role")}

    def __init__(self, *args, organization=None, **kwargs):
        self.organization = organization
        super().__init__(*args, **kwargs)

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if Membership.objects.filter(organization=self.organization, user__email__iexact=email).exists():
            raise forms.ValidationError(_("This person is already a member."))
        if self.organization.invitations.filter(
            email__iexact=email, accepted_at__isnull=True, revoked_at__isnull=True
        ).exists():
            raise forms.ValidationError(_("An invitation is already open for this email."))
        return email


class RoleForm(forms.Form):
    role = forms.ChoiceField(choices=Role.choices)


class DeleteWorkspaceForm(BootstrapFormMixin, forms.Form):
    confirm_name = forms.CharField(label=_("Type the company name to confirm"))

    def __init__(self, *args, organization=None, **kwargs):
        self.organization = organization
        super().__init__(*args, **kwargs)

    def clean_confirm_name(self):
        value = self.cleaned_data["confirm_name"].strip()
        if value != self.organization.name:
            raise forms.ValidationError(_("The name does not match."))
        return value
