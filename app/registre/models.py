"""Registrele asociației (INIT 7).

Registre cu temei în Legea nr. 196/2018:
- registrul unic de procese-verbale (art. 49 alin. (5)), cu indexul hotărârilor și deciziilor;
- cartea tehnică a construcției, cu jurnalul evenimentelor (art. 57 lit. j), art. 37);
- cartea de imobil (art. 57 lit. i)), o pagină pe apartament, după formatul tipizat.
Evidența corespondenței e internă (nu e un registru numit de lege).

Regula comună: o înscriere nu se șterge și nu se renumerotează. O corectură păstrează valoarea
veche în `Operatie`, iar toate operațiile formează un lanț de hash-uri (vezi `lant.py`).
"""
from django.conf import settings
from django.db import models, transaction
from django.utils import timezone

from . import lant


class Operatie(models.Model):
    """O operație într-un registru: înscriere, corectură, plecare, mențiune, schimbare de stare.

    Rândurile nu se modifică și nu se șterg; fiecare e legat de cel anterior prin hash.
    """

    class Tip(models.TextChoices):
        INSCRIERE = "inscriere", "Înscriere"
        CORECTURA = "corectura", "Corectură"
        PLECARE = "plecare", "Plecare"
        MENTIUNE = "mentiune", "Mențiune de corectură"
        STARE = "stare", "Schimbare de stare"
        DATE = "date", "Actualizare"

    nr = models.PositiveIntegerField("nr. în lanț", unique=True)
    registru = models.CharField(max_length=10)
    obiect = models.CharField(max_length=60, db_index=True, help_text="Ex.: evenimenttehnic:5")
    tip = models.CharField(max_length=12, choices=Tip.choices)
    continut = models.JSONField(default=dict)
    motiv = models.CharField("motivul", max_length=400, blank=True)
    utilizator = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    la = models.DateTimeField(default=timezone.now)
    hash_anterior = models.CharField(max_length=64, blank=True)
    hash = models.CharField(max_length=64)

    class Meta:
        verbose_name = "operație în registru"
        verbose_name_plural = "operații în registre"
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
    """Comportamentul comun al unei înscrieri: instantaneu, înscriere, corectură cu istoric."""

    COD_REGISTRU = ""
    CAMPURI: list = []
    CAMPURI_ACTUALIZARE: set = set()  # schimbări firești (ex. starea), nu corecturi ale unei greșeli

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
        """Aplică valorile noi și consemnează vechiul și noul. Întoarce operația sau None dacă nu s-a schimbat nimic."""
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


# --- Registrul unic de procese-verbale ------------------------------------------------

class Inregistrare(InRegistru):
    """O înscriere în registrul unic de procese-verbale (art. 49 alin. (5)): AG și comitet executiv.

    Procesele-verbale ale cenzorului nu intră aici (decizie 8 dec. 2026).
    """

    class Registru(models.TextChoices):
        PROCESE_VERBALE = "pv", "Registrul unic de procese-verbale"

    COD_REGISTRU = "pv"
    CAMPURI = ["registru", "numar", "data", "obiect", "proces_verbal"]

    registru = models.CharField(max_length=10, choices=Registru.choices)
    numar = models.PositiveIntegerField("nr. de ordine")
    data = models.DateField("data înregistrării", default=timezone.localdate)
    obiect = models.CharField("obiect", max_length=300)
    proces_verbal = models.OneToOneField("sedinte.ProcesVerbal", null=True, blank=True, on_delete=models.PROTECT,
                                         related_name="inregistrare")
    inregistrat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                       related_name="+")
    creata_la = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "înregistrare în registru"
        verbose_name_plural = "înregistrări în registre"
        ordering = ["registru", "-numar"]
        constraints = [models.UniqueConstraint(fields=["registru", "numar"], name="numar_unic_in_registru")]

    def __str__(self):
        return f"{self.get_registru_display()} · nr. {self.numar}"

    @classmethod
    def adauga(cls, registru, **kwargs):
        """Adaugă la sfârșitul registrului, cu următorul număr de ordine (numerotare continuă).

        Înscrierea și hotărârile procesului-verbal intră în lanțul registrelor.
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


# --- Cartea tehnică a construcției ------------------------------------------------------

class DateCladire(InRegistru):
    """Fișa clădirii din cartea tehnică (un singur rând)."""

    COD_REGISTRU = "teh"
    CAMPURI = ["an_constructie", "regim_inaltime", "structura", "suprafata_construita", "proiectant", "constructor",
               "autorizatie", "data_receptie", "loc_pastrare", "observatii"]

    an_constructie = models.PositiveSmallIntegerField("anul construcției", null=True, blank=True)
    regim_inaltime = models.CharField("regim de înălțime", max_length=40, blank=True, help_text="Ex.: P+4, S+P+10")
    structura = models.CharField("sistemul structural", max_length=200, blank=True,
                                 help_text="Ex.: diafragme din beton armat, planșee din beton armat")
    suprafata_construita = models.DecimalField("suprafața construită desfășurată (m²)", max_digits=9,
                                               decimal_places=2, null=True, blank=True)
    proiectant = models.CharField("proiectant", max_length=200, blank=True)
    constructor = models.CharField("constructor (executant)", max_length=200, blank=True)
    autorizatie = models.CharField("autorizația de construire", max_length=200, blank=True)
    data_receptie = models.DateField("data recepției la terminarea lucrărilor", null=True, blank=True)
    loc_pastrare = models.CharField(
        "unde se păstrează cartea tehnică", max_length=250, blank=True,
        help_text="Ex.: originalul la sediul asociației; copie scanată în aplicație; reconstituită parțial")
    observatii = models.TextField("observații", blank=True)
    actualizata_la = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = verbose_name_plural = "datele clădirii"

    def __str__(self):
        return "Datele clădirii"

    @classmethod
    def curente(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


def _cale_teh(instance, filename):
    return f"registre/carte-tehnica/{filename}"


class DocumentTehnic(InRegistru):
    """Inventarul documentelor din cartea tehnică, pe capitole."""

    class Capitol(models.TextChoices):
        PROIECTARE = "A", "A · Documentația privind proiectarea"
        EXECUTIE = "B", "B · Documentația privind execuția"
        RECEPTIE = "C", "C · Documentația privind recepția"
        EXPLOATARE = "D", "D · Urmărirea comportării în exploatare și intervențiile în timp"

    COD_REGISTRU = "teh"
    CAMPURI = ["capitol", "titlu", "data", "unde", "fisier"]

    capitol = models.CharField("capitolul", max_length=1, choices=Capitol.choices)
    titlu = models.CharField("documentul", max_length=250)
    data = models.DateField("data documentului", null=True, blank=True)
    unde = models.CharField("unde se află originalul", max_length=200, blank=True)
    fisier = models.FileField("copie scanată", upload_to=_cale_teh, blank=True)
    adaugat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    adaugat_la = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "document din cartea tehnică"
        verbose_name_plural = "documente din cartea tehnică"
        ordering = ["capitol", "data", "pk"]

    def __str__(self):
        return self.titlu


class EvenimentTehnic(InRegistru):
    """Jurnalul evenimentelor din cartea tehnică: constatări, intervenții, lucrări, revizii,
    modificări ale proprietăților individuale (art. 37). Numerotare continuă."""

    class Categorie(models.TextChoices):
        CONSTATARE = "constatare", "Constatare, degradare sau avarie"
        INTERVENTIE = "interventie", "Intervenție sau reparație pe părțile comune"
        LUCRARE = "lucrare", "Lucrare de reabilitare sau modernizare"
        REVIZIE = "revizie", "Revizie sau verificare tehnică periodică"
        EXPERTIZA = "expertiza", "Expertiză tehnică"
        MODIFICARE_AP = "modificare_ap", "Modificare într-o proprietate individuală"
        ALTUL = "altul", "Alt eveniment"

    class Stare(models.TextChoices):
        DESCHIS = "deschis", "Deschis"
        REZOLVAT = "rezolvat", "Rezolvat"
        INREGISTRAT = "inregistrat", "Înregistrat"

    COD_REGISTRU = "teh"
    CAMPURI = ["numar", "data", "categorie", "titlu", "descriere", "apartament", "executant", "autorizatie",
               "hotarare", "stare", "data_rezolvare", "rezolvare", "fisier"]
    CAMPURI_ACTUALIZARE = {"stare", "data_rezolvare", "rezolvare", "fisier"}

    numar = models.PositiveIntegerField("nr.", unique=True)
    data = models.DateField("data evenimentului", default=timezone.localdate)
    categorie = models.CharField("categoria", max_length=20, choices=Categorie.choices)
    titlu = models.CharField("pe scurt", max_length=200)
    descriere = models.TextField("descriere", blank=True)
    apartament = models.ForeignKey("asociatie.Apartament", null=True, blank=True, on_delete=models.PROTECT,
                                   related_name="+", verbose_name="apartamentul (dacă e cazul)")
    executant = models.CharField("executant / firma", max_length=200, blank=True)
    autorizatie = models.CharField("autorizație, aviz sau contract", max_length=200, blank=True,
                                   help_text="Ex.: Autorizația de construire nr. 120/2026")
    hotarare = models.ForeignKey("sedinte.Hotarare", null=True, blank=True, on_delete=models.PROTECT,
                                 related_name="+", verbose_name="hotărârea sau decizia legată")
    stare = models.CharField(max_length=12, choices=Stare.choices, default=Stare.INREGISTRAT)
    data_rezolvare = models.DateField("data rezolvării", null=True, blank=True)
    rezolvare = models.TextField("cum s-a rezolvat", blank=True)
    fisier = models.FileField("fotografii sau document", upload_to=_cale_teh, blank=True)
    inregistrat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                       related_name="+")
    creat_la = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "eveniment în cartea tehnică"
        verbose_name_plural = "jurnalul evenimentelor"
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


# --- Cartea de imobil -------------------------------------------------------------------

class InscriereImobil(InRegistru):
    """Un rând din cartea de imobil (pagina apartamentului), după formatul tipizat (INIT 7.1).

    Persoana plecată rămâne înscrisă, cu data plecării. Acces: președintele (toate paginile) și
    proprietarul apartamentului (doar pagina lui).
    """

    class ActTip(models.TextChoices):
        CI = "CI", "Carte de identitate"
        CIS = "CIS", "Carte de identitate simplă"
        BI = "BI", "Buletin de identitate"
        PASAPORT = "P", "Pașaport"
        SEDERE = "PS", "Permis de ședere"
        ALT = "ALT", "Alt act"

    class FelAdresa(models.TextChoices):
        DOMICILIU = "domiciliu", "de domiciliu"
        RESEDINTA = "resedinta", "de reședință"

    COD_REGISTRU = "imob"
    CAMPURI = ["apartament", "nume", "prenume", "act_tip", "act_serie", "act_numar", "data_mutare", "fel_adresa",
               "domiciliu_act", "data_plecare"]

    apartament = models.ForeignKey("asociatie.Apartament", on_delete=models.PROTECT, related_name="locatari")
    nume = models.CharField("numele de familie", max_length=100)
    prenume = models.CharField("prenumele", max_length=100)
    act_tip = models.CharField("actul de identitate", max_length=4, choices=ActTip.choices, default=ActTip.CI)
    act_serie = models.CharField("seria", max_length=10, blank=True)
    act_numar = models.CharField("numărul", max_length=20, blank=True)
    data_mutare = models.DateField("data mutării în imobil")
    fel_adresa = models.CharField("felul adresei", max_length=10, choices=FelAdresa.choices,
                                  default=FelAdresa.DOMICILIU)
    domiciliu_act = models.CharField("domiciliul (înscris în actul de identitate)", max_length=250)
    data_plecare = models.DateField("data mutării (plecării)", null=True, blank=True)
    inregistrat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                       related_name="+")
    creata_la = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "înscriere în cartea de imobil"
        verbose_name_plural = "cartea de imobil"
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


# --- Evidența corespondenței (internă) ---------------------------------------------------

def _cale_cor(instance, filename):
    return f"registre/corespondenta/{instance.an}/{filename}"


class Corespondenta(InRegistru):
    """Evidența corespondenței (art. 55 alin. (2) „corespondența”; nu e un registru numit de lege).
    Numerotare pe an: nr. 12/2026."""

    class Directie(models.TextChoices):
        INTRARE = "intrare", "Intrare"
        IESIRE = "iesire", "Ieșire"

    COD_REGISTRU = "cor"
    CAMPURI = ["an", "numar", "directie", "data", "corespondent", "obiect", "raspuns_la", "fisier"]

    an = models.PositiveSmallIntegerField()
    numar = models.PositiveIntegerField("nr.")
    directie = models.CharField("intrare / ieșire", max_length=8, choices=Directie.choices)
    data = models.DateField("data", default=timezone.localdate)
    corespondent = models.CharField("emitent / destinatar", max_length=200)
    obiect = models.CharField("conținutul pe scurt", max_length=300)
    raspuns_la = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="raspunsuri",
                                   verbose_name="răspuns la")
    fisier = models.FileField("documentul scanat", upload_to=_cale_cor, blank=True)
    inregistrat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                       related_name="+")
    creata_la = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "corespondență"
        verbose_name_plural = "evidența corespondenței"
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
