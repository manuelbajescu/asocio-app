from django.apps import AppConfig
from django.utils.translation import gettext_lazy


class RegistreConfig(AppConfig):
    name = "registre"
    verbose_name = gettext_lazy("Registre")
