"""API of the verification mechanism, used by the documents and voting modules.

    canale(persoana)                       → where the code can be received
    trimite_cod(request, persoana, ...)    → create the verification and send the code
    confirma(request, v, cod, hash_curent) → check the code, add the evidence to the chain
    foloseste(v)                           → mark the verification as used (in the action's transaction)
    verifica_lant()                        → recompute the evidence chain
"""
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.notify import SEMNATURA, trimite
from accounts.telefon import mascat
from asociatie.audit import ip_client, jurnal

from .models import Semnatura, Verificare, sha256
from django.utils.translation import gettext as _, ngettext
from core import limba

CODURI_PE_ORA = 6


class EroareVerificare(Exception):
    """The message is meant for the user."""


def masca_email(email: str) -> str:
    nume, _sep, domeniu = email.partition("@")
    return (nume[:2] + "•••@" + domeniu) if domeniu else email


def afisare_contact(canal, contact):
    return mascat(contact) if canal == "sms" else masca_email(contact)


def canale(persoana) -> list[dict]:
    """Channels on which the person can receive the code: the contacts in the association's records.

    The security code is not an association communication, so it does not require the consent in spec 6.2;
    but the contact was defined by the president and confirmed at enrollment or consent.
    """
    rez = []
    if persoana.telefon:
        rez.append({"canal": "sms", "contact": persoana.telefon, "afisat": mascat(persoana.telefon),
                    "eticheta": _("SMS pe telefon")})
    if persoana.email:
        rez.append({"canal": "email", "contact": persoana.email, "afisat": masca_email(persoana.email),
                    "eticheta": _("E-mail")})
    return rez


def _text(canal, cod, descriere, nume_asoc, prenume):
    """The code message, in the active language. `descriere` is the statement being confirmed, as stored
    in the proof (in Romanian), so it is quoted as is."""
    minute = Verificare.VALABIL_MINUTE
    if canal == "sms":
        from sedinte.servicii import fara_diacritice

        return fara_diacritice(
            _("Asocio: codul {cod} confirma: {descriere}. Valabil {minute} min. "
              "Nu il da nimanui, nici presedintelui.").format(cod=cod, descriere=descriere, minute=minute))
    return (
        _("Bună ziua, {prenume},").format(prenume=prenume) + "\n\n"
        + _("Codul tău pentru a confirma în Asocio ({asociatie}):").format(asociatie=nume_asoc)
        + f"\n\n    {descriere}\n\n" + _("este:") + f"\n\n    {cod}\n\n"
        + _("Codul e valabil {minute} minute și se folosește o singură dată. "
            "Nu-l da nimănui: nici președintele, nici administratorul nu ți-l vor cere.").format(minute=minute) + "\n"
        + _("Dacă nu tu ai cerut codul, ignoră mesajul și anunță conducerea asociației.") + f"\n\n{SEMNATURA}"
    )


def trimite_cod(request, persoana, *, canal, scop, obiect, descriere, hash_continut):
    """Create a new verification (cancelling old ones for the same object) and send the code.

    Returns (verification, plain_code). The plain code is used only on the demo instance, for display.
    """
    from asociatie.models import Asociatie

    if persoana.contact_in_carantina:
        raise EroareVerificare(_("Contactul tău a fost schimbat recent de altcineva. Din motive de siguranță, "
                                 "codurile de confirmare sunt oprite {ore} de ore după schimbare.").format(
            ore=settings.CONTACT_CHANGE_QUARANTINE_HOURS))
    alegeri = {c["canal"]: c["contact"] for c in canale(persoana)}
    if canal not in alegeri:
        raise EroareVerificare(_("Nu ai acest canal în evidența asociației."))
    acum = timezone.now()
    recente = Verificare.objects.filter(persoana=persoana, creata_la__gte=acum - timedelta(hours=1)).count()
    if recente >= CODURI_PE_ORA:
        raise EroareVerificare(_("Ai cerut prea multe coduri în ultima oră. Încearcă din nou mai târziu."))
    Verificare.objects.filter(persoana=persoana, obiect=obiect, verificata_la__isnull=True,
                              expira_la__gt=acum).update(expira_la=acum)
    user = request.user if request.user.is_authenticated else None
    v, cod = Verificare.genereaza(persoana=persoana, utilizator=user, scop=scop, obiect=obiect,
                                  descriere=descriere[:250], hash_continut=hash_continut, canal=canal,
                                  contact=alegeri[canal], ip_cerere=ip_client(request))
    nume_asoc = Asociatie.curenta().denumire
    with limba.pentru_persoana(persoana):
        m = trimite(canal, alegeri[canal], _text(canal, cod, descriere, nume_asoc, persoana.prenume),
                    subiect=_("Codul tău de confirmare Asocio: {cod}").format(cod=cod), scop=f"cod_{scop}"[:30],
                    persoana=persoana)
    v.mesaj = m
    v.save(update_fields=["mesaj"])
    if m.stare == m.Stare.EROARE:
        v.expira_la = acum
        v.save(update_fields=["expira_la"])
        raise EroareVerificare(_("Codul nu a putut fi trimis. Încearcă celălalt canal sau din nou peste câteva minute."))
    return v, cod


def jurnal_cod_demo(v: Verificare, cod: str, cand):
    """Demo data: the message with the code shows up in the message log, as if sent at `cand`."""
    from accounts.notify import simulat
    from asociatie.models import Asociatie

    with limba.pentru_persoana(v.persoana):
        text = _text(v.canal, cod, v.descriere, Asociatie.curenta().denumire, v.persoana.prenume)
        subiect = _("Codul tău de confirmare Asocio: {cod}").format(cod=cod) if v.canal == "email" else ""
    v.mesaj = simulat(v.canal, v.contact, text, cand, scop=f"cod_{v.scop}"[:30], persoana=v.persoana,
                      subiect=subiect)
    v.save(update_fields=["mesaj"])


def _adauga_in_lant(v: Verificare):
    for _incercare in range(3):
        try:
            with transaction.atomic():
                ultim = (Verificare.objects.select_for_update().filter(nr_lant__isnull=False)
                         .order_by("-nr_lant").first())
                v.nr_lant = (ultim.nr_lant + 1) if ultim else 1
                v.hash_anterior = ultim.hash_dovada if ultim else "0" * 64
                v.hash_dovada = v.calculeaza_hash_dovada()
                v.save(update_fields=["verificata_la", "ip", "user_agent", "incercari", "nr_lant",
                                      "hash_anterior", "hash_dovada"])
                return
        except IntegrityError:  # two confirmations at the same instant: retry with the next number
            continue
    raise EroareVerificare(_("Nu am putut înregistra confirmarea. Încearcă din nou."))


def confirma(request, v: Verificare, cod: str, hash_curent: str) -> Verificare:
    """Check the code. Raises EroareVerificare with the message for the user if it fails."""
    if v.verificata_la:
        raise EroareVerificare(_("Codul a fost deja folosit."))
    if not v.in_asteptare:
        raise EroareVerificare(_("Codul a expirat sau ai epuizat încercările. Cere un cod nou."))
    if hash_curent != v.hash_continut:
        v.expira_la = timezone.now()
        v.save(update_fields=["expira_la"])
        raise EroareVerificare(_("Documentul s-a schimbat între timp. Citește versiunea nouă și cere un cod nou."))
    v.incercari += 1
    if not v.potriveste(cod):
        v.save(update_fields=["incercari"])
        ramase = v.incercari_ramase
        urmare = (ngettext("Mai ai {n} încercare.", "Mai ai {n} încercări.", ramase).format(n=ramase) if ramase
                  else _("Ai epuizat încercările; cere un cod nou."))
        raise EroareVerificare(_("Codul nu e corect.") + " " + urmare)
    v.verificata_la = timezone.now()
    v.ip = ip_client(request)
    v.user_agent = request.META.get("HTTP_USER_AGENT", "")[:300]
    _adauga_in_lant(v)
    jurnal(request, "identitate_verificata",
           f"Identitate verificată cu cod pe {v.get_canal_display()} ({afisare_contact(v.canal, v.contact)}) "
           f"pentru: {v.descriere} · dovada nr. {v.nr_lant}", persoana=v.persoana)
    return v


def foloseste(v: Verificare):
    """Mark the verification as used. Called in the action's transaction; refuses a second use."""
    n = Verificare.objects.filter(pk=v.pk, verificata_la__isnull=False, folosita_la__isnull=True).update(
        folosita_la=timezone.now())
    if n != 1:
        raise EroareVerificare(_("Confirmarea a fost deja folosită."))


def salveaza_semnatura(v: Verificare, png: bytes) -> Semnatura:
    """Store the drawn signature of a verified code. The caller has already bound its hash into the code."""
    return Semnatura.objects.create(verificare=v, imagine=png, sha256=sha256(png))


def verifica_lant():
    """Recompute the whole chain. Returns (number_checked, list_of_problems)."""
    probleme, anterior, n = [], "0" * 64, 0
    asteptat_nr = 1
    for v in Verificare.objects.filter(nr_lant__isnull=False).order_by("nr_lant").iterator():
        n += 1
        if v.nr_lant != asteptat_nr:
            probleme.append(_("Lipsește dovada nr. {nr} (urmează nr. {urmator}).").format(nr=asteptat_nr, urmator=v.nr_lant))
        asteptat_nr = v.nr_lant + 1
        if v.hash_anterior != anterior:
            probleme.append(_("Dovada nr. {nr}: legătura cu dovada anterioară nu se potrivește.").format(nr=v.nr_lant))
        if v.calculeaza_hash_dovada() != v.hash_dovada:
            probleme.append(_("Dovada nr. {nr}: conținutul a fost modificat după înregistrare.").format(nr=v.nr_lant))
        anterior = v.hash_dovada
    for s in Semnatura.objects.select_related("verificare").iterator():
        if not s.integra:
            probleme.append(_("Dovada nr. {nr}: imaginea semnăturii a fost modificată.").format(nr=s.verificare.nr_lant))
    return n, probleme
