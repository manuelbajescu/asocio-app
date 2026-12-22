"""Sending messages (email, SMS), logged in `Mesaj`.

Every message goes through here, so the president's monthly log (the "Sent
messages" page) is complete. SMS go out without diacritics and their segments
are counted, because providers bill per segment.

The demo instance never sends anything real: settings force the console backends,
and messages are recorded with the "simulated" status.
"""
import logging
from email.utils import make_msgid

from django.conf import settings
from django.core.mail import EmailMessage
from django.utils import translation
from django.utils.translation import gettext as _, gettext_lazy

from .models import Mesaj, User
from .sms import fara_diacritice, send_sms

log = logging.getLogger(__name__)
SEMNATURA = gettext_lazy("Asocio · Asociația ta. Vocea fiecăruia.")


def subiect_jurnal(subiect: str, scop: str) -> str:
    """Subject in the log. One-time codes are not logged: the president can see the log."""
    if scop.startswith("cod_"):
        return "Cod de confirmare (ascuns)" if subiect else ""  # stored log text, kept in Romanian
    return subiect[:200]


def _simulat(canal):
    if settings.ASOCIO_DEMO:
        return True
    if canal == "sms":
        return settings.SMS_PROVIDER == "console"
    return "console" in settings.EMAIL_BACKEND


def trimite(canal, destinatar, text, subiect="", scop="", persoana=None) -> Mesaj:
    """Send on the given channel and return the log row. Never raises: errors are logged."""
    if canal == "sms":
        text = fara_diacritice(text)  # GSM 7-bit: 160 characters per segment instead of 70
    m = Mesaj(canal=canal, destinatar=destinatar, subiect=subiect_jurnal(subiect, scop), scop=scop,
              persoana=persoana)
    m.masoara(text)
    try:
        if canal == "sms":
            m.id_furnizor = send_sms(destinatar, text) or ""
        else:
            reply_to = [settings.EMAIL_REPLY_TO] if settings.EMAIL_REPLY_TO else None
            # Django would build the Message-ID from the container's hostname (a random id with no DNS),
            # which spam filters distrust: use the real domain instead.
            headers = {"Message-ID": make_msgid(domain=settings.ASOCIO_DOMAIN), "Auto-Submitted": "auto-generated"}
            EmailMessage(subject=subiect, body=text, to=[destinatar], reply_to=reply_to, headers=headers).send()
        m.stare = Mesaj.Stare.SIMULAT if _simulat(canal) else Mesaj.Stare.TRIMIS
    except Exception as exc:  # noqa: BLE001 - any provider error is shown to the president
        log.exception("Trimiterea %s către %s a eșuat", canal, destinatar)
        m.stare = Mesaj.Stare.EROARE
        m.eroare = str(exc)[:300]
    m.save()
    return m


def mesaj_invitatie(inv, token) -> dict:
    """Channel, recipient, text and subject of the enrollment invitation, in the association's default language."""
    from asociatie.models import Asociatie

    asoc = Asociatie.curenta()
    nume_asoc = asoc.denumire
    link = inv.link(token)
    with translation.override(asoc.limba_implicita or settings.LANGUAGE_CODE):
        if inv.canal == inv.Canal.SMS:
            return {"canal": "sms", "destinatar": inv.telefon,
                    "text": _("{asociatie}: activează-ți contul Asocio aici: {link}").format(asociatie=nume_asoc, link=link)}
        salut = _("Bună ziua, {nume},").format(nume=inv.nume) if inv.nume else _("Bună ziua,")
        if inv.rol == User.Rol.PRESEDINTE:  # invited when the instance is created, not by a president
            intro = _("Contul tău de președinte pentru {asociatie} este pregătit în Asocio.").format(asociatie=nume_asoc)
        elif inv.apartament:
            intro = _("Președintele asociației {asociatie} te-a adăugat în Asocio pentru apartamentul {apartament}.").format(asociatie=nume_asoc, apartament=inv.apartament)
        else:
            intro = _("Președintele asociației {asociatie} te-a adăugat în Asocio.").format(asociatie=nume_asoc)
        text = (
            f"{salut}\n\n{intro} "
            + _("Asocio este aplicația în care asociația publică ședințele, documentele și voturile.") + "\n\n"
            + _("Ca să-ți activezi contul și să-ți setezi parola, deschide linkul:") + f"\n{link}\n\n"
            + _("Linkul e valabil {zile} zile și poate fi folosit o singură dată.").format(zile=settings.ENROLLMENT_LINK_DAYS)
            + f"\n\n{SEMNATURA}"
        )
        return {"canal": "email", "destinatar": inv.email, "text": text,
                "subiect": _("Contul tău Asocio pentru {asociatie}").format(asociatie=nume_asoc)}


def trimite_invitatie(inv, token) -> Mesaj:
    """Send the enrollment link on the invitation's channel."""
    return trimite(**mesaj_invitatie(inv, token), scop="inrolare", persoana=inv.persoana)


def mesaj_resetare(r, token) -> dict:
    """Channel, recipient, text and subject of a password reset link, in the account holder's language."""
    from asociatie.models import Asociatie
    from core import limba

    u = r.utilizator
    nume_asoc = Asociatie.curenta().denumire
    link = r.link(token)
    with translation.override(limba.a_utilizatorului(u)):
        if r.canal == "sms":
            return {"canal": "sms", "destinatar": u.telefon,
                    "text": _("{asociatie}: setează o parolă nouă pentru contul Asocio aici: {link}").format(
                        asociatie=nume_asoc, link=link)}
        salut = _("Bună ziua, {nume},").format(nume=u.get_full_name()) if u.get_full_name() else _("Bună ziua,")
        if r.creata_de_id and r.creata_de_id != u.pk:
            intro = _("Președintele asociației {asociatie} ți-a trimis un link ca să-ți setezi o parolă nouă "
                      "în Asocio.").format(asociatie=nume_asoc)
        else:
            intro = _("Am primit o cerere de resetare a parolei contului tău Asocio pentru asociația "
                      "{asociatie}.").format(asociatie=nume_asoc)
        text = (
            f"{salut}\n\n{intro}\n\n"
            + _("Ca să alegi o parolă nouă, deschide linkul:") + f"\n{link}\n\n"
            + _("Linkul e valabil {ore} ore și poate fi folosit o singură dată.").format(
                ore=settings.PASSWORD_RESET_LINK_HOURS)
            + " " + _("Dacă nu tu ai cerut resetarea, ignoră mesajul: parola ta actuală rămâne valabilă.")
            + f"\n\n{SEMNATURA}"
        )
        return {"canal": "email", "destinatar": u.email, "text": text,
                "subiect": _("Parolă nouă pentru contul Asocio · {asociatie}").format(asociatie=nume_asoc)}


def trimite_resetare(r, token) -> Mesaj:
    """Send the password reset link on its channel (logged like every other message)."""
    from asociatie.models import Persoana

    persoana = Persoana.objects.filter(utilizator=r.utilizator).first()
    return trimite(**mesaj_resetare(r, token), scop="resetare_parola", persoana=persoana)


def simulat(canal, destinatar, text, creat_la, subiect="", scop="", persoana=None) -> Mesaj:
    """Demo data only: a message "sent" in the past, measured like a real one, without sending anything."""
    if canal == "sms":
        text = fara_diacritice(text)
    m = Mesaj(canal=canal, destinatar=destinatar, subiect=subiect_jurnal(subiect, scop), scop=scop,
              persoana=persoana, stare=Mesaj.Stare.SIMULAT, id_furnizor=f"demo-{canal}")
    m.masoara(text)
    m.save()
    Mesaj.objects.filter(pk=m.pk).update(creat_la=creat_la)
    m.creat_la = creat_la
    return m
