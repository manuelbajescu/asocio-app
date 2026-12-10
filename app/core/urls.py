from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("ghid/", views.ghid, name="ghid"),
    path("healthz", views.healthz, name="healthz"),
]
