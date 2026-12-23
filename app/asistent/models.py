"""The president's assistant: settings, drafts, photos and usage.

Drafts live here, apart from the association's records. Nothing the model returns reaches the records until
the president reviews it and saves it, through the same checks as the ordinary import.
"""
import uuid
from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy


class SetariAsistent(models.Model):
    """One row (pk=1). Off until the president turns it on."""

    class Furnizor(models.TextChoices):
        ANTHROPIC = "anthropic", "Anthropic (Claude)"

    class Model(models.TextChoices):
        PRECIS = "precis", gettext_lazy("Precis")
        ECONOMIC = "economic", gettext_lazy("Economic")

    activ = models.BooleanField(default=False)
    furnizor = models.CharField(max_length=20, choices=Furnizor.choices, default=Furnizor.ANTHROPIC)
    model = models.CharField(max_length=20, choices=Model.choices, default=Model.PRECIS)
    limita_usd = models.DecimalField(
        gettext_lazy("limita pe lună, în dolari"), max_digits=5, decimal_places=0, default=Decimal("5"),
        validators=[MinValueValidator(1), MaxValueValidator(200)])
    # Encrypted (asistent.criptare); only the last characters can ever be shown.
    cheie_criptata = models.TextField(blank=True, editable=False)
    cheie_sfarsit = models.CharField(max_length=4, blank=True, editable=False)
    cheie_verificata_la = models.DateTimeField(null=True, blank=True, editable=False)
    # Who gave the key and accepted the data note; without their mandate the key is deleted (asistent.signals).
    cheie_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="+", editable=False)

    class Meta:
        verbose_name = gettext_lazy("setările asistentului")
        verbose_name_plural = gettext_lazy("setările asistentului")

    def __str__(self):
        return "Setările asistentului"

    @classmethod
    def curente(cls):
        return cls.objects.get_or_create(pk=1)[0]


class Ciorna(models.Model):
    """Something the assistant prepares and the president checks. Deleted once saved or given up."""

    class Stare(models.TextChoices):
        ASTEPTARE = "asteptare", gettext_lazy("în așteptare")
        IN_LUCRU = "in_lucru", gettext_lazy("în lucru")
        GATA = "gata", gettext_lazy("de verificat")
        ESUATA = "esuata", gettext_lazy("nu a reușit")

    cod = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    # A key of asistent.sarcini.SARCINI, "raspuns" for an answer to a question, "" until the assistant recognises it
    sarcina = models.CharField(max_length=20, blank=True, default="lista")
    text = models.TextField(blank=True)  # what the president wrote
    # The closed meeting whose minutes are being completed
    sedinta = models.ForeignKey("sedinte.Sedinta", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    stare = models.CharField(max_length=10, choices=Stare.choices, default=Stare.ASTEPTARE, db_index=True)
    eroare = models.CharField(max_length=30, blank=True, help_text="A code from asistent.furnizori.MESAJE.")
    # The staircase to use where the paper doesn't say
    scara = models.CharField(max_length=20, blank=True)
    # {"randuri": [...], "campuri": {...}, "observatii": "..."}, depending on the task
    date = models.JSONField(default=dict, blank=True)
    creata_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    creata_la = models.DateTimeField(default=timezone.now)
    in_coada_la = models.DateTimeField(default=timezone.now)
    pornita_la = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = gettext_lazy("ciornă")
        verbose_name_plural = gettext_lazy("ciorne")
        ordering = ["-creata_la"]

    def __str__(self):
        return f"Ciorna {self.cod}"

    @property
    def in_curs(self) -> bool:
        return self.stare in (self.Stare.ASTEPTARE, self.Stare.IN_LUCRU)

    @property
    def titlu(self) -> str:
        from .sarcini import titlu

        return titlu(self.sarcina)

    @property
    def icon(self) -> str:
        from .sarcini import SARCINI

        s = SARCINI.get(self.sarcina)
        return s.icon if s else "asistent"

    @property
    def randuri(self) -> list:
        return self.date.get("randuri", [])


def _cale_poza(poza, nume):
    """A random name: phones put dates and places in file names."""
    return f"asistent/{uuid.uuid4().hex}.{nume.rsplit('.', 1)[-1]}"


class Poza(models.Model):
    ciorna = models.ForeignKey(Ciorna, on_delete=models.CASCADE, related_name="poze")
    fisier = models.FileField(upload_to=_cale_poza)
    ordine = models.PositiveSmallIntegerField(default=0)
    # Turned upright, resized and stripped of metadata (location, phone model). Only then sent or shown.
    pregatita = models.BooleanField(default=False)

    class Meta:
        verbose_name = gettext_lazy("poză")
        verbose_name_plural = gettext_lazy("poze")
        ordering = ["ordine", "pk"]


class Consum(models.Model):
    """One request to the provider and its estimated cost. Reserved at the maximum before the request, then
    corrected with the reported tokens, so an interrupted request can't slip past the monthly limit."""

    creat_la = models.DateTimeField(default=timezone.now, db_index=True)
    model = models.CharField(max_length=60)
    tokeni_intrare = models.PositiveIntegerField(default=0)
    tokeni_iesire = models.PositiveIntegerField(default=0)
    cost_usd = models.DecimalField(max_digits=9, decimal_places=5, default=0)
    rezervat = models.BooleanField(default=False)

    class Meta:
        verbose_name = gettext_lazy("consum")
        verbose_name_plural = gettext_lazy("consum")
