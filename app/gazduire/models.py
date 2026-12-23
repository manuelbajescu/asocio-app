from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy


class Acceptare(models.Model):
    """The association accepted a version of the data processing agreement. A row never changes and is never deleted:
    it holds the exact text and who the parties' data said they were at that moment."""

    versiune = models.CharField(gettext_lazy("versiunea"), max_length=20, unique=True)
    data_versiunii = models.DateField(gettext_lazy("data versiunii"))
    text = models.TextField(gettext_lazy("textul acceptat (HTML)"))
    amprenta = models.CharField(gettext_lazy("amprenta SHA-256 a textului"), max_length=64)
    asociatia = models.JSONField(gettext_lazy("datele asociației la acceptare"), default=dict)
    acceptat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    nume = models.CharField(gettext_lazy("numele președintelui"), max_length=254)
    acceptat_la = models.DateTimeField(default=timezone.now)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-acceptat_la", "-pk"]
        verbose_name = gettext_lazy("acceptare a acordului de prelucrare a datelor")
        verbose_name_plural = gettext_lazy("acceptări ale acordului de prelucrare a datelor")

    def __str__(self):
        return f"{self.versiune} · {self.nume}"
