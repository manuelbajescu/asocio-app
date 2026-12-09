"""Meetings: the general assembly (ordinary / extraordinary) and the executive committee meeting (spec 6).

The flow: draft → convened (board notice, signed notice list, email / SMS only with consent)
→ in progress (attendance, quorum) → closed → minutes published in the single register.

The legal rules (notice period, quorum, majorities) still need checking with a lawyer
(spec 10, L1–L3): they live in `reguli.py`, not in the code, and the app never claims legal validity.
"""
import hashlib
import secrets
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from asociatie.models import Apartament, Persoana


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Sedinta(models.Model):
    class Tip(models.TextChoices):
        AG_ORDINARA = "ag_ordinara", "Adunare generală ordinară"
        AG_EXTRAORDINARA = "ag_extraordinara", "Adunare generală extraordinară"
        COMITET = "comitet", "Ședința comitetului executiv"

    class Stare(models.TextChoices):
        CIORNA = "ciorna", "Ciornă"
        CONVOCATA = "convocata", "Convocată"
        IN_DESFASURARE = "in_desfasurare", "În desfășurare"
        INCHEIATA = "incheiata", "Încheiată"
        ANULATA = "anulata", "Anulată"

    class RegulaCvorum(models.TextChoices):
        NUMAR = "numar", "După numărul de apartamente (proprietari)"
        COTA = "cota", "După cotele-părți indivize"
        AMBELE = "ambele", "După număr și după cote-părți"

    tip = models.CharField("tipul ședinței", max_length=20, choices=Tip.choices)
    data_ora = models.DateTimeField("data și ora")
    locatie = models.CharField("locul ședinței", max_length=200, blank=True,
                               help_text="Ex.: Sala de la parter, scara A")
    fizic = models.BooleanField("cu participare fizică", default=True)
    online = models.BooleanField("cu participare online", default=False)
    link_online = models.URLField("linkul pentru participarea online", blank=True,
                                  help_text="Se arată doar celor convocați, în aplicație.")
    descriere = models.TextField("informații pentru proprietari", blank=True)
    regula_cvorum = models.CharField("cum se calculează cvorumul", max_length=10, choices=RegulaCvorum.choices,
                                     default=RegulaCvorum.NUMAR)
    stare = models.CharField(max_length=20, choices=Stare.choices, default=Stare.CIORNA)

    creata_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="+")
    creata_la = models.DateTimeField(auto_now_add=True)
    convocata_la = models.DateTimeField(null=True, blank=True)
    convocata_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="+")
    inceputa_la = models.DateTimeField(null=True, blank=True)
    incheiata_la = models.DateTimeField(null=True, blank=True)
    anulata_la = models.DateTimeField(null=True, blank=True)
    motiv_anulare = models.CharField(max_length=300, blank=True)

    # Legal basis of the notice (spec 6.1): the board notice and the signed notice list.
    afis_afisat_la = models.DateField("data afișării la avizier", null=True, blank=True)
    afis_foto = models.FileField("fotografia afișului", upload_to="sedinte/afis/", blank=True)
    tabel_scan = models.FileField("tabelul nominal convocator semnat (scanat)", upload_to="sedinte/tabel/",
                                  blank=True)
    tabel_scan_la = models.DateTimeField(null=True, blank=True)
    reamintire_la = models.DateTimeField("ultima reamintire trimisă celor care n-au confirmat", null=True,
                                         blank=True)

    class Meta:
        verbose_name = "ședință"
        verbose_name_plural = "ședințe"
        ordering = ["-data_ora"]

    def __str__(self):
        return f"{self.get_tip_display()} · {timezone.localtime(self.data_ora):%d.%m.%Y %H:%M}"

    @property
    def este_ag(self):
        return self.tip != self.Tip.COMITET

    @property
    def tip_scurt(self):
        return {"ag_ordinara": "AG ordinară", "ag_extraordinara": "AG extraordinară",
                "comitet": "Ședință de comitet"}[self.tip]

    @property
    def forma(self):
        if self.fizic and self.online:
            return "fizic și online"
        return "online" if self.online else "fizic"

    @property
    def editabila(self):
        return self.stare in (self.Stare.CIORNA, self.Stare.CONVOCATA)

    @property
    def activa(self):
        return self.stare in (self.Stare.CONVOCATA, self.Stare.IN_DESFASURARE)

    @property
    def confirmare_deschisa(self):
        """"I acknowledge" can be pressed from the notice until the meeting's start time
        (or until check-in opens, if earlier). After that only the record remains."""
        return self.stare == self.Stare.CONVOCATA and self.data_ora > timezone.now()

    @property
    def zile_pana_la(self):
        return (timezone.localtime(self.data_ora).date() - timezone.localdate()).days

    @property
    def zile_inainte_convocare(self):
        """How many days passed between the notice and the meeting."""
        if not self.convocata_la:
            return None
        return (timezone.localtime(self.data_ora).date() - timezone.localtime(self.convocata_la).date()).days

    def puncte_acceptate(self):
        return self.puncte.filter(stare=PunctOrdineZi.Stare.ACCEPTAT)

    def participanti_cu_vot(self):
        return self.participanti.filter(cu_drept_de_vot=True)


class PunctOrdineZi(models.Model):
    class Tip(models.TextChoices):
        VOT = "vot", "Supus votului"
        INFORMARE = "informare", "Informare, fără vot"

    class Majoritate(models.TextChoices):
        SIMPLA = "simpla", "Majoritate simplă"
        ABSOLUTA = "absoluta", "Majoritatea tuturor proprietarilor"
        DOUA_TREIMI = "doua_treimi", "Două treimi"
        NECONFIGURATA = "", "–"

    class Stare(models.TextChoices):
        ACCEPTAT = "acceptat", "Pe ordinea de zi"
        PROPUS = "propus", "Propus de un proprietar"
        RESPINS = "respins", "Nepreluat"

    sedinta = models.ForeignKey(Sedinta, on_delete=models.CASCADE, related_name="puncte")
    ordine = models.PositiveSmallIntegerField(default=0)
    titlu = models.CharField("titlu", max_length=200)
    descriere = models.TextField("descriere", blank=True)
    tip = models.CharField("tip", max_length=10, choices=Tip.choices, default=Tip.VOT)
    majoritate = models.CharField(
        "majoritatea necesară", max_length=15, choices=Majoritate.choices, default=Majoritate.SIMPLA, blank=True,
        help_text="Se folosește la vot (modulul de vot). Regula exactă pe categorii de hotărâri e de verificat "
                  "cu juristul asociației.")
    stare = models.CharField(max_length=10, choices=Stare.choices, default=Stare.ACCEPTAT)
    propus_de = models.ForeignKey(Persoana, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    propus_la = models.DateTimeField(null=True, blank=True)
    raspuns = models.CharField("răspunsul conducerii", max_length=300, blank=True)
    note_secretar = models.TextField("notițele secretarului", blank=True)

    class Meta:
        verbose_name = "punct pe ordinea de zi"
        verbose_name_plural = "puncte pe ordinea de zi"
        ordering = ["sedinta", "stare", "ordine", "pk"]

    def __str__(self):
        return f"{self.ordine}. {self.titlu}"


def _cale_document(instance, filename):
    return f"sedinte/{instance.sedinta_id}/{filename}"


class DocumentSedinta(models.Model):
    sedinta = models.ForeignKey(Sedinta, on_delete=models.CASCADE, related_name="documente")
    punct = models.ForeignKey(PunctOrdineZi, null=True, blank=True, on_delete=models.SET_NULL,
                              related_name="documente", verbose_name="punctul de pe ordinea de zi")
    titlu = models.CharField("titlu", max_length=200)
    fisier = models.FileField("fișierul", upload_to=_cale_document)
    marime = models.PositiveIntegerField(default=0)
    incarcat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    incarcat_la = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "document al ședinței"
        verbose_name_plural = "documente ale ședințelor"
        ordering = ["punct__ordine", "titlu"]

    def __str__(self):
        return self.titlu

    @property
    def extensie(self):
        return self.fisier.name.rsplit(".", 1)[-1].upper() if "." in self.fisier.name else ""


class Participant(models.Model):
    """A person convened to the meeting: owner (general assembly) or board member (committee).

    The list is fixed at the notice (with the apartments at that time), so history stays correct.
    """

    class Rsvp(models.TextChoices):
        FIZIC = "fizic", "Particip fizic"
        ONLINE = "online", "Particip online"
        REPREZENTANT = "reprezentant", "Trimit un reprezentant"
        NU = "nu", "Nu particip"

    class Prezenta(models.TextChoices):
        FIZIC = "fizic", "Prezent fizic"
        ONLINE = "online", "Prezent online"
        REPREZENTANT = "reprezentant", "Prin reprezentant"

    sedinta = models.ForeignKey(Sedinta, on_delete=models.CASCADE, related_name="participanti")
    persoana = models.ForeignKey(Persoana, on_delete=models.PROTECT, related_name="participari")
    apartamente = models.ManyToManyField(Apartament, blank=True, related_name="+")
    calitate = models.CharField(max_length=60, blank=True, help_text="Ex.: proprietar, membru în comitet")
    cu_drept_de_vot = models.BooleanField(default=True)

    rsvp = models.CharField("participare", max_length=15, choices=Rsvp.choices, blank=True)
    rsvp_la = models.DateTimeField(null=True, blank=True)
    rsvp_inregistrat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                            on_delete=models.SET_NULL, related_name="+")
    reprezentant = models.CharField("numele reprezentantului", max_length=150, blank=True)
    imputernicire = models.FileField("împuternicirea (PDF sau fotografie)", upload_to="sedinte/imputerniciri/",
                                     blank=True)

    prezenta = models.CharField(max_length=15, choices=Prezenta.choices, blank=True)
    prezenta_la = models.DateTimeField(null=True, blank=True)
    prezenta_inregistrata_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                                 on_delete=models.SET_NULL, related_name="+")

    tabel_semnat_la = models.DateTimeField("semnat în tabelul nominal convocator", null=True, blank=True)
    vazut_la = models.DateTimeField("a deschis convocarea în aplicație", null=True, blank=True)
    luat_la_cunostinta_la = models.DateTimeField("„Am luat la cunoștință”", null=True, blank=True)

    class Meta:
        verbose_name = "participant"
        verbose_name_plural = "participanți"
        ordering = ["pk"]
        constraints = [models.UniqueConstraint(fields=["sedinta", "persoana"], name="participant_unic")]

    def __str__(self):
        return f"{self.persoana} · {self.sedinta}"

    @property
    def prezent(self):
        return bool(self.prezenta)

    def lista_apartamente(self):
        return ", ".join(a.numar for a in self.apartamente.all())

    def cota(self):
        return sum((a.cota_parte or Decimal(0) for a in self.apartamente.all()), Decimal(0))


class ConvocareElectronica(models.Model):
    """A notice sent by email or SMS, only on channels with written consent (spec 6.2).

    Proof levels (spec 5.C): sent → delivered → opened → "I acknowledge".
    "Delivered" comes from the provider's report (not yet wired for real instances).
    """

    participant = models.ForeignKey(Participant, on_delete=models.CASCADE, related_name="convocari")
    canal = models.CharField(max_length=10, choices=[("email", "E-mail"), ("sms", "SMS")])
    contact = models.CharField(max_length=254)
    acord = models.ForeignKey("asociatie.AcordComunicare", null=True, on_delete=models.PROTECT, related_name="+")
    mesaj = models.ForeignKey("accounts.Mesaj", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    reamintire = models.BooleanField("reamintire (nu prima convocare)", default=False)
    trimis_la = models.DateTimeField(default=timezone.now)
    livrat_la = models.DateTimeField(null=True, blank=True)
    deschis_la = models.DateTimeField(null=True, blank=True)
    confirmat_la = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "convocare electronică"
        verbose_name_plural = "convocări electronice"
        ordering = ["participant", "canal"]

    def __str__(self):
        return f"{self.get_canal_display()} către {self.contact}"

    @classmethod
    def creeaza(cls, **kwargs):
        token = secrets.token_urlsafe(24)
        return cls.objects.create(token_hash=_hash(token), **kwargs), token

    @classmethod
    def din_token(cls, token):
        return cls.objects.select_related("participant__sedinta", "participant__persoana").filter(
            token_hash=_hash(token)).first()

    @property
    def esuata(self):
        return self.mesaj_id is not None and self.mesaj.stare == "eroare"

    @property
    def nivel(self):
        if self.esuata:
            return "eroare", "Eroare la trimitere"
        if self.confirmat_la or self.participant.luat_la_cunostinta_la:
            return "confirmat", "Luat la cunoștință"
        if self.deschis_la:
            return "deschis", "Deschis"
        if self.livrat_la:
            return "livrat", "Livrat"
        return "trimis", "Trimis"


class ProcesVerbal(models.Model):
    """The meeting's minutes. The draft is generated from the data; once published it never changes
    and enters the single register of minutes (art. 49(5))."""

    class Stare(models.TextChoices):
        CIORNA = "ciorna", "Proiect"
        PUBLICAT = "publicat", "Publicat"

    sedinta = models.OneToOneField(Sedinta, on_delete=models.PROTECT, related_name="proces_verbal")
    continut = models.TextField("conținutul procesului-verbal")
    observatii_cenzor = models.TextField("observațiile cenzorului", blank=True)
    stare = models.CharField(max_length=10, choices=Stare.choices, default=Stare.CIORNA)
    redactat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    actualizat_la = models.DateTimeField(auto_now=True)
    publicat_la = models.DateTimeField(null=True, blank=True)
    publicat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    fisier_semnat = models.FileField("procesul-verbal semnat (scanat)", upload_to="sedinte/pv/", blank=True)

    class Meta:
        verbose_name = "proces-verbal"
        verbose_name_plural = "procese-verbale"

    def __str__(self):
        return f"Proces-verbal · {self.sedinta}"

    @property
    def publicat(self):
        return self.stare == self.Stare.PUBLICAT


class Hotarare(models.Model):
    """A general assembly decision or executive committee decision, recorded in the minutes."""

    class Tip(models.TextChoices):
        HOTARARE_AG = "hotarare_ag", "Hotărâre AG"
        DECIZIE_COMITET = "decizie_comitet", "Decizie a comitetului"

    class Stare(models.TextChoices):
        IN_VIGOARE = "in_vigoare", "În vigoare"
        MODIFICATA = "modificata", "Modificată"
        ABROGATA = "abrogata", "Abrogată"
        CONTESTATA = "contestata", "Contestată"

    proces_verbal = models.ForeignKey(ProcesVerbal, on_delete=models.PROTECT, related_name="hotarari")
    punct = models.ForeignKey(PunctOrdineZi, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                              verbose_name="punctul de pe ordinea de zi")
    tip = models.CharField(max_length=20, choices=Tip.choices)
    numar = models.PositiveIntegerField("număr", null=True, blank=True, help_text="Se atribuie la publicare.")
    text = models.TextField("textul hotărârii")
    rezultat_vot = models.CharField("rezultatul votului, cum a fost consemnat", max_length=300, blank=True,
                                    help_text="Ex.: 31 pentru, 4 împotrivă, 2 abțineri")
    stare = models.CharField(max_length=15, choices=Stare.choices, default=Stare.IN_VIGOARE)

    class Meta:
        verbose_name = "hotărâre / decizie"
        verbose_name_plural = "hotărâri și decizii"
        ordering = ["proces_verbal", "pk"]
        constraints = [models.UniqueConstraint(fields=["tip", "numar"], name="numar_unic_pe_tip_hotarare")]

    def __str__(self):
        return f"{self.get_tip_display()} nr. {self.numar or '—'}"

    @property
    def denumire(self):
        data = timezone.localtime(self.proces_verbal.sedinta.data_ora)
        baza = "Hotărârea AG" if self.tip == self.Tip.HOTARARE_AG else "Decizia comitetului"
        return f"{baza} nr. {self.numar or '…'} din {data:%d.%m.%Y}"
