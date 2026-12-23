"""Demo instance: a fictional handwritten list and a ready answer. No key, no upload, nothing sent."""
from decimal import Decimal
from pathlib import Path

from django.core.files.base import ContentFile

from . import lista
from .models import Ciorna, Consum, Poza, SetariAsistent

POZA = Path(__file__).parent / "demo_lista.jpg"
# (staircase, apartment, family name, given name, phone, unclear)
RANDURI = [
    ("A", "14", "Stan", "Andrei", "", []),  # already in the demo's records
    ("B", "38", "Dobre", "Cristina", "0722 000 038", []),
    ("C", "41", "Popa", "Ion", "0722 000 041", []),
    ("C", "42", "Marin", "Elena", "0722 000 072", [("telefon", ["0722 000 072", "0722 000 012"])]),
    ("C", "43", "Stan", "Vasile", "0722 000 043", []),
    ("C", "43", "Stan", "Maria", "", []),
    ("C", "44", "Negru", "Paul", "0722 000 044", [("nume", ["Negru", "Neagu"])]),
    ("C", "45", "Georgescu", "Dan", "0722 000 045", []),
]


def raspuns_demo() -> dict:
    vazute, randuri = set(), []
    for scara, ap, nume, prenume, telefon, neclar in RANDURI:
        randuri.append({"scara": scara, "apartament": ap, "nume": nume, "prenume": prenume, "telefon": telefon,
                        "calitate": "coproprietar" if (scara, ap) in vazute else "proprietar",
                        "neclar": [{"camp": c, "variante": v} for c, v in neclar]})
        vazute.add((scara, ap))
    return {"este_lista": True, "observatii": "Un rând tăiat cu o linie, la apartamentul 46, nu a fost trecut.",
            "randuri": randuri}


def ciorna_demo(user) -> Ciorna:
    c = Ciorna.objects.create(creata_de=user, stare=Ciorna.Stare.GATA, date=lista.curata(raspuns_demo()))
    Poza(ciorna=c, pregatita=True).fisier.save("poza.jpg", ContentFile(POZA.read_bytes()), save=True)
    return c


def asistent_demo(user):
    """Turned on, with a draft to try."""
    SetariAsistent.objects.update_or_create(pk=1, defaults={"activ": True})
    Consum.objects.create(model="claude-opus-5-6", tokeni_intrare=9_200, tokeni_iesire=5_150, cost_usd=Decimal("0.13980"))
    ciorna_demo(user)
