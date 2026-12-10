from django.urls import path

from . import views

urlpatterns = [
    path("consultari/", views.lista, name="consultari"),
    path("consultari/noua/", views.noua, name="consultare_noua"),
    path("consultari/<int:pk>/", views.consultare, name="consultare"),
    path("consultari/<int:pk>/editeaza/", views.editeaza, name="consultare_editeaza"),
    path("consultari/<int:pk>/sterge/", views.sterge, name="consultare_sterge"),
    path("consultari/<int:pk>/intrebari/noua/", views.intrebare_noua, name="consultare_intrebare_noua"),
    path("consultari/<int:pk>/intrebari/<int:ipk>/", views.intrebare_editeaza, name="consultare_intrebare"),
    path("consultari/<int:pk>/intrebari/<int:ipk>/sterge/", views.intrebare_sterge,
         name="consultare_intrebare_sterge"),
    path("consultari/<int:pk>/intrebari/<int:ipk>/muta/", views.intrebare_muta, name="consultare_intrebare_muta"),
    path("consultari/<int:pk>/deschide/", views.deschide, name="consultare_deschide"),
    path("consultari/<int:pk>/inchide/", views.inchide, name="consultare_inchide"),
    path("consultari/<int:pk>/reamintire/", views.reamintire, name="consultare_reamintire"),
    path("consultari/<int:pk>/rezultate.csv", views.export_csv, name="consultare_csv"),
    path("p/<str:token>/", views.link, name="consultare_link"),  # "p" for opinion: c/ is the meeting notice
]
