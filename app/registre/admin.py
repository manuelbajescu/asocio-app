from django.contrib import admin

from .models import Corespondenta, EvenimentTehnic, Inregistrare, Operatie


class FaraStergere(admin.ModelAdmin):
    def has_delete_permission(self, request, obj=None):
        return False  # registrele nu se șterg

    def has_change_permission(self, request, obj=None):
        return False  # corecturile se fac din aplicație, cu istoric în lanț


@admin.register(Inregistrare)
class InregistrareAdmin(FaraStergere):
    list_display = ["registru", "numar", "data", "obiect"]
    list_filter = ["registru"]


@admin.register(EvenimentTehnic)
class EvenimentTehnicAdmin(FaraStergere):
    list_display = ["numar", "data", "categorie", "titlu", "stare"]
    readonly_fields = ["numar"]


@admin.register(Corespondenta)
class CorespondentaAdmin(FaraStergere):
    list_display = ["an", "numar", "directie", "data", "corespondent", "obiect"]
    readonly_fields = ["an", "numar"]


@admin.register(Operatie)
class OperatieAdmin(FaraStergere):
    """Lanțul se citește doar; nu se modifică din administrare."""
    list_display = ["nr", "registru", "obiect", "tip", "la", "utilizator"]
    list_filter = ["registru", "tip"]

    def has_add_permission(self, request):
        return False
