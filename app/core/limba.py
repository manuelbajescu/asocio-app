"""Interface language: Romanian (default) or English.

- A logged-in user sees the language chosen in their profile (`User.limba`);
  if they have not chosen one, the association's default (`Asociatie.limba_implicita`).
- Emails and SMS go out in the recipient's language, worked out the same way.
- Official documents (notice, attendance sheet, minutes, registers, printouts) stay in Romanian:
  they are documents of a Romanian association under Law 196/2018.
"""
from contextlib import contextmanager

from django.conf import settings
from django.utils import translation

CODURI = {cod for cod, _ in settings.LANGUAGES}


def valida(cod):
    return cod if cod in CODURI else None


def implicita():
    """The association's default language (for new users and for people without an account)."""
    from asociatie.models import Asociatie

    return valida(Asociatie.curenta().limba_implicita) or settings.LANGUAGE_CODE


def a_utilizatorului(user):
    if user is not None and getattr(user, "is_authenticated", False) and valida(getattr(user, "limba", "")):
        return user.limba
    return implicita()


def a_persoanei(persoana):
    """Language for messages sent to a person in the records (with or without an account)."""
    user = getattr(persoana, "utilizator", None) if persoana is not None else None
    if user is not None and valida(user.limba):
        return user.limba
    return implicita()


@contextmanager
def pentru_persoana(persoana):
    with translation.override(a_persoanei(persoana)):
        yield


def romana(view):
    """Decorator for views that render official documents: always in Romanian."""
    from functools import wraps

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        with translation.override(settings.LANGUAGE_CODE):
            response = view(request, *args, **kwargs)
            if hasattr(response, "render") and not getattr(response, "is_rendered", True):
                response.render()
            return response

    return wrapper


def pentru_vizitator(request, persoana):
    """Pages opened from a personal email / SMS link, without logging in: if the visitor hasn't picked a
    language (no cookie), show the page in the recipient's language, the same as the message."""
    if getattr(request.user, "is_authenticated", False) or request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME):
        return
    cod = a_persoanei(persoana)
    translation.activate(cod)
    request.LANGUAGE_CODE = cod
