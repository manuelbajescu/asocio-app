from django.urls import path

from . import views

urlpatterns = [
    path("asistent/", views.asistent, name="asistent"),
    path("asistent/discutie/", views.discutie, name="asistent_discutie"),
    path("asistent/discutie/trimite/", views.discutie_trimite, name="asistent_trimite"),
    path("asistent/discutie/noua/", views.discutie_noua, name="asistent_discutie_noua"),
    path("asistent/discutie/reincearca/", views.discutie_reincearca, name="asistent_discutie_reincearca"),
    path("asistent/setari/", views.setari, name="asistent_setari"),
    path("asistent/setari/stare/", views.stare, name="asistent_stare"),
    path("asistent/setari/cheie/", views.cheie, name="asistent_cheie"),
    path("asistent/setari/cheie/sterge/", views.cheie_sterge, name="asistent_cheie_sterge"),
    path("asistent/nou/<slug:cod>/", views.cerere_noua, name="asistent_nou"),
    path("asistent/import/", views.lista_noua, name="asistent_import"),
    path("asistent/ciorne/<uuid:cod>/", views.ciorna, name="asistent_ciorna"),
    path("asistent/ciorne/<uuid:cod>/reincearca/", views.ciorna_reincearca, name="asistent_reincearca"),
    path("asistent/ciorne/<uuid:cod>/renunta/", views.ciorna_renunta, name="asistent_renunta"),
    path("asistent/poze/<int:pk>/", views.poza, name="asistent_poza"),
]
