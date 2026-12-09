from django.urls import path

from . import views

urlpatterns = [
    path("sedinte/<int:pk>/vot/<int:punct_pk>/", views.punct, name="vot_punct"),
    path("sedinte/<int:pk>/vot/<int:punct_pk>/deschide/", views.deschide, name="vot_deschide"),
    path("sedinte/<int:pk>/vot/<int:punct_pk>/inchide/", views.inchide, name="vot_inchide"),
    path("sedinte/<int:pk>/vot/<int:punct_pk>/consemneaza/", views.consemneaza, name="vot_consemneaza"),
    path("sedinte/<int:pk>/vot/<int:punct_pk>/buletin/", views.buletin, name="vot_buletin"),
]
