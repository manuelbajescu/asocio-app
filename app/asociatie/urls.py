from django.contrib.auth import views as auth_views
from django.urls import path

from . import mesaje, views

urlpatterns = [
    path("asociatie/", views.asociatie, name="asociatie"),
    path("asociatie/editeaza/", views.asociatie_editeaza, name="asociatie_editeaza"),
    path("apartamente/", views.apartamente, name="apartamente"),
    path("apartamente/nou/", views.apartament_form, name="apartament_nou"),
    path("apartamente/import/", views.importa, name="import"),
    path("apartamente/import/model.csv", views.import_model, name="import_model"),
    path("apartamente/<int:pk>/", views.apartament, name="apartament"),
    path("apartamente/<int:pk>/editeaza/", views.apartament_form, name="apartament_editeaza"),
    path("apartamente/<int:pk>/proprietar/", views.proprietar_adauga, name="proprietar_adauga"),
    path("proprietati/<int:pk>/incheie/", views.proprietate_incheie, name="proprietate_incheie"),
    path("persoane/<int:pk>/", views.persoana, name="persoana"),
    path("persoane/<int:pk>/editeaza/", views.persoana_editeaza, name="persoana_editeaza"),
    path("persoane/<int:pk>/invita/", views.persoana_invita, name="persoana_invita"),
    path("persoane/<int:pk>/reseteaza-parola/", views.persoana_reseteaza_parola, name="persoana_reseteaza_parola"),
    path("persoane/<int:pk>/acord-hartie/", views.acord_hartie, name="acord_hartie"),
    path("invitatii/trimite/", views.invitatii_grup, name="invitatii_grup"),
    path("acorduri/", views.acorduri, name="acorduri"),
    path("acorduri/text/", views.acord_text, name="acord_text"),
    path("acorduri/<int:pk>/document/", views.acord_document, name="acord_document"),
    path("acorduri/<int:pk>/retrage/", views.acord_retrage_scris, name="acord_retrage_scris"),
    path("roluri/", views.roluri, name="roluri"),
    path("roluri/<int:pk>/editeaza/", views.mandat_editeaza, name="mandat_editeaza"),
    path("roluri/<int:pk>/incheie/", views.mandat_incheie, name="mandat_incheie"),
    path("jurnal/", views.jurnal_audit, name="jurnal"),
    path("mesaje/", mesaje.mesaje, name="mesaje"),
    path("mesaje/export.csv", mesaje.mesaje_csv, name="mesaje_csv"),
    path("profil/", views.profil, name="profil"),
    path("profil/date/", views.profil_date, name="profil_date"),
    path("profil/limba/", views.profil_limba, name="profil_limba"),
    path("profil/acord/<str:canal>/", views.profil_acord, name="profil_acord"),
    path("profil/acord/<str:canal>/confirma/", views.profil_acord_confirma, name="profil_acord_confirma"),
    path("profil/acord/<str:canal>/retrage/", views.profil_acord_retrage, name="profil_acord_retrage"),
    path("profil/parola/", auth_views.PasswordChangeView.as_view(
        template_name="asociatie/parola.html", success_url="/profil/?parola=ok",
        extra_context={"nav": "profil"}), name="parola"),
]
