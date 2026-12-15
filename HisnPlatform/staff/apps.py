from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class StaffConfig(AppConfig):
    name = "staff"
    verbose_name = _("Staff console")

    def ready(self):
        from . import middleware  # noqa: F401  (connects the login signal)
