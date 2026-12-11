"""The association's documents and proof that owners were informed (spec 5.C, 8).

A `Document` has versions (`Versiune`). When a version is published, the list of people to inform
is fixed (`Informare`, one per person and version), and notifications go out on channels with
written consent (`Notificare`, with a personal link). Proof levels, per information record:
sent → delivered → opened → "I acknowledge" (code-verified, see the `verificare` app)
or a signed paper sheet. If the document asks for it (`cere_semnatura`), the acknowledgement also
carries a handwritten signature drawn on screen (`verificare.Semnatura`), bound into the code's hash.

A new version requires a new acknowledgement: old acknowledgements stay in the history, tied to
the SHA-256 fingerprint of the version they acknowledged.
"""
import hashlib
import secrets

from django.conf import settings
from django.db import models
from django.utils import timezone

from asociatie.models import Apartament, Persoana
from django.utils.translation import gettext as _, gettext_lazy


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Document(models.Model):
    class Categorie(models.TextChoices):
        REGULAMENT = "regulament", gettext_lazy("Regulamentul condominiului")
        STATUT = "statut", gettext_lazy("Statut și acord de asociere")
        HOTARARE = "hotarare", gettext_lazy("Hotărâre sau decizie")
        CONTRACT = "contract", gettext_lazy("Contract")
        RAPORT_CENZOR = "raport_cenzor", gettext_lazy("Raportul cenzorului")
        BUGET = "buget", gettext_lazy("Buget și situații supuse aprobării")
        ANUNT = "anunt", gettext_lazy("Anunț important")
        ALTUL = "altul", gettext_lazy("Alt document")

    class Emitent(models.TextChoices):
        PRESEDINTE = "presedinte", gettext_lazy("președintele asociației")
        COMITET = "comitet", gettext_lazy("comitetul executiv")
        ADUNARE = "adunare", gettext_lazy("adunarea generală")
        CENZOR = "cenzor", gettext_lazy("cenzorul")

    class Destinatari(models.TextChoices):
        PROPRIETARI = "proprietari", gettext_lazy("Toți proprietarii")
        CONDUCERE = "conducere", gettext_lazy("Doar conducerea (președinte, comitet, cenzor)")

    class Stare(models.TextChoices):
        CIORNA = "ciorna", gettext_lazy("Ciornă")
        PUBLICAT = "publicat", gettext_lazy("Publicat")
        RETRAS = "retras", gettext_lazy("Retras")

    titlu = models.CharField(gettext_lazy("titlu"), max_length=200)
    categorie = models.CharField(gettext_lazy("categorie"), max_length=20, choices=Categorie.choices, default=Categorie.ALTUL)
    emitent = models.CharField(gettext_lazy("emis de"), max_length=20, choices=Emitent.choices, default=Emitent.COMITET)
    descriere = models.TextField(gettext_lazy("pe scurt, pentru proprietari"), blank=True)
    destinatari = models.CharField(gettext_lazy("pentru cine"), max_length=20, choices=Destinatari.choices,
                                   default=Destinatari.PROPRIETARI)
    cere_confirmare = models.BooleanField(gettext_lazy("cere „Am luat la cunoștință”"), default=True)
    cere_semnatura = models.BooleanField(
        gettext_lazy("cere și semnătura olografă"), default=False,
        help_text=gettext_lazy("Proprietarul semnează cu degetul sau cu creionul pe ecran, apoi confirmă cu codul primit."))
    termen_confirmare = models.DateField(gettext_lazy("termen pentru confirmare"), null=True, blank=True)
    sedinta = models.ForeignKey("sedinte.Sedinta", null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="documente_publicate", verbose_name=gettext_lazy("legat de ședința"))
    punct = models.ForeignKey("sedinte.PunctOrdineZi", null=True, blank=True, on_delete=models.SET_NULL,
                              related_name="+", verbose_name=gettext_lazy("punctul de pe ordinea de zi"))
    stare = models.CharField(max_length=10, choices=Stare.choices, default=Stare.CIORNA)
    creat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="+")
    creat_la = models.DateTimeField(default=timezone.now)
    publicat_la = models.DateTimeField(null=True, blank=True)
    publicat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    retras_la = models.DateTimeField(null=True, blank=True)
    motiv_retragere = models.CharField(max_length=300, blank=True)

    class Meta:
        verbose_name = gettext_lazy("document")
        verbose_name_plural = gettext_lazy("documente")
        ordering = ["-publicat_la", "-creat_la"]

    def __str__(self):
        return self.titlu

    @property
    def publicat(self):
        return self.stare == self.Stare.PUBLICAT

    def versiune_curenta(self):
        cache = getattr(self, "_v_curenta", None)
        if cache is None:
            cache = self.versiuni.order_by("-numar").first()
            self._v_curenta = cache
        return cache

    def versiune_publicata(self):
        return self.versiuni.filter(publicata_la__isnull=False).order_by("-numar").first()


def _cale_versiune(instance, filename):
    return f"documente/{instance.document_id}/v{instance.numar}-{filename}"


class Versiune(models.Model):
    document = models.ForeignKey(Document, on_delete=models.PROTECT, related_name="versiuni")
    numar = models.PositiveSmallIntegerField(default=1)
    text = models.TextField(gettext_lazy("textul documentului"), blank=True,
                            help_text=gettext_lazy("Opțional. Se afișează direct în pagină, ușor de citit pe telefon."))
    fisier = models.FileField(gettext_lazy("fișierul (PDF sau imagine)"), upload_to=_cale_versiune, blank=True)
    nume_fisier = models.CharField(max_length=200, blank=True)
    marime = models.PositiveIntegerField(default=0)
    nota = models.CharField(gettext_lazy("ce s-a schimbat"), max_length=300, blank=True)
    amprenta = models.CharField(gettext_lazy("amprenta SHA-256"), max_length=64, editable=False)
    creata_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="+")
    creata_la = models.DateTimeField(default=timezone.now)
    publicata_la = models.DateTimeField(null=True, blank=True)
    borderou_scan = models.FileField(gettext_lazy("borderoul semnat (scanat)"), upload_to="documente/borderouri/", blank=True)
    borderou_scan_la = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = gettext_lazy("versiune a documentului")
        verbose_name_plural = gettext_lazy("versiuni ale documentelor")
        ordering = ["document", "-numar"]
        constraints = [models.UniqueConstraint(fields=["document", "numar"], name="versiune_unica")]

    def __str__(self):
        return f"{self.document} · versiunea {self.numar}"

    @property
    def extensie(self):
        return self.fisier.name.rsplit(".", 1)[-1].upper() if self.fisier and "." in self.fisier.name else ""

    def calculeaza_amprenta(self) -> str:
        """SHA-256 over the text and the file's bytes: the acknowledgement is tied to the exact content."""
        h = hashlib.sha256()
        h.update(b"text:")
        h.update(self.text.replace("\r\n", "\n").encode())
        h.update(b"\nfisier:")
        if self.fisier:
            self.fisier.open("rb")
            try:
                for bucata in self.fisier.chunks():
                    h.update(bucata)
            finally:
                self.fisier.close()
        return h.hexdigest()

    @property
    def amprenta_scurta(self):
        return f"{self.amprenta[:8]}…{self.amprenta[-8:]}" if self.amprenta else ""


class Informare(models.Model):
    """A person who must be informed about a published version (the list is fixed at publication)."""

    class Mod(models.TextChoices):
        APLICATIE = "aplicatie", gettext_lazy("În aplicație, verificat cu cod")
        HARTIE = "hartie", gettext_lazy("Borderou semnat pe hârtie")

    versiune = models.ForeignKey(Versiune, on_delete=models.PROTECT, related_name="informari")
    persoana = models.ForeignKey(Persoana, on_delete=models.PROTECT, related_name="informari")
    apartamente = models.ManyToManyField(Apartament, blank=True, related_name="+")
    calitate = models.CharField(max_length=60, blank=True)
    deschis_la = models.DateTimeField(gettext_lazy("a deschis documentul"), null=True, blank=True)
    confirmat_la = models.DateTimeField(gettext_lazy("„Am luat la cunoștință”"), null=True, blank=True)
    mod = models.CharField(max_length=10, choices=Mod.choices, blank=True)
    verificare = models.OneToOneField("verificare.Verificare", null=True, blank=True, on_delete=models.PROTECT,
                                      related_name="informare")
    prin_link = models.BooleanField(gettext_lazy("confirmat din linkul primit, fără autentificare"), default=False)
    hartie_inregistrata_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                               on_delete=models.SET_NULL, related_name="+")
    hartie_data = models.DateField(gettext_lazy("data semnării pe borderou"), null=True, blank=True)

    class Meta:
        verbose_name = gettext_lazy("informare")
        verbose_name_plural = gettext_lazy("informări")
        ordering = ["pk"]
        constraints = [models.UniqueConstraint(fields=["versiune", "persoana"], name="informare_unica")]

    def __str__(self):
        return f"{self.persoana} · {self.versiune}"

    def lista_apartamente(self):
        return ", ".join(a.numar for a in self.apartamente.all())

    def notificari_bune(self):
        return [n for n in self.notificari.all() if not n.esuata]

    @property
    def nivel(self):
        """(code, label) for the highest proof level reached."""
        if self.confirmat_la:
            if self.mod == self.Mod.HARTIE:
                return "hartie", _("Borderou semnat")
            if self.semnatura is not None:
                return "confirmat", _("Semnat")
            return "confirmat", _("Luat la cunoștință")
        notif = self.notificari_bune()
        if self.deschis_la or any(n.deschis_la for n in notif):
            return "deschis", _("Deschis")
        if any(n.livrat_la for n in notif):
            return "livrat", _("Livrat, nedeschis")
        if notif:
            return "trimis", _("Trimis, nedeschis")
        if any(n.esuata for n in self.notificari.all()):
            return "eroare", _("Eroare la trimitere")
        if self.persoana.utilizator_id:
            return "nenotificat", _("Doar în aplicație")
        return "nenotificat", _("Fără cont, de dat pe borderou")

    @property
    def semnatura(self):
        """The handwritten signature drawn in the app, if any."""
        vf = self.verificare if self.verificare_id else None
        return getattr(vf, "semnatura", None) if vf is not None else None

    @property
    def canal(self):
        if self.confirmat_la and self.mod == self.Mod.HARTIE:
            return _("Hârtie")
        if self.confirmat_la and not self.prin_link:
            return _("Aplicație")
        canale = sorted({n.get_canal_display() for n in self.notificari_bune()})
        return " + ".join(canale) if canale else (_("Aplicație") if self.persoana.utilizator_id else "–")

    @property
    def ultima_actiune(self):
        momente = [self.confirmat_la, self.deschis_la]
        for n in self.notificari_bune():
            momente += [n.trimis_la, n.livrat_la, n.deschis_la]
        momente = [m for m in momente if m]
        return max(momente) if momente else None


class Notificare(models.Model):
    """An email or SMS sent about a version, only on channels with written consent (spec 6.2)."""

    class Tip(models.TextChoices):
        PUBLICARE = "publicare", gettext_lazy("Publicare")
        REAMINTIRE = "reamintire", gettext_lazy("Reamintire")

    informare = models.ForeignKey(Informare, on_delete=models.CASCADE, related_name="notificari")
    tip = models.CharField(max_length=12, choices=Tip.choices, default=Tip.PUBLICARE)
    canal = models.CharField(max_length=10, choices=[("email", gettext_lazy("E-mail")), ("sms", gettext_lazy("SMS"))])
    contact = models.CharField(max_length=254)
    acord = models.ForeignKey("asociatie.AcordComunicare", null=True, on_delete=models.PROTECT, related_name="+")
    mesaj = models.ForeignKey("accounts.Mesaj", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    trimis_la = models.DateTimeField(default=timezone.now)
    livrat_la = models.DateTimeField(null=True, blank=True)
    deschis_la = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = gettext_lazy("notificare despre document")
        verbose_name_plural = gettext_lazy("notificări despre documente")
        ordering = ["informare", "trimis_la"]

    def __str__(self):
        return _("{canal} către {contact}").format(canal=self.get_canal_display(), contact=self.contact)

    @classmethod
    def creeaza(cls, **kwargs):
        token = secrets.token_urlsafe(24)
        return cls.objects.create(token_hash=_hash(token), **kwargs), token

    @classmethod
    def din_token(cls, token):
        return (cls.objects.select_related("informare__versiune__document", "informare__persoana")
                .filter(token_hash=_hash(token)).first())

    @property
    def esuata(self):
        return self.mesaj_id is not None and self.mesaj.stare == "eroare"
