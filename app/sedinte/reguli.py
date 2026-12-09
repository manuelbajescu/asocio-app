"""Procedural rules used by the meetings module.

Every value here MUST BE CHECKED with a lawyer (spec 10: L1 notice, L2 quorum, L3 majorities).
The app uses them only to show warnings and indicative calculations; it never declares a meeting
or decision "legally valid".
"""
from decimal import Decimal
from django.utils.translation import gettext_lazy

# How many days before the meeting the notice should be published (warning, not blocking).
TERMEN_CONVOCARE_ZILE = {"ag_ordinara": 10, "ag_extraordinara": 10, "comitet": 0}

# Quorum: "half plus one" of apartments, or over 50% of the shares.
PRAG_COTA = Decimal("50")

NOTA_LEGALA = gettext_lazy("Calcul orientativ. Regulile de convocare, cvorum și majoritate se verifică cu juristul "
               "asociației (Legea nr. 196/2018 și statutul).")


def necesar_numar(total: int) -> int:
    return total // 2 + 1 if total else 0
