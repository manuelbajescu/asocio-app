from django.contrib import admin

from .models import Verificare


@admin.register(Verificare)
class VerificareAdmin(admin.ModelAdmin):
    list_display = ("creata_la", "persoana", "scop", "obiect", "canal", "verificata_la", "nr_lant")
    list_filter = ("scop", "canal")
    search_fields = ("obiect", "descriere", "persoana__nume")
    exclude = ("cod_hash",)

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request):
        return False
