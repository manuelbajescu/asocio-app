from django.apps import AppConfig
from django.utils.translation import gettext_lazy


class VerificareConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "verificare"
    verbose_name = gettext_lazy("Verificarea identității la confirmări și voturi")
