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
from django.utils.translation import gettext as _, gettext_lazy


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Sedinta(models.Model):
    class Tip(models.TextChoices):
        AG_ORDINARA = "ag_ordinara", gettext_lazy("Adunare generală ordinară")
        AG_EXTRAORDINARA = "ag_extraordinara", gettext_lazy("Adunare generală extraordinară")
        COMITET = "comitet", gettext_lazy("Ședința comitetului executiv")

    class Stare(models.TextChoices):
        CIORNA = "ciorna", gettext_lazy("Ciornă")
        CONVOCATA = "convocata", gettext_lazy("Convocată")
        IN_DESFASURARE = "in_desfasurare", gettext_lazy("În desfășurare")
        INCHEIATA = "incheiata", gettext_lazy("Încheiată")
        ANULATA = "anulata", gettext_lazy("Anulată")

    class RegulaCvorum(models.TextChoices):
        NUMAR = "numar", gettext_lazy("După numărul de apartamente (proprietari)")
        COTA = "cota", gettext_lazy("După cotele-părți indivize")
        AMBELE = "ambele", gettext_lazy("După număr și după cote-părți")

    tip = models.CharField(gettext_lazy("tipul ședinței"), max_length=20, choices=Tip.choices)
    data_ora = models.DateTimeField(gettext_lazy("data și ora"))
    locatie = models.CharField(gettext_lazy("locul ședinței"), max_length=200, blank=True,
                               help_text=gettext_lazy("Ex.: Sala de la parter, scara A"))
    fizic = models.BooleanField(gettext_lazy("cu participare fizică"), default=True)
    online = models.BooleanField(gettext_lazy("cu participare online"), default=False)
    link_online = models.URLField(gettext_lazy("linkul pentru participarea online"), blank=True,
                                  help_text=gettext_lazy("Se arată doar celor convocați, în aplicație."))
    descriere = models.TextField(gettext_lazy("informații pentru proprietari"), blank=True)
    regula_cvorum = models.CharField(gettext_lazy("cum se calculează cvorumul"), max_length=10, choices=RegulaCvorum.choices,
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
    afis_afisat_la = models.DateField(gettext_lazy("data afișării la avizier"), null=True, blank=True)
    afis_foto = models.FileField(gettext_lazy("fotografia afișului"), upload_to="sedinte/afis/", blank=True)
    tabel_scan = models.FileField(gettext_lazy("tabelul nominal convocator semnat (scanat)"), upload_to="sedinte/tabel/",
                                  blank=True)
    tabel_scan_la = models.DateTimeField(null=True, blank=True)
    reamintire_la = models.DateTimeField(gettext_lazy("ultima reamintire trimisă celor care n-au confirmat"), null=True,
                                         blank=True)

    class Meta:
        verbose_name = gettext_lazy("ședință")
        verbose_name_plural = gettext_lazy("ședințe")
        ordering = ["-data_ora"]

    def __str__(self):
        return f"{self.get_tip_display()} · {timezone.localtime(self.data_ora):%d.%m.%Y %H:%M}"

    @property
    def este_ag(self):
        return self.tip != self.Tip.COMITET

    @property
    def tip_scurt(self):
        return {"ag_ordinara": _("AG ordinară"), "ag_extraordinara": _("AG extraordinară"),
                "comitet": _("Ședință de comitet")}[self.tip]

    @property
    def forma(self):
        if self.fizic and self.online:
            return _("fizic și online")
        return _("online") if self.online else _("fizic")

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
        VOT = "vot", gettext_lazy("Supus votului")
        INFORMARE = "informare", gettext_lazy("Informare, fără vot")

    class Majoritate(models.TextChoices):
        SIMPLA = "simpla", gettext_lazy("Majoritate simplă")
        ABSOLUTA = "absoluta", gettext_lazy("Majoritatea tuturor proprietarilor")
        DOUA_TREIMI = "doua_treimi", gettext_lazy("Două treimi")
        NECONFIGURATA = "", "–"

    class Stare(models.TextChoices):
        ACCEPTAT = "acceptat", gettext_lazy("Pe ordinea de zi")
        PROPUS = "propus", gettext_lazy("Propus de un proprietar")
        RESPINS = "respins", gettext_lazy("Nepreluat")

    sedinta = models.ForeignKey(Sedinta, on_delete=models.CASCADE, related_name="puncte")
    ordine = models.PositiveSmallIntegerField(default=0)
    titlu = models.CharField(gettext_lazy("titlu"), max_length=200)
    descriere = models.TextField(gettext_lazy("descriere"), blank=True)
    tip = models.CharField(gettext_lazy("tip"), max_length=10, choices=Tip.choices, default=Tip.VOT)
    majoritate = models.CharField(
        gettext_lazy("majoritatea necesară"), max_length=15, choices=Majoritate.choices, default=Majoritate.SIMPLA, blank=True,
        help_text=gettext_lazy("Se folosește la vot (modulul de vot). Regula exactă pe categorii de hotărâri e de verificat "
                  "cu juristul asociației."))
    stare = models.CharField(max_length=10, choices=Stare.choices, default=Stare.ACCEPTAT)
    propus_de = models.ForeignKey(Persoana, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    propus_la = models.DateTimeField(null=True, blank=True)
    raspuns = models.CharField(gettext_lazy("răspunsul conducerii"), max_length=300, blank=True)
    note_secretar = models.TextField(gettext_lazy("notițele secretarului"), blank=True)

    class Meta:
        verbose_name = gettext_lazy("punct pe ordinea de zi")
        verbose_name_plural = gettext_lazy("puncte pe ordinea de zi")
        ordering = ["sedinta", "stare", "ordine", "pk"]

    def __str__(self):
        return f"{self.ordine}. {self.titlu}"


def _cale_document(instance, filename):
    return f"sedinte/{instance.sedinta_id}/{filename}"


class DocumentSedinta(models.Model):
    sedinta = models.ForeignKey(Sedinta, on_delete=models.CASCADE, related_name="documente")
    punct = models.ForeignKey(PunctOrdineZi, null=True, blank=True, on_delete=models.SET_NULL,
                              related_name="documente", verbose_name=gettext_lazy("punctul de pe ordinea de zi"))
    titlu = models.CharField(gettext_lazy("titlu"), max_length=200)
    fisier = models.FileField(gettext_lazy("fișierul"), upload_to=_cale_document)
    marime = models.PositiveIntegerField(default=0)
    incarcat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    incarcat_la = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = gettext_lazy("document al ședinței")
        verbose_name_plural = gettext_lazy("documente ale ședințelor")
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
        FIZIC = "fizic", gettext_lazy("Particip fizic")
        ONLINE = "online", gettext_lazy("Particip online")
        REPREZENTANT = "reprezentant", gettext_lazy("Trimit un reprezentant")
        NU = "nu", gettext_lazy("Nu particip")

    class Prezenta(models.TextChoices):
        FIZIC = "fizic", gettext_lazy("Prezent fizic")
        ONLINE = "online", gettext_lazy("Prezent online")
        REPREZENTANT = "reprezentant", gettext_lazy("Prin reprezentant")

    sedinta = models.ForeignKey(Sedinta, on_delete=models.CASCADE, related_name="participanti")
    persoana = models.ForeignKey(Persoana, on_delete=models.PROTECT, related_name="participari")
    apartamente = models.ManyToManyField(Apartament, blank=True, related_name="+")
    calitate = models.CharField(max_length=60, blank=True, help_text=gettext_lazy("Ex.: proprietar, membru în comitet"))
    cu_drept_de_vot = models.BooleanField(default=True)

    rsvp = models.CharField(gettext_lazy("participare"), max_length=15, choices=Rsvp.choices, blank=True)
    rsvp_la = models.DateTimeField(null=True, blank=True)
    rsvp_inregistrat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                            on_delete=models.SET_NULL, related_name="+")
    reprezentant = models.CharField(gettext_lazy("numele reprezentantului"), max_length=150, blank=True)
    imputernicire = models.FileField(gettext_lazy("împuternicirea (PDF sau fotografie)"), upload_to="sedinte/imputerniciri/",
                                     blank=True)

    prezenta = models.CharField(max_length=15, choices=Prezenta.choices, blank=True)
    prezenta_la = models.DateTimeField(null=True, blank=True)
    prezenta_inregistrata_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                                 on_delete=models.SET_NULL, related_name="+")

    tabel_semnat_la = models.DateTimeField(gettext_lazy("semnat în tabelul nominal convocator"), null=True, blank=True)
    vazut_la = models.DateTimeField(gettext_lazy("a deschis convocarea în aplicație"), null=True, blank=True)
    luat_la_cunostinta_la = models.DateTimeField(gettext_lazy("„Am luat la cunoștință”"), null=True, blank=True)
    semnatura_prezenta = models.OneToOneField(
        "verificare.Verificare", null=True, blank=True, on_delete=models.PROTECT, related_name="prezenta_semnata",
        verbose_name=gettext_lazy("semnătura pe lista de prezență"),
        help_text=gettext_lazy("Semnătură olografă pe ecran, confirmată cu cod (verificare.Semnatura)."))

    class Meta:
        verbose_name = gettext_lazy("participant")
        verbose_name_plural = gettext_lazy("participanți")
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

    def continut_prezenta(self) -> str:
        """What a signature on the attendance list confirms; its SHA-256 is what the code is bound to."""
        return (f"prezenta|sedinta:{self.sedinta_id}|participant:{self.pk}|persoana:{self.persoana_id}|"
                f"{self.persoana.nume_complet}|ap:{self.lista_apartamente()}|{self.prezenta}")

    @property
    def semnatura(self):
        """The handwritten signature on the attendance list, if signed in the app."""
        vf = self.semnatura_prezenta if self.semnatura_prezenta_id else None
        return getattr(vf, "semnatura", None) if vf is not None else None


class ConvocareElectronica(models.Model):
    """A notice sent by email or SMS, only on channels with written consent (spec 6.2).

    Proof levels (spec 5.C): sent → delivered → opened → "I acknowledge".
    "Delivered" comes from the provider's report (not yet wired for real instances).
    """

    participant = models.ForeignKey(Participant, on_delete=models.CASCADE, related_name="convocari")
    canal = models.CharField(max_length=10, choices=[("email", gettext_lazy("E-mail")), ("sms", gettext_lazy("SMS"))])
    contact = models.CharField(max_length=254)
    acord = models.ForeignKey("asociatie.AcordComunicare", null=True, on_delete=models.PROTECT, related_name="+")
    mesaj = models.ForeignKey("accounts.Mesaj", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    reamintire = models.BooleanField(gettext_lazy("reamintire (nu prima convocare)"), default=False)
    trimis_la = models.DateTimeField(default=timezone.now)
    livrat_la = models.DateTimeField(null=True, blank=True)
    deschis_la = models.DateTimeField(null=True, blank=True)
    confirmat_la = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = gettext_lazy("convocare electronică")
        verbose_name_plural = gettext_lazy("convocări electronice")
        ordering = ["participant", "canal"]

    def __str__(self):
        return _("{canal} către {contact}").format(canal=self.get_canal_display(), contact=self.contact)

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
            return "eroare", _("Eroare la trimitere")
        if self.confirmat_la or self.participant.luat_la_cunostinta_la:
            return "confirmat", _("Luat la cunoștință")
        if self.deschis_la:
            return "deschis", "Deschis"
        if self.livrat_la:
            return "livrat", "Livrat"
        return "trimis", "Trimis"


class ProcesVerbal(models.Model):
    """The meeting's minutes. The draft is generated from the data; once published it never changes
    and enters the single register of minutes (art. 49(5))."""

    class Stare(models.TextChoices):
        CIORNA = "ciorna", gettext_lazy("Proiect")
        PUBLICAT = "publicat", gettext_lazy("Publicat")

    sedinta = models.OneToOneField(Sedinta, on_delete=models.PROTECT, related_name="proces_verbal")
    continut = models.TextField(gettext_lazy("conținutul procesului-verbal"))
    observatii_cenzor = models.TextField(gettext_lazy("observațiile cenzorului"), blank=True)
    stare = models.CharField(max_length=10, choices=Stare.choices, default=Stare.CIORNA)
    redactat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    actualizat_la = models.DateTimeField(auto_now=True)
    publicat_la = models.DateTimeField(null=True, blank=True)
    publicat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    fisier_semnat = models.FileField(gettext_lazy("procesul-verbal semnat (scanat)"), upload_to="sedinte/pv/", blank=True)

    class Meta:
        verbose_name = gettext_lazy("proces-verbal")
        verbose_name_plural = gettext_lazy("procese-verbale")

    def __str__(self):
        return f"Proces-verbal · {self.sedinta}"

    @property
    def publicat(self):
        return self.stare == self.Stare.PUBLICAT

    def amprenta(self) -> str:
        """SHA-256 of what the signatories sign: the text, the auditor's notes and the decisions."""
        h = hashlib.sha256()
        h.update(f"pv:{self.pk}\ncontinut:{self.continut.replace(chr(13), '')}\n"
                 f"observatii:{self.observatii_cenzor.replace(chr(13), '')}\n".encode())
        for x in self.hotarari.order_by("pk"):
            h.update(f"hotarare:{x.tip}:{x.numar}:{x.text.replace(chr(13), '')}:{x.rezultat_vot}\n".encode())
        return h.hexdigest()


class SemnaturaPV(models.Model):
    """A board member's handwritten signature on the published minutes, confirmed with a one-time code.

    The code is bound to the minutes' fingerprint plus the signature image (see `verificare.semnatura`)."""

    proces_verbal = models.ForeignKey(ProcesVerbal, on_delete=models.PROTECT, related_name="semnaturi")
    persoana = models.ForeignKey(Persoana, on_delete=models.PROTECT, related_name="+")
    calitate = models.CharField(gettext_lazy("în calitate de"), max_length=80)
    verificare = models.OneToOneField("verificare.Verificare", on_delete=models.PROTECT, related_name="semnatura_pv")
    semnat_la = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = gettext_lazy("semnătură pe procesul-verbal")
        verbose_name_plural = gettext_lazy("semnături pe procesele-verbale")
        ordering = ["semnat_la"]
        constraints = [models.UniqueConstraint(fields=["proces_verbal", "persoana"], name="semnatura_pv_unica")]

    def __str__(self):
        return f"{self.persoana} · {self.proces_verbal}"

    @property
    def semnatura(self):
        return getattr(self.verificare, "semnatura", None)


class Hotarare(models.Model):
    """A general assembly decision or executive committee decision, recorded in the minutes."""

    class Tip(models.TextChoices):
        HOTARARE_AG = "hotarare_ag", gettext_lazy("Hotărâre AG")
        DECIZIE_COMITET = "decizie_comitet", gettext_lazy("Decizie a comitetului")

    class Stare(models.TextChoices):
        IN_VIGOARE = "in_vigoare", gettext_lazy("În vigoare")
        MODIFICATA = "modificata", gettext_lazy("Modificată")
        ABROGATA = "abrogata", gettext_lazy("Abrogată")
        CONTESTATA = "contestata", gettext_lazy("Contestată")

    proces_verbal = models.ForeignKey(ProcesVerbal, on_delete=models.PROTECT, related_name="hotarari")
    punct = models.ForeignKey(PunctOrdineZi, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                              verbose_name=gettext_lazy("punctul de pe ordinea de zi"))
    tip = models.CharField(max_length=20, choices=Tip.choices)
    numar = models.PositiveIntegerField(gettext_lazy("număr"), null=True, blank=True, help_text=gettext_lazy("Se atribuie la publicare."))
    text = models.TextField(gettext_lazy("textul hotărârii"))
    rezultat_vot = models.CharField(gettext_lazy("rezultatul votului, cum a fost consemnat"), max_length=300, blank=True,
                                    help_text=gettext_lazy("Ex.: 31 pentru, 4 împotrivă, 2 abțineri"))
    stare = models.CharField(max_length=15, choices=Stare.choices, default=Stare.IN_VIGOARE)

    class Meta:
        verbose_name = gettext_lazy("hotărâre / decizie")
        verbose_name_plural = gettext_lazy("hotărâri și decizii")
        ordering = ["proces_verbal", "pk"]
        constraints = [models.UniqueConstraint(fields=["tip", "numar"], name="numar_unic_pe_tip_hotarare")]

    def __str__(self):
        return f"{self.get_tip_display()} nr. {self.numar or '—'}"

    @property
    def denumire(self):
        data = timezone.localtime(self.proces_verbal.sedinta.data_ora)
        model = (_("Hotărârea AG nr. {numar} din {data}") if self.tip == self.Tip.HOTARARE_AG else
                 _("Decizia comitetului nr. {numar} din {data}"))
        return model.format(numar=self.numar or "…", data=f"{data:%d.%m.%Y}")
