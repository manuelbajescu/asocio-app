from django.conf import settings
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("", include("core.urls")),
    path("", include("accounts.urls")),
    path("", include("asociatie.urls")),
    path("", include("sedinte.urls")),
    path("", include("registre.urls")),
    path("", include("documente.urls")),
    path("", include("vot.urls")),
    path("", include("consultari.urls")),
    path("", include("probleme.urls")),
    path("", include("asistent.urls")),
    path("", include("gazduire.urls")),
    path("i18n/", include("django.conf.urls.i18n")),
]
if settings.DJANGO_ADMIN_ENABLED:
    urlpatterns.append(path("admin/", admin.site.urls))
