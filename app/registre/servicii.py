"""Verificarea lanțului registrelor și regulile de acces la cartea de imobil."""
from django.apps import apps

from asociatie.models import Apartament, Proprietate
from asociatie.permisiuni import PRESEDINTE, persoana, roluri

from .models import Operatie

# model_name din `obiect` → (aplicația, modelul)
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
        probleme.append(f"Operația nr. {nr_asteptat} lipsește din lanț (urmează nr. {op.nr}).")
    if op.hash_anterior != anterior:
        probleme.append(f"Operația nr. {op.nr}: legătura cu operația anterioară e ruptă.")
    if op.calculeaza_hash() != op.hash:
        probleme.append(f"Operația nr. {op.nr}: conținutul a fost modificat după înregistrare.")
    stare = stari.setdefault(op.obiect, {})
    if op.tip == Operatie.Tip.INSCRIERE:
        stare.update(op.continut)
    elif op.tip != Operatie.Tip.MENTIUNE:
        for camp, v in op.continut.get("inainte", {}).items():
            if camp in stare and stare[camp] != v:
                probleme.append(f"Operația nr. {op.nr}: valoarea veche a câmpului „{camp}” nu corespunde.")
        stare.update(op.continut.get("dupa", {}))


def _verifica_inscrierea(obiect, stare, probleme):
    from .models import CAMPURI_HOTARARE
    nume, _, pk = obiect.partition(":")
    if nume not in MODELE:
        return
    model = apps.get_model(*MODELE[nume])
    obj = model.objects.filter(pk=pk).first()
    if obj is None:
        probleme.append(f"Înscrierea {obiect} a fost ștearsă.")
        return
    campuri = CAMPURI_HOTARARE if nume == "hotarare" else model.CAMPURI
    for camp, v in _instantaneu(obj, [c for c in campuri if c in stare]).items():
        if stare[camp] != v:
            probleme.append(f"Înscrierea {obiect}: câmpul „{camp}” a fost modificat fără corectură.")


def verifica() -> tuple[int, list[str]]:
    """Verifică lanțul de hash-uri și că starea curentă a fiecărei înscrieri e cea rezultată din operații.

    Întoarce (numărul de operații, lista problemelor).
    """
    probleme, anterior, stari = [], "", {}
    ops = list(Operatie.objects.order_by("nr"))
    for i, op in enumerate(ops, 1):
        _verifica_operatie(op, i, anterior, stari, probleme)
        anterior = op.hash
    for obiect, stare in stari.items():
        _verifica_inscrierea(obiect, stare, probleme)
    return len(ops), probleme


# --- Cartea de imobil ------------------------------------------------------------------

def e_presedinte(user):
    return PRESEDINTE in roluri(user)


def apartamente_proprii(user):
    p = persoana(user)
    if p is None:
        return Apartament.objects.none()
    return Apartament.objects.filter(
        pk__in=Proprietate.objects.filter(Proprietate.Q_ACTIVA, persoana=p).values("apartament")).select_related("scara")


def apartamente_vizibile(user):
    """Paginile din cartea de imobil pe care le poate vedea utilizatorul."""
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
    """[(etichetă, valoarea veche, valoarea nouă)] pentru afișarea unei corecturi."""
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
