"""The association's registers (spec 7).

Registers with a basis in Law no. 196/2018:
- the single register of minutes (art. 49(5)), with the index of decisions;
- the technical book of the building, with the event log (art. 57(j), art. 37);
- the residents' book (art. 57(i)), one page per apartment, in the standard format.
The correspondence record is internal (not a register named by law).

Common rule: an entry is never deleted or renumbered. A correction keeps the old value
in `Operatie`, and all operations form a hash chain (see `lant.py`).
"""
from django.conf import settings
from django.db import models, transaction
from django.utils import timezone

from . import lant
from django.utils.translation import gettext_lazy


class Operatie(models.Model):
    """An operation in a register: entry, correction, departure, note, status change.

    Rows are never modified or deleted; each is linked to the previous one by hash.
    """

    class Tip(models.TextChoices):
        INSCRIERE = "inscriere", gettext_lazy("Înscriere")
        CORECTURA = "corectura", gettext_lazy("Corectură")
        PLECARE = "plecare", gettext_lazy("Plecare")
        MENTIUNE = "mentiune", gettext_lazy("Mențiune de corectură")
        STARE = "stare", gettext_lazy("Schimbare de stare")
        DATE = "date", gettext_lazy("Actualizare")

    nr = models.PositiveIntegerField(gettext_lazy("nr. în lanț"), unique=True)
    registru = models.CharField(max_length=10)
    obiect = models.CharField(max_length=60, db_index=True, help_text=gettext_lazy("Ex.: evenimenttehnic:5"))
    tip = models.CharField(max_length=12, choices=Tip.choices)
    continut = models.JSONField(default=dict)
    motiv = models.CharField(gettext_lazy("motivul"), max_length=400, blank=True)
    utilizator = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    la = models.DateTimeField(default=timezone.now)
    hash_anterior = models.CharField(max_length=64, blank=True)
    hash = models.CharField(max_length=64)

    class Meta:
        verbose_name = gettext_lazy("operație în registru")
        verbose_name_plural = gettext_lazy("operații în registre")
        ordering = ["nr"]

    def __str__(self):
        return f"{self.nr} · {self.obiect} · {self.get_tip_display()}"

    def calculeaza_hash(self):
        return lant.hash_operatie(self.nr, self.registru, self.obiect, self.tip, self.continut, self.motiv,
                                  self.utilizator_id, self.la, self.hash_anterior)

    @property
    def cod(self):
        return f"{self.hash[:4]}-{self.hash[4:8]}-{self.hash[8:12]}".upper()

    @classmethod
    def consemneaza(cls, registru, obiect, tip, continut, utilizator=None, motiv="", la=None):
        with transaction.atomic():
            ultima = cls.objects.select_for_update().order_by("-nr").first()
            op = cls(nr=(ultima.nr if ultima else 0) + 1, registru=registru, obiect=obiect, tip=tip,
                     continut=continut, motiv=motiv, utilizator=utilizator, la=la or timezone.now(),
                     hash_anterior=ultima.hash if ultima else "")
            op.la = op.la.replace(microsecond=0)
            op.hash = op.calculeaza_hash()
            op.save()
            return op

    def schimbari(self):
        from .servicii import schimbari
        return schimbari(self)

    @classmethod
    def ultima(cls):
        return cls.objects.order_by("-nr").first()


class InRegistru(models.Model):
    """Common behaviour of an entry: snapshot, entry, correction with history."""

    COD_REGISTRU = ""
    CAMPURI: list = []
    CAMPURI_ACTUALIZARE: set = set()  # natural changes (e.g. status), not corrections of a mistake

    class Meta:
        abstract = True

    @property
    def ref(self):
        return f"{self._meta.model_name}:{self.pk}"

    def instantaneu(self, campuri=None):
        return {c: lant.valoare(getattr(self, self._meta.get_field(c).attname)) for c in (campuri or self.CAMPURI)}

    def consemneaza_inscrierea(self, utilizator=None, la=None):
        return Operatie.consemneaza(self.COD_REGISTRU, self.ref, Operatie.Tip.INSCRIERE, self.instantaneu(),
                                    utilizator=utilizator, la=la)

    def operatii(self):
        return Operatie.objects.filter(obiect=self.ref).select_related("utilizator").order_by("nr")

    def corecturi(self):
        return self.operatii().exclude(tip=Operatie.Tip.INSCRIERE)

    def corecteaza(self, valori: dict, motiv: str, utilizator=None, tip=None):
        """Apply the new values and record old and new. Returns the operation, or None if nothing changed."""
        inainte = self.instantaneu(list(valori))
        for camp, v in valori.items():
            setattr(self, camp, v)
        dupa = self.instantaneu(list(valori))
        schimbate = [c for c in valori if inainte[c] != dupa[c]]
        if not schimbate:
            return None
        if tip is None:
            tip = Operatie.Tip.DATE if set(schimbate) <= self.CAMPURI_ACTUALIZARE else Operatie.Tip.CORECTURA
        with transaction.atomic():
            self.save()
            return Operatie.consemneaza(self.COD_REGISTRU, self.ref, tip, {
                "inainte": {c: inainte[c] for c in schimbate}, "dupa": {c: dupa[c] for c in schimbate}},
                utilizator=utilizator, motiv=motiv)


# --- Single register of minutes ------------------------------------------------

class Inregistrare(InRegistru):
    """An entry in the single register of minutes (art. 49(5)): general assembly and executive committee.

    The auditor's minutes are not included here.
    """

    class Registru(models.TextChoices):
        PROCESE_VERBALE = "pv", gettext_lazy("Registrul unic de procese-verbale")

    COD_REGISTRU = "pv"
    CAMPURI = ["registru", "numar", "data", "obiect", "proces_verbal"]

    registru = models.CharField(max_length=10, choices=Registru.choices)
    numar = models.PositiveIntegerField(gettext_lazy("nr. de ordine"))
    data = models.DateField(gettext_lazy("data înregistrării"), default=timezone.localdate)
    obiect = models.CharField(gettext_lazy("obiect"), max_length=300)
    proces_verbal = models.OneToOneField("sedinte.ProcesVerbal", null=True, blank=True, on_delete=models.PROTECT,
                                         related_name="inregistrare")
    inregistrat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                       related_name="+")
    creata_la = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = gettext_lazy("înregistrare în registru")
        verbose_name_plural = gettext_lazy("înregistrări în registre")
        ordering = ["registru", "-numar"]
        constraints = [models.UniqueConstraint(fields=["registru", "numar"], name="numar_unic_in_registru")]

    def __str__(self):
        return f"{self.get_registru_display()} · nr. {self.numar}"

    @classmethod
    def adauga(cls, registru, **kwargs):
        """Append to the end of the register, with the next sequence number (continuous numbering).

        The entry and the minutes' decisions enter the register chain.
        """
        with transaction.atomic():
            ultima = cls.objects.select_for_update().filter(registru=registru).order_by("-numar").first()
            inr = cls.objects.create(registru=registru, numar=(ultima.numar if ultima else 0) + 1, **kwargs)
            user = kwargs.get("inregistrat_de")
            inr.consemneaza_inscrierea(utilizator=user)
            if inr.proces_verbal_id:
                for h in inr.proces_verbal.hotarari.order_by("pk"):
                    consemneaza_hotararea(h, utilizator=user)
            return inr

    def mentiuni(self):
        return self.operatii().filter(tip=Operatie.Tip.MENTIUNE)


CAMPURI_HOTARARE = ["tip", "numar", "text", "rezultat_vot", "stare", "proces_verbal"]


def ref_hotarare(h):
    return f"hotarare:{h.pk}"


def instantaneu_hotarare(h):
    return {c: lant.valoare(getattr(h, h._meta.get_field(c).attname)) for c in CAMPURI_HOTARARE}


def consemneaza_hotararea(h, utilizator=None, la=None):
    return Operatie.consemneaza("hot", ref_hotarare(h), Operatie.Tip.INSCRIERE, instantaneu_hotarare(h),
                                utilizator=utilizator, la=la)


# --- Technical book of the building ------------------------------------------------------

class DateCladire(InRegistru):
    """The building record in the technical book (a single row)."""

    COD_REGISTRU = "teh"
    CAMPURI = ["an_constructie", "regim_inaltime", "structura", "suprafata_construita", "proiectant", "constructor",
               "autorizatie", "data_receptie", "loc_pastrare", "observatii"]

    an_constructie = models.PositiveSmallIntegerField(gettext_lazy("anul construcției"), null=True, blank=True)
    regim_inaltime = models.CharField(gettext_lazy("regim de înălțime"), max_length=40, blank=True, help_text=gettext_lazy("Ex.: P+4, S+P+10"))
    structura = models.CharField(gettext_lazy("sistemul structural"), max_length=200, blank=True,
                                 help_text=gettext_lazy("Ex.: diafragme din beton armat, planșee din beton armat"))
    suprafata_construita = models.DecimalField(gettext_lazy("suprafața construită desfășurată (m²)"), max_digits=9,
                                               decimal_places=2, null=True, blank=True)
    proiectant = models.CharField(gettext_lazy("proiectant"), max_length=200, blank=True)
    constructor = models.CharField(gettext_lazy("constructor (executant)"), max_length=200, blank=True)
    autorizatie = models.CharField(gettext_lazy("autorizația de construire"), max_length=200, blank=True)
    data_receptie = models.DateField(gettext_lazy("data recepției la terminarea lucrărilor"), null=True, blank=True)
    loc_pastrare = models.CharField(
        gettext_lazy("unde se păstrează cartea tehnică"), max_length=250, blank=True,
        help_text=gettext_lazy("Ex.: originalul la sediul asociației; copie scanată în aplicație; reconstituită parțial"))
    observatii = models.TextField(gettext_lazy("observații"), blank=True)
    actualizata_la = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = verbose_name_plural = gettext_lazy("datele clădirii")

    def __str__(self):
        return str(gettext_lazy("Datele clădirii"))

    @classmethod
    def curente(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


def _cale_teh(instance, filename):
    return f"registre/carte-tehnica/{filename}"


class DocumentTehnic(InRegistru):
    """Inventory of the technical book's documents, by chapter."""

    class Capitol(models.TextChoices):
        PROIECTARE = "A", gettext_lazy("A · Documentația privind proiectarea")
        EXECUTIE = "B", gettext_lazy("B · Documentația privind execuția")
        RECEPTIE = "C", gettext_lazy("C · Documentația privind recepția")
        EXPLOATARE = "D", gettext_lazy("D · Urmărirea comportării în exploatare și intervențiile în timp")

    COD_REGISTRU = "teh"
    CAMPURI = ["capitol", "titlu", "data", "unde", "fisier"]

    capitol = models.CharField(gettext_lazy("capitolul"), max_length=1, choices=Capitol.choices)
    titlu = models.CharField(gettext_lazy("documentul"), max_length=250)
    data = models.DateField(gettext_lazy("data documentului"), null=True, blank=True)
    unde = models.CharField(gettext_lazy("unde se află originalul"), max_length=200, blank=True)
    fisier = models.FileField(gettext_lazy("copie scanată"), upload_to=_cale_teh, blank=True)
    adaugat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    adaugat_la = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = gettext_lazy("document din cartea tehnică")
        verbose_name_plural = gettext_lazy("documente din cartea tehnică")
        ordering = ["capitol", "data", "pk"]

    def __str__(self):
        return self.titlu


class EvenimentTehnic(InRegistru):
    """The technical book's event log: findings, interventions, works, inspections,
    changes to individual units (art. 37). Continuous numbering."""

    class Categorie(models.TextChoices):
        CONSTATARE = "constatare", gettext_lazy("Constatare, degradare sau avarie")
        INTERVENTIE = "interventie", gettext_lazy("Intervenție sau reparație pe părțile comune")
        LUCRARE = "lucrare", gettext_lazy("Lucrare de reabilitare sau modernizare")
        REVIZIE = "revizie", gettext_lazy("Revizie sau verificare tehnică periodică")
        EXPERTIZA = "expertiza", gettext_lazy("Expertiză tehnică")
        MODIFICARE_AP = "modificare_ap", gettext_lazy("Modificare într-o proprietate individuală")
        ALTUL = "altul", gettext_lazy("Alt eveniment")

    class Stare(models.TextChoices):
        DESCHIS = "deschis", gettext_lazy("Deschis")
        REZOLVAT = "rezolvat", gettext_lazy("Rezolvat")
        INREGISTRAT = "inregistrat", gettext_lazy("Înregistrat")

    COD_REGISTRU = "teh"
    CAMPURI = ["numar", "data", "categorie", "titlu", "descriere", "apartament", "executant", "autorizatie",
               "hotarare", "stare", "data_rezolvare", "rezolvare", "fisier"]
    CAMPURI_ACTUALIZARE = {"stare", "data_rezolvare", "rezolvare", "fisier"}

    numar = models.PositiveIntegerField(gettext_lazy("nr."), unique=True)
    data = models.DateField(gettext_lazy("data evenimentului"), default=timezone.localdate)
    categorie = models.CharField(gettext_lazy("categoria"), max_length=20, choices=Categorie.choices)
    titlu = models.CharField(gettext_lazy("pe scurt"), max_length=200)
    descriere = models.TextField(gettext_lazy("descriere"), blank=True)
    apartament = models.ForeignKey("asociatie.Apartament", null=True, blank=True, on_delete=models.PROTECT,
                                   related_name="+", verbose_name=gettext_lazy("apartamentul (dacă e cazul)"))
    executant = models.CharField(gettext_lazy("executant / firma"), max_length=200, blank=True)
    autorizatie = models.CharField(gettext_lazy("autorizație, aviz sau contract"), max_length=200, blank=True,
                                   help_text=gettext_lazy("Ex.: Autorizația de construire nr. 120/2026"))
    hotarare = models.ForeignKey("sedinte.Hotarare", null=True, blank=True, on_delete=models.PROTECT,
                                 related_name="+", verbose_name=gettext_lazy("hotărârea sau decizia legată"))
    stare = models.CharField(max_length=12, choices=Stare.choices, default=Stare.INREGISTRAT)
    data_rezolvare = models.DateField(gettext_lazy("data rezolvării"), null=True, blank=True)
    rezolvare = models.TextField(gettext_lazy("cum s-a rezolvat"), blank=True)
    fisier = models.FileField(gettext_lazy("fotografii sau document"), upload_to=_cale_teh, blank=True)
    inregistrat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                       related_name="+")
    creat_la = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = gettext_lazy("eveniment în cartea tehnică")
        verbose_name_plural = gettext_lazy("jurnalul evenimentelor")
        ordering = ["-numar"]

    def __str__(self):
        return f"Ev. {self.numar} · {self.titlu}"

    @classmethod
    def adauga(cls, utilizator=None, **kwargs):
        with transaction.atomic():
            ultim = cls.objects.select_for_update().order_by("-numar").first()
            ev = cls.objects.create(numar=(ultim.numar if ultim else 0) + 1, inregistrat_de=utilizator, **kwargs)
            ev.consemneaza_inscrierea(utilizator=utilizator)
            return ev


# --- Residents' book -------------------------------------------------------------------

class InscriereImobil(InRegistru):
    """A row in the residents' book (the apartment's page), in the standard format (spec 7.1).

    A person who moved out stays recorded, with the departure date. Access: the president (all pages) and
    the apartment's owner (their page only).
    """

    class ActTip(models.TextChoices):
        CI = "CI", gettext_lazy("Carte de identitate")
        CIS = "CIS", gettext_lazy("Carte de identitate simplă")
        BI = "BI", gettext_lazy("Buletin de identitate")
        PASAPORT = "P", gettext_lazy("Pașaport")
        SEDERE = "PS", gettext_lazy("Permis de ședere")
        ALT = "ALT", gettext_lazy("Alt act")

    class FelAdresa(models.TextChoices):
        DOMICILIU = "domiciliu", gettext_lazy("de domiciliu")
        RESEDINTA = "resedinta", gettext_lazy("de reședință")

    COD_REGISTRU = "imob"
    CAMPURI = ["apartament", "nume", "prenume", "act_tip", "act_serie", "act_numar", "data_mutare", "fel_adresa",
               "domiciliu_act", "data_plecare"]

    apartament = models.ForeignKey("asociatie.Apartament", on_delete=models.PROTECT, related_name="locatari")
    nume = models.CharField(gettext_lazy("numele de familie"), max_length=100)
    prenume = models.CharField(gettext_lazy("prenumele"), max_length=100)
    act_tip = models.CharField(gettext_lazy("actul de identitate"), max_length=4, choices=ActTip.choices, default=ActTip.CI)
    act_serie = models.CharField(gettext_lazy("seria"), max_length=10, blank=True)
    act_numar = models.CharField(gettext_lazy("numărul"), max_length=20, blank=True)
    data_mutare = models.DateField(gettext_lazy("data mutării în imobil"))
    fel_adresa = models.CharField(gettext_lazy("felul adresei"), max_length=10, choices=FelAdresa.choices,
                                  default=FelAdresa.DOMICILIU)
    domiciliu_act = models.CharField(gettext_lazy("domiciliul (înscris în actul de identitate)"), max_length=250)
    data_plecare = models.DateField(gettext_lazy("data mutării (plecării)"), null=True, blank=True)
    inregistrat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                       related_name="+")
    creata_la = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = gettext_lazy("înscriere în cartea de imobil")
        verbose_name_plural = gettext_lazy("cartea de imobil")
        ordering = ["apartament__numar_sortare", "data_mutare", "pk"]

    def __str__(self):
        return f"{self.nume_tipar} · ap. {self.apartament.numar}"

    @property
    def nume_tipar(self):
        return f"{self.nume} {self.prenume}".upper()

    @property
    def plecat(self):
        return self.data_plecare is not None

    @property
    def act_scurt(self):
        return "" if self.act_tip == self.ActTip.CI else self.get_act_tip_display().lower()

    @property
    def masca_serie(self):
        return self.masca(self.act_serie) if self.act_serie else "—"

    @property
    def masca_numar(self):
        return self.masca(self.act_numar) if self.act_numar else "—"

    @staticmethod
    def masca(s):
        s = s or ""
        return ("•" * max(len(s) - 2, 2) + s[-2:]) if len(s) > 2 else "••"


# --- Correspondence record (internal) ---------------------------------------------------

def _cale_cor(instance, filename):
    return f"registre/corespondenta/{instance.an}/{filename}"


class Corespondenta(InRegistru):
    """Correspondence record (art. 55(2) "correspondence"; not a register named by law).
    Numbered per year: no. 12/2026."""

    class Directie(models.TextChoices):
        INTRARE = "intrare", gettext_lazy("Intrare")
        IESIRE = "iesire", gettext_lazy("Ieșire")

    COD_REGISTRU = "cor"
    CAMPURI = ["an", "numar", "directie", "data", "corespondent", "obiect", "raspuns_la", "fisier"]

    an = models.PositiveSmallIntegerField()
    numar = models.PositiveIntegerField(gettext_lazy("nr."))
    directie = models.CharField(gettext_lazy("intrare / ieșire"), max_length=8, choices=Directie.choices)
    data = models.DateField(gettext_lazy("data"), default=timezone.localdate)
    corespondent = models.CharField(gettext_lazy("emitent / destinatar"), max_length=200)
    obiect = models.CharField(gettext_lazy("conținutul pe scurt"), max_length=300)
    raspuns_la = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="raspunsuri",
                                   verbose_name=gettext_lazy("răspuns la"))
    fisier = models.FileField(gettext_lazy("documentul scanat"), upload_to=_cale_cor, blank=True)
    inregistrat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                       related_name="+")
    creata_la = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = gettext_lazy("corespondență")
        verbose_name_plural = gettext_lazy("evidența corespondenței")
        ordering = ["-an", "-numar"]
        constraints = [models.UniqueConstraint(fields=["an", "numar"], name="corespondenta_nr_unic_pe_an")]

    def __str__(self):
        return f"Nr. {self.numar}/{self.an} · {self.obiect}"

    @property
    def nr_complet(self):
        return f"{self.numar}/{self.an}"

    @classmethod
    def adauga(cls, utilizator=None, **kwargs):
        an = kwargs["data"].year
        with transaction.atomic():
            ultim = cls.objects.select_for_update().filter(an=an).order_by("-numar").first()
            c = cls.objects.create(an=an, numar=(ultim.numar if ultim else 0) + 1, inregistrat_de=utilizator,
                                   **kwargs)
            c.consemneaza_inscrierea(utilizator=utilizator)
            return c
