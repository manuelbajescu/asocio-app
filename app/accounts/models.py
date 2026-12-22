import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy, gettext as _


class User(AbstractUser):
    """User of a single instance (association).

    Logs in with email or phone number. `username` stays
    internal (generated), so nobody sees it.
    Actual roles (mandates with a period) come from a separate module; `rol` is
    only the starting role, set at enrollment.
    """

    class Rol(models.TextChoices):
        PRESEDINTE = "presedinte", gettext_lazy("Președinte")
        COMITET = "comitet", gettext_lazy("Comitet executiv")
        CENZOR = "cenzor", gettext_lazy("Cenzor")
        PROPRIETAR = "proprietar", gettext_lazy("Proprietar")

    email = models.EmailField(gettext_lazy("e-mail"), unique=True, null=True, blank=True)
    telefon = models.CharField(gettext_lazy("telefon"), max_length=20, unique=True, null=True, blank=True)
    rol = models.CharField(max_length=20, choices=Rol.choices, default=Rol.PROPRIETAR)
    limba = models.CharField(
        gettext_lazy("limba interfeței"), max_length=5, blank=True, choices=settings.LANGUAGES,
        help_text=gettext_lazy("Goală: limba implicită a asociației."),
    )

    def __str__(self):
        return self.get_full_name() or self.email or self.telefon or self.username


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _expira():
    return timezone.now() + timedelta(days=settings.ENROLLMENT_LINK_DAYS)


class Invitatie(models.Model):
    """Enrollment link: the president defines the contact, the owner sets the password.

    The token is sent only in the link; the database keeps its hash.
    """

    class Canal(models.TextChoices):
        EMAIL = "email", gettext_lazy("E-mail")
        SMS = "sms", gettext_lazy("SMS")

    persoana = models.ForeignKey(
        "asociatie.Persoana", null=True, blank=True, on_delete=models.CASCADE, related_name="invitatii"
    )
    apartament = models.CharField(max_length=20, blank=True)
    nume = models.CharField(max_length=150, blank=True)
    email = models.EmailField(blank=True)
    telefon = models.CharField(max_length=20, blank=True)
    canal = models.CharField(max_length=10, choices=Canal.choices, default=Canal.EMAIL)
    rol = models.CharField(max_length=20, choices=User.Rol.choices, default=User.Rol.PROPRIETAR)
    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    creata_de = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    creata_la = models.DateTimeField(auto_now_add=True)
    expira_la = models.DateTimeField(default=_expira)
    folosita_la = models.DateTimeField(null=True, blank=True)
    utilizator = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="invitatii"
    )

    class Meta:
        verbose_name = gettext_lazy("invitație")
        verbose_name_plural = gettext_lazy("invitații")

    def __str__(self):
        return f"Ap. {self.apartament} · {self.email or self.telefon}"

    @classmethod
    def creeaza(cls, **kwargs):
        """Create the invitation and return (invitation, plain_token)."""
        token = secrets.token_urlsafe(32)
        inv = cls.objects.create(token_hash=_hash(token), **kwargs)
        return inv, token

    @classmethod
    def gaseste_valida(cls, token: str):
        inv = cls.objects.filter(token_hash=_hash(token)).first()
        if inv and inv.este_valida:
            return inv
        return None

    @property
    def este_valida(self):
        return self.folosita_la is None and self.expira_la > timezone.now()

    def link(self, token: str) -> str:
        return f"{settings.ASOCIO_BASE_URL.rstrip('/')}/inrolare/{token}/"


def _expira_resetare():
    return timezone.now() + timedelta(hours=settings.PASSWORD_RESET_LINK_HOURS)


class ResetareParola(models.Model):
    """Password reset link for an account that is already active.

    Asked for by the owner ("Forgot password") or sent by the president. Like the
    invitation, the token travels only in the link and the database keeps its hash.
    The current password keeps working until the link is used.
    """

    utilizator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="resetari_parola")
    canal = models.CharField(max_length=10, choices=Invitatie.Canal.choices)
    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    creata_de = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        help_text=gettext_lazy("Gol: cerută chiar de titularul contului."),
    )
    creata_la = models.DateTimeField(auto_now_add=True)
    expira_la = models.DateTimeField(default=_expira_resetare)
    folosita_la = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = gettext_lazy("resetare parolă")
        verbose_name_plural = gettext_lazy("resetări parolă")
        ordering = ["-creata_la"]

    def __str__(self):
        return f"{self.utilizator} · {self.get_canal_display()} · {self.creata_la:%Y-%m-%d %H:%M}"

    @classmethod
    def creeaza(cls, utilizator, canal, creata_de=None):
        """Cancel the user's earlier links, create a new one and return (reset, plain_token)."""
        acum = timezone.now()
        cls.objects.filter(utilizator=utilizator, folosita_la__isnull=True, expira_la__gt=acum).update(expira_la=acum)
        token = secrets.token_urlsafe(32)
        r = cls.objects.create(utilizator=utilizator, canal=canal, creata_de=creata_de, token_hash=_hash(token))
        return r, token

    @classmethod
    def gaseste_valida(cls, token: str):
        r = cls.objects.select_related("utilizator").filter(token_hash=_hash(token)).first()
        if r and r.este_valida and r.utilizator.is_active:
            return r
        return None

    @property
    def este_valida(self):
        return self.folosita_la is None and self.expira_la > timezone.now()

    def link(self, token: str) -> str:
        return f"{settings.ASOCIO_BASE_URL.rstrip('/')}/parola-noua/{token}/"


# Purpose of each message, for the monthly log (order as in the tables).
SCOPURI = {
    "convocare": gettext_lazy("Convocare la ședință"),
    "reamintire_convocare": gettext_lazy("Reamintire convocare"),
    "document": gettext_lazy("Notificare document nou"),
    "reamintire_document": gettext_lazy("Reamintire document"),
    "consultare": gettext_lazy("Consultare nouă"),
    "reamintire_consultare": gettext_lazy("Reamintire consultare"),
    "sesizare": gettext_lazy("Sesizare către președinte"),
    "inrolare": gettext_lazy("Invitație de activare a contului"),
    "resetare_parola": gettext_lazy("Link de resetare a parolei"),
    "contact_schimbat": gettext_lazy("Anunț: contact schimbat"),
    "cod_acord": gettext_lazy("Cod: acord de comunicare"),
    "cod_vot": gettext_lazy("Cod: vot"),
    "cod_document_confirmare": gettext_lazy("Cod: confirmare document"),
}


def eticheta_scop(scop: str) -> str:
    if scop in SCOPURI:
        return str(SCOPURI[scop])
    if scop.startswith("cod_"):
        return _("Cod de verificare")
    return scop.replace("_", " ").capitalize() or _("Altele")


class Mesaj(models.Model):
    """Log of messages sent (email, SMS): the "sent" proof from spec 6.1 and the record for billing."""

    class Stare(models.TextChoices):
        TRIMIS = "trimis", gettext_lazy("Trimis")
        EROARE = "eroare", gettext_lazy("Eroare")
        SIMULAT = "simulat", gettext_lazy("Simulat (demo / fără furnizor)")

    canal = models.CharField(max_length=10, choices=Invitatie.Canal.choices)
    destinatar = models.CharField(max_length=254)
    subiect = models.CharField(max_length=200, blank=True)
    scop = models.CharField(max_length=30, blank=True)
    persoana = models.ForeignKey(
        "asociatie.Persoana", null=True, blank=True, on_delete=models.SET_NULL, related_name="mesaje"
    )
    stare = models.CharField(max_length=10, choices=Stare.choices)
    id_furnizor = models.CharField(max_length=100, blank=True)
    eroare = models.CharField(max_length=300, blank=True)
    caractere = models.PositiveIntegerField(default=0, help_text=gettext_lazy("Lungimea textului trimis."))
    segmente = models.PositiveSmallIntegerField(
        default=1, help_text=gettext_lazy("SMS: segmentele taxate de furnizor (160/153 caractere GSM, 70/67 cu diacritice). "
                             "E-mail: 1."))
    creat_la = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = gettext_lazy("mesaj trimis")
        verbose_name_plural = gettext_lazy("mesaje trimise")
        ordering = ["-creat_la"]

    def __str__(self):
        return _("{canal} către {contact}").format(canal=self.get_canal_display(), contact=self.destinatar) + f" · {self.get_stare_display()}"

    @property
    def eticheta_scop(self):
        return eticheta_scop(self.scop)

    def masoara(self, text: str):
        """Fill in length and segments from the text sent."""
        from .sms import lungime_sms

        self.caractere = len(text)
        self.segmente = lungime_sms(text)[2] if self.canal == "sms" else 1


class IncercareLogin(models.Model):
    """A failed login, kept for a day: the basis of the login throttling (accounts.limitare)."""

    identificator = models.CharField(max_length=254, db_index=True, help_text=gettext_lazy("E-mailul sau telefonul tastat, normalizat."))
    ip = models.GenericIPAddressField(null=True, blank=True, db_index=True)
    cand = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        verbose_name = gettext_lazy("autentificare eșuată")
        verbose_name_plural = gettext_lazy("autentificări eșuate")
