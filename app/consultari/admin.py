from django.contrib import admin

from .models import Consultare, Intrebare, Participant


class IntrebareInline(admin.TabularInline):
    model = Intrebare
    extra = 0


@admin.register(Consultare)
class ConsultareAdmin(admin.ModelAdmin):
    list_display = ["titlu", "stare", "anonima", "destinatari", "deschisa_la", "inchisa_la"]
    inlines = [IntrebareInline]


@admin.register(Participant)
class ParticipantAdmin(admin.ModelAdmin):
    list_display = ["persoana", "consultare", "raspuns_la", "prin_link"]
    list_filter = ["consultare"]
