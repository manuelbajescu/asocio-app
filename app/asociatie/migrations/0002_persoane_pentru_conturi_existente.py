"""Conturile create înainte de acest modul primesc o persoană în evidență, iar rolurile lor de conducere devin mandate."""
from django.db import migrations
from django.utils import timezone


def inainte(apps, schema_editor):
    user_model = apps.get_model("accounts", "User")
    persoana_model = apps.get_model("asociatie", "Persoana")
    mandat_model = apps.get_model("asociatie", "Mandat")
    for u in user_model.objects.all():
        if persoana_model.objects.filter(utilizator=u).exists():
            continue
        p = persoana_model.objects.create(prenume=u.first_name, nume=u.last_name, email=u.email or "",
                                    telefon=u.telefon or "", utilizator=u)
        if u.rol in ("presedinte", "comitet", "cenzor"):
            mandat_model.objects.create(persoana=p, rol=u.rol, data_inceput=timezone.localdate(),
                                  hotarare="Preluat din contul existent")


class Migration(migrations.Migration):
    dependencies = [
        ("asociatie", "0001_initial"),
        ("accounts", "0001_initial"),
    ]
    operations = [migrations.RunPython(inainte, migrations.RunPython.noop)]
