"""The user guides: one PDF per role, built from docs/guides/ (see docs/guides/README.md)."""
from dataclasses import dataclass

from django.utils.functional import Promise
from django.utils.translation import gettext_lazy

from asociatie.permisiuni import CENZOR, COMITET, PRESEDINTE, PROPRIETAR


@dataclass(frozen=True)
class Ghid:
    rol: str
    titlu: Promise
    descriere: Promise

    @property
    def fisier(self) -> str:
        return f"core/ghiduri/ghid-{self.rol}.pdf"


GHIDURI = [
    Ghid(PRESEDINTE, gettext_lazy("Ghidul președintelui"),
         gettext_lazy("Asociația și proprietarii, convocarea și conducerea ședințelor, documentele, registrele, asistentul.")),
    Ghid(COMITET, gettext_lazy("Ghidul membrului în comitetul executiv"),
         gettext_lazy("Pregătirea ședințelor, check-in, vot, procesul-verbal, documentele și registrele.")),
    Ghid(CENZOR, gettext_lazy("Ghidul cenzorului"),
         gettext_lazy("Verificarea ședințelor, voturilor, documentelor, registrelor și a jurnalului de audit.")),
    Ghid(PROPRIETAR, gettext_lazy("Ghidul proprietarului"),
         gettext_lazy("Convocări, participare, vot cu cod, documente de confirmat, registre și profil.")),
]


def ghiduri_pentru(roluri: set) -> tuple[list, list]:
    """Split the guides into the user's own (in the order above) and the rest."""
    ale_mele = [g for g in GHIDURI if g.rol in roluri]
    return ale_mele, [g for g in GHIDURI if g.rol not in roluri]
