"""Majority rules used when counting votes.

Every value here MUST BE CHECKED with a lawyer (spec 10: L3 majorities, L4 online voting,
L5 absentees' votes, L6 representation). The app computes the indicative result under the
configured rule; it never declares a decision "legally valid".
"""
from decimal import Decimal
from django.utils.translation import gettext as _, gettext_lazy

# A simple majority is measured against:
#   "prezenti"  – apartments (or shares) present at the meeting; not voting counts as "not in favour"
#   "exprimate" – votes cast (for + against + abstentions)
# Default "prezenti", the stricter option, until L3 is checked.
BAZA_MAJORITATE_SIMPLA = "prezenti"

# A qualified majority (two thirds) is measured against all apartments (or shares) in the association.
PRAG_DOUA_TREIMI = Decimal(2) / Decimal(3)

# Absentees' written vote (art. 50 of Law 196/2018): disabled until legal review (L5).
VOT_ABSENTI_ACTIV = False

NOTA_LEGALA = gettext_lazy("Calcul orientativ, după regula de majoritate configurată. Majoritățile pe categorii de hotărâri, "
               "votul online și votul prin reprezentant se verifică cu juristul asociației (Legea nr. 196/2018 "
               "și statutul).")
NOTA_ABSENTI = gettext_lazy("Legea 196/2018 (art. 50) prevede declarații scrise și semnate ale proprietarilor absenți. Funcția "
                "rămâne oprită până la verificarea juridică; până atunci, opinia absenților se consemnează doar "
                "consultativ, în procesul-verbal.")


def baza_majoritate(majoritate: str) -> str:
    """"prezenti", "exprimate" or "total"."""
    if majoritate in ("absoluta", "doua_treimi"):
        return "total"
    return BAZA_MAJORITATE_SIMPLA


def trece(pentru, baza_valoare, majoritate: str) -> bool:
    if not baza_valoare:
        return False
    if majoritate == "doua_treimi":
        return Decimal(pentru) >= Decimal(baza_valoare) * PRAG_DOUA_TREIMI
    return Decimal(pentru) * 2 > Decimal(baza_valoare)


def descriere(majoritate: str, comitet=False) -> str:
    if comitet:
        return _("Majoritatea membrilor prezenți ai comitetului")
    baza = baza_majoritate(majoritate)
    if majoritate == "absoluta":
        return _("Majoritatea tuturor proprietarilor")
    if majoritate == "doua_treimi":
        return _("Două treimi din toți proprietarii")
    if baza == "exprimate":
        return _("Majoritate simplă din voturile exprimate")
    return _("Majoritate simplă din cei prezenți")
