from django.apps import AppConfig
from django.utils.translation import gettext_lazy


class ProblemeConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "probleme"
    verbose_name = gettext_lazy("Probleme raportate")
