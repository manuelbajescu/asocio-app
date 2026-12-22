"""The association, building structure, people, ownerships, mandates and consents.

One instance = one association, so `Asociatie` has a single row (pk=1).
"""
import hashlib
import re
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _, gettext_lazy


class Asociatie(models.Model):
    denumire = models.CharField(gettext_lazy("denumire"), max_length=200)
    cif = models.CharField(gettext_lazy("cod de identificare fiscală"), max_length=20, blank=True)
    nr_inregistrare = models.CharField(
        gettext_lazy("înregistrare"), max_length=200, blank=True,
        help_text=gettext_lazy("Ex.: Încheierea nr. 1234/2009 a Judecătoriei Sectorului 3"),
    )
    data_infiintare = models.DateField(gettext_lazy("data înființării"), null=True, blank=True)
    adresa = models.CharField(gettext_lazy("adresa imobilului"), max_length=250, blank=True)
    localitate = models.CharField(gettext_lazy("localitate"), max_length=100, blank=True)
    judet = models.CharField(gettext_lazy("județ / sector"), max_length=100, blank=True)
    email = models.EmailField(gettext_lazy("e-mail de contact"), blank=True)
    telefon = models.CharField(gettext_lazy("telefon de contact"), max_length=20, blank=True)
    limba_implicita = models.CharField(
        gettext_lazy("limba implicită"), max_length=5, choices=settings.LANGUAGES, default="ro",
        help_text=gettext_lazy("Limba în care văd aplicația și primesc mesajele cei care nu și-au ales alta în profil."),
    )
    actualizata_la = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = verbose_name_plural = gettext_lazy("asociația")

    def __str__(self):
        return self.denumire

    @classmethod
    def curenta(cls):
        obj, _ = cls.objects.get_or_create(pk=1, defaults={"denumire": settings.ASOCIO_NAME})
        return obj


class Scara(models.Model):
    denumire = models.CharField(gettext_lazy("scara"), max_length=20, unique=True)
    ordine = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = gettext_lazy("scară")
        verbose_name_plural = gettext_lazy("scări")
        ordering = ["ordine", "denumire"]

    def __str__(self):
        return _("Scara {denumire}").format(denumire=self.denumire)


def _numar_sortare(numar: str) -> int:
    m = re.match(r"\d+", numar or "")
    return int(m.group()) if m else 0


class Apartament(models.Model):
    scara = models.ForeignKey(Scara, verbose_name=gettext_lazy("scara"), null=True, blank=True, on_delete=models.PROTECT,
                              related_name="apartamente")
    numar = models.CharField(gettext_lazy("număr"), max_length=10)
    numar_sortare = models.PositiveIntegerField(default=0, editable=False)
    etaj = models.CharField(gettext_lazy("etaj"), max_length=10, blank=True)
    nr_camere = models.PositiveSmallIntegerField(gettext_lazy("camere"), null=True, blank=True)
    suprafata_utila = models.DecimalField(gettext_lazy("suprafața utilă (m²)"), max_digits=7, decimal_places=2,
                                          null=True, blank=True)
    cota_parte = models.DecimalField(
        gettext_lazy("cota-parte indiviză (%)"), max_digits=7, decimal_places=4, null=True, blank=True,
        help_text=gettext_lazy("Din actul de proprietate, în procente (ex. 1,5625)."),
    )
    observatii = models.TextField(gettext_lazy("observații"), blank=True)

    class Meta:
        verbose_name = gettext_lazy("apartament")
        verbose_name_plural = gettext_lazy("apartamente")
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
    """A person in the association: owner, co-owner, board member.

    The account (`utilizator`) appears only after enrollment. Contacts are defined by the president.
    """

    prenume = models.CharField(gettext_lazy("prenume"), max_length=100)
    nume = models.CharField(gettext_lazy("nume"), max_length=100)
    email = models.EmailField(gettext_lazy("e-mail"), blank=True)
    telefon = models.CharField(gettext_lazy("telefon"), max_length=20, blank=True)
    utilizator = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                      related_name="persoana")
    observatii = models.TextField(gettext_lazy("observații"), blank=True)
    creata_la = models.DateTimeField(auto_now_add=True)
    contact_schimbat_la = models.DateTimeField(
        null=True, blank=True, help_text=gettext_lazy("Când altcineva (președintele) a schimbat ultima dată e-mailul sau "
                                                      "telefonul unui cont activ. Începe perioada de carantină."))

    class Meta:
        verbose_name = gettext_lazy("persoană")
        verbose_name_plural = gettext_lazy("persoane")
        ordering = ["nume", "prenume"]

    def __str__(self):
        # The first president is enrolled with only an email. The contact isn't shown instead of the name,
        # because pages open to every owner display this.
        return self.nume_complet or _("(fără nume)")

    @classmethod
    def proprietari_actuali(cls):
        """People with at least one active ownership (no proxies or former owners)."""
        return cls.objects.filter(pk__in=Proprietate.objects.filter(Proprietate.Q_ACTIVA).values("persoana"))

    @property
    def contact_in_carantina(self) -> bool:
        """True for a while after someone else changed the contact of an active account: the new contact
        can't receive one-time codes or password reset links yet (see actualizeaza_contact)."""
        if not self.contact_schimbat_la:
            return False
        ore = settings.CONTACT_CHANGE_QUARANTINE_HOURS
        return self.contact_schimbat_la + timedelta(hours=ore) > timezone.now()

    @property
    def nume_complet(self):
        return f"{self.prenume} {self.nume}".strip()

    @property
    def initiale(self):
        return ((self.prenume[:1] + self.nume[:1]) or self.email[:1] or "?").upper()

    @property
    def nume_sau_contact(self):
        """For the person themselves and for whoever may see contacts (vede_contacte)."""
        return self.nume_complet or self.email or self.telefon or str(self)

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
        """(code, label) for display."""
        if self.utilizator_id and self.utilizator.has_usable_password():
            return "inrolat", _("Înrolat")
        inv = self.ultima_invitatie()
        if inv is None:
            return ("neinvitat", _("Neinvitat")) if (self.email or self.telefon) else ("fara_contact", _("Fără contact"))
        if inv.este_valida:
            return "invitat", _("Invitat")
        return "expirata", _("Invitație expirată")


class Proprietate(models.Model):
    """Person ↔ apartment link, with a period (history is kept)."""

    class Tip(models.TextChoices):
        PROPRIETAR = "proprietar", gettext_lazy("Proprietar")
        COPROPRIETAR = "coproprietar", gettext_lazy("Coproprietar")

    Q_ACTIVA = Q(data_sfarsit__isnull=True)

    persoana = models.ForeignKey(Persoana, on_delete=models.CASCADE, related_name="proprietati")
    apartament = models.ForeignKey(Apartament, on_delete=models.CASCADE, related_name="proprietati")
    tip = models.CharField(gettext_lazy("calitate"), max_length=20, choices=Tip.choices, default=Tip.PROPRIETAR)
    cota_detinere = models.CharField(gettext_lazy("cota de deținere"), max_length=20, blank=True, help_text=gettext_lazy("Ex.: 1/2"))
    contact_principal = models.BooleanField(gettext_lazy("contact principal al apartamentului"), default=True)
    act_proprietate = models.CharField(gettext_lazy("actul de proprietate"), max_length=200, blank=True)
    data_inceput = models.DateField(gettext_lazy("de la"), default=timezone.localdate)
    data_sfarsit = models.DateField(gettext_lazy("până la"), null=True, blank=True)

    class Meta:
        verbose_name = gettext_lazy("proprietate")
        verbose_name_plural = gettext_lazy("proprietăți")
        ordering = ["-contact_principal", "persoana__nume"]

    def __str__(self):
        return f"{self.persoana} · {self.apartament}"


class Mandat(models.Model):
    """Board role with a period, so the board's history stays correct (spec 4.1)."""

    class Rol(models.TextChoices):
        PRESEDINTE = "presedinte", gettext_lazy("Președinte")
        COMITET = "comitet", gettext_lazy("Membru în comitetul executiv")
        CENZOR = "cenzor", gettext_lazy("Cenzor")

    Q_ACTIV = Q(data_sfarsit__isnull=True)

    persoana = models.ForeignKey(Persoana, on_delete=models.CASCADE, related_name="mandate")
    rol = models.CharField(gettext_lazy("rol"), max_length=20, choices=Rol.choices)
    data_inceput = models.DateField(gettext_lazy("de la"), default=timezone.localdate)
    data_sfarsit = models.DateField(gettext_lazy("până la"), null=True, blank=True)
    hotarare = models.CharField(gettext_lazy("hotărârea de alegere"), max_length=200, blank=True,
                                help_text=gettext_lazy("Ex.: Hotărârea AG nr. 3 din 12.03.2025"))

    class Meta:
        verbose_name = gettext_lazy("mandat")
        verbose_name_plural = gettext_lazy("mandate")
        ordering = ["data_sfarsit", "rol", "-data_inceput"]

    def __str__(self):
        return f"{self.get_rol_display()}: {self.persoana}"

    @property
    def activ(self):
        return self.data_sfarsit is None

    def presedinti_anteriori(self):
        """Ended mandates of other presidents, latest first; empty unless this is a president's mandate."""
        if self.rol != self.Rol.PRESEDINTE:
            return Mandat.objects.none()
        return Mandat.objects.filter(rol=self.rol, data_sfarsit__isnull=False).exclude(
            persoana=self.persoana_id).select_related("persoana").order_by("-data_inceput")


class Canal(models.TextChoices):
    EMAIL = "email", gettext_lazy("E-mail")
    SMS = "sms", gettext_lazy("SMS")


class AcordComunicare(models.Model):
    """An owner's written consent for a channel (spec 6.2). Never deleted: withdrawn."""

    class Mod(models.TextChoices):
        APLICATIE = "aplicatie", gettext_lazy("În aplicație, cu cod de confirmare")
        HARTIE = "hartie", gettext_lazy("Pe hârtie, scanat de președinte")

    persoana = models.ForeignKey(Persoana, on_delete=models.PROTECT, related_name="acorduri")
    canal = models.CharField(max_length=10, choices=Canal.choices)
    contact = models.CharField(gettext_lazy("adresa sau numărul confirmat"), max_length=254)
    versiune_text = models.PositiveSmallIntegerField()
    text = models.TextField(gettext_lazy("textul acordului, la data acordării"))
    mod = models.CharField(max_length=10, choices=Mod.choices)
    acordat_la = models.DateTimeField(default=timezone.now)
    data_semnarii = models.DateField(gettext_lazy("data semnării"), null=True, blank=True)
    document = models.FileField(gettext_lazy("formularul scanat"), upload_to="acorduri/", blank=True)
    inregistrat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                       related_name="+")
    ip = models.GenericIPAddressField(null=True, blank=True)
    retras_la = models.DateTimeField(null=True, blank=True)
    motiv_retragere = models.CharField(max_length=200, blank=True)
    retras_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="+")

    class Meta:
        verbose_name = gettext_lazy("acord de comunicare electronică")
        verbose_name_plural = gettext_lazy("acorduri de comunicare electronică")
        ordering = ["-acordat_la"]

    def __str__(self):
        return f"{self.persoana} · {self.get_canal_display()} · {'activ' if self.activ else 'retras'}"

    @property
    def activ(self):
        return self.retras_la is None


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class CodConfirmare(models.Model):
    """6-digit code sent on the channel the consent is for. Only the hash is stored."""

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
    """Audit log: who, what, when, from where."""

    cand = models.DateTimeField(default=timezone.now, db_index=True)
    utilizator = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    actiune = models.CharField(max_length=50)
    descriere = models.TextField()
    persoana = models.ForeignKey(Persoana, null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="evenimente")
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        verbose_name = gettext_lazy("eveniment din jurnal")
        verbose_name_plural = gettext_lazy("jurnal de audit")
        ordering = ["-cand"]

    def __str__(self):
        return f"{self.cand:%d.%m.%Y %H:%M} · {self.descriere}"
