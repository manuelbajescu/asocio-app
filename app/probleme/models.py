import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy


def _cale_captura(problema, nume):
    """The name on disk says nothing about the reporter's file (phones put dates and places in names)."""
    return f"probleme/{problema.cod}.{nume.rsplit('.', 1)[-1]}"


class Problema(models.Model):
    """A problem reported from inside the app.

    Two kinds, chosen by the reporter: about the app itself (goes to the support team that runs the
    instance: `ASOCIO_SUPPORT_EMAIL` and the hosting console) or about the building (goes to the president
    and never leaves the instance).
    """

    class Destinatie(models.TextChoices):
        APP = "app", gettext_lazy("Aplicația Asocio")
        BLOC = "bloc", gettext_lazy("Blocul sau asociația")

    class Email(models.TextChoices):
        NETRIMIS = "", gettext_lazy("Netrimis")
        TRIMIS = "trimis", gettext_lazy("Trimis")
        EROARE = "eroare", gettext_lazy("Eroare")
        SIMULAT = "simulat", gettext_lazy("Simulat (demo / fără furnizor)")

    class StareSuport(models.TextChoices):
        NOUA = "noua", gettext_lazy("trimis")
        IN_LUCRU = "in_lucru", gettext_lazy("în lucru")
        REZOLVATA = "rezolvata", gettext_lazy("rezolvată")

    cod = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    destinatie = models.CharField(max_length=10, choices=Destinatie.choices)
    text = models.TextField()
    captura = models.FileField(upload_to=_cale_captura, blank=True)
    creata_la = models.DateTimeField(default=timezone.now, db_index=True)
    # Name and contact are copied, so the report still makes sense if the account goes away.
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="probleme")
    autor_nume = models.CharField(max_length=200, blank=True)
    autor_contact = models.CharField(max_length=254, blank=True)
    # Context added automatically
    rol = models.CharField(max_length=20, blank=True)
    pagina = models.CharField(max_length=200, blank=True)
    versiune = models.CharField(max_length=60, blank=True)
    browser = models.CharField(max_length=300, blank=True)
    # About the app: delivery to the support team
    email_stare = models.CharField(max_length=10, choices=Email.choices, blank=True, default="")
    preluata_la = models.DateTimeField(null=True, blank=True, help_text="When the hosting console took the report.")
    stare_suport = models.CharField(max_length=10, choices=StareSuport.choices, default=StareSuport.NOUA,
                                    help_text="Set by the support team in the hosting console.")
    # About the building: closed by the president
    rezolvata_la = models.DateTimeField(null=True, blank=True)
    rezolvata_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="+")

    class Meta:
        verbose_name = gettext_lazy("problemă raportată")
        verbose_name_plural = gettext_lazy("probleme raportate")
        ordering = ["-creata_la"]

    def __str__(self):
        return f"{self.get_destinatie_display()} · {self.rezumat}"

    @property
    def rezumat(self) -> str:
        """The start of the text, on one line (email subjects)."""
        t = " ".join(self.text.split())
        return t if len(t) <= 60 else t[:59].rstrip() + "…"
