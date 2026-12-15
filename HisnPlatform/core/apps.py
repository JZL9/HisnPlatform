from django.apps import AppConfig
from django.utils.module_loading import autodiscover_modules
from django.utils.translation import gettext_lazy as _


class CoreConfig(AppConfig):
    name = "core"
    verbose_name = _("Core")

    def ready(self):
        autodiscover_modules("jobs")
        from . import ai  # noqa: F401  (registers the finding_explain purpose on the AI gateway)
        from . import checks  # noqa: F401  (deploy checks)
