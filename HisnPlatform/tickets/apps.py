from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class TicketsConfig(AppConfig):
    name = "tickets"
    verbose_name = _("Consultation tickets")

    def ready(self):
        from . import ratings  # noqa: F401  (registers moderation adapters)
