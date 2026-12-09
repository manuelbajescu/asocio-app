"""Rolurile efective ale unui utilizator și matricea de permisiuni (INIT 4.3).

Rolurile de conducere vin din mandatele active ale persoanei; „proprietar” vine
din proprietățile active. Matricea e un dicționar, ca să poată deveni
configurabilă per asociație mai târziu.
"""
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

PRESEDINTE, COMITET, CENZOR, PROPRIETAR = "presedinte", "comitet", "cenzor", "proprietar"
CONDUCERE = {PRESEDINTE, COMITET, CENZOR}

MATRICE = {
    # Asociația
    "vede_asociatia": {PRESEDINTE, COMITET, CENZOR, PROPRIETAR},
    "editeaza_asociatia": {PRESEDINTE},
    # Apartamente, proprietari și roluri
    "vede_apartamente": {PRESEDINTE, COMITET, CENZOR},
    "vede_contacte": {PRESEDINTE},
    "gestioneaza_proprietari": {PRESEDINTE},
    "trimite_invitatii": {PRESEDINTE},
    "vede_roluri": {PRESEDINTE, COMITET, CENZOR, PROPRIETAR},
    "gestioneaza_roluri": {PRESEDINTE},
    # Acordul pentru comunicare electronică (6.2)
    "vede_acorduri": {PRESEDINTE, COMITET, CENZOR},
    "inregistreaza_acord_hartie": {PRESEDINTE},
    "da_acord_propriu": {PROPRIETAR, PRESEDINTE, COMITET, CENZOR},
    # Jurnal de audit
    "vede_jurnal": {PRESEDINTE, COMITET, CENZOR},
    # Evidența lunară a mesajelor trimise (e-mail, SMS), baza costului de comunicare
    "vede_mesaje": {PRESEDINTE},
    # Ședințe (INIT 4.3, 6)
    "vede_sedinte": {PRESEDINTE, COMITET, CENZOR, PROPRIETAR},
    "vede_sedinte_comitet": {PRESEDINTE, COMITET, CENZOR},
    "creeaza_sedinta_ag": {PRESEDINTE, COMITET},  # comitetul pregătește (propune); convoacă președintele
    "convoaca_ag": {PRESEDINTE},
    "gestioneaza_sedinta_comitet": {PRESEDINTE, COMITET},
    "editeaza_ordinea_de_zi": {PRESEDINTE, COMITET},
    "propune_punct": {PROPRIETAR},
    "inregistreaza_prezenta": {PRESEDINTE, COMITET},
    "redacteaza_pv": {PRESEDINTE, COMITET},
    "observatii_pv": {CENZOR},
    "publica_pv": {PRESEDINTE},
    # Registre (INIT 7): proprietarii văd doar extrasele publice (PV-urile AG)
    "vede_registre": {PRESEDINTE, COMITET, CENZOR, PROPRIETAR},
    "vede_registre_complete": {PRESEDINTE, COMITET, CENZOR},
    "vede_evidente": {PRESEDINTE, COMITET, CENZOR},  # evidențe interne: proprietari, mandate, împuterniciri, corespondență
    "inregistreaza_registre": {PRESEDINTE, COMITET},  # jurnalul cărții tehnice, corespondența
    "corecteaza_registre": {PRESEDINTE},  # corecturi cu istoric, mențiuni, starea hotărârilor
    # Cartea de imobil (INIT 7.1): doar președintele; proprietarul își vede pagina apartamentului (verificat separat)
    "gestioneaza_carte_imobil": {PRESEDINTE},
    # Documente și luare la cunoștință (INIT 4.3, 5.C)
    "vede_documente": {PRESEDINTE, COMITET, CENZOR, PROPRIETAR},
    "vede_documente_toate": {PRESEDINTE, COMITET, CENZOR},  # ciorne, documente interne, dovezile informării
    "publica_documente": {PRESEDINTE, COMITET},
    "inregistreaza_borderou": {PRESEDINTE, COMITET},
}

ETICHETE_ROL = {
    PRESEDINTE: "Președinte",
    COMITET: "Comitet executiv",
    CENZOR: "Cenzor",
    PROPRIETAR: "Proprietar",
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
        rez.add(user.rol)  # cont vechi, fără persoană asociată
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
    """Decorator de view: autentificare + permisiunea din matrice."""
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
    """Ține `User.rol` (rolul afișat) la zi cu mandatele active."""
    if user is None:
        return
    if hasattr(user, "_asocio_roluri"):
        del user._asocio_roluri
    nou = rol_principal(user) or PROPRIETAR
    if user.rol != nou:
        user.rol = nou
        user.save(update_fields=["rol"])
