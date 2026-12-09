"""Sending messages (email, SMS), logged in `Mesaj`.

Every message goes through here, so the president's monthly log (the "Sent
messages" page) is complete. SMS go out without diacritics and their segments
are counted, because providers bill per segment.

The demo instance never sends anything real: settings force the console backends,
and messages are recorded with the "simulated" status.
"""
import logging

from django.conf import settings
from django.core.mail import EmailMessage

from .models import Mesaj
from .sms import fara_diacritice, send_sms

log = logging.getLogger(__name__)
SEMNATURA = "Asocio · Asociația ta. Vocea fiecăruia."


def subiect_jurnal(subiect: str, scop: str) -> str:
    """Subject in the log. One-time codes are not logged: the president can see the log."""
    if scop.startswith("cod_"):
        return "Cod de confirmare (ascuns)" if subiect else ""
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
            EmailMessage(subject=subiect, body=text, to=[destinatar], reply_to=reply_to).send()
        m.stare = Mesaj.Stare.SIMULAT if _simulat(canal) else Mesaj.Stare.TRIMIS
    except Exception as exc:  # noqa: BLE001 - any provider error is shown to the president
        log.exception("Trimiterea %s către %s a eșuat", canal, destinatar)
        m.stare = Mesaj.Stare.EROARE
        m.eroare = str(exc)[:300]
    m.save()
    return m


def mesaj_invitatie(inv, token) -> dict:
    """Channel, recipient, text and subject of the enrollment invitation."""
    from asociatie.models import Asociatie

    nume_asoc = Asociatie.curenta().denumire
    link = inv.link(token)
    if inv.canal == inv.Canal.SMS:
        return {"canal": "sms", "destinatar": inv.telefon,
                "text": f"{nume_asoc}: activează-ți contul Asocio aici: {link}"}
    text = (
        f"Bună ziua{', ' + inv.nume if inv.nume else ''},\n\n"
        f"Președintele asociației {nume_asoc} te-a adăugat în Asocio"
        f"{' pentru apartamentul ' + inv.apartament if inv.apartament else ''}.\n\n"
        f"Ca să-ți activezi contul și să-ți setezi parola, deschide linkul:\n{link}\n\n"
        f"Linkul e valabil {settings.ENROLLMENT_LINK_DAYS} zile și poate fi folosit o singură dată.\n\n"
        + SEMNATURA
    )
    return {"canal": "email", "destinatar": inv.email, "text": text,
            "subiect": f"Contul tău Asocio pentru {nume_asoc}"}


def trimite_invitatie(inv, token) -> Mesaj:
    """Send the enrollment link on the invitation's channel."""
    return trimite(**mesaj_invitatie(inv, token), scop="inrolare", persoana=inv.persoana)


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
