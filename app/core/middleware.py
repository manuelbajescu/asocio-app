from django.conf import settings
from django.utils import translation

from . import limba


class LimbaUtilizator:
    """After authentication: a logged-in user sees the language from their profile.

    LocaleMiddleware has already chosen a language from the cookie or the browser; for a
    logged-in user the profile wins. The cookie is kept in sync, so the login page
    after logging out stays in the same language.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        cod = None
        if request.user.is_authenticated:
            cod = limba.a_utilizatorului(request.user)
            translation.activate(cod)
            request.LANGUAGE_CODE = cod
        response = self.get_response(request)
        if cod and request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME) != cod:
            response.set_cookie(
                settings.LANGUAGE_COOKIE_NAME, cod, max_age=settings.LANGUAGE_COOKIE_AGE,
                samesite=settings.LANGUAGE_COOKIE_SAMESITE, secure=settings.SESSION_COOKIE_SECURE, httponly=True,
            )
        return response


class AntetSecuritate:
    """Content-Security-Policy and Permissions-Policy on every response (HSTS comes from SecurityMiddleware)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if settings.CONTENT_SECURITY_POLICY:
            response.headers.setdefault("Content-Security-Policy", settings.CONTENT_SECURITY_POLICY)
        response.headers.setdefault("Permissions-Policy", settings.PERMISSIONS_POLICY)
        return response
