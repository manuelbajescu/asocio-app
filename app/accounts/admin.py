from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Invitatie, User


@admin.register(User)
class AsocioUserAdmin(UserAdmin):
    list_display = ("__str__", "email", "telefon", "rol", "is_active")
    fieldsets = UserAdmin.fieldsets + (("Asocio", {"fields": ("telefon", "rol")}),)


@admin.register(Invitatie)
class InvitatieAdmin(admin.ModelAdmin):
    list_display = ("apartament", "nume", "email", "telefon", "canal", "rol", "expira_la", "folosita_la")
    readonly_fields = ("token_hash", "creata_la", "folosita_la", "utilizator")
