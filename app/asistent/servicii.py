"""The assistant's operations: settings, the queue, reading a list, saving it.

There is no permanent worker. Starting a draft launches `manage.py asistent_lucreaza`, which empties the queue one
draft at a time and exits, so an idle instance uses no extra memory and a slow request never holds a web thread.
"""
import logging
import subprocess
import sys
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.translation import gettext as _

from asociatie import permisiuni
from asociatie.audit import jurnal
from asociatie.servicii import importa_randuri

from . import criptare, imagini, lista
from .furnizori import MAX_IESIRE, MODELE, PRET_NECUNOSCUT, PRETURI, Anthropic, EroareFurnizor, Folosire
from .models import Ciorna, Consum, Poza, SetariAsistent

log = logging.getLogger(__name__)

ZILE_POZE = 7
ZILE_CIORNE = 30
MINUTE_IN_LUCRU = 15
MINUTE_IN_COADA = 3
MAX_POZE = 6
# Instructions, schema and the request around the photos, rounded up.
TOKENI_TEXT = 4_000
MIN_IESIRE = 6_000


# --- Settings ----------------------------------------------------------------------------------

def disponibil() -> bool:
    """The server's switch (ASSISTANT_ENABLED), above the president's."""
    return settings.ASSISTANT_ENABLED


def activ() -> bool:
    return disponibil() and SetariAsistent.objects.filter(pk=1, activ=True).exists()


def cheia(s: SetariAsistent) -> str | None:
    """The key, only while the president who gave it still holds the office."""
    if not (s.cheie_criptata and are_drept(s.cheie_de_id)):
        return None
    return criptare.decripteaza(s.cheie_criptata)


def are_drept(user_id) -> bool:
    from django.contrib.auth import get_user_model

    u = get_user_model().objects.filter(pk=user_id, is_active=True).first() if user_id else None
    return bool(u and permisiuni.poate(u, "configureaza_asistent"))


def porneste_sau_opreste(request, s: SetariAsistent, porneste: bool):
    if s.activ == porneste:
        return
    s.activ = porneste
    s.save(update_fields=["activ"])
    jurnal(request, "asistent_setari", "Asistentul a fost pornit" if porneste else "Asistentul a fost oprit")


def verifica_cheia(cheie: str, model: str) -> str:
    """Test the key in a separate process (see furnizori.py). Returns "" or an error code. The key goes through
    standard input, so it doesn't show in the server's process list."""
    try:
        r = subprocess.run([sys.executable, str(settings.BASE_DIR / "manage.py"), "asistent_verifica_cheia", model],
                           input=cheie, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return "retea"
    if r.returncode != 0:
        log.error("Asistent: verificarea cheii s-a oprit cu codul %s", r.returncode)
        return "retea"
    return r.stdout.strip()


def pune_cheia(request, s: SetariAsistent, cheie: str):
    inlocuita = bool(s.cheie_criptata)
    s.cheie_criptata, s.cheie_sfarsit = criptare.cripteaza(cheie), cheie[-4:]
    s.cheie_verificata_la, s.cheie_de = timezone.now(), request.user
    s.save()
    jurnal(request, "asistent_cheie", f"Cheia API a asistentului a fost {'înlocuită' if inlocuita else 'adăugată'} "
           f"({s.get_furnizor_display()}, se termină în {s.cheie_sfarsit}); nota despre datele personale a fost acceptată")


def sterge_cheia(request, s: SetariAsistent, motiv: str = ""):
    s.cheie_criptata = s.cheie_sfarsit = ""
    s.cheie_verificata_la = s.cheie_de = None
    s.activ = False
    s.save()
    jurnal(request, "asistent_cheie", "Cheia API a asistentului a fost ștearsă și asistentul a fost oprit" + motiv)


def salveaza_preferinte(request, s: SetariAsistent, model: str, limita: Decimal):
    vechi = SetariAsistent.objects.get(pk=s.pk)
    schimbari = []
    if vechi.model != model:
        schimbari.append(f"modelul din {vechi.model} în {model}")
    if vechi.limita_usd != limita:
        schimbari.append(f"limita lunară din {vechi.limita_usd} $ în {limita} $")
    s.model, s.limita_usd = model, limita
    s.save(update_fields=["model", "limita_usd"])
    if schimbari:
        jurnal(request, "asistent_setari", "Setările asistentului: " + "; ".join(schimbari))


# --- Usage -------------------------------------------------------------------------------------

def folosit_luna() -> Decimal:
    acum = timezone.localtime()
    inceput = acum.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return Consum.objects.filter(creat_la__gte=inceput).aggregate(s=Sum("cost_usd"))["s"] or Decimal(0)


def _rezerva(s: SetariAsistent, model: str, intrare: int) -> tuple[Consum, int]:
    """Set aside the most this request can cost. What is left of the limit caps the answer's length, so the month
    never goes over; too little left means no request at all."""
    p_in = max(PRETURI[model][0], PRET_NECUNOSCUT[0])
    p_out = max(PRETURI[model][1], PRET_NECUNOSCUT[1])
    ramas = (s.limita_usd - folosit_luna()) * 1_000_000 - p_in * intrare
    max_iesire = min(MAX_IESIRE, int(ramas / p_out))
    if max_iesire < MIN_IESIRE:
        raise EroareFurnizor("limita")
    c = Consum.objects.create(model=model, tokeni_intrare=intrare, tokeni_iesire=max_iesire, rezervat=True,
                              cost_usd=(p_in * intrare + p_out * max_iesire) / 1_000_000)
    return c, max_iesire


def _deconteaza(c: Consum, f: Folosire):
    if not f.intrare:  # nothing was processed
        c.delete()
        return
    c.tokeni_intrare, c.tokeni_iesire, c.cost_usd, c.rezervat = f.intrare, f.iesire, f.cost, False
    c.save()


# --- Drafts ------------------------------------------------------------------------------------

def creeaza_ciorna(request, poze, scara: str = "") -> Ciorna:
    """`poze` are uploads already checked by the form, each with its real extension."""
    with transaction.atomic():
        c = Ciorna.objects.create(creata_de=request.user, scara=scara)
        for i, (f, ext) in enumerate(poze):
            Poza(ciorna=c, ordine=i).fisier.save(f"poza.{ext}", f, save=True)
        n = len(poze)
        jurnal(request, "asistent_ciorna", f"A cerut asistentului citirea unei liste de proprietari din {n} "
               f"{'poză' if n == 1 else 'poze'}")
        transaction.on_commit(porneste_lucratorul)
    return c


def reincearca(c: Ciorna):
    acum = timezone.now()
    if Ciorna.objects.filter(pk=c.pk, stare=Ciorna.Stare.ESUATA).update(
            stare=Ciorna.Stare.ASTEPTARE, eroare="", in_coada_la=acum, pornita_la=None):
        porneste_lucratorul()


def sterge_ciorna(c: Ciorna):
    _sterge_poze(c)
    c.delete()


def _sterge_poze(c: Ciorna):
    for p in c.poze.all():
        p.fisier.delete(save=False)
        p.delete()


def salveaza_randuri(c: Ciorna, date) -> None:
    """The president's edits from the review form. Rows not in the form (already in the app) stay as they are."""
    for i, r in enumerate(c.randuri):
        if f"r{i}-prezent" not in date:
            continue
        r["inclus"] = f"r{i}-inclus" in date
        for camp in lista.CAMPURI:
            if f"r{i}-{camp}" in date:
                r[camp] = lista.curata_camp(camp, date[f"r{i}-{camp}"])
        intrebari = {n["camp"] for n in r["neclar"]}
        noi = {k for k in date.getlist(f"r{i}-ok") if k in intrebari or k.startswith("coprop-")}
        r["confirmate"] = sorted(noi | set(r["confirmate"]))[:20]
    c.save(update_fields=["date"])


def importa(request, c: Ciorna):
    """Save the reviewed list. Returns (summary, errors); the draft and its photos are gone after a success."""
    with transaction.atomic():
        randuri = lista.pentru_import(c.randuri)
        rez, erori = importa_randuri(request, randuri, "Import din poză, pregătit de asistent și verificat")
        if erori:
            return None, erori
        poze = [p.fisier for p in c.poze.all()]
        c.delete()
        transaction.on_commit(lambda: [f.delete(save=False) for f in poze])
    return rez, []


def curata():
    """Photos go after 7 days and unfinished drafts after 30. Called from the home page, so it needs no scheduler."""
    acum = timezone.now()
    for c in Ciorna.objects.filter(poze__isnull=False, creata_la__lt=acum - timedelta(days=ZILE_POZE)).distinct():
        _sterge_poze(c)
    for c in Ciorna.objects.filter(creata_la__lt=acum - timedelta(days=ZILE_CIORNE)):
        sterge_ciorna(c)


# --- The queue ---------------------------------------------------------------------------------

def porneste_lucratorul():
    subprocess.Popen([sys.executable, str(settings.BASE_DIR / "manage.py"), "asistent_lucreaza"],
                     stdin=subprocess.DEVNULL, start_new_session=True)


def expira():
    """Drafts whose process died (restart, out of memory) become failed, with a "try again" button."""
    acum, stare = timezone.now(), Ciorna.Stare
    esec = {"stare": stare.ESUATA, "eroare": "intrerupta"}
    Ciorna.objects.filter(stare=stare.IN_LUCRU, pornita_la__lt=acum - timedelta(minutes=MINUTE_IN_LUCRU)).update(**esec)
    if not Ciorna.objects.filter(stare=stare.IN_LUCRU).exists():
        Ciorna.objects.filter(stare=stare.ASTEPTARE, in_coada_la__lt=acum - timedelta(minutes=MINUTE_IN_COADA)
                              ).update(**esec)


def ia_urmatoarea() -> Ciorna | None:
    """Claim the oldest waiting draft; None if there is none or another process is working."""
    SetariAsistent.curente()
    with transaction.atomic():
        SetariAsistent.objects.select_for_update().get(pk=1)  # one claim at a time
        if Ciorna.objects.filter(stare=Ciorna.Stare.IN_LUCRU,
                                 pornita_la__gte=timezone.now() - timedelta(minutes=MINUTE_IN_LUCRU)).exists():
            return None
        c = Ciorna.objects.filter(stare=Ciorna.Stare.ASTEPTARE).order_by("in_coada_la").first()
        if c:
            c.stare, c.pornita_la = Ciorna.Stare.IN_LUCRU, timezone.now()
            c.save(update_fields=["stare", "pornita_la"])
        return c


def proceseaza(c: Ciorna):
    try:
        date = _citeste(c)
        rez = {"stare": Ciorna.Stare.GATA, "date": date, "eroare": ""}
    except EroareFurnizor as exc:
        rez = {"stare": Ciorna.Stare.ESUATA, "eroare": exc.cod}
    except Exception as exc:  # noqa: BLE001 - the draft must not stay "in progress"; no content in the log
        log.error("Asistent: %s la ciorna %s", type(exc).__name__, c.cod)
        rez = {"stare": Ciorna.Stare.ESUATA, "eroare": "intrerupta"}
    # Unless it was given up, or expired and restarted, in the meantime.
    Ciorna.objects.filter(pk=c.pk, stare=Ciorna.Stare.IN_LUCRU, pornita_la=c.pornita_la).update(**rez)


def _pregateste_poze(c: Ciorna) -> list[bytes]:
    rez = []
    for p in c.poze.all():
        try:
            with p.fisier.open("rb") as f:
                continut = f.read() if p.pregatita else imagini.pregateste(f)
        except (imagini.PozaInvalida, OSError):
            raise EroareFurnizor("poza") from None
        if not p.pregatita:
            vechi = p.fisier.name
            p.fisier.save("poza.jpg", ContentFile(continut), save=False)
            p.pregatita = True
            if Poza.objects.filter(pk=p.pk).update(fisier=p.fisier.name, pregatita=True):
                p.fisier.storage.delete(vechi)
            else:  # given up meanwhile
                p.fisier.storage.delete(p.fisier.name)
                raise EroareFurnizor("oprit")
        rez.append(continut)
    if not rez:
        raise EroareFurnizor("poza")
    return rez


def _citeste(c: Ciorna) -> dict:
    s = SetariAsistent.curente()
    cheie = cheia(s)
    if not (activ() and cheie):
        raise EroareFurnizor("oprit")
    poze = _pregateste_poze(c)
    model = MODELE[s.model]
    furnizor = Anthropic(cheie, model)
    consum, max_iesire = _rezerva(s, model, TOKENI_TEXT + sum(imagini.tokeni_jpeg(p) for p in poze))
    raspuns, folosire, eroare = furnizor.citeste(lista.INSTRUCTIUNI, lista.CERERE, poze, lista.SCHEMA, max_iesire)
    _deconteaza(consum, folosire)
    if eroare == "prea_lunga" and max_iesire < MAX_IESIRE:
        eroare = "limita"
    if eroare == "cheie_invalida":
        SetariAsistent.objects.filter(pk=1).update(cheie_verificata_la=None)
    if eroare:
        raise EroareFurnizor(eroare)
    date = lista.curata(raspuns, c.scara)
    if not raspuns.get("este_lista") or not date["randuri"]:
        raise EroareFurnizor("nu_e_lista")
    if len(raspuns["randuri"]) > lista.MAX_RANDURI:
        raise EroareFurnizor("prea_lunga")
    return date
