from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class ExtensionConfig(AppConfig):
    name = "extension"
    verbose_name = _("Browser extension")
