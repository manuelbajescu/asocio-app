"""What the assistant can prepare. Each task says what the model is asked, turns its answer into a draft and saves the
draft, once reviewed, through the app's own operations. A new task = a class here and, if it isn't a form, a review page.
"""
from django.utils.translation import gettext_lazy

from .date import ActualizareDate
from .formulare import ConsultareNoua, CorespondentaNoua, DocumentNou, EvenimentNou, SedintaNoua
from .lista import ImportProprietari
from .pv import DecizieNoua, ProcesVerbalNou

SARCINI = {s.cod: s for s in (
    SedintaNoua(), ProcesVerbalNou(), DecizieNoua(), DocumentNou(), ConsultareNoua(), ActualizareDate(),
    ImportProprietari(), CorespondentaNoua(), EvenimentNou())}
RASPUNS = "raspuns"


def titlu(cod: str):
    if cod in SARCINI:
        return SARCINI[cod].titlu
    return gettext_lazy("Răspuns") if cod == RASPUNS else gettext_lazy("Cerere")
