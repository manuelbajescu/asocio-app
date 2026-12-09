"""Voting on agenda items (spec 5.B).

An item put to the vote gets a `VotPunct` when voting opens. The voting unit is
the apartment at the general assembly (co-owners have one vote per apartment) and the member
with voting rights at a committee meeting. Each vote is a `Vot` row that is never modified:
changing a vote cancels the old row and creates a new one, linked to each other.

Voting in the app requires identity verification with a one-time code (the
`verificare` app), bound to the chosen option. Votes in the room and through a representative are recorded
by the board, with the name of whoever recorded them. On closing, the result is frozen, and the
SHA-256 fingerprint of all valid votes is kept, so any later change shows up.
"""
import json
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from asociatie.models import Apartament
from sedinte.models import Participant, PunctOrdineZi
from verificare.models import sha256
from django.utils.translation import gettext_lazy


class VotPunct(models.Model):
    class Stare(models.TextChoices):
        DESCHIS = "deschis", gettext_lazy("Vot deschis")
        INCHIS = "inchis", gettext_lazy("Vot închis")

    class Numarare(models.TextChoices):
        NUMAR = "numar", gettext_lazy("după numărul de apartamente (proprietari)")
        COTA = "cota", gettext_lazy("după cotele-părți indivize")
        AMBELE = "ambele", gettext_lazy("după apartamente și după cotele-părți")
        MEMBRI = "membri", gettext_lazy("după membrii comitetului")

    punct = models.OneToOneField(PunctOrdineZi, on_delete=models.PROTECT, related_name="vot")
    stare = models.CharField(max_length=10, choices=Stare.choices, default=Stare.DESCHIS)
    majoritate = models.CharField(max_length=15, blank=True, help_text=gettext_lazy("Copiată de la punct la deschidere."))
    numarare = models.CharField(max_length=10, choices=Numarare.choices)
    deschis_la = models.DateTimeField(default=timezone.now)
    deschis_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    inchis_la = models.DateTimeField(null=True, blank=True)
    inchis_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="+")
    rezultat = models.JSONField(gettext_lazy("rezultatul înghețat la închidere"), default=dict, blank=True)
    adoptat = models.BooleanField(null=True)
    amprenta = models.CharField(gettext_lazy("amprenta SHA-256 a voturilor la închidere"), max_length=64, blank=True)

    class Meta:
        verbose_name = gettext_lazy("vot pe punct")
        verbose_name_plural = gettext_lazy("voturi pe puncte")

    def __str__(self):
        return f"Vot · {self.punct}"

    @property
    def deschis(self):
        return self.stare == self.Stare.DESCHIS

    @property
    def inchis(self):
        return self.stare == self.Stare.INCHIS

    def voturi_valabile(self):
        return self.voturi.filter(anulat_la__isnull=True)

    def calculeaza_amprenta(self) -> str:
        randuri = [v.continut_amprenta() for v in self.voturi_valabile().order_by("pk")]
        return sha256(json.dumps({"vot_punct": self.pk, "voturi": randuri}, sort_keys=True, ensure_ascii=False))


class Vot(models.Model):
    class Optiune(models.TextChoices):
        PENTRU = "pentru", gettext_lazy("Pentru")
        IMPOTRIVA = "impotriva", gettext_lazy("Împotrivă")
        ABTINERE = "abtinere", gettext_lazy("Abținere")

    class Cale(models.TextChoices):
        APLICATIE = "aplicatie", gettext_lazy("Din aplicație, verificat cu cod")
        SALA = "sala", gettext_lazy("În sală, consemnat de secretar")
        REPREZENTANT = "reprezentant", gettext_lazy("Prin reprezentant, consemnat de secretar")

    vot_punct = models.ForeignKey(VotPunct, on_delete=models.PROTECT, related_name="voturi")
    participant = models.ForeignKey(Participant, on_delete=models.PROTECT, related_name="voturi")
    apartament = models.ForeignKey(Apartament, null=True, blank=True, on_delete=models.PROTECT, related_name="+",
                                   help_text=gettext_lazy("Gol la ședința comitetului (votează membrul)."))
    cota = models.DecimalField(max_digits=7, decimal_places=4, default=Decimal(0))
    optiune = models.CharField(max_length=10, choices=Optiune.choices)
    cale = models.CharField(max_length=15, choices=Cale.choices)
    prezenta = models.CharField(gettext_lazy("prezența votantului în momentul votului"), max_length=15, blank=True)
    verificare = models.ForeignKey("verificare.Verificare", null=True, blank=True, on_delete=models.PROTECT,
                                   related_name="voturi")
    hash_continut = models.CharField(max_length=64, blank=True)
    inregistrat_la = models.DateTimeField(default=timezone.now)
    inregistrat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                       related_name="+")
    anulat_la = models.DateTimeField(null=True, blank=True)
    inlocuit_de = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        verbose_name = gettext_lazy("vot")
        verbose_name_plural = gettext_lazy("voturi")
        ordering = ["vot_punct", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["vot_punct", "apartament"], name="un_vot_valabil_pe_apartament",
                                    condition=Q(anulat_la__isnull=True, apartament__isnull=False)),
            models.UniqueConstraint(fields=["vot_punct", "participant"], name="un_vot_valabil_pe_membru",
                                    condition=Q(anulat_la__isnull=True, apartament__isnull=True)),
        ]

    def __str__(self):
        unde = f"ap. {self.apartament.numar}" if self.apartament_id else str(self.participant.persoana)
        return f"{unde}: {self.get_optiune_display()}"

    @property
    def online(self):
        return self.prezenta == Participant.Prezenta.ONLINE

    def continut_amprenta(self) -> dict:
        return {
            "id": self.pk, "participant": self.participant_id, "apartament": self.apartament_id,
            "cota": str(self.cota), "optiune": self.optiune, "cale": self.cale,
            "verificare": self.verificare_id, "hash_continut": self.hash_continut,
            "inregistrat_la": self.inregistrat_la.isoformat(), "inregistrat_de": self.inregistrat_de_id,
        }
