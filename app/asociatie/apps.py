from django.apps import AppConfig
from django.utils.translation import gettext_lazy


class AsociatieConfig(AppConfig):
    name = "asociatie"
    verbose_name = gettext_lazy("Asociația, apartamentele și proprietarii")
