"""Minutes and decisions of a closed meeting.

Attendance, quorum, the agenda and the votes counted in the app are never the model's: the app puts them in the text.
The model only words the discussions and the decisions, and marks what it couldn't read as [word?].

Draft rows: {"punct": agenda item pk or None, "discutii", "decizie", "vot", "inclus", "neclar": [{"camp", "citit",
"variante"}]}. A point has one row with its discussions, plus one more row for each further decision.
"""
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _, gettext_lazy

from asociatie.audit import jurnal
from sedinte.models import Hotarare, ProcesVerbal, PunctOrdineZi, Sedinta
from sedinte.servicii import genereaza_continut_pv, vot_inchis

from ..furnizori import EroareFurnizor
from .baza import (LISTA_TEXTE, MAX_OBSERVATII, OBSERVATII, TEXT, Sarcina, curata_text, lista_de, obiect)

CAMPURI = {"discutii": 6000, "decizie": 3000, "vot": 300}
MAX_RANDURI = 60


def sedinte_posibile():
    """Closed meetings whose minutes are still a draft: the only ones the assistant can work on."""
    return Sedinta.objects.filter(stare=Sedinta.Stare.INCHEIATA, proces_verbal__stare=ProcesVerbal.Stare.CIORNA)


def _editat_manual(pv) -> bool:
    return pv.continut.replace("\r\n", "\n").strip() != genereaza_continut_pv(pv.sedinta).strip()


class ProcesVerbalNou(Sarcina):
    cod, icon = "pv", "documente"
    titlu = gettext_lazy("Proces-verbal")
    descriere = gettext_lazy("Poza ciornei de la ședință sau câteva notițe devin proiectul de proces-verbal.")
    exemplu = gettext_lazy("La lift s-au prezentat trei oferte. S-a ales a doua, 5 voturi pentru, unul împotrivă.")
    recunoastere = "write the minutes of a meeting that already took place, from notes"
    cu_sedinta = True
    cu_text = True  # False: only the decisions
    INSTRUCTIUNI = """Task: the body of the minutes (proces-verbal) of a meeting that took place. The app itself writes \
the convening, the attendance, the quorum, the agenda and the votes counted in it: do not repeat them.

For each agenda item that the notes cover, one entry in puncte:
- punct: the number of the agenda item; 0 for something discussed outside the agenda.
- discutii: what was said and proposed, in the past tense and reported speech, without judgements. Name people only \
where the notes do. Keep every amount, date and name exactly.
- decizie: the text of the decision only if the notes say that it was adopted; as a rule that can stand alone \
("Se aprobă ..."). Otherwise "". A rejected proposal is not a decision: say it in discutii. More than one decision at \
the same item: further entries with the same punct and an empty discutii.
- vot: the result of the vote exactly as recorded, such as "5 pentru, 1 împotrivă, 0 abțineri"; "" if the notes do \
not give it. Never work out a missing number.

Where you cannot read a word or a number with certainty, write your best reading between square brackets with a \
question mark, such as [Popescu?], and add an entry to neclar with the same reading, without brackets, in citit and 2 \
to 4 plausible readings in variante.

found: false if the notes are not about a meeting."""

    def schema(self, c):
        return obiect({
            "found": {"type": "boolean"},
            "puncte": lista_de(obiect({
                "punct": {"type": "integer"}, "discutii": TEXT, "decizie": TEXT, "vot": TEXT,
                "neclar": lista_de(obiect({"camp": {"type": "string", "enum": list(CAMPURI)}, "citit": TEXT,
                                           "variante": LISTA_TEXTE}))})),
            "observatii": OBSERVATII})

    def context(self, c):
        s = c.sedinta
        organ = "general assembly of the owners" if s.este_ag else "executive committee"
        rand = [f"Meeting: {organ}, {timezone.localtime(s.data_ora):%Y-%m-%d}.", "Agenda:"]
        for i, pt in enumerate(s.puncte_acceptate(), 1):
            rand.append(f"{i}. {pt.titlu}" + (" (information, no vote)" if pt.tip == PunctOrdineZi.Tip.INFORMARE else ""))
            vp = vot_inchis(pt)
            if vp:
                rand.append(f"   Voted in the app: {'adopted' if vp.adoptat else 'not adopted'}.")
            if pt.note_secretar.strip():
                rand.append(f"   The secretary's notes, to be merged in: {pt.note_secretar.strip()}")
        return "\n".join(rand)

    def curata(self, raspuns, c):
        puncte = {i: pt.pk for i, pt in enumerate(c.sedinta.puncte_acceptate(), 1)}
        randuri = []
        for r in (raspuns.get("puncte") or [])[:MAX_RANDURI]:
            rand = {n: curata_text(r.get(n), maxim, randuri=n != "vot") for n, maxim in CAMPURI.items()}
            if not self.cu_text:
                rand["discutii"] = ""
            if not any(rand.values()):
                continue
            rand["punct"], rand["neclar"] = puncte.get(r.get("punct")), []
            for n in r.get("neclar") or []:
                citit = curata_text(n.get("citit"), 100)
                variante = [curata_text(v, 100) for v in n.get("variante") or []]
                variante = list(dict.fromkeys(v for v in [citit, *variante] if v))[:4]
                if n.get("camp") in CAMPURI and citit and f"[{citit}?]" in rand[n["camp"]]:
                    rand["neclar"].append({"camp": n["camp"], "citit": citit, "variante": variante})
            rand["inclus"] = bool(rand["decizie"])
            randuri.append(rand)
        if not raspuns.get("found") or not any(r["decizie"] or r["discutii"] for r in randuri):
            raise EroareFurnizor("nimic")
        return {"randuri": self._aseaza(randuri, list(puncte.values())),
                "observatii": curata_text(raspuns.get("observatii"), MAX_OBSERVATII)}

    def _aseaza(self, randuri, puncte):
        """Agenda order, everything outside the agenda last. The discussions of a point stay on its first row."""
        rez = []
        for pk in [*puncte, None]:
            ale_punctului = [r for r in randuri if r["punct"] == pk]
            if not self.cu_text:
                rez += [r for r in ale_punctului if r["decizie"]]
                continue
            if not ale_punctului:
                if pk is not None:
                    rez.append({"punct": pk, "discutii": "", "decizie": "", "vot": "", "neclar": [], "inclus": False})
                continue
            primul, altele = ale_punctului[0], ale_punctului[1:]
            primul["discutii"] = "\n".join(r["discutii"] for r in ale_punctului if r["discutii"])[:CAMPURI["discutii"]]
            for r in altele:
                r["discutii"] = ""
                primul["neclar"] += [n for n in r["neclar"] if n["camp"] == "discutii"]
                r["neclar"] = [n for n in r["neclar"] if n["camp"] != "discutii"]
            rez += [primul, *(r for r in altele if r["decizie"])]
        return rez

    # --- review

    def analizeaza(self, c) -> list[dict]:
        """For each row: its agenda item, the vote taken in the app, the decision it would replace, what is wrong."""
        s = c.sedinta
        puncte = {pt.pk: (i, pt) for i, pt in enumerate(s.puncte_acceptate(), 1)}
        existente = {}
        for h in s.proces_verbal.hotarari.order_by("pk"):
            existente.setdefault(h.punct_id, []).append(h)
        rez, vazute = [], set()
        for i, r in enumerate(c.randuri):
            nr, pt = puncte.get(r["punct"], (0, None))
            vp = vot_inchis(pt) if pt else None
            lista = existente.get(pt.pk, []) if pt else []
            v = {"i": i, "r": r, "nr": nr, "pt": pt, "vp": vp, "primul": r["punct"] not in vazute, "erori": {},
                 "respins": bool(vp and not vp.adoptat), "vot_app": vp.rezultat.get("text", "")[:300] if vp else "",
                 "hotarare": lista.pop(0) if lista else None,
                 "neclar": [n for n in r["neclar"] if f"[{n['citit']}?]" in r[n["camp"]]]}
            vazute.add(r["punct"])
            h = v["hotarare"]
            v["inlocuieste"] = h.text if h and not h.text.rstrip().endswith("…") and h.text.strip() != r["decizie"] else ""
            if r["inclus"] and not v["respins"]:
                if not r["decizie"]:
                    v["erori"]["decizie"] = _("Scrie textul sau debifează.")
                if not (r["vot"] or v["vot_app"]):
                    v["erori"]["vot"] = _("Lipsește votul. Scrie-l cum a fost consemnat la ședință.")
            rez.append(v)
        return rez

    def de_verificat(self, c):
        if c.sedinta is None or not sedinte_posibile().filter(pk=c.sedinta_id).exists():
            return 0
        return sum(len(v["neclar"]) + len(v["erori"]) for v in self.analizeaza(c))

    def rezumat(self, c):
        if c.sedinta is None:
            return []
        randuri = self.analizeaza(c)
        rez = [(_("Ședința"), str(c.sedinta))]
        if self.cu_text:
            rez.append((_("Puncte cu discuții"), str(sum(bool(v["r"]["discutii"]) for v in randuri))))
        return rez + [(_("Decizie"), v["r"]["decizie"] + (f" ({v['vot_app'] or v['r']['vot']})" if v["vot_app"] or v["r"]["vot"] else ""))
                      for v in randuri if v["r"]["inclus"] and not v["respins"]][:4]

    def pastreaza(self, c, date):
        for i, r in enumerate(c.randuri):
            if f"r{i}-prezent" not in date:
                continue
            for n, maxim in CAMPURI.items():
                if f"r{i}-{n}" in date:
                    r[n] = curata_text(date[f"r{i}-{n}"], maxim, randuri=n != "vot")
            r["inclus"] = f"r{i}-inclus" in date

    def cere_inlocuire(self, c) -> bool:
        return self.cu_text and _editat_manual(c.sedinta.proces_verbal)

    def salveaza(self, request, c) -> tuple[str, str]:
        """Into the draft minutes, which the president publishes separately. The caller holds the transaction."""
        s = c.sedinta
        pv = ProcesVerbal.objects.select_for_update().get(sedinta=s)
        if pv.publicat:
            raise EroareFurnizor("sedinta")
        tip = Hotarare.Tip.HOTARARE_AG if s.este_ag else Hotarare.Tip.DECIZIE_COMITET
        for v in self.analizeaza(c):
            r = v["r"]
            if not r["inclus"] or v["respins"]:
                continue
            h = v["hotarare"] or Hotarare(proces_verbal=pv, punct=v["pt"], tip=tip)
            h.text, h.rezultat_vot = r["decizie"], v["vot_app"] or r["vot"]
            h.save()
        if self.cu_text:
            discutii = {r["punct"]: r["discutii"] for r in c.randuri if r["punct"] and r["discutii"]}
            alte = "\n".join(r["discutii"] for r in c.randuri if not r["punct"] and r["discutii"])
            pv.continut = genereaza_continut_pv(s, discutii, alte)
        pv.redactat_de = request.user
        pv.save()
        jurnal(request, "pv", f"Proiectul de proces-verbal pentru {s} a fost completat cu ciorna asistentului, "
                              "verificată de președinte")
        return (f"{reverse('sedinta', args=[s.pk])}?tab=pv",
                _("Ciorna a intrat în proiectul procesului-verbal. Citește-l încă o dată înainte să-l publici."))


class DecizieNoua(ProcesVerbalNou):
    cod, icon = "decizie", "voturi"
    titlu = gettext_lazy("Hotărâre sau decizie")
    descriere = gettext_lazy("Textul unei decizii luate la o ședință încheiată, cu votul consemnat.")
    exemplu = gettext_lazy("Decizie: se prelungește contractul de curățenie până la 31 decembrie 2027, 4 pentru, 0 împotrivă.")
    recunoastere = ("word a decision already adopted at a meeting (executive committee decision, general assembly "
                    "decision) that took place")
    cu_text = False
    INSTRUCTIUNI = ProcesVerbalNou.INSTRUCTIUNI + """

Here only the decisions are needed: leave discutii empty. found is false if the request contains no decision."""
