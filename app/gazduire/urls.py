from django.urls import path

from . import views

urlpatterns = [
    path("acord-date/", views.acord, name="acord_gazduire"),
    path("acord-date/acceptat/<int:pk>/", views.acceptat, name="acord_gazduire_acceptat"),
]
