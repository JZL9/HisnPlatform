import csv
from io import StringIO

from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.utils.translation import gettext_lazy as _

from domains.models import Domain

from .models import Campaign, Target

MAX_ROWS = 500
MAX_BYTES = 200 * 1024
CSV_COLUMNS = ["email", "name", "department"]


def verified_domains(organization):
    return set(Domain.objects.filter(
        organization=organization, status=Domain.Status.VERIFIED,
    ).values_list("name", flat=True))


def on_verified_domain(email, domains):
    local, separator, domain = email.rpartition("@")
    if not local or not separator or any(character in email for character in "\r\n\x00"):
        return False
    return any(domain == allowed or domain.endswith("." + allowed) for allowed in domains)


def parse_targets(source, domains, *, has_header):
    reader = csv.reader(StringIO(source, newline=""), strict=True)
    if has_header and next(reader, None) != CSV_COLUMNS:
        raise ValidationError(_("Use the CSV header email,name,department."))
    targets = {}
    bad_lines = []
    count = 0
    while True:
        line = reader.line_num + 1
        row = next(reader, None)
        if row is None:
            break
        if not row:
            continue
        count += 1
        if count > MAX_ROWS:
            raise ValidationError(_("Provide at most 500 target rows."))
        if (has_header and len(row) != 3) or len(row) > 3:
            bad_lines.append(line)
            continue
        email, name, department = (value.strip() for value in (row + ["", ""])[:3])
        try:
            local, domain = email.rsplit("@", 1)
            email = f"{local.lower()}@{domain.encode('idna').decode('ascii').lower()}"
            validate_email(email)
            if (
                not on_verified_domain(email, domains)
                or len(email) > 254 or len(name) > 150 or len(department) > 150
                or any("\x00" in value for value in (name, department))
            ):
                raise ValueError
        except (ValidationError, ValueError):
            bad_lines.append(line)
            continue
        targets.setdefault(email, Target(email=email, name=name, department=department))
    if bad_lines:
        raise ValidationError(
            _("Check lines %(lines)s. Each row must be valid and use a verified workspace domain or subdomain."),
            params={"lines": ", ".join(map(str, bad_lines[:5]))},
        )
    if not targets:
        raise ValidationError(_("Provide at least one target."))
    return list(targets.values())


def team_targets(organization, domains):
    """Workspace members whose email is on a verified domain, as campaign targets."""
    from organizations.models import Membership

    targets = []
    for membership in Membership.objects.filter(organization=organization, user__is_active=True).select_related("user"):
        email = (membership.user.email or "").strip().lower()
        if email and on_verified_domain(email, domains):
            targets.append(Target(email=email, name=membership.user.get_full_name()[:150]))
    return targets


class CampaignForm(forms.ModelForm):
    include_team = forms.BooleanField(
        label=_("Send to everyone in this workspace"), required=False, initial=True,
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
        help_text=_("Members whose email is on one of your verified domains. You can add more people below."),
    )
    acknowledged = forms.BooleanField(
        label=_("I confirm that employees have been informed according to company policy."),
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )
    csv_file = forms.FileField(
        label=_("CSV file"), required=False,
        widget=forms.ClearableFileInput(attrs={"accept": "text/csv", "class": "form-control"}),
        help_text=_("Use UTF-8 with the header email,name,department. Maximum 500 rows and 200 KB."),
    )
    pasted_targets = forms.CharField(
        label=_("Paste targets"), required=False,
        widget=forms.Textarea(attrs={"rows": 5, "class": "form-control"}),
        help_text=_("Use one email per line. To include a name and department, separate the fields with commas."),
    )

    class Meta:
        model = Campaign
        fields = ["name", "template_code", "language", "difficulty", "include_team", "scheduled_at", "acknowledged"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "template_code": forms.Select(attrs={"class": "form-select"}),
            "language": forms.Select(attrs={"class": "form-select"}),
            "difficulty": forms.Select(attrs={"class": "form-select"}),
            "scheduled_at": forms.DateTimeInput(attrs={"type": "datetime-local", "class": "form-control"}),
        }
        help_texts = {"scheduled_at": _("Leave blank to send as soon as you start the campaign.")}

    def __init__(self, *args, organization, **kwargs):
        super().__init__(*args, **kwargs)
        self.organization = organization

    def clean(self):
        cleaned = super().clean()
        upload = cleaned.get("csv_file")
        pasted = cleaned.get("pasted_targets")
        if upload and pasted:
            raise ValidationError(_("Upload a CSV file or paste targets. Choose one method."))
        domains = verified_domains(self.organization)
        team = team_targets(self.organization, domains) if cleaned.get("include_team") else []
        if not upload and not pasted:
            if not team:
                raise ValidationError(_("Choose who receives the test: your team, a CSV file or pasted emails."))
            self.targets = team
            return cleaned
        if upload and upload.content_type != "text/csv":
            raise ValidationError(_("The uploaded file must have the text/csv content type."))
        if (upload.size if upload else len(pasted.encode("utf-8"))) > MAX_BYTES:
            raise ValidationError(_("The target list must be 200 KB or smaller."))
        try:
            source = upload.read(MAX_BYTES + 1).decode("utf-8-sig") if upload else pasted
            extra = parse_targets(source, domains, has_header=bool(upload))
        except (UnicodeError, csv.Error) as error:
            raise ValidationError(_("Use valid UTF-8 CSV for the target list.")) from error
        merged = {target.email: target for target in team}
        merged.update({target.email: target for target in extra})
        if len(merged) > MAX_ROWS:
            raise ValidationError(_("A campaign can have at most 500 people."))
        self.targets = list(merged.values())
        return cleaned
