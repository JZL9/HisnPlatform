from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class MailguardConfig(AppConfig):
    name = "mailguard"
    verbose_name = _("Email protection")

    def ready(self):
        from . import ai, jobs  # noqa: F401  (register the AI purpose and job handlers)
