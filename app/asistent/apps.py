from django.apps import AppConfig
from django.utils.translation import gettext_lazy


class AsistentConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "asistent"
    verbose_name = gettext_lazy("Asistentul președintelui")

    def ready(self):
        from . import signals  # noqa: F401
