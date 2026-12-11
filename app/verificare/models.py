"""Step-up identity verification for actions with evidential value.

A password login is not enough for "I acknowledge" or for voting: at the moment of the
action, the app sends a one-time code to the person's phone or email from the
association's records. The code is bound to a specific object (e.g. version 2 of a document) and to
its SHA-256 fingerprint; if the object changes in the meantime, the code is no longer valid.

Every successful verification gets a sequence number and a hash that includes the previous
verification's hash (`hash_dovada`). Any later change to any database row breaks the chain
and shows up in `manage.py verifica_dovezi`.

Modules using the mechanism (documents, voting) keep a link to `Verificare`
and mark the verification as used (`foloseste`) in the same transaction as their action.
"""
import hashlib
import json
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext as _, gettext_lazy


def sha256(data) -> str:
    if isinstance(data, str):
        data = data.encode()
    return hashlib.sha256(data).hexdigest()


class Verificare(models.Model):
    VALABIL_MINUTE = 10
    INCERCARI_MAXIME = 5

    class Canal(models.TextChoices):
        EMAIL = "email", gettext_lazy("E-mail")
        SMS = "sms", gettext_lazy("SMS")

    persoana = models.ForeignKey("asociatie.Persoana", on_delete=models.PROTECT, related_name="verificari")
    utilizator = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+", help_text=gettext_lazy("Gol când confirmarea vine din linkul primit, fără cont."))
    scop = models.CharField(max_length=40, help_text=gettext_lazy("Ex.: document_confirmare, vot"))
    obiect = models.CharField(max_length=120, help_text=gettext_lazy("Referința exactă, ex. document:5:v2"))
    descriere = models.CharField(max_length=250, help_text=gettext_lazy("Ce confirmă persoana, în cuvinte (apare și în mesajul cu cod)"))
    hash_continut = models.CharField(gettext_lazy("amprenta SHA-256 a conținutului confirmat"), max_length=64)

    canal = models.CharField(max_length=10, choices=Canal.choices)
    contact = models.CharField(max_length=254)
    mesaj = models.ForeignKey("accounts.Mesaj", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    cod_hash = models.CharField(max_length=64)
    creata_la = models.DateTimeField(default=timezone.now)
    expira_la = models.DateTimeField()
    incercari = models.PositiveSmallIntegerField(default=0)
    ip_cerere = models.GenericIPAddressField(null=True, blank=True)

    verificata_la = models.DateTimeField(null=True, blank=True)
    ip = models.GenericIPAddressField(gettext_lazy("IP la confirmare"), null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    folosita_la = models.DateTimeField(null=True, blank=True)

    nr_lant = models.PositiveIntegerField(null=True, blank=True, unique=True)
    hash_anterior = models.CharField(max_length=64, blank=True)
    hash_dovada = models.CharField(max_length=64, blank=True)

    class Meta:
        verbose_name = gettext_lazy("verificare de identitate")
        verbose_name_plural = gettext_lazy("verificări de identitate")
        ordering = ["-creata_la"]
        indexes = [models.Index(fields=["persoana", "obiect"])]

    def __str__(self):
        stare = _("verificată") if self.verificata_la else _("în așteptare")
        return f"{self.persoana} · {self.descriere} · {stare}"

    @staticmethod
    def hash_cod(cod: str, sare: str) -> str:
        return sha256(f"{sare}:{cod}")

    @classmethod
    def genereaza(cls, **kwargs):
        cod = f"{secrets.randbelow(10**6):06d}"
        v = cls(expira_la=timezone.now() + timedelta(minutes=cls.VALABIL_MINUTE), **kwargs)
        v.cod_hash = "-"
        v.save()
        v.cod_hash = cls.hash_cod(cod, f"{v.pk}:{v.persoana_id}:{v.obiect}")
        v.save(update_fields=["cod_hash"])
        return v, cod

    @property
    def in_asteptare(self):
        return (self.verificata_la is None and self.expira_la > timezone.now()
                and self.incercari < self.INCERCARI_MAXIME)

    @property
    def incercari_ramase(self):
        return max(0, self.INCERCARI_MAXIME - self.incercari)

    def potriveste(self, cod: str) -> bool:
        asteptat = self.cod_hash
        return secrets.compare_digest(asteptat, self.hash_cod((cod or "").strip(), f"{self.pk}:{self.persoana_id}:{self.obiect}"))

    def continut_dovada(self) -> dict:
        """The fields covered by the chain hash (key order is fixed)."""
        return {
            "nr": self.nr_lant,
            "persoana": self.persoana_id,
            "utilizator": self.utilizator_id,
            "scop": self.scop,
            "obiect": self.obiect,
            "hash_continut": self.hash_continut,
            "canal": self.canal,
            "contact": self.contact,
            "verificata_la": self.verificata_la.isoformat() if self.verificata_la else None,
            "ip": self.ip,
            "hash_anterior": self.hash_anterior,
        }

    def calculeaza_hash_dovada(self) -> str:
        return sha256(json.dumps(self.continut_dovada(), sort_keys=True, ensure_ascii=False))

    @property
    def cod_dovada(self):
        """Short displayable form of the hash (e.g. on the owner's receipt)."""
        h = self.hash_dovada
        return f"{h[:4]}-{h[4:8]}-{h[8:12]}".upper() if h else ""


class Semnatura(models.Model):
    """Handwritten signature drawn on screen, attached to a code verification (see `semnatura.py`).

    Its SHA-256 is part of the verification's `hash_continut`, so the hash chain covers it."""

    verificare = models.OneToOneField(Verificare, on_delete=models.PROTECT, related_name="semnatura")
    imagine = models.BinaryField(gettext_lazy("imaginea semnăturii (PNG)"))
    sha256 = models.CharField(gettext_lazy("amprenta SHA-256 a imaginii"), max_length=64)
    creata_la = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = gettext_lazy("semnătură olografă")
        verbose_name_plural = gettext_lazy("semnături olografe")

    def __str__(self):
        return _("Semnătura · {verificare}").format(verificare=self.verificare)

    @property
    def data_url(self):
        from .semnatura import data_url
        return data_url(bytes(self.imagine))

    @property
    def integra(self):
        return sha256(bytes(self.imagine)) == self.sha256
