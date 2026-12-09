"""Register chain verification and access rules for the residents' book."""
from django.apps import apps

from asociatie.models import Apartament, Proprietate
from asociatie.permisiuni import PRESEDINTE, persoana, roluri

from .models import Operatie
from django.utils.translation import gettext as _

# model_name from `obiect` → (app, model)
MODELE = {
    "inregistrare": ("registre", "Inregistrare"),
    "datecladire": ("registre", "DateCladire"),
    "documenttehnic": ("registre", "DocumentTehnic"),
    "evenimenttehnic": ("registre", "EvenimentTehnic"),
    "inscriereimobil": ("registre", "InscriereImobil"),
    "corespondenta": ("registre", "Corespondenta"),
    "hotarare": ("sedinte", "Hotarare"),
}


def _instantaneu(obj, campuri):
    from . import lant
    return {c: lant.valoare(getattr(obj, obj._meta.get_field(c).attname)) for c in campuri}


def _verifica_operatie(op, nr_asteptat, anterior, stari, probleme):
    if op.nr != nr_asteptat:
        probleme.append(_("Operația nr. {nr} lipsește din lanț (urmează nr. {urmator}).").format(nr=nr_asteptat, urmator=op.nr))
    if op.hash_anterior != anterior:
        probleme.append(_("Operația nr. {nr}: legătura cu operația anterioară e ruptă.").format(nr=op.nr))
    if op.calculeaza_hash() != op.hash:
        probleme.append(_("Operația nr. {nr}: conținutul a fost modificat după înregistrare.").format(nr=op.nr))
    stare = stari.setdefault(op.obiect, {})
    if op.tip == Operatie.Tip.INSCRIERE:
        stare.update(op.continut)
    elif op.tip != Operatie.Tip.MENTIUNE:
        for camp, v in op.continut.get("inainte", {}).items():
            if camp in stare and stare[camp] != v:
                probleme.append(_("Operația nr. {nr}: valoarea veche a câmpului „{camp}” nu corespunde.").format(nr=op.nr, camp=camp))
        stare.update(op.continut.get("dupa", {}))


def _verifica_inscrierea(obiect, stare, probleme):
    from .models import CAMPURI_HOTARARE
    nume, _sep, pk = obiect.partition(":")
    if nume not in MODELE:
        return
    model = apps.get_model(*MODELE[nume])
    obj = model.objects.filter(pk=pk).first()
    if obj is None:
        probleme.append(_("Înscrierea {obiect} a fost ștearsă.").format(obiect=obiect))
        return
    campuri = CAMPURI_HOTARARE if nume == "hotarare" else model.CAMPURI
    for camp, v in _instantaneu(obj, [c for c in campuri if c in stare]).items():
        if stare[camp] != v:
            probleme.append(_("Înscrierea {obiect}: câmpul „{camp}” a fost modificat fără corectură.").format(obiect=obiect, camp=camp))


def verifica() -> tuple[int, list[str]]:
    """Check the hash chain and that each entry's current state is what the operations produce.

    Returns (number of operations, list of problems).
    """
    probleme, anterior, stari = [], "", {}
    ops = list(Operatie.objects.order_by("nr"))
    for i, op in enumerate(ops, 1):
        _verifica_operatie(op, i, anterior, stari, probleme)
        anterior = op.hash
    for obiect, stare in stari.items():
        _verifica_inscrierea(obiect, stare, probleme)
    return len(ops), probleme


# --- Residents' book ------------------------------------------------------------------

def e_presedinte(user):
    return PRESEDINTE in roluri(user)


def apartamente_proprii(user):
    p = persoana(user)
    if p is None:
        return Apartament.objects.none()
    return Apartament.objects.filter(
        pk__in=Proprietate.objects.filter(Proprietate.Q_ACTIVA, persoana=p).values("apartament")).select_related("scara")


def apartamente_vizibile(user):
    """The residents' book pages the user may see."""
    if e_presedinte(user):
        return Apartament.objects.select_related("scara").all()
    return apartamente_proprii(user)


def vede_cartea_de_imobil(user):
    return apartamente_vizibile(user).exists()


def _afiseaza(field, v):
    from datetime import date
    if v in (None, ""):
        return "—"
    if field is None:
        return str(v)
    if field.choices:
        return dict(field.choices).get(v, v)
    if field.is_relation:
        obj = field.related_model.objects.filter(pk=v).first()
        return getattr(obj, "denumire", None) or str(obj) if obj else f"#{v}"
    if field.get_internal_type() == "DateField":
        try:
            return date.fromisoformat(v).strftime("%d.%m.%Y")
        except ValueError:
            return v
    if field.get_internal_type() == "FileField":
        return str(v).rsplit("/", 1)[-1]
    return str(v)


def schimbari(op):
    """[(label, old value, new value)] for displaying a correction."""
    nume = op.obiect.partition(":")[0]
    model = apps.get_model(*MODELE[nume]) if nume in MODELE else None
    rez = []
    inainte, dupa = op.continut.get("inainte", {}), op.continut.get("dupa", {})
    for camp in dupa:
        try:
            field = model._meta.get_field(camp) if model else None
        except Exception:  # noqa: BLE001 - FieldDoesNotExist
            field = None
        eticheta = str(field.verbose_name) if field else camp
        rez.append((eticheta, _afiseaza(field, inainte.get(camp)), _afiseaza(field, dupa.get(camp))))
    return rez
