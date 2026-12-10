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
    path("i18n/", include("django.conf.urls.i18n")),
    path("admin/", admin.site.urls),
]
