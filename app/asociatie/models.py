"""Asociația, structura imobilului, persoanele, proprietățile, mandatele și acordurile.

O instanță = o asociație, deci `Asociatie` are un singur rând (pk=1).
"""
import hashlib
import re
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class Asociatie(models.Model):
    denumire = models.CharField("denumire", max_length=200)
    cif = models.CharField("cod de identificare fiscală", max_length=20, blank=True)
    nr_inregistrare = models.CharField(
        "înregistrare", max_length=200, blank=True,
        help_text="Ex.: Încheierea nr. 1234/2009 a Judecătoriei Sectorului 3",
    )
    data_infiintare = models.DateField("data înființării", null=True, blank=True)
    adresa = models.CharField("adresa imobilului", max_length=250, blank=True)
    localitate = models.CharField("localitate", max_length=100, blank=True)
    judet = models.CharField("județ / sector", max_length=100, blank=True)
    email = models.EmailField("e-mail de contact", blank=True)
    telefon = models.CharField("telefon de contact", max_length=20, blank=True)
    actualizata_la = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = verbose_name_plural = "asociația"

    def __str__(self):
        return self.denumire

    @classmethod
    def curenta(cls):
        obj, _ = cls.objects.get_or_create(pk=1, defaults={"denumire": settings.ASOCIO_NAME})
        return obj


class Scara(models.Model):
    denumire = models.CharField("scara", max_length=20, unique=True)
    ordine = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = "scară"
        verbose_name_plural = "scări"
        ordering = ["ordine", "denumire"]

    def __str__(self):
        return f"Scara {self.denumire}"


def _numar_sortare(numar: str) -> int:
    m = re.match(r"\d+", numar or "")
    return int(m.group()) if m else 0


class Apartament(models.Model):
    scara = models.ForeignKey(Scara, verbose_name="scara", null=True, blank=True, on_delete=models.PROTECT,
                              related_name="apartamente")
    numar = models.CharField("număr", max_length=10)
    numar_sortare = models.PositiveIntegerField(default=0, editable=False)
    etaj = models.CharField("etaj", max_length=10, blank=True)
    nr_camere = models.PositiveSmallIntegerField("camere", null=True, blank=True)
    suprafata_utila = models.DecimalField("suprafața utilă (m²)", max_digits=7, decimal_places=2,
                                          null=True, blank=True)
    cota_parte = models.DecimalField(
        "cota-parte indiviză (%)", max_digits=7, decimal_places=4, null=True, blank=True,
        help_text="Din actul de proprietate, în procente (ex. 1,5625).",
    )
    observatii = models.TextField("observații", blank=True)

    class Meta:
        verbose_name = "apartament"
        verbose_name_plural = "apartamente"
        ordering = ["scara__ordine", "scara__denumire", "numar_sortare", "numar"]
        constraints = [models.UniqueConstraint(fields=["scara", "numar"], name="apartament_unic_pe_scara")]

    def __str__(self):
        return f"Ap. {self.numar}" + (f" · Sc. {self.scara.denumire}" if self.scara_id else "")

    def save(self, *args, **kwargs):
        self.numar_sortare = _numar_sortare(self.numar)
        super().save(*args, **kwargs)

    def proprietati_active(self):
        return self.proprietati.filter(Proprietate.Q_ACTIVA).select_related("persoana")


class Persoana(models.Model):
    """Un om din asociație: proprietar, coproprietar, membru în conducere.

    Contul (`utilizator`) apare abia după înrolare. Contactele sunt definite de președinte.
    """

    prenume = models.CharField("prenume", max_length=100)
    nume = models.CharField("nume", max_length=100)
    email = models.EmailField("e-mail", blank=True)
    telefon = models.CharField("telefon", max_length=20, blank=True)
    utilizator = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                      related_name="persoana")
    observatii = models.TextField("observații", blank=True)
    creata_la = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "persoană"
        verbose_name_plural = "persoane"
        ordering = ["nume", "prenume"]

    def __str__(self):
        return self.nume_complet

    @classmethod
    def proprietari_actuali(cls):
        """Persoanele cu cel puțin o proprietate activă (fără mandatari sau foști proprietari)."""
        return cls.objects.filter(pk__in=Proprietate.objects.filter(Proprietate.Q_ACTIVA).values("persoana"))

    @property
    def nume_complet(self):
        return f"{self.prenume} {self.nume}".strip()

    @property
    def initiale(self):
        return ((self.prenume[:1] + self.nume[:1]) or "?").upper()

    def proprietati_active(self):
        return self.proprietati.filter(Proprietate.Q_ACTIVA).select_related("apartament", "apartament__scara")

    def mandate_active(self):
        return self.mandate.filter(Mandat.Q_ACTIV)

    def acord_activ(self, canal):
        return self.acorduri.filter(canal=canal, retras_la__isnull=True).order_by("-acordat_la").first()

    def ultima_invitatie(self):
        return self.invitatii.order_by("-creata_la").first()

    @property
    def stare_inrolare(self):
        """(cod, etichetă) pentru afișare."""
        if self.utilizator_id and self.utilizator.has_usable_password():
            return "inrolat", "Înrolat"
        inv = self.ultima_invitatie()
        if inv is None:
            return ("neinvitat", "Neinvitat") if (self.email or self.telefon) else ("fara_contact", "Fără contact")
        if inv.este_valida:
            return "invitat", "Invitat"
        return "expirata", "Invitație expirată"


class Proprietate(models.Model):
    """Legătura persoană ↔ apartament, cu perioadă (istoria rămâne)."""

    class Tip(models.TextChoices):
        PROPRIETAR = "proprietar", "Proprietar"
        COPROPRIETAR = "coproprietar", "Coproprietar"

    Q_ACTIVA = Q(data_sfarsit__isnull=True)

    persoana = models.ForeignKey(Persoana, on_delete=models.CASCADE, related_name="proprietati")
    apartament = models.ForeignKey(Apartament, on_delete=models.CASCADE, related_name="proprietati")
    tip = models.CharField("calitate", max_length=20, choices=Tip.choices, default=Tip.PROPRIETAR)
    cota_detinere = models.CharField("cota de deținere", max_length=20, blank=True, help_text="Ex.: 1/2")
    contact_principal = models.BooleanField("contact principal al apartamentului", default=True)
    act_proprietate = models.CharField("actul de proprietate", max_length=200, blank=True)
    data_inceput = models.DateField("de la", default=timezone.localdate)
    data_sfarsit = models.DateField("până la", null=True, blank=True)

    class Meta:
        verbose_name = "proprietate"
        verbose_name_plural = "proprietăți"
        ordering = ["-contact_principal", "persoana__nume"]

    def __str__(self):
        return f"{self.persoana} · {self.apartament}"


class Mandat(models.Model):
    """Rol de conducere cu perioadă, ca istoria conducerii să rămână corectă (INIT 4.1)."""

    class Rol(models.TextChoices):
        PRESEDINTE = "presedinte", "Președinte"
        COMITET = "comitet", "Membru în comitetul executiv"
        CENZOR = "cenzor", "Cenzor"

    Q_ACTIV = Q(data_sfarsit__isnull=True)

    persoana = models.ForeignKey(Persoana, on_delete=models.CASCADE, related_name="mandate")
    rol = models.CharField("rol", max_length=20, choices=Rol.choices)
    data_inceput = models.DateField("de la", default=timezone.localdate)
    data_sfarsit = models.DateField("până la", null=True, blank=True)
    hotarare = models.CharField("hotărârea de alegere", max_length=200, blank=True,
                                help_text="Ex.: Hotărârea AG nr. 3 din 12.03.2025")

    class Meta:
        verbose_name = "mandat"
        verbose_name_plural = "mandate"
        ordering = ["data_sfarsit", "rol", "-data_inceput"]

    def __str__(self):
        return f"{self.get_rol_display()}: {self.persoana}"

    @property
    def activ(self):
        return self.data_sfarsit is None


class Canal(models.TextChoices):
    EMAIL = "email", "E-mail"
    SMS = "sms", "SMS"


class AcordComunicare(models.Model):
    """Acordul scris al unui proprietar pentru un canal (INIT 6.2). Nu se șterge: se retrage."""

    class Mod(models.TextChoices):
        APLICATIE = "aplicatie", "În aplicație, cu cod de confirmare"
        HARTIE = "hartie", "Pe hârtie, scanat de președinte"

    persoana = models.ForeignKey(Persoana, on_delete=models.PROTECT, related_name="acorduri")
    canal = models.CharField(max_length=10, choices=Canal.choices)
    contact = models.CharField("adresa sau numărul confirmat", max_length=254)
    versiune_text = models.PositiveSmallIntegerField()
    text = models.TextField("textul acordului, la data acordării")
    mod = models.CharField(max_length=10, choices=Mod.choices)
    acordat_la = models.DateTimeField(default=timezone.now)
    data_semnarii = models.DateField("data semnării", null=True, blank=True)
    document = models.FileField("formularul scanat", upload_to="acorduri/", blank=True)
    inregistrat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                       related_name="+")
    ip = models.GenericIPAddressField(null=True, blank=True)
    retras_la = models.DateTimeField(null=True, blank=True)
    motiv_retragere = models.CharField(max_length=200, blank=True)
    retras_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="+")

    class Meta:
        verbose_name = "acord de comunicare electronică"
        verbose_name_plural = "acorduri de comunicare electronică"
        ordering = ["-acordat_la"]

    def __str__(self):
        return f"{self.persoana} · {self.get_canal_display()} · {'activ' if self.activ else 'retras'}"

    @property
    def activ(self):
        return self.retras_la is None


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class CodConfirmare(models.Model):
    """Cod de 6 cifre trimis pe canalul pentru care se dă acordul. Se păstrează doar hash-ul."""

    VALABIL_MINUTE = 15
    INCERCARI_MAXIME = 5

    persoana = models.ForeignKey(Persoana, on_delete=models.CASCADE, related_name="+")
    canal = models.CharField(max_length=10, choices=Canal.choices)
    contact = models.CharField(max_length=254)
    cod_hash = models.CharField(max_length=64)
    creat_la = models.DateTimeField(auto_now_add=True)
    expira_la = models.DateTimeField()
    incercari = models.PositiveSmallIntegerField(default=0)
    folosit_la = models.DateTimeField(null=True, blank=True)

    @classmethod
    def genereaza(cls, persoana, canal, contact):
        cls.objects.filter(persoana=persoana, canal=canal, folosit_la__isnull=True).update(
            expira_la=timezone.now())
        cod = f"{secrets.randbelow(10**6):06d}"
        obj = cls.objects.create(
            persoana=persoana, canal=canal, contact=contact, cod_hash=_hash(f"{persoana.pk}:{cod}"),
            expira_la=timezone.now() + timedelta(minutes=cls.VALABIL_MINUTE),
        )
        return obj, cod

    @property
    def valid(self):
        return self.folosit_la is None and self.expira_la > timezone.now() and self.incercari < self.INCERCARI_MAXIME

    def verifica(self, cod: str) -> bool:
        if not self.valid:
            return False
        self.incercari += 1
        ok = secrets.compare_digest(self.cod_hash, _hash(f"{self.persoana_id}:{cod.strip()}"))
        if ok:
            self.folosit_la = timezone.now()
        self.save(update_fields=["incercari", "folosit_la"])
        return ok


class Eveniment(models.Model):
    """Jurnal de audit: cine, ce, când, de unde."""

    cand = models.DateTimeField(default=timezone.now, db_index=True)
    utilizator = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    actiune = models.CharField(max_length=50)
    descriere = models.TextField()
    persoana = models.ForeignKey(Persoana, null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="evenimente")
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        verbose_name = "eveniment din jurnal"
        verbose_name_plural = "jurnal de audit"
        ordering = ["-cand"]

    def __str__(self):
        return f"{self.cand:%d.%m.%Y %H:%M} · {self.descriere}"
