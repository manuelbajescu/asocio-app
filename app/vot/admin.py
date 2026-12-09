from django.contrib import admin

from .models import Vot, VotPunct


class VotInline(admin.TabularInline):
    model = Vot
    extra = 0
    can_delete = False
    readonly_fields = [f.name for f in Vot._meta.fields]


@admin.register(VotPunct)
class VotPunctAdmin(admin.ModelAdmin):
    list_display = ["__str__", "stare", "adoptat", "inchis_la"]
    readonly_fields = ["rezultat", "amprenta", "adoptat"]
    inlines = [VotInline]
