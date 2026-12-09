from django.contrib import admin

from .models import AcordComunicare, Apartament, Asociatie, Eveniment, Mandat, Persoana, Proprietate, Scara

admin.site.register([Asociatie, Scara])


class ProprietateInline(admin.TabularInline):
    model = Proprietate
    extra = 0


@admin.register(Apartament)
class ApartamentAdmin(admin.ModelAdmin):
    list_display = ("numar", "scara", "etaj", "cota_parte")
    list_filter = ("scara",)
    inlines = [ProprietateInline]


@admin.register(Persoana)
class PersoanaAdmin(admin.ModelAdmin):
    list_display = ("nume_complet", "email", "telefon", "utilizator")
    search_fields = ("nume", "prenume", "email", "telefon")


@admin.register(Mandat)
class MandatAdmin(admin.ModelAdmin):
    list_display = ("persoana", "rol", "data_inceput", "data_sfarsit")


@admin.register(AcordComunicare)
class AcordAdmin(admin.ModelAdmin):
    list_display = ("persoana", "canal", "contact", "mod", "acordat_la", "retras_la")
    list_filter = ("canal", "mod")

    def has_delete_permission(self, request, obj=None):
        return False  # consents are withdrawn, not deleted


@admin.register(Eveniment)
class EvenimentAdmin(admin.ModelAdmin):
    list_display = ("cand", "utilizator", "actiune", "descriere")
    list_filter = ("actiune",)

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
