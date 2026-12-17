from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("inrolare/<str:token>/", views.inrolare, name="inrolare"),
    path("autentificare/", views.Autentificare.as_view(), name="login"),
    path("parola-uitata/", views.parola_uitata, name="parola_uitata"),
    path("parola-uitata/trimis/", views.parola_uitata_trimis, name="parola_uitata_trimis"),
    path("parola-noua/<str:token>/", views.parola_noua, name="parola_noua"),
    path("iesire/", auth_views.LogoutView.as_view(), name="logout"),
]
