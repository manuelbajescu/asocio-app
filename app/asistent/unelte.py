"""What the model can ask for during a conversation: read-only lookups and drafts. Nothing here changes the records.

Each draft tool is one of asistent.sarcini: the same fields, the same cleaning and the same review page as a draft
asked for directly. A new task gets its tool by being in the SARCINI registry.
"""
import hashlib
import json
import logging

from . import situatie
from .furnizori import MESAJE, EroareFurnizor
from .models import Ciorna, Discutie
from .sarcini import SARCINI
from .sarcini.baza import TEXT, obiect
from .sarcini.formulare import SarcinaFormular
from .sarcini.pv import sedinte_posibile

log = logging.getLogger(__name__)
PREFIX = "ciorna_"
GASIT = {"lista": "este_lista"}  # the task's own "is there anything here" field; calling the tool says yes
CIORNA = {**TEXT, "description": "The code of the draft to replace, when changing one already made in this "
          "conversation; \"\" for a new one. Always give the complete content, not only what changes."}

CAUTARI = {
    "vezi_situatia": ("The association at a glance: meetings, documents, consultations, open events, counts, rules, and "
                      "what the app flags now. Look here before recommending anything.", {}, lambda d: situatie.generala()),
    "vezi_sedinta": ("One meeting in detail: agenda, notes, files, confirmations, decisions.",
                     {"sedinta": {**TEXT, "description": "The meeting's id, from vezi_situatia."}},
                     lambda d: situatie.sedinta(str(d.get("sedinta", ""))) or "There is no such meeting."),
    "vezi_proprietari": ("Owners and board members: name, apartments, role, phone, e-mail, whether they have an "
                         "account. Only when the request is about particular people, and only for them.",
                         {"cautare": {**TEXT, "description": "A name or an apartment number; \"\" for the board."}},
                         lambda d: situatie.proprietari(str(d.get("cautare", "")))),
    "cauta": ("Search past decisions, documents, consultations and technical events by words.",
              {"cuvinte": {**TEXT, "description": "One to three words that all have to appear, in Romanian, preferably "
                           "stems (\"curățen\", not \"curățeniei\")."}},
              lambda d: situatie.cauta(str(d.get("cuvinte", "")))),
}


def _schema(sarcina) -> dict:
    schema = sarcina.schema(Ciorna(sarcina=sarcina.cod))
    campuri = {n: x for n, x in schema["properties"].items() if n != GASIT.get(sarcina.cod, "found")}
    extra = {"ciorna": CIORNA}
    if sarcina.cu_sedinta:
        extra["sedinta"] = {**TEXT, "description": "The id of the closed meeting it is about."}
    return obiect({**extra, **campuri})


def definitii() -> list[dict]:
    """The tools as the provider expects them; the same bytes every time, so they stay in its cache."""
    rez = [{"name": n, "description": descriere, "input_schema": obiect(campuri)}
           for n, (descriere, campuri, _f) in CAUTARI.items()]
    for cod, s in SARCINI.items():
        rez.append({"name": PREFIX + cod, "input_schema": _schema(s),
                    "description": f"Prepare or change a draft: {s.recunoastere}.\n\n{s.indicatii()}"})
    return [{**u, "eager_input_streaming": True} for u in rez]


def ruleaza(d: Discutie, nume: str, date, cerere: str) -> tuple[str, bool]:
    """Run one call. Returns (text for the model, whether it is an error)."""
    if not isinstance(date, dict):
        return "The input has to be an object.", True
    try:
        if nume in CAUTARI:
            return CAUTARI[nume][2](date), False
        sarcina = SARCINI.get(nume.removeprefix(PREFIX)) if nume.startswith(PREFIX) else None
        if sarcina is None:
            return "There is no such tool.", True
        return _ciorna(d, sarcina, date, cerere), False
    except EroareFurnizor as exc:
        return f"The draft was not made: {MESAJE.get(exc.cod, exc.cod)}", True
    except (AttributeError, KeyError, TypeError, ValueError) as exc:  # the input doesn't follow the schema
        log.warning("Asistent: %s la %s", type(exc).__name__, nume)
        return "The input does not follow the tool's schema. Check the types of the fields and try again.", True


def _ciorna(d: Discutie, sarcina, date: dict, cerere: str) -> str:
    cod = str(date.get("ciorna") or "")
    c = next((x for x in d.ciorne.all() if str(x.cod) == cod and x.sarcina == sarcina.cod), None)
    if cod and c is None:
        return "That draft no longer exists: it was saved or deleted. Leave ciorna empty to make a new one."
    noua = c is None
    c = c or Ciorna(sarcina=sarcina.cod, discutie=d, creata_de=d.utilizator, text=cerere)
    if sarcina.cu_sedinta:
        pk = str(date.get("sedinta") or "")
        c.sedinta = sedinte_posibile().filter(pk=pk).first() if pk.isascii() and pk.isdigit() else None
        if c.sedinta is None:
            raise EroareFurnizor("fara_sedinta" if not sedinte_posibile().exists() else "sedinta")
    c.date = sarcina.curata({**date, GASIT.get(sarcina.cod, "found"): True}, c)
    c.stare = Ciorna.Stare.GATA
    # Never over what the president saved or deleted meanwhile.
    if noua:
        c.save()
    elif not Ciorna.objects.filter(pk=c.pk).update(date=c.date, sedinta=c.sedinta):
        return "The president saved or deleted this draft meanwhile. It was not changed."
    if noua:
        for p in _poze_libere(d):
            p.ciorna = c
            p.save(update_fields=["ciorna"])
    d.stiute[str(c.cod)] = amprenta(c)
    return f"Draft {c.cod} {'made' if noua else 'changed'}. " + _ce_ramane(sarcina, c)


def _poze_libere(d: Discutie):
    from .models import Poza

    return Poza.objects.filter(mesaj__discutie=d, ciorna=None)


def _ce_ramane(sarcina, c) -> str:
    """What the review page will ask the president, so the model asks it in the conversation first."""
    if isinstance(sarcina, SarcinaFormular):
        lipsa = c.date.get("lipsa", [])
        return f"Missing, ask for it: {', '.join(lipsa)}." if lipsa else "Nothing required is missing."
    n = sarcina.de_verificat(c)
    detalii = []
    for v in sarcina.analizeaza(c) if hasattr(sarcina, "analizeaza") else ():
        erori = v.get("erori") or ({"": v["eroare"]} if v.get("eroare") else {})
        detalii += [f"{camp} {mesaj}".strip() for camp, mesaj in erori.items()]
    return f"The president has {n} things to settle on the review page. " + " ".join(dict.fromkeys(detalii)) if n else \
        "Nothing is left to settle."


def amprenta(c: Ciorna) -> str:
    return hashlib.sha256(json.dumps(c.date, sort_keys=True).encode()).hexdigest()[:16]
