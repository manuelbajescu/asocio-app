from django.apps import AppConfig
from django.utils.translation import gettext_lazy


class GazduireConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "gazduire"
    verbose_name = gettext_lazy("Acordul cu cel care găzduiește aplicația")
