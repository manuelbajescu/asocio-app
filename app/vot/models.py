"""Votul pe punctele ordinii de zi (INIT 5.B).

Un punct supus votului primește, la deschidere, un `VotPunct`. Unitatea de vot este
apartamentul la adunarea generală (coproprietarii au un singur vot pe apartament) și membrul
cu drept de vot la ședința comitetului. Fiecare vot e un rând `Vot`, care nu se modifică:
schimbarea votului anulează rândul vechi și creează unul nou, cu legătură între ele.

Votul din aplicație cere verificarea identității cu cod de unică folosință (aplicația
`verificare`), legat de opțiunea aleasă. Votul din sală și cel prin reprezentant le consemnează
conducerea, cu numele celui care a consemnat. La închidere rezultatul se îngheață, iar amprenta
SHA-256 a tuturor voturilor valabile se păstrează, ca o modificare ulterioară să se vadă.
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


class VotPunct(models.Model):
    class Stare(models.TextChoices):
        DESCHIS = "deschis", "Vot deschis"
        INCHIS = "inchis", "Vot închis"

    class Numarare(models.TextChoices):
        NUMAR = "numar", "după numărul de apartamente (proprietari)"
        COTA = "cota", "după cotele-părți indivize"
        AMBELE = "ambele", "după apartamente și după cotele-părți"
        MEMBRI = "membri", "după membrii comitetului"

    punct = models.OneToOneField(PunctOrdineZi, on_delete=models.PROTECT, related_name="vot")
    stare = models.CharField(max_length=10, choices=Stare.choices, default=Stare.DESCHIS)
    majoritate = models.CharField(max_length=15, blank=True, help_text="Copiată de la punct la deschidere.")
    numarare = models.CharField(max_length=10, choices=Numarare.choices)
    deschis_la = models.DateTimeField(default=timezone.now)
    deschis_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    inchis_la = models.DateTimeField(null=True, blank=True)
    inchis_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="+")
    rezultat = models.JSONField("rezultatul înghețat la închidere", default=dict, blank=True)
    adoptat = models.BooleanField(null=True)
    amprenta = models.CharField("amprenta SHA-256 a voturilor la închidere", max_length=64, blank=True)

    class Meta:
        verbose_name = "vot pe punct"
        verbose_name_plural = "voturi pe puncte"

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
        PENTRU = "pentru", "Pentru"
        IMPOTRIVA = "impotriva", "Împotrivă"
        ABTINERE = "abtinere", "Abținere"

    class Cale(models.TextChoices):
        APLICATIE = "aplicatie", "Din aplicație, verificat cu cod"
        SALA = "sala", "În sală, consemnat de secretar"
        REPREZENTANT = "reprezentant", "Prin reprezentant, consemnat de secretar"

    vot_punct = models.ForeignKey(VotPunct, on_delete=models.PROTECT, related_name="voturi")
    participant = models.ForeignKey(Participant, on_delete=models.PROTECT, related_name="voturi")
    apartament = models.ForeignKey(Apartament, null=True, blank=True, on_delete=models.PROTECT, related_name="+",
                                   help_text="Gol la ședința comitetului (votează membrul).")
    cota = models.DecimalField(max_digits=7, decimal_places=4, default=Decimal(0))
    optiune = models.CharField(max_length=10, choices=Optiune.choices)
    cale = models.CharField(max_length=15, choices=Cale.choices)
    prezenta = models.CharField("prezența votantului în momentul votului", max_length=15, blank=True)
    verificare = models.ForeignKey("verificare.Verificare", null=True, blank=True, on_delete=models.PROTECT,
                                   related_name="voturi")
    hash_continut = models.CharField(max_length=64, blank=True)
    inregistrat_la = models.DateTimeField(default=timezone.now)
    inregistrat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                       related_name="+")
    anulat_la = models.DateTimeField(null=True, blank=True)
    inlocuit_de = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        verbose_name = "vot"
        verbose_name_plural = "voturi"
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
