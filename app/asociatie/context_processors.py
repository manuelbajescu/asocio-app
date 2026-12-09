from django.utils.functional import SimpleLazyObject

from . import permisiuni
from .models import Apartament, Asociatie, Scara


def _sumar():
    a = Asociatie.curenta()
    return {"obj": a, "apartamente": Apartament.objects.count(), "scari": Scara.objects.count()}


def asociatie(request):
    user = getattr(request, "user", None)
    return {
        "asociatie": SimpleLazyObject(_sumar),
        "poate": SimpleLazyObject(lambda: {a: permisiuni.poate(user, a) for a in permisiuni.MATRICE}),
        "rol_principal": SimpleLazyObject(
            lambda: permisiuni.ETICHETE_ROL.get(permisiuni.rol_principal(user), "")),
        "persoana_mea": SimpleLazyObject(lambda: permisiuni.persoana(user)),
    }
