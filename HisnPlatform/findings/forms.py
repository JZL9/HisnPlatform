from datetime import timedelta

from django import forms
from django.contrib.auth import get_user_model
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.forms import BootstrapFormMixin
from domains.controls import SEVERITY_LABELS

from .models import Finding

STATUS_FILTERS = [
    ("open", _("All open")),
    ("all", _("All")),
    (Finding.Status.OPEN, _("Open, unassigned")),
    (Finding.Status.ASSIGNED, _("Assigned")),
    (Finding.Status.AWAITING, _("Awaiting verification")),
    (Finding.Status.RESOLVED, _("Resolved")),
    (Finding.Status.ACCEPTED, _("Accepted risk")),
]


class FindingFilterForm(BootstrapFormMixin, forms.Form):
    q = forms.CharField(label=_("Search"), required=False, max_length=100)
    status = forms.ChoiceField(label=_("Status"), choices=STATUS_FILTERS, required=False)
    severity = forms.ChoiceField(label=_("Severity"), required=False,
                                 choices=[("", _("Any severity"))] + list(SEVERITY_LABELS.items()))
    source = forms.ChoiceField(label=_("Source"), required=False,
                               choices=[("", _("Any source"))] + list(Finding.Source.choices))
    assignee = forms.ChoiceField(label=_("Assignee"), required=False,
                                 choices=[("", _("Anyone")), ("me", _("Assigned to me")), ("none", _("Unassigned"))])


class AssignForm(BootstrapFormMixin, forms.Form):
    assignee = forms.ModelChoiceField(label=_("Responsible person"), queryset=get_user_model().objects.none())
    due_date = forms.DateField(label=_("Due date"), required=False, widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, *args, organization=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["assignee"].queryset = get_user_model().objects.filter(
            memberships__organization=organization, memberships__role__in=["owner", "analyst"]
        ).order_by("username")
        self.fields["assignee"].label_from_instance = lambda user: user.get_full_name() or user.get_username()

    def clean_due_date(self):
        due = self.cleaned_data.get("due_date")
        if due and due < timezone.localdate():
            raise forms.ValidationError(_("The due date cannot be in the past."))
        return due


class NoteForm(BootstrapFormMixin, forms.Form):
    note = forms.CharField(label=_("Note"), max_length=500, widget=forms.Textarea(attrs={"rows": 2}),
                           help_text=_("Do not paste passwords, keys or personal data."))


class RiskExceptionForm(BootstrapFormMixin, forms.Form):
    reason = forms.CharField(label=_("Why is this risk accepted?"), max_length=500, widget=forms.Textarea(attrs={"rows": 2}))
    expires_on = forms.DateField(label=_("Review again on"), widget=forms.DateInput(attrs={"type": "date"}))

    def clean_expires_on(self):
        value = self.cleaned_data["expires_on"]
        today = timezone.localdate()
        if value <= today or value > today + timedelta(days=180):
            raise forms.ValidationError(_("Choose a date within the next 180 days."))
        return value
