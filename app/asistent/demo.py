"""Demo instance: fictional requests with ready answers. No key, no upload, nothing sent. The answers go through the
same cleaning and review as real ones."""
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from django.core.files.base import ContentFile
from django.utils import timezone
from django.utils.formats import date_format

from accounts.telefon import formateaza
from asociatie.models import Apartament, Proprietate

from .models import Ciorna, Consum, Poza, SetariAsistent
from .sarcini import RASPUNS, SARCINI, dirijare
from .sarcini.pv import sedinte_posibile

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


def _ziua(zi_din_saptamana: int, peste: int):
    """The first such weekday at least `peste` days from now."""
    d = timezone.localdate() + timedelta(days=peste)
    return d + timedelta(days=(zi_din_saptamana - d.weekday()) % 7)


def _zi(d) -> str:
    return date_format(d, "j F").lower()


def _schimbari() -> tuple[Apartament, Proprietate]:
    """An apartment, and an owner without an account, from the demo's own records."""
    p = Proprietate.objects.filter(Proprietate.Q_ACTIVA, persoana__utilizator=None, tip="proprietar").exclude(
        persoana__telefon="").select_related("persoana", "apartament__scara").order_by("apartament__pk").first()
    return Apartament.objects.exclude(pk=p.apartament_id).select_related("scara").order_by("-pk").first(), p


def _formular(campuri, randuri=(), neclar=(), observatii=""):
    return {"found": True, "campuri": campuri, "randuri": list(randuri), "neclar": list(neclar), "observatii": observatii}


def _sedinta():
    d = _ziua(1, 10)
    return (f"Ședință de comitet marți, {_zi(d)}, la 19:00, în sala de la parter, despre lift și deszăpezire.", _formular(
        {"tip": "comitet", "data": d.isoformat(), "ora": "19:00", "locatie": "Sala de la parter", "fizic": True,
         "online": False}, [{"titlu": "Liftul", "descriere": "", "tip": "informare"},
                            {"titlu": "Deszăpezirea", "descriere": "", "tip": "informare"}],
        ["La lift și la deszăpezire se votează ceva sau doar se discută? Le-am trecut ca informări, fără vot."]))


def _pv():
    return ("Am început la 19:05. La documente: secretarul le are aproape gata, le trimite tuturor până vineri. "
            "La curățenie: două oferte, firma de acum cere 1.800 lei pe lună, cealaltă 2.100. S-a hotărât "
            "prelungirea cu firma de acum pe un an. Toți au fost pentru.", {
                "found": True, "observatii": "",
                "puncte": [
                    {"punct": 1, "discutii": "Secretarul a arătat că documentele pentru adunarea generală sunt aproape gata "
                     "și că le trimite tuturor până vineri.", "decizie": "", "vot": "", "neclar": []},
                    {"punct": 2, "discutii": "Au fost prezentate două oferte. Firma actuală cere 1.800 lei pe lună, iar "
                     "cealaltă firmă [2.100?] lei pe lună.", "decizie": "Se aprobă prelungirea pe un an a contractului de "
                     "curățenie cu firma actuală, pentru 1.800 lei pe lună.", "vot": "",
                     "neclar": [{"camp": "discutii", "citit": "2.100", "variante": ["2.100", "2.700"]}]}]})


def _decizie():
    return ("Decizie: se prelungește contractul de curățenie până la 31 decembrie 2027, 3 pentru, 0 împotrivă.", {
        "found": True, "observatii": "",
        "puncte": [{"punct": 2, "discutii": "", "decizie": "Se aprobă prelungirea contractului de curățenie până la "
                    "31 decembrie 2027.", "vot": "3 pentru, 0 împotrivă", "neclar": []}]})


def _document():
    d = _ziua(3, 5)
    return (f"Anunț: joi, {_zi(d)}, între 9 și 13 se oprește apa caldă pe scara B, pentru înlocuirea unei coloane.", _formular({
        "titlu": f"Apa caldă se oprește pe scara B joi, {_zi(d)}", "categorie": "anunt", "emitent": "presedinte",
        "destinatari": "proprietari", "descriere": f"Joi, {_zi(d)}, între 9:00 și 13:00, scara B nu are apă caldă.",
        "text": f"Joi, {_zi(d)}, între orele 9:00 și 13:00, se oprește apa caldă pe scara B, pentru înlocuirea unei "
                "coloane.\n\nVă rugăm să țineți robinetele de apă caldă închise în acest interval.\n\n"
                "Pentru întrebări: [de completat: persoana și telefonul]."}))


def _consultare():
    return ("Întreabă proprietarii dacă vor camere video la intrare și ce sumă ar plăti: 50, 100 sau 150 de lei.", _formular(
        {"titlu": "Montăm camere video la intrare?", "descriere": "", "destinatari": "proprietari", "anonima": False,
         "termen_zi": ""},
        [{"text": "Sunteți de acord cu montarea unor camere video la intrare?", "tip": "unic",
          "variante": ["Da", "Nu", "Nu m-am hotărât"], "obligatorie": True},
         {"text": "Ce sumă ați plăti o singură dată, pe apartament?", "tip": "unic",
          "variante": ["50 de lei", "100 de lei", "150 de lei"], "obligatorie": True}],
        ["Suma e pe apartament, plătită o singură dată? Așa am înțeles."]))


def _date():
    ap, p = _schimbari()
    unde = {x: (x.scara.denumire if x.scara_id else "", x.numar) for x in (ap, p.apartament)}
    sc, nr = unde[p.apartament]
    rand = [{"scara": sc, "apartament": nr, "persoana": p.persoana.nume, "camp": "telefon", "valoare": "0722 000 112",
             "variante": []},
            {"scara": unde[ap][0], "apartament": unde[ap][1], "persoana": "", "camp": "suprafata", "valoare": "52,30",
             "variante": []}]
    return (f"Scara {sc}, apartamentul {nr}: telefonul nou la {p.persoana.nume} e {formateaza('0722000112', ' ')}. "
            f"Scara {unde[ap][0]}, apartamentul {unde[ap][1]} are 52,30 m².",
            {"found": True, "schimbari": rand, "observatii": ""})


def _corespondenta():
    azi = timezone.localdate()
    return ("Am primit azi o adresă de la primărie despre curățarea fațadei.", _formular({
        "directie": "intrare", "data": azi.isoformat(), "corespondent": "Primăria", "obiect": "Curățarea fațadei blocului"},
        neclar=["Adresa are un număr și o dată? Dacă da, trece-le la conținut."]))


def _eveniment():
    d = timezone.localdate() - timedelta(days=3)
    return (f"Pe {_zi(d)} s-a spart o țeavă în subsol, la scara B. A reparat-o instalatorul a doua zi.", _formular({
        "data": d.isoformat(), "categorie": "interventie", "titlu": "Țeavă spartă în subsol, scara B",
        "descriere": "S-a spart o țeavă în subsolul scării B.", "apartament": "", "scara": "", "executant": "",
        "autorizatie": "", "stare": "rezolvat", "data_rezolvare": (d + timedelta(days=1)).isoformat(),
        "rezolvare": "Țeava a fost reparată de instalator."},
        neclar=["Cine a făcut reparația? Numele firmei sau al instalatorului nu era scris."]))


def _raspuns():
    return ("Cum trimit convocarea celor care nu vor e-mail?", {
        "sarcina": RASPUNS, "sedinta": "", "observatii": "", "pagini": ["sedinte", "acorduri"],
        "raspuns": "Pe e-mail și SMS aplicația convoacă doar proprietarii cu acord scris. Pentru ceilalți tipărești din "
                   "pagina ședinței afișul pentru avizier și tabelul convocator, pe care îl semnează.\n"
                   "După ce strângi semnăturile, încarci tabelul scanat tot acolo."})


EXEMPLE = {"sedinta": _sedinta, "pv": _pv, "decizie": _decizie, "document": _document, "consultare": _consultare,
           "date": _date, "corespondenta": _corespondenta, "eveniment": _eveniment, RASPUNS: _raspuns}


def exemplu(cod: str) -> str:
    """The request shown to the visitor."""
    return EXEMPLE[cod]()[0]


def ciorna_demo(user, cod: str = "lista") -> Ciorna:
    c = Ciorna(creata_de=user, stare=Ciorna.Stare.GATA, sarcina=cod)
    if cod == "lista":
        c.date = SARCINI[cod].curata(raspuns_demo(), c)
        c.save()
        Poza(ciorna=c, pregatita=True).fisier.save("poza.jpg", ContentFile(POZA.read_bytes()), save=True)
        return c
    c.text, raspuns = EXEMPLE[cod]()
    if cod == RASPUNS:
        c.date = dirijare.curata(raspuns)[2]
    else:
        if SARCINI[cod].cu_sedinta:
            c.sedinta = sedinte_posibile().filter(tip="comitet").first() or sedinte_posibile().first()
        c.date = SARCINI[cod].curata(raspuns, c)
    c.save()
    return c


def asistent_demo(user):
    """Turned on, with two drafts to try."""
    SetariAsistent.objects.update_or_create(pk=1, defaults={"activ": True})
    Consum.objects.create(model="claude-opus-5-6", tokeni_intrare=9_200, tokeni_iesire=5_150, cost_usd=Decimal("0.13980"))
    ciorna_demo(user)
    ciorna_demo(user, "sedinta")
