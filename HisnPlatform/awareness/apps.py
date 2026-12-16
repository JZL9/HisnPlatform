from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class AwarenessConfig(AppConfig):
    name = "awareness"
    verbose_name = _("Phishing awareness")

    def ready(self):
        from . import jobs  # noqa: F401
