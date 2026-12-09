"""Regulile de majoritate folosite la numărarea voturilor.

Toate valorile de aici sunt DE VERIFICAT cu un jurist (INIT 10: L3 majorități, L4 vot online,
L5 votul absenților, L6 reprezentare). Aplicația calculează rezultatul orientativ după regula
configurată; nu declară nicio hotărâre „valabilă juridic”.
"""
from decimal import Decimal

# Majoritatea simplă se raportează la:
#   "prezenti"  – apartamentele (sau cotele-părți) prezente la ședință; cine nu votează contează ca „nu pentru”
#   "exprimate" – voturile exprimate (pentru + împotrivă + abțineri)
# Implicit „prezenti”, varianta mai strictă, până la verificarea L3.
BAZA_MAJORITATE_SIMPLA = "prezenti"

# Majoritatea calificată (două treimi) se raportează la totalul apartamentelor (sau cotelor-părți) din asociație.
PRAG_DOUA_TREIMI = Decimal(2) / Decimal(3)

# Votul în scris al absenților (art. 50 din Legea 196/2018): oprit până la verificarea juridică (L5).
VOT_ABSENTI_ACTIV = False

NOTA_LEGALA = ("Calcul orientativ, după regula de majoritate configurată. Majoritățile pe categorii de hotărâri, "
               "votul online și votul prin reprezentant se verifică cu juristul asociației (Legea nr. 196/2018 "
               "și statutul).")
NOTA_ABSENTI = ("Legea 196/2018 (art. 50) prevede declarații scrise și semnate ale proprietarilor absenți. Funcția "
                "rămâne oprită până la verificarea juridică; până atunci, opinia absenților se consemnează doar "
                "consultativ, în procesul-verbal.")


def baza_majoritate(majoritate: str) -> str:
    """„prezenti”, „exprimate” sau „total”."""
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
        return "Majoritatea membrilor prezenți ai comitetului"
    baza = baza_majoritate(majoritate)
    if majoritate == "absoluta":
        return "Majoritatea tuturor proprietarilor"
    if majoritate == "doua_treimi":
        return "Două treimi din toți proprietarii"
    return "Majoritate simplă " + ("din voturile exprimate" if baza == "exprimate" else "din cei prezenți")
