from django.urls import path

from . import views

urlpatterns = [
    path("probleme/", views.lista, name="probleme"),
    path("probleme/noua/", views.noua, name="problema_noua"),
    path("probleme/<int:pk>/captura/", views.captura, name="problema_captura"),
    path("probleme/<int:pk>/rezolvata/", views.rezolvata, name="problema_rezolvata"),
]
