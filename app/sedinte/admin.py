from django.contrib import admin

from .models import ConvocareElectronica, DocumentSedinta, Hotarare, Participant, ProcesVerbal, PunctOrdineZi, Sedinta


class PunctInline(admin.TabularInline):
    model = PunctOrdineZi
    extra = 0


@admin.register(Sedinta)
class SedintaAdmin(admin.ModelAdmin):
    list_display = ["__str__", "stare", "convocata_la"]
    list_filter = ["tip", "stare"]
    inlines = [PunctInline]


admin.site.register([DocumentSedinta, Participant, ConvocareElectronica, ProcesVerbal, Hotarare])
