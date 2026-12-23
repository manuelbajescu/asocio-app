"""The data processing agreement (GDPR art. 28) between the association and whoever hosts the app.

The text belongs to the server, not to this repository: `HOSTING_AGREEMENT_FILE` points to an HTML file with a small
header (`versiune`, `data`). Without it, or while it still has blanks to fill in, nothing is shown or asked.
"""
import hashlib
import logging
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from django.db import transaction

from asociatie.audit import ip_client, jurnal
from asociatie.models import Asociatie
from asociatie.permisiuni import persoana

from .models import Acceptare

log = logging.getLogger(__name__)
DE_COMPLETAT = "[de completat"


@dataclass(frozen=True)
class Acord:
    versiune: str
    data: date
    html: str
    amprenta: str


def citeste(continut: str) -> Acord:
    """Raises ValueError when the header is missing or incomplete."""
    _gol, antet, html = continut.split("---\n", 2)
    camp = {}
    for rand in antet.splitlines():
        cheie, _sep, valoare = rand.partition(":")
        camp[cheie.strip()] = valoare.strip().strip("\"'")
    versiune, html = camp.get("versiune", ""), html.strip()
    if not versiune or len(versiune) > 20 or not html:
        raise ValueError("version or text missing")
    return Acord(versiune, date.fromisoformat(camp.get("data", "")), html, hashlib.sha256(html.encode()).hexdigest())


@lru_cache(maxsize=2)
def _din_fisier(cale: str, _modificat: int) -> Acord | None:
    try:
        acord = citeste(Path(cale).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        log.error("The hosting agreement can't be read: %s", exc)
        return None
    if DE_COMPLETAT in acord.html:
        log.warning("The hosting agreement still has blanks to fill in; it is not shown.")
        return None
    return acord


def curent() -> Acord | None:
    """The agreement in force on this server. Read again when the file changes, without a restart."""
    cale = settings.HOSTING_AGREEMENT_FILE
    if not cale:
        return None
    try:
        modificat = Path(cale).stat().st_mtime_ns
    except OSError:
        modificat = 0
    return _din_fisier(cale, modificat)


def ultima() -> Acceptare | None:
    return Acceptare.objects.first()


def asteapta() -> str:
    """What the president still has to do: "prima" (nothing accepted yet), "noua" (a newer version) or ""."""
    acord = curent()
    if acord is None or settings.ASOCIO_DEMO or Acceptare.objects.filter(versiune=acord.versiune).exists():
        return ""
    return "noua" if Acceptare.objects.exists() else "prima"


def accepta(request, acord: Acord) -> Acceptare:
    a = Asociatie.curenta()
    p = persoana(request.user)
    with transaction.atomic():
        rand, creat = Acceptare.objects.get_or_create(versiune=acord.versiune, defaults={
            "data_versiunii": acord.data, "text": acord.html, "amprenta": acord.amprenta,
            "asociatia": {"denumire": a.denumire, "cif": a.cif, "nr_inregistrare": a.nr_inregistrare,
                          "adresa": a.adresa, "localitate": a.localitate, "judet": a.judet},
            "acceptat_de": request.user, "nume": (p and p.nume_complet) or str(request.user),
            "ip": ip_client(request)})
        if creat:
            jurnal(request, "acord_gazduire", f"A acceptat, în numele asociației, acordul de prelucrare a datelor, "
                                             f"versiunea {acord.versiune} (amprenta {acord.amprenta[:16]}…)")
    return rand
