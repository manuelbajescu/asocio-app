"""Consultations: non-binding polls of the owners' opinion (spec 5.B, "consultare / sondaj consultativ").

A consultation is not a vote: it has no legal weight, needs no verification code, doesn't go into the
registers or the minutes, and is shown everywhere as "fără valoare juridică". The president or the
executive committee uses it to sound out the owners before a decision ("Do we change the cleaning
company?", "Which day suits you for the general meeting?").

- `Consultare` has one or more questions (`Intrebare`): single choice, multiple choice or free text.
- When it opens, the list of people asked is fixed (`Participant`, one per person, like the people
  convened to a meeting) and notifications go out on channels with written consent (`Notificare`,
  with a personal link that opens the form without logging in).
- One answer per person. In a named consultation the answer (`Raspuns`) is tied to the participant
  and can be changed until it closes. In an anonymous one the answer is stored with no link to the
  person (random UUID key, no timestamp): the participant only records *that* they answered, and the
  answer can't be changed afterwards.
"""
import hashlib
import secrets
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext as _, gettext_lazy

from asociatie.models import Apartament, Persoana


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Consultare(models.Model):
    class Destinatari(models.TextChoices):
        PROPRIETARI = "proprietari", gettext_lazy("Toți proprietarii")
        CONDUCERE = "conducere", gettext_lazy("Doar conducerea (președinte, comitet, cenzor)")

    class Rezultate(models.TextChoices):
        DUPA_RASPUNS = "dupa_raspuns", gettext_lazy("Imediat după ce răspund")
        LA_INCHIDERE = "la_inchidere", gettext_lazy("După închiderea consultării")
        CONDUCERE = "conducere", gettext_lazy("Doar conducerea vede rezultatele")

    class Stare(models.TextChoices):
        CIORNA = "ciorna", gettext_lazy("Ciornă")
        DESCHISA = "deschisa", gettext_lazy("Deschisă")
        INCHISA = "inchisa", gettext_lazy("Închisă")

    titlu = models.CharField(gettext_lazy("întrebarea sau tema"), max_length=200)
    descriere = models.TextField(gettext_lazy("context pentru proprietari"), blank=True)
    destinatari = models.CharField(gettext_lazy("pe cine întrebăm"), max_length=20, choices=Destinatari.choices,
                                   default=Destinatari.PROPRIETARI)
    anonima = models.BooleanField(
        gettext_lazy("consultare anonimă"), default=False,
        help_text=gettext_lazy("Nimeni, nici conducerea, nu vede ce a răspuns fiecare: se vede doar cine a participat. "
                               "Răspunsul nu mai poate fi schimbat după trimitere."))
    rezultate = models.CharField(gettext_lazy("proprietarii văd rezultatele"), max_length=20,
                                 choices=Rezultate.choices, default=Rezultate.LA_INCHIDERE)
    termen = models.DateTimeField(gettext_lazy("se închide automat la"), null=True, blank=True)
    stare = models.CharField(max_length=10, choices=Stare.choices, default=Stare.CIORNA)
    creat_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="+")
    creat_la = models.DateTimeField(default=timezone.now)
    deschisa_la = models.DateTimeField(null=True, blank=True)
    deschisa_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    inchisa_la = models.DateTimeField(null=True, blank=True)
    inchisa_de = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")

    class Meta:
        verbose_name = gettext_lazy("consultare")
        verbose_name_plural = gettext_lazy("consultări")
        ordering = ["-deschisa_la", "-creat_la"]

    def __str__(self):
        return self.titlu

    @property
    def deschisa(self):
        """Open for answers: opened and not past the deadline (a passed deadline closes it on next read)."""
        return self.stare == self.Stare.DESCHISA and not self.expirata

    @property
    def expirata(self):
        return self.termen is not None and self.termen <= timezone.now()

    def inchide_daca_a_expirat(self) -> bool:
        """Closes an open consultation whose deadline has passed. Returns True if it closed it now."""
        if self.stare != self.Stare.DESCHISA or not self.expirata:
            return False
        n = Consultare.objects.filter(pk=self.pk, stare=self.Stare.DESCHISA).update(
            stare=self.Stare.INCHISA, inchisa_la=self.termen)
        self.stare, self.inchisa_la = self.Stare.INCHISA, self.termen
        return bool(n)

    @classmethod
    def inchide_expirate(cls):
        for c in cls.objects.filter(stare=cls.Stare.DESCHISA, termen__lte=timezone.now()):
            c.inchide_daca_a_expirat()

    @property
    def rezultate_disponibile(self):
        """Whether results can be shown at all. An anonymous consultation shows them only once closed:
        watching live totals change would reveal who answered what."""
        if self.stare == self.Stare.CIORNA:
            return False
        return self.stare == self.Stare.INCHISA or not self.anonima

    def rezultate_vizibile(self, a_raspuns: bool) -> bool:
        """For an owner (the board sees them whenever `rezultate_disponibile`)."""
        if not self.rezultate_disponibile or self.rezultate == self.Rezultate.CONDUCERE:
            return False
        if self.stare == self.Stare.INCHISA:
            return True
        return self.rezultate == self.Rezultate.DUPA_RASPUNS and a_raspuns


class Intrebare(models.Model):
    class Tip(models.TextChoices):
        UNIC = "unic", gettext_lazy("O singură variantă")
        MULTIPLU = "multiplu", gettext_lazy("Mai multe variante")
        TEXT = "text", gettext_lazy("Răspuns liber (text)")

    consultare = models.ForeignKey(Consultare, on_delete=models.CASCADE, related_name="intrebari")
    ordine = models.PositiveSmallIntegerField(default=1)
    text = models.CharField(gettext_lazy("întrebarea"), max_length=300)
    tip = models.CharField(gettext_lazy("tipul răspunsului"), max_length=10, choices=Tip.choices, default=Tip.UNIC)
    obligatorie = models.BooleanField(gettext_lazy("răspuns obligatoriu"), default=True)

    class Meta:
        verbose_name = gettext_lazy("întrebare")
        verbose_name_plural = gettext_lazy("întrebări")
        ordering = ["consultare", "ordine", "pk"]

    def __str__(self):
        return self.text

    @property
    def cu_variante(self):
        return self.tip != self.Tip.TEXT


class Optiune(models.Model):
    intrebare = models.ForeignKey(Intrebare, on_delete=models.CASCADE, related_name="optiuni")
    ordine = models.PositiveSmallIntegerField(default=1)
    text = models.CharField(max_length=200)

    class Meta:
        verbose_name = gettext_lazy("variantă de răspuns")
        verbose_name_plural = gettext_lazy("variante de răspuns")
        ordering = ["intrebare", "ordine", "pk"]

    def __str__(self):
        return self.text


class Participant(models.Model):
    """A person asked (the list is fixed when the consultation opens; new owners are added later)."""

    consultare = models.ForeignKey(Consultare, on_delete=models.CASCADE, related_name="participanti")
    persoana = models.ForeignKey(Persoana, on_delete=models.PROTECT, related_name="consultari")
    apartamente = models.ManyToManyField(Apartament, blank=True, related_name="+")
    calitate = models.CharField(max_length=60, blank=True)
    deschis_la = models.DateTimeField(null=True, blank=True)
    raspuns_la = models.DateTimeField(gettext_lazy("a răspuns la"), null=True, blank=True)
    modificat_la = models.DateTimeField(null=True, blank=True)
    prin_link = models.BooleanField(gettext_lazy("a răspuns din linkul primit, fără autentificare"), default=False)

    class Meta:
        verbose_name = gettext_lazy("persoană consultată")
        verbose_name_plural = gettext_lazy("persoane consultate")
        ordering = ["pk"]
        constraints = [models.UniqueConstraint(fields=["consultare", "persoana"], name="participant_consultare_unic")]

    def __str__(self):
        return f"{self.persoana} · {self.consultare}"

    def lista_apartamente(self):
        return ", ".join(a.numar for a in self.apartamente.all())

    def notificari_bune(self):
        return [n for n in self.notificari.all() if not n.esuata]

    @property
    def canal(self):
        canale = sorted({n.get_canal_display() for n in self.notificari_bune()})
        return " + ".join(canale) if canale else (_("Aplicație") if self.persoana.utilizator_id else "–")


class Raspuns(models.Model):
    """The answer to one question. In an anonymous consultation `participant` is empty and the random
    key and missing timestamp keep the row from being matched to a person."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    intrebare = models.ForeignKey(Intrebare, on_delete=models.CASCADE, related_name="raspunsuri")
    participant = models.ForeignKey(Participant, null=True, blank=True, on_delete=models.CASCADE,
                                    related_name="raspunsuri")
    optiuni = models.ManyToManyField(Optiune, blank=True, related_name="raspunsuri", through="OptiuneAleasa")
    text = models.TextField(blank=True)

    class Meta:
        verbose_name = gettext_lazy("răspuns")
        verbose_name_plural = gettext_lazy("răspunsuri")

    def __str__(self):
        return f"{self.intrebare}"


class OptiuneAleasa(models.Model):
    """A chosen option. Random key here too: a sequential id would reveal the order of answers."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    raspuns = models.ForeignKey(Raspuns, on_delete=models.CASCADE)
    optiune = models.ForeignKey(Optiune, on_delete=models.CASCADE)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["raspuns", "optiune"], name="optiune_aleasa_unica")]


class Notificare(models.Model):
    """An email or SMS sent about a consultation, only on channels with written consent (spec 6.2)."""

    class Tip(models.TextChoices):
        DESCHIDERE = "deschidere", gettext_lazy("Deschidere")
        REAMINTIRE = "reamintire", gettext_lazy("Reamintire")

    participant = models.ForeignKey(Participant, on_delete=models.CASCADE, related_name="notificari")
    tip = models.CharField(max_length=12, choices=Tip.choices, default=Tip.DESCHIDERE)
    canal = models.CharField(max_length=10, choices=[("email", gettext_lazy("E-mail")), ("sms", gettext_lazy("SMS"))])
    contact = models.CharField(max_length=254)
    acord = models.ForeignKey("asociatie.AcordComunicare", null=True, on_delete=models.PROTECT, related_name="+")
    mesaj = models.ForeignKey("accounts.Mesaj", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    trimis_la = models.DateTimeField(default=timezone.now)
    deschis_la = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = gettext_lazy("notificare despre consultare")
        verbose_name_plural = gettext_lazy("notificări despre consultări")
        ordering = ["participant", "trimis_la"]

    def __str__(self):
        return _("{canal} către {contact}").format(canal=self.get_canal_display(), contact=self.contact)

    @classmethod
    def creeaza(cls, **kwargs):
        token = secrets.token_urlsafe(24)
        return cls.objects.create(token_hash=_hash(token), **kwargs), token

    @classmethod
    def din_token(cls, token):
        return (cls.objects.select_related("participant__consultare", "participant__persoana")
                .filter(token_hash=_hash(token)).first())

    @property
    def esuata(self):
        return self.mesaj_id is not None and self.mesaj.stare == "eroare"
