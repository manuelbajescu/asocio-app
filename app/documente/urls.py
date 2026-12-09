from django.urls import path

from . import views

urlpatterns = [
    path("documente/", views.lista, name="documente"),
    path("documente/nou/", views.nou, name="document_nou_general"),
    path("documente/<int:pk>/", views.document, name="document"),
    path("documente/<int:pk>/editeaza/", views.editeaza, name="document_editeaza"),
    path("documente/<int:pk>/sterge/", views.sterge_ciorna, name="document_sterge_ciorna"),
    path("documente/<int:pk>/publica/", views.publica, name="document_publica"),
    path("documente/<int:pk>/versiune-noua/", views.versiune_noua, name="document_versiune_noua"),
    path("documente/<int:pk>/retrage/", views.retrage, name="document_retrage"),
    path("documente/<int:pk>/reamintire/", views.reamintire, name="document_reamintire"),
    path("documente/<int:pk>/confirma/", views.confirma, name="document_confirma"),
    path("documente/<int:pk>/v<int:numar>/fisier/", views.fisier, name="document_fisier"),
    path("documente/<int:pk>/borderou/", views.borderou, name="document_borderou"),
    path("documente/<int:pk>/borderou/semnat/", views.borderou_scan, name="document_borderou_scan"),
    path("documente/<int:pk>/informari/<int:inf_pk>/hartie/", views.hartie, name="document_hartie"),
    path("documente/<int:pk>/informari/<int:inf_pk>/dovada/", views.dovada, name="document_dovada"),
    path("d/<str:token>/", views.link, name="document_link"),
    path("d/<str:token>/fisier/", views.link_fisier, name="document_link_fisier"),
]
