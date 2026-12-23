from django.utils.functional import SimpleLazyObject

from . import permisiuni
from .models import Apartament, Asociatie, Scara


def _sumar():
    a = Asociatie.curenta()
    return {"obj": a, "apartamente": Apartament.objects.count(), "scari": Scara.objects.count()}


def _asistent(user):
    from asistent import servicii

    if not (servicii.disponibil() and permisiuni.poate(user, "foloseste_asistent")):
        return ""
    return "activ" if servicii.activ() else "oprit"


def asociatie(request):
    user = getattr(request, "user", None)
    return {
        "asociatie": SimpleLazyObject(_sumar),
        "poate": SimpleLazyObject(lambda: {a: permisiuni.poate(user, a) for a in permisiuni.MATRICE}),
        "rol_principal": SimpleLazyObject(
            lambda: permisiuni.ETICHETE_ROL.get(permisiuni.rol_principal(user), "")),
        # The assistant's links: "" (not for this user or this server), "oprit" or "activ".
        "asistent_stare": SimpleLazyObject(lambda: _asistent(user)),
        "persoana_mea": SimpleLazyObject(lambda: permisiuni.persoana(user)),
    }
