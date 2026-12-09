import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class User(AbstractUser):
    """Utilizator al unei singure instanțe (asociații).

    Se autentifică cu e-mailul sau cu numărul de telefon. `username` rămâne
    intern (generat), ca să nu-l vadă nimeni.
    Rolurile reale (mandate cu perioadă) vin într-un modul separat; `rol` e
    doar rolul de pornire, setat la înrolare.
    """

    class Rol(models.TextChoices):
        PRESEDINTE = "presedinte", "Președinte"
        COMITET = "comitet", "Comitet executiv"
        CENZOR = "cenzor", "Cenzor"
        PROPRIETAR = "proprietar", "Proprietar"

    email = models.EmailField("e-mail", unique=True, null=True, blank=True)
    telefon = models.CharField("telefon", max_length=20, unique=True, null=True, blank=True)
    rol = models.CharField(max_length=20, choices=Rol.choices, default=Rol.PROPRIETAR)

    def __str__(self):
        return self.get_full_name() or self.email or self.telefon or self.username


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _expira():
    return timezone.now() + timedelta(days=settings.ENROLLMENT_LINK_DAYS)


class Invitatie(models.Model):
    """Link de înrolare: președintele definește contactul, proprietarul își setează parola.

    Tokenul se trimite doar în link; în baza de date păstrăm hash-ul lui.
    """

    class Canal(models.TextChoices):
        EMAIL = "email", "E-mail"
        SMS = "sms", "SMS"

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
        verbose_name = "invitație"
        verbose_name_plural = "invitații"

    def __str__(self):
        return f"Ap. {self.apartament} · {self.email or self.telefon}"

    @classmethod
    def creeaza(cls, **kwargs):
        """Creează invitația și întoarce (invitatie, token_in_clar)."""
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


# Scopul fiecărui mesaj, pentru evidența lunară (ordinea e cea din tabele).
SCOPURI = {
    "convocare": "Convocare la ședință",
    "reamintire_convocare": "Reamintire convocare",
    "document": "Notificare document nou",
    "reamintire_document": "Reamintire document",
    "inrolare": "Invitație de activare a contului",
    "cod_acord": "Cod: acord de comunicare",
    "cod_vot": "Cod: vot",
    "cod_document_confirmare": "Cod: confirmare document",
}


def eticheta_scop(scop: str) -> str:
    if scop in SCOPURI:
        return SCOPURI[scop]
    if scop.startswith("cod_"):
        return "Cod de verificare"
    return scop.replace("_", " ").capitalize() or "Altele"


class Mesaj(models.Model):
    """Jurnalul mesajelor trimise (e-mail, SMS): dovada „trimis” din INIT 6.1 și evidența pentru facturare."""

    class Stare(models.TextChoices):
        TRIMIS = "trimis", "Trimis"
        EROARE = "eroare", "Eroare"
        SIMULAT = "simulat", "Simulat (demo / fără furnizor)"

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
    caractere = models.PositiveIntegerField(default=0, help_text="Lungimea textului trimis.")
    segmente = models.PositiveSmallIntegerField(
        default=1, help_text="SMS: segmentele taxate de furnizor (160/153 caractere GSM, 70/67 cu diacritice). "
                             "E-mail: 1.")
    creat_la = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "mesaj trimis"
        verbose_name_plural = "mesaje trimise"
        ordering = ["-creat_la"]

    def __str__(self):
        return f"{self.get_canal_display()} către {self.destinatar} · {self.get_stare_display()}"

    @property
    def eticheta_scop(self):
        return eticheta_scop(self.scop)

    def masoara(self, text: str):
        """Completează lungimea și segmentele din textul trimis."""
        from .sms import lungime_sms

        self.caractere = len(text)
        self.segmente = lungime_sms(text)[2] if self.canal == "sms" else 1
