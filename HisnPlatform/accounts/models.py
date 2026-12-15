from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _


class AccountType(models.TextChoices):
    COMPANY = "company", _("Company")
    CONSULTANT = "consultant", _("Consultant")
    STAFF = "staff", _("Platform staff")


class User(AbstractUser):
    email = models.EmailField(_("email address"), unique=True)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    # Set only by trusted server code: sign-up views (company/consultant) and the
    # staff invitation flow (staff). Never listed in a public form's fields.
    # Unrelated to Django's ``is_staff`` flag, which only opens Django admin.
    account_type = models.CharField(
        max_length=12, choices=AccountType.choices, default=AccountType.COMPANY, db_index=True, editable=False
    )

    @property
    def is_company(self):
        return self.account_type == AccountType.COMPANY

    @property
    def is_consultant(self):
        return self.account_type == AccountType.CONSULTANT

    @property
    def is_platform_staff(self):
        return self.account_type == AccountType.STAFF
