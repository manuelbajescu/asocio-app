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


# Two-digit country codes; +1 and +7 have one digit and all the others have three.
_PREFIXE_DE_DOUA_CIFRE = re.compile(r"2[07]|3[0-469]|4[013-9]|5[1-8]|6[0-6]|8[1246]|9[0-58]")
_SPATIU_INSECABIL = "\u00a0"


def formateaza(telefon: str, separator: str = _SPATIU_INSECABIL) -> str:
    """For display only, easier to read: 0722 123 456, 021 123 4567, +39 312 345 678.

    Anything that isn't a phone number (an email, a name, free text) comes back unchanged, so it can be
    applied to a contact that may be either. The separator is a no-break space, so that a number is never
    split over two lines; `normalizeaza` strips it, so a number copied from a page still works at login.
    """
    if not telefon or not valid(telefon):
        return telefon
    t = normalizeaza(telefon)
    if t.startswith(("021", "031")):  # Bucharest landlines have a three-digit area code
        grupe = [t[:3], t[3:6], t[6:]]
    elif t.startswith("0"):
        grupe = [t[:4], t[4:7], t[7:]]
    else:
        n = 1 if t[1] in "17" else 2 if _PREFIXE_DE_DOUA_CIFRE.match(t, 1) else 3
        # Groups of three, with no lone digit at the end and at most four groups (fits in max_length=20).
        grupe = [t[:n + 1], *re.findall(r"\d{3}(?=\d{2})|\d+", t[n + 1:])]
        if len(grupe) > 5:
            grupe[4:] = ["".join(grupe[4:])]
    return separator.join(grupe)
