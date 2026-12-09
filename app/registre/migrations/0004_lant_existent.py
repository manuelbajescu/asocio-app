"""Pune în lanțul registrelor înscrierile făcute înainte de modulul de registre (PV-uri și hotărâri)."""
from django.db import migrations

from registre import lant

CAMPURI_PV = ["registru", "numar", "data", "obiect", "proces_verbal"]
CAMPURI_HOT = ["tip", "numar", "text", "rezultat_vot", "stare", "proces_verbal"]


def _inst(obj, campuri):
    return {c: lant.valoare(getattr(obj, obj._meta.get_field(c).attname)) for c in campuri}


def inainte(apps, schema_editor):
    operatie = apps.get_model("registre", "Operatie")
    inregistrare = apps.get_model("registre", "Inregistrare")
    hotarare = apps.get_model("sedinte", "Hotarare")
    if operatie.objects.exists():
        return
    nr, anterior = 0, ""

    def adauga(registru, obiect, continut, utilizator_id, la):
        nonlocal nr, anterior
        nr += 1
        la = la.replace(microsecond=0)
        h = lant.hash_operatie(nr, registru, obiect, "inscriere", continut, "", utilizator_id, la, anterior)
        operatie.objects.create(nr=nr, registru=registru, obiect=obiect, tip="inscriere", continut=continut,
                                motiv="", utilizator_id=utilizator_id, la=la, hash_anterior=anterior, hash=h)
        anterior = h

    for inr in inregistrare.objects.order_by("numar"):
        adauga("pv", f"inregistrare:{inr.pk}", _inst(inr, CAMPURI_PV), inr.inregistrat_de_id, inr.creata_la)
        if inr.proces_verbal_id:
            for h in hotarare.objects.filter(proces_verbal_id=inr.proces_verbal_id).order_by("pk"):
                adauga("hot", f"hotarare:{h.pk}", _inst(h, CAMPURI_HOT), inr.inregistrat_de_id, inr.creata_la)


class Migration(migrations.Migration):
    dependencies = [("registre", "0003_registre_complete"), ("sedinte", "0001_initial")]
    operations = [migrations.RunPython(inainte, migrations.RunPython.noop)]
