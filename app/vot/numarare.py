"""Vote counting: by apartments and by shares at the general assembly, by members at the committee.

An apartment is "present" if at least one of its convened owners is present
(in person, online or through a representative), as for quorum. Co-owners have a single vote.
"""
from dataclasses import dataclass, field
from decimal import Decimal

from . import reguli
from django.utils import translation
from django.utils.translation import gettext as _, ngettext

OPTIUNI = ("pentru", "impotriva", "abtinere")


def unitati(sedinta):
    """The meeting's voting units, in apartment (or member) order."""
    participanti = list(sedinta.participanti.filter(cu_drept_de_vot=True).select_related("persoana")
                        .prefetch_related("apartamente", "apartamente__scara"))
    if not sedinta.este_ag:
        return [{"cheie": f"p{p.pk}", "apartament": None, "participanti": [p], "cota": Decimal(0),
                 "prezent": bool(p.prezenta), "eticheta": str(p.persoana)} for p in participanti]
    rez = {}
    for p in participanti:
        for a in p.apartamente.all():
            u = rez.setdefault(a.pk, {"cheie": f"a{a.pk}", "apartament": a, "participanti": [],
                                      "cota": a.cota_parte or Decimal(0), "prezent": False,
                                      "eticheta": _("Ap. {numar}").format(numar=a.numar)})
            u["participanti"].append(p)
            u["prezent"] = u["prezent"] or bool(p.prezenta)
    return sorted(rez.values(), key=lambda u: (u["apartament"].numar_sortare, u["apartament"].numar))


def cheie_vot(v):
    return f"a{v.apartament_id}" if v.apartament_id else f"p{v.participant_id}"


@dataclass
class Rezultat:
    majoritate: str = ""
    numarare: str = "numar"
    comitet: bool = False
    total: int = 0
    prezenti: int = 0
    cota_totala: Decimal = Decimal(0)
    cota_prezenta: Decimal = Decimal(0)
    n: dict = field(default_factory=lambda: dict.fromkeys(OPTIUNI, 0))
    c: dict = field(default_factory=lambda: dict.fromkeys(OPTIUNI, Decimal(0)))
    pe_cale: dict = field(default_factory=lambda: {"sala": 0, "aplicatie_sala": 0, "aplicatie_online": 0,
                                                   "reprezentant": 0})

    # --- calculation bases --------------------------------------------------------
    @property
    def exprimate(self):
        return sum(self.n.values())

    @property
    def cota_exprimata(self):
        return sum(self.c.values(), Decimal(0))

    @property
    def baza(self):
        return "membri" if self.comitet else reguli.baza_majoritate(self.majoritate)

    def _baza_n(self):
        b = self.baza
        return self.exprimate if b == "exprimate" else self.total if b == "total" else self.prezenti

    def _baza_c(self):
        b = self.baza
        return self.cota_exprimata if b == "exprimate" else self.cota_totala if b == "total" else self.cota_prezenta

    @property
    def adoptat_numar(self):
        return reguli.trece(self.n["pentru"], self._baza_n(), "simpla" if self.comitet else self.majoritate)

    @property
    def adoptat_cota(self):
        return reguli.trece(self.c["pentru"], self._baza_c(), self.majoritate)

    @property
    def adoptat(self):
        if self.comitet or self.numarare == "numar":
            return self.adoptat_numar
        if self.numarare == "cota":
            return self.adoptat_cota
        return self.adoptat_numar and self.adoptat_cota

    @property
    def nu_au_votat(self):
        return max(self.prezenti - self.exprimate, 0)

    @property
    def unitate(self):
        return _("membri") if self.comitet else _("apartamente")

    @property
    def descriere_majoritate(self):
        return reguli.descriere(self.majoritate, self.comitet)

    def bare(self):
        """For display: percentage of votes cast."""
        t = self.exprimate
        etichete = {"pentru": _("Pentru"), "impotriva": _("Împotrivă"), "abtinere": _("Abținere")}
        return [{"cheie": k, "eticheta": etichete[k], "n": self.n[k], "cota": self.c[k],
                 "pct": round(100 * self.n[k] / t) if t else 0} for k in OPTIUNI]

    @property
    def text(self):
        """E.g. "12 pentru, 3 împotrivă, 1 abținere, din 20 apartamente prezente", in the active language."""
        n = self.n
        abt = ngettext("{n} abținere", "{n} abțineri", n["abtinere"]).format(n=n["abtinere"])
        if self.comitet:
            model = _("{pentru} pentru, {impotriva} împotrivă, {abtineri}, din {prezenti} membri prezenți")
        else:
            model = _("{pentru} pentru, {impotriva} împotrivă, {abtineri}, din {prezenti} apartamente prezente")
        txt = model.format(pentru=n["pentru"], impotriva=n["impotriva"], abtineri=abt, prezenti=self.prezenti)
        if not self.comitet and self.numarare in ("cota", "ambele"):
            cota = str(self.c["pentru"].quantize(Decimal("0.01")))
            if translation.get_language() != "en":
                cota = cota.replace(".", ",")
            txt += _("; cote-părți pentru: {cota}%").format(cota=cota)
        return txt

    # --- freeze ------------------------------------------------------------------
    def to_dict(self):
        return {"majoritate": self.majoritate, "numarare": self.numarare, "comitet": self.comitet,
                "total": self.total, "prezenti": self.prezenti, "cota_totala": str(self.cota_totala),
                "cota_prezenta": str(self.cota_prezenta), "n": dict(self.n),
                "c": {k: str(v) for k, v in self.c.items()}, "pe_cale": dict(self.pe_cale),
                "adoptat": self.adoptat, "text": self.text}

    @classmethod
    def from_dict(cls, d):
        return cls(majoritate=d["majoritate"], numarare=d["numarare"], comitet=d["comitet"], total=d["total"],
                   prezenti=d["prezenti"], cota_totala=Decimal(d["cota_totala"]),
                   cota_prezenta=Decimal(d["cota_prezenta"]), n=dict(d["n"]),
                   c={k: Decimal(v) for k, v in d["c"].items()}, pe_cale=dict(d["pe_cale"]))


def calculeaza(vp, lista_unitati=None) -> Rezultat:
    """The current result (or the frozen one, if voting is closed)."""
    if vp.inchis and vp.rezultat:
        return Rezultat.from_dict(vp.rezultat)
    s = vp.punct.sedinta
    lista_unitati = lista_unitati if lista_unitati is not None else unitati(s)
    r = Rezultat(majoritate=vp.majoritate, numarare=vp.numarare, comitet=not s.este_ag)
    r.total = len(lista_unitati)
    r.prezenti = sum(1 for u in lista_unitati if u["prezent"])
    r.cota_totala = sum((u["cota"] for u in lista_unitati), Decimal(0))
    r.cota_prezenta = sum((u["cota"] for u in lista_unitati if u["prezent"]), Decimal(0))
    for v in vp.voturi_valabile():
        r.n[v.optiune] += 1
        r.c[v.optiune] += v.cota
        if v.cale == "aplicatie":
            r.pe_cale["aplicatie_online" if v.online else "aplicatie_sala"] += 1
        else:
            r.pe_cale[v.cale] += 1
    return r
