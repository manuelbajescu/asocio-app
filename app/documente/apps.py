from django.apps import AppConfig
from django.utils.translation import gettext_lazy


class DocumenteConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "documente"
    verbose_name = gettext_lazy("Documente și luare la cunoștință")
