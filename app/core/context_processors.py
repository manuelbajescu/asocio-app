from django.conf import settings


def instance(request):
    return {
        "ASOCIO_NAME": settings.ASOCIO_NAME,
        "ASOCIO_SLUG": settings.ASOCIO_SLUG,
        "ASOCIO_DEMO": settings.ASOCIO_DEMO,
    }
