"""Calculul cvorumului: după apartamente (proprietari) și după cotele-părți indivize.

Un apartament e „prezent” dacă cel puțin unul dintre proprietarii lui convocați e prezent
(personal sau prin reprezentant). Coproprietarii aceluiași apartament contează o singură dată.
La ședința comitetului se numără membrii cu drept de vot.
"""
from dataclasses import dataclass, field
from decimal import Decimal

from . import reguli
from .models import Participant, Sedinta


@dataclass
class Cvorum:
    regula: str
    total: int = 0
    prezenti: int = 0
    cota_totala: Decimal = Decimal(0)
    cota_prezenta: Decimal = Decimal(0)
    comitet: bool = False
    sursa: str = "prezenta"
    detalii: dict = field(default_factory=dict)

    @property
    def necesar(self):
        return reguli.necesar_numar(self.total)

    @property
    def lipsesc(self):
        return max(self.necesar - self.prezenti, 0)

    @property
    def procent_cota(self):
        if not self.cota_totala:
            return Decimal(0)
        return (self.cota_prezenta / self.cota_totala * 100).quantize(Decimal("0.01"))

    @property
    def procent_numar(self):
        return round(100 * self.prezenti / self.total) if self.total else 0

    @property
    def ok_numar(self):
        return self.total > 0 and self.prezenti >= self.necesar

    @property
    def ok_cota(self):
        return self.cota_totala > 0 and self.procent_cota > reguli.PRAG_COTA

    @property
    def intrunit(self):
        if self.comitet or self.regula == Sedinta.RegulaCvorum.NUMAR:
            return self.ok_numar
        if self.regula == Sedinta.RegulaCvorum.COTA:
            return self.ok_cota
        return self.ok_numar and self.ok_cota

    @property
    def descriere_regula(self):
        if self.comitet:
            return "Jumătate plus unu din membrii comitetului executiv."
        return {
            "numar": "Jumătate plus unu din apartamentele cu proprietari.",
            "cota": "Peste jumătate din cotele-părți indivize.",
            "ambele": "Jumătate plus unu din apartamente și peste jumătate din cotele-părți.",
        }[self.regula]


def _contat(p: Participant, sursa: str) -> bool:
    if sursa == "rsvp":
        return p.rsvp in (Participant.Rsvp.FIZIC, Participant.Rsvp.ONLINE, Participant.Rsvp.REPREZENTANT)
    return bool(p.prezenta)


def calculeaza(sedinta: Sedinta, sursa: str = "prezenta") -> Cvorum:
    """`sursa`: „prezenta” (check-in) sau „rsvp” (estimare din confirmări)."""
    participanti = list(sedinta.participanti.filter(cu_drept_de_vot=True).prefetch_related("apartamente"))
    c = Cvorum(regula=sedinta.regula_cvorum, comitet=not sedinta.este_ag, sursa=sursa)
    if c.comitet:
        c.total = len(participanti)
        c.prezenti = sum(1 for p in participanti if _contat(p, sursa))
        return c
    apartamente, prezente = {}, set()
    for p in participanti:
        for a in p.apartamente.all():
            apartamente[a.pk] = a.cota_parte or Decimal(0)
            if _contat(p, sursa):
                prezente.add(a.pk)
    c.total = len(apartamente)
    c.prezenti = len(prezente)
    c.cota_totala = sum(apartamente.values(), Decimal(0))
    c.cota_prezenta = sum((apartamente[pk] for pk in prezente), Decimal(0))
    return c
