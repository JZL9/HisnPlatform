from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class BrandwatchConfig(AppConfig):
    name = "brandwatch"
    verbose_name = _("Lookalike domain watch")

    def ready(self):
        from . import jobs  # noqa: F401
