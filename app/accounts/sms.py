"""Trimiterea SMS printr-un furnizor terț.

Furnizorul se alege cu SMS_PROVIDER:
- `console`: scrie mesajul în log (implicit; instanța demo îl folosește mereu);
- `bird`: Bird (bird.com), API-ul SMS v1 (POST /v1/sms/messages);
- `smslink`: SMSLink.ro, SMS Gateway HTTP.

Trecerea de la un furnizor la altul e doar o schimbare de configurare (SMS_PROVIDER + cheile).

Interfața e aceeași pentru orice furnizor: send(telefon, text) -> id_mesaj.
Vezi ARCHITECTURE.md, secțiunea SMS.
"""
import json
import logging
import math
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import uuid

from django.conf import settings

from .telefon import e164, normalizeaza

log = logging.getLogger(__name__)


class SMSError(Exception):
    pass


# --- Lungimea facturată: segmente --------------------------------------------
# Furnizorii taxează pe segment, nu pe mesaj. Cu alfabetul GSM 7-bit un SMS are
# 160 de caractere (153 pe segment când e lung); cu un singur caracter din afara
# lui (ex. ă, ș, ț, „”) tot mesajul trece pe UCS-2: 70 de caractere (67 pe segment).

GSM_BAZA = set(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
)
GSM_EXTINS = set("^{}\\[~]|€\f")  # ocupă câte 2 poziții (caracter de escape + caracter)


def lungime_sms(text: str) -> tuple[str, int, int]:
    """(codare, unități, segmente) pentru textul dat, așa cum îl numără operatorul."""
    if all(c in GSM_BAZA or c in GSM_EXTINS for c in text):
        unitati = sum(2 if c in GSM_EXTINS else 1 for c in text)
        return "GSM-7", unitati, 1 if unitati <= 160 else math.ceil(unitati / 153)
    unitati = len(text.encode("utf-16-le")) // 2
    return "UCS-2", unitati, 1 if unitati <= 70 else math.ceil(unitati / 67)


def fara_diacritice(text: str) -> str:
    """Textul SMS fără diacritice: rămâne în GSM 7-bit, deci de 2 ori mai multe caractere pe segment."""
    text = text.replace("ș", "s").replace("ş", "s").replace("ț", "t").replace("ţ", "t")
    text = text.replace("Ș", "S").replace("Ş", "S").replace("Ț", "T").replace("Ţ", "T")
    text = text.replace("„", '"').replace("”", '"').replace("“", '"').replace("–", "-").replace("—", "-")
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


class ConsoleSMS:
    def send(self, telefon: str, text: str) -> str:
        msg_id = f"console-{uuid.uuid4()}"
        log.info("SMS către %s (%s): %s", telefon, msg_id, text)
        return msg_id


class BirdSMS:
    """Bird (ex-MessageBird). Cheia API (bk_eu1_… sau bk_us1_…) alege și regiunea.

    Variabile: SMS_API_KEY, SMS_SENDER (ID alfanumeric înregistrat, ex. „Asocio”),
    opțional SMS_BIRD_PROFILE (messaging_profile_id, dacă cheia e limitată la un profil).
    """

    timeout = 15

    def __init__(self):
        self.key = settings.SMS_API_KEY
        if not self.key:
            raise SMSError("SMS_API_KEY lipsește pentru Bird.")
        region = "eu1"
        parts = self.key.split("_")
        if len(parts) > 2 and parts[0] == "bk":
            region = parts[1]
        self.url = f"https://{region}.platform.bird.com/v1/sms/messages"

    def payload(self, telefon: str, text: str) -> dict:
        data = {"to": e164(telefon), "text": text, "category": "transactional"}
        if settings.SMS_SENDER:
            data["from"] = settings.SMS_SENDER
        if settings.SMS_BIRD_PROFILE:
            data["messaging_profile_id"] = settings.SMS_BIRD_PROFILE
        return data

    def send(self, telefon: str, text: str) -> str:
        req = urllib.request.Request(
            self.url,
            data=json.dumps(self.payload(telefon, text)).encode(),
            method="POST",
            headers={
                "Authorization": f"Bearer {self.key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                body = json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as exc:
            detaliu = exc.read()[:300].decode(errors="replace")
            raise SMSError(f"Bird a răspuns {exc.code}: {detaliu}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise SMSError(f"Bird nu poate fi contactat: {exc}") from exc
        return body.get("id", "")


class SMSLinkSMS:
    """SMSLink.ro, SMS Gateway HTTP: https://secure.smslink.ro/sms/gateway/communicate/

    Variabile: SMS_API_USER (Connection ID), SMS_API_KEY (parola conexiunii),
    SMS_SENDER (expeditor personalizat, doar dacă e activat în cont; altfel gol).
    Răspuns: „MESSAGE;<cod>;<id_mesaj>;...” la succes, „ERROR;<cod>;<text>” la eroare.
    """

    url = "https://secure.smslink.ro/sms/gateway/communicate/"
    timeout = 15

    def __init__(self):
        if not settings.SMS_API_USER or not settings.SMS_API_KEY:
            raise SMSError("SMS_API_USER (Connection ID) și SMS_API_KEY (parola) lipsesc pentru SMSLink.")

    def params(self, telefon: str, text: str) -> dict:
        data = {
            "connection_id": settings.SMS_API_USER,
            "password": settings.SMS_API_KEY,
            "to": normalizeaza(telefon),
            "message": text,
        }
        if settings.SMS_SENDER and settings.SMS_SENDER_SMSLINK:
            data["sender"] = settings.SMS_SENDER
        return data

    def send(self, telefon: str, text: str) -> str:
        req = urllib.request.Request(
            self.url, data=urllib.parse.urlencode(self.params(telefon, text)).encode(), method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                raspuns = r.read().decode(errors="replace").strip()
        except (urllib.error.URLError, TimeoutError) as exc:
            raise SMSError(f"SMSLink nu poate fi contactat: {exc}") from exc
        parti = raspuns.split(";")
        if parti[0] != "MESSAGE":
            raise SMSError(f"SMSLink a răspuns: {raspuns[:200]}")
        return parti[2] if len(parti) > 2 else ""


PROVIDERS = {"console": ConsoleSMS, "bird": BirdSMS, "smslink": SMSLinkSMS}


def get_backend():
    try:
        cls = PROVIDERS[settings.SMS_PROVIDER]
    except KeyError as exc:
        raise RuntimeError(f"Furnizorul SMS '{settings.SMS_PROVIDER}' nu e implementat.") from exc
    return cls()


def send_sms(telefon: str, text: str) -> str:
    return get_backend().send(telefon, text)
