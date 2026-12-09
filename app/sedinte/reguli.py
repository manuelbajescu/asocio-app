"""Regulile de procedură folosite de modulul de ședințe.

Toate valorile de aici sunt DE VERIFICAT cu un jurist (INIT 10: L1 convocare, L2 cvorum, L3 majorități).
Aplicația le folosește doar ca să afișeze avertizări și calcule orientative; nu declară nicio ședință
sau hotărâre „valabilă juridic”.
"""
from decimal import Decimal

# Câte zile înainte de ședință ar trebui publicată convocarea (avertizare, nu blocare).
TERMEN_CONVOCARE_ZILE = {"ag_ordinara": 10, "ag_extraordinara": 10, "comitet": 0}

# Cvorum: „jumătate plus unu” din apartamente, respectiv peste 50% din cotele-părți.
PRAG_COTA = Decimal("50")

NOTA_LEGALA = ("Calcul orientativ. Regulile de convocare, cvorum și majoritate se verifică cu juristul "
               "asociației (Legea nr. 196/2018 și statutul).")


def necesar_numar(total: int) -> int:
    return total // 2 + 1 if total else 0
