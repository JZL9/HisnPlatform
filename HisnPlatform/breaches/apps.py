from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class BreachesConfig(AppConfig):
    name = "breaches"
    verbose_name = _("Breached credential alerts")

    def ready(self):
        from . import jobs  # noqa: F401
