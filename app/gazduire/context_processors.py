from django.utils.functional import SimpleLazyObject

from asociatie.permisiuni import poate

from . import servicii


def _stare(user) -> dict:
    acord = servicii.curent()
    if acord is None:
        return {}
    return {"acord": acord, "ultima": servicii.ultima(),
            "asteapta": servicii.asteapta() if poate(user, "accepta_acordul_gazduirii") else ""}


def acord_gazduire(request):
    return {"acord_gazduire": SimpleLazyObject(lambda: _stare(getattr(request, "user", None)))}
