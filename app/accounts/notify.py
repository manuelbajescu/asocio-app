"""Trimiterea mesajelor (e-mail, SMS), cu jurnal în `Mesaj`.

Orice mesaj trece pe aici, ca evidența lunară a președintelui (pagina „Mesaje
trimise”) să fie completă. SMS-urile pleacă fără diacritice și li se numără
segmentele, pentru că furnizorii taxează pe segment.

Instanța demo nu trimite nimic real: setările forțează backend-urile de consolă,
iar mesajele apar cu starea „simulat”.
"""
import logging

from django.conf import settings
from django.core.mail import EmailMessage

from .models import Mesaj
from .sms import fara_diacritice, send_sms

log = logging.getLogger(__name__)
SEMNATURA = "Asocio · Asociația ta. Vocea fiecăruia."


def subiect_jurnal(subiect: str, scop: str) -> str:
    """Subiectul din jurnal. Codurile de unică folosință nu intră în jurnal: președintele vede evidența."""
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
    """Trimite pe canalul dat și întoarce rândul din jurnal. Nu ridică excepții: erorile se jurnalizează."""
    if canal == "sms":
        text = fara_diacritice(text)  # GSM 7-bit: 160 de caractere pe segment în loc de 70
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
    except Exception as exc:  # noqa: BLE001 - orice eroare a furnizorului se arată președintelui
        log.exception("Trimiterea %s către %s a eșuat", canal, destinatar)
        m.stare = Mesaj.Stare.EROARE
        m.eroare = str(exc)[:300]
    m.save()
    return m


def mesaj_invitatie(inv, token) -> dict:
    """Canalul, destinatarul, textul și subiectul invitației de înrolare."""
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
    """Trimite linkul de înrolare pe canalul invitației."""
    return trimite(**mesaj_invitatie(inv, token), scop="inrolare", persoana=inv.persoana)


def simulat(canal, destinatar, text, creat_la, subiect="", scop="", persoana=None) -> Mesaj:
    """Doar pentru datele demo: un mesaj „trimis” în trecut, măsurat ca unul real, fără să plece nimic."""
    if canal == "sms":
        text = fara_diacritice(text)
    m = Mesaj(canal=canal, destinatar=destinatar, subiect=subiect_jurnal(subiect, scop), scop=scop,
              persoana=persoana, stare=Mesaj.Stare.SIMULAT, id_furnizor=f"demo-{canal}")
    m.masoara(text)
    m.save()
    Mesaj.objects.filter(pk=m.pk).update(creat_la=creat_la)
    m.creat_la = creat_la
    return m
