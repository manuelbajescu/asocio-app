import re


def normalizeaza(telefon: str) -> str:
    """How numbers are stored: 07xxxxxxxx for Romania, +<code> abroad."""
    t = re.sub(r"[\s().\-/]", "", telefon or "")
    if t.startswith("0040"):
        t = "0" + t[4:]
    elif t.startswith("+40"):
        t = "0" + t[3:]
    elif t.startswith("00"):
        t = "+" + t[2:]
    return t


def e164(telefon: str) -> str:
    """For the SMS provider: +40722123456."""
    t = normalizeaza(telefon)
    if t.startswith("0"):
        return "+40" + t[1:]
    return t


def valid(telefon: str) -> bool:
    t = normalizeaza(telefon)
    return bool(re.fullmatch(r"0\d{9}|\+[1-9]\d{7,14}", t))


def mascat(telefon: str) -> str:
    t = normalizeaza(telefon)
    return t[:2] + "•• ••• " + t[-3:] if len(t) >= 8 else t
