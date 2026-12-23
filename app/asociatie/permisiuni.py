"""A user's effective roles and the permission matrix (spec 4.3).

Board roles come from the person's active mandates; "owner" comes
from active ownerships. The matrix is a dictionary, so it can become
configurable per association later.
"""
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.utils.translation import gettext_lazy

PRESEDINTE, COMITET, CENZOR, PROPRIETAR = "presedinte", "comitet", "cenzor", "proprietar"
CONDUCERE = {PRESEDINTE, COMITET, CENZOR}

MATRICE = {
    # Association
    "vede_asociatia": {PRESEDINTE, COMITET, CENZOR, PROPRIETAR},
    "editeaza_asociatia": {PRESEDINTE},
    "accepta_acordul_gazduirii": {PRESEDINTE},  # the data processing agreement with the host
    # Apartments, owners and roles
    "vede_apartamente": {PRESEDINTE, COMITET, CENZOR},
    "vede_contacte": {PRESEDINTE},
    "gestioneaza_proprietari": {PRESEDINTE},
    "trimite_invitatii": {PRESEDINTE},
    "vede_roluri": {PRESEDINTE, COMITET, CENZOR, PROPRIETAR},
    "gestioneaza_roluri": {PRESEDINTE},
    # Consent to electronic communication (6.2)
    "vede_acorduri": {PRESEDINTE, COMITET, CENZOR},
    "inregistreaza_acord_hartie": {PRESEDINTE},
    "da_acord_propriu": {PROPRIETAR, PRESEDINTE, COMITET, CENZOR},
    # Audit log
    "vede_jurnal": {PRESEDINTE, COMITET, CENZOR},
    # Monthly log of messages sent (email, SMS), the basis of the communication cost
    "vede_mesaje": {PRESEDINTE},
    # Meetings (spec 4.3, 6)
    "vede_sedinte": {PRESEDINTE, COMITET, CENZOR, PROPRIETAR},
    "vede_sedinte_comitet": {PRESEDINTE, COMITET, CENZOR},
    "creeaza_sedinta_ag": {PRESEDINTE, COMITET},  # the committee prepares (proposes); the president convenes
    "convoaca_ag": {PRESEDINTE},
    "gestioneaza_sedinta_comitet": {PRESEDINTE, COMITET},
    "editeaza_ordinea_de_zi": {PRESEDINTE, COMITET},
    "propune_punct": {PROPRIETAR},
    "inregistreaza_prezenta": {PRESEDINTE, COMITET},
    "redacteaza_pv": {PRESEDINTE, COMITET},
    "observatii_pv": {CENZOR},
    "publica_pv": {PRESEDINTE},
    # Registers (spec 7): owners see only the public extracts (general assembly minutes)
    "vede_registre": {PRESEDINTE, COMITET, CENZOR, PROPRIETAR},
    "vede_registre_complete": {PRESEDINTE, COMITET, CENZOR},
    "vede_evidente": {PRESEDINTE, COMITET, CENZOR},  # internal records: owners, mandates, proxies, correspondence
    "inregistreaza_registre": {PRESEDINTE, COMITET},  # technical book log, correspondence
    "corecteaza_registre": {PRESEDINTE},  # corrections with history, notes, decision status
    # Residents' book (spec 7.1): president only; the owner sees their apartment's page (checked separately)
    "gestioneaza_carte_imobil": {PRESEDINTE},
    # Documents and acknowledgement (spec 4.3, 5.C)
    "vede_documente": {PRESEDINTE, COMITET, CENZOR, PROPRIETAR},
    "vede_documente_toate": {PRESEDINTE, COMITET, CENZOR},  # drafts, internal documents, proof of information
    "publica_documente": {PRESEDINTE, COMITET},
    "inregistreaza_borderou": {PRESEDINTE, COMITET},
    # Consultations: non-binding polls of the owners' opinion (spec 5.B)
    "vede_consultari": {PRESEDINTE, COMITET, CENZOR, PROPRIETAR},
    "vede_consultari_toate": {PRESEDINTE, COMITET, CENZOR},  # drafts, participation, named answers
    "gestioneaza_consultari": {PRESEDINTE, COMITET},
    # Problem reports about the building; anyone can report, and sees their own reports
    "rezolva_sesizari": {PRESEDINTE},
    # The assistant that prepares drafts: settings and API key; asking for drafts and saving them
    "configureaza_asistent": {PRESEDINTE},
    "foloseste_asistent": {PRESEDINTE},
}

ETICHETE_ROL = {
    PRESEDINTE: gettext_lazy("Președinte"),
    COMITET: gettext_lazy("Comitet executiv"),
    CENZOR: gettext_lazy("Cenzor"),
    PROPRIETAR: gettext_lazy("Proprietar"),
}


def persoana(user):
    if not getattr(user, "is_authenticated", False):
        return None
    try:
        return user.persoana
    except Exception:  # noqa: BLE001 - RelatedObjectDoesNotExist
        return None


def roluri(user) -> set:
    if not getattr(user, "is_authenticated", False):
        return set()
    cached = getattr(user, "_asocio_roluri", None)
    if cached is not None:
        return cached
    rez = set()
    if user.is_superuser:
        rez.add(PRESEDINTE)
    p = persoana(user)
    if p is not None:
        rez.update(p.mandate_active().values_list("rol", flat=True))
        if p.proprietati_active().exists():
            rez.add(PROPRIETAR)
    elif user.rol:
        rez.add(user.rol)  # old account, with no linked person
    user._asocio_roluri = rez
    return rez


def poate(user, actiune) -> bool:
    return bool(roluri(user) & MATRICE[actiune])


def rol_principal(user) -> str:
    r = roluri(user)
    for rol in (PRESEDINTE, COMITET, CENZOR, PROPRIETAR):
        if rol in r:
            return rol
    return ""


def cere(actiune):
    """View decorator: authentication + the permission from the matrix."""
    def deco(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not poate(request.user, actiune):
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return wrapper
    return deco


def sincronizeaza_rol(user):
    """Keep `User.rol` (the displayed role) in sync with active mandates."""
    if user is None:
        return
    if hasattr(user, "_asocio_roluri"):
        del user._asocio_roluri
    nou = rol_principal(user) or PROPRIETAR
    if user.rol != nou:
        user.rol = nou
        user.save(update_fields=["rol"])
