from django.apps import AppConfig
from django.utils.translation import gettext_lazy


class VotConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "vot"
    verbose_name = gettext_lazy("Vot")
