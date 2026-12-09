from django.urls import path

from . import views

urlpatterns = [
    path("registre/", views.registre, name="registre"),
    path("registre/pv/<int:pk>/mentiune/", views.mentiune, name="registru_mentiune"),
    path("registre/hotarari/<int:pk>/stare/", views.stare_hotarare, name="hotarare_stare"),
    path("registre/cartea-tehnica/cladire/", views.cladire, name="cladire"),
    path("registre/cartea-tehnica/evenimente/nou/", views.eveniment_nou, name="eveniment_nou"),
    path("registre/cartea-tehnica/evenimente/<int:pk>/", views.eveniment, name="eveniment"),
    path("registre/cartea-tehnica/evenimente/<int:pk>/corecteaza/", views.eveniment_corecteaza,
         name="eveniment_corecteaza"),
    path("registre/cartea-tehnica/evenimente/<int:pk>/fisier/", views.eveniment_fisier, name="eveniment_fisier"),
    path("registre/cartea-tehnica/documente/nou/", views.document_tehnic_nou, name="document_tehnic_nou"),
    path("registre/cartea-tehnica/documente/<int:pk>/corecteaza/", views.document_tehnic_corecteaza,
         name="document_tehnic_corecteaza"),
    path("registre/cartea-tehnica/documente/<int:pk>/fisier/", views.document_tehnic_fisier,
         name="document_tehnic_fisier"),
    path("registre/corespondenta/nou/", views.corespondenta_noua, name="corespondenta_noua"),
    path("registre/corespondenta/<int:pk>/corecteaza/", views.corespondenta_corecteaza,
         name="corespondenta_corecteaza"),
    path("registre/corespondenta/<int:pk>/fisier/", views.corespondenta_fisier, name="corespondenta_fisier"),
    path("registre/cartea-de-imobil/", views.carte_imobil, name="carte_imobil"),
    path("registre/cartea-de-imobil/tipar/", views.carte_imobil_tipar, name="carte_imobil_tipar"),
    path("registre/cartea-de-imobil/<int:ap_pk>/inscrie/", views.inscriere_noua, name="inscriere_noua"),
    path("registre/cartea-de-imobil/inscrieri/<int:pk>/corecteaza/", views.inscriere_corecteaza,
         name="inscriere_corecteaza"),
    path("registre/cartea-de-imobil/inscrieri/<int:pk>/plecare/", views.inscriere_plecare, name="inscriere_plecare"),
    path("registre/<str:r>/tipar/", views.tipar, name="registru_tipar"),
]
