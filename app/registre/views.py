"""Registrele asociației (INIT 7): o pagină cu lista registrelor și conținutul celui ales,
paginile de înscriere și corectură, cartea de imobil și exporturile pentru tipar / PDF."""
import mimetypes

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods

from asociatie.audit import jurnal
from asociatie.models import Apartament, Asociatie, Mandat, Proprietate
from asociatie.permisiuni import cere, poate
from sedinte import cvorum
from sedinte.models import Hotarare, Participant

from . import servicii
from .forms import (CorespondentaForm, DateCladireForm, DocumentTehnicForm, EvenimentForm, InscriereForm,
                    MentiuneForm, PlecareForm, StareHotarareForm)
from .models import (Corespondenta, DateCladire, DocumentTehnic, EvenimentTehnic, InscriereImobil, Inregistrare,
                     Operatie, ref_hotarare)

TPL_FORM = "registre/form.html"
GET_POST = ["GET", "POST"]

INTERNA = "evidență internă"

# cod → (denumire, subtitlu, temei / natură, cine vede: "toti" | "conducere" | "imobil")
REGISTRE = {
    "pv": ("Registrul unic de procese-verbale", "adunarea generală și comitetul executiv", "art. 49 alin. (5)", "toti"),
    "hot": ("Hotărâri AG și decizii ale comitetului", "index generat din registrul unic", "art. 49, art. 55", "toti"),
    "teh": ("Cartea tehnică a construcției", "cu jurnalul evenimentelor", "art. 57 lit. j)", "toti"),
    "imob": ("Cartea de imobil", "locatarii, o pagină pe apartament", "art. 57 lit. i)", "imobil"),
    "prop": ("Evidența proprietarilor", "apartamente și cote-părți indivize", INTERNA, "conducere"),
    "mand": ("Evidența mandatelor", "președinte, comitet, cenzor", INTERNA, "toti"),
    "imp": ("Evidența împuternicirilor", "reprezentanți la adunări", INTERNA, "conducere"),
    "cor": ("Evidența corespondenței", "intrări și ieșiri, pe an", INTERNA, "conducere"),
}
SCURT = {"pv": "Procese-verbale", "hot": "Hotărâri", "teh": "Cartea tehnică", "imob": "Cartea de imobil",
         "prop": "Proprietari", "mand": "Mandate", "imp": "Împuterniciri", "cor": "Corespondență"}
CHIP_STARE_HOT = {"in_vigoare": "good", "modificata": "warn", "abrogata": "", "contestata": "bad"}


def _fisier(f):
    if not f:
        raise Http404
    tip = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
    return FileResponse(f.open("rb"), content_type=tip)


def _vizibile(user):
    complet = poate(user, "vede_evidente")
    imob = servicii.vede_cartea_de_imobil(user)
    rez = []
    for cod, (nume, sub, temei, cine) in REGISTRE.items():
        if cine == "conducere" and not complet:
            continue
        if cine == "imobil" and not imob:
            continue
        rez.append(cod)
    return rez


# --- Datele fiecărui registru (folosite și pe ecran, și la tipar) -------------------------------

def _pv(user):
    complet = poate(user, "vede_registre_complete")
    qs = Inregistrare.objects.filter(registru=Inregistrare.Registru.PROCESE_VERBALE).select_related(
        "proces_verbal__sedinta").prefetch_related("proces_verbal__hotarari").order_by("-numar")
    if not complet:
        qs = qs.exclude(proces_verbal__sedinta__tip="comitet")
    mentiuni = {}
    for op in Operatie.objects.filter(registru="pv", tip=Operatie.Tip.MENTIUNE).order_by("nr"):
        mentiuni.setdefault(op.obiect, []).append(op)
    rows = []
    for i in qs:
        s = i.proces_verbal.sedinta if i.proces_verbal_id else None
        c = cvorum.calculeaza(s) if s else None
        rows.append({"i": i, "s": s, "c": c, "mentiuni": mentiuni.get(i.ref, []),
                     "hotarari": [h for h in i.proces_verbal.hotarari.all() if h.numar] if s else []})
    return rows


def _hotarari(user):
    qs = Hotarare.objects.filter(numar__isnull=False).select_related(
        "proces_verbal__sedinta", "proces_verbal__inregistrare").order_by("-proces_verbal__sedinta__data_ora", "-numar")
    if not poate(user, "vede_registre_complete"):
        qs = qs.filter(tip=Hotarare.Tip.HOTARARE_AG)
    stari = {}
    for op in Operatie.objects.filter(registru="hot", tip=Operatie.Tip.STARE).order_by("nr"):
        stari[op.obiect] = op
    return [{"h": h, "op": stari.get(ref_hotarare(h)), "chip": CHIP_STARE_HOT.get(h.stare, "")} for h in qs]


def _tehnica():
    corectate = set(Operatie.objects.filter(registru="teh", obiect__startswith="evenimenttehnic:",
                                            tip=Operatie.Tip.CORECTURA).values_list("obiect", flat=True))
    ev = list(EvenimentTehnic.objects.select_related("apartament", "hotarare__proces_verbal__sedinta"))
    for e in ev:
        e.corectat = e.ref in corectate
    docs = DocumentTehnic.objects.all()
    capitole = [(cod, nume, [d for d in docs if d.capitol == cod]) for cod, nume in DocumentTehnic.Capitol.choices]
    return {"cladire": DateCladire.objects.filter(pk=1).first(), "evenimente": ev, "capitole": capitole,
            "deschise": sum(1 for e in ev if e.stare == EvenimentTehnic.Stare.DESCHIS)}


def _proprietari():
    return Proprietate.objects.select_related("persoana", "apartament__scara").order_by(
        "apartament__scara__ordine", "apartament__numar_sortare", "data_sfarsit", "-contact_principal")


def _mandate():
    ordine = {"presedinte": 0, "comitet": 1, "cenzor": 2}
    return sorted(Mandat.objects.select_related("persoana"),
                  key=lambda m: (m.data_sfarsit is not None, ordine[m.rol], -(m.data_inceput.toordinal())))


def _imputerniciri():
    return Participant.objects.filter(Q(rsvp=Participant.Rsvp.REPREZENTANT) | Q(prezenta=Participant.Prezenta.REPREZENTANT)
                                      | ~Q(imputernicire="")).select_related(
        "persoana", "sedinta").prefetch_related("apartamente").order_by("-sedinta__data_ora", "persoana__nume")


def _corespondenta():
    return Corespondenta.objects.select_related("raspuns_la")


def _numere(user, vizibile):
    n = {}
    if "pv" in vizibile:
        qs = Inregistrare.objects.filter(registru="pv")
        if not poate(user, "vede_registre_complete"):
            qs = qs.exclude(proces_verbal__sedinta__tip="comitet")
        n["pv"] = qs.count()
    if "hot" in vizibile:
        qs = Hotarare.objects.filter(numar__isnull=False)
        if not poate(user, "vede_registre_complete"):
            qs = qs.filter(tip=Hotarare.Tip.HOTARARE_AG)
        n["hot"] = qs.count()
    n["teh"] = EvenimentTehnic.objects.count()
    if "imob" in vizibile:
        n["imob"] = servicii.apartamente_vizibile(user).count()
    if "prop" in vizibile:
        n["prop"] = Proprietate.objects.filter(Proprietate.Q_ACTIVA).values("apartament").distinct().count()
    n["mand"] = Mandat.objects.filter(Mandat.Q_ACTIV).count()
    if "imp" in vizibile:
        n["imp"] = _imputerniciri().count()
    if "cor" in vizibile:
        n["cor"] = Corespondenta.objects.filter(an=timezone.localdate().year).count()
    return n


def _date_registru(request, r):
    if r == "pv":
        return {"rows": _pv(request.user)}
    if r == "hot":
        return {"rows": _hotarari(request.user)}
    if r == "teh":
        return _tehnica()
    if r == "imob":
        aps = servicii.apartamente_vizibile(request.user).annotate(
            n_activi=Count("locatari", filter=Q(locatari__data_plecare__isnull=True)),
            n_plecati=Count("locatari", filter=Q(locatari__data_plecare__isnull=False)))
        return {"apartamente": aps}
    if r == "prop":
        return {"rows": _proprietari()}
    if r == "mand":
        return {"rows": _mandate()}
    if r == "imp":
        return {"rows": _imputerniciri()}
    if r == "cor":
        return {"rows": _corespondenta()}
    raise Http404


@cere("vede_registre")
@require_GET
def registre(request):
    vizibile = _vizibile(request.user)
    r = request.GET.get("r", "pv")
    if r not in vizibile:
        r = "pv"
    numere = _numere(request.user, vizibile)
    lista = [{"cod": c, "nume": REGISTRE[c][0], "scurt": SCURT[c], "sub": REGISTRE[c][1], "temei": REGISTRE[c][2],
              "n": numere.get(c, "")} for c in vizibile]
    ctx = {"lista": lista, "r": r, "reg": REGISTRE[r], "nav": "registre",
           "complet": poate(request.user, "vede_registre_complete"),
           "poate_inregistra": poate(request.user, "inregistreaza_registre"),
           "poate_corecta": poate(request.user, "corecteaza_registre"),
           "e_presedinte": servicii.e_presedinte(request.user),
           "ultima": Operatie.ultima()}
    ctx.update(_date_registru(request, r))
    return render(request, "registre/registre.html", ctx)


@cere("vede_registre")
@require_GET
def tipar(request, r):
    """Exportul unui registru pentru tipar sau PDF (din browser: Tipărește → Salvează ca PDF)."""
    if r == "imob":
        return redirect(f"{reverse('carte_imobil_tipar')}?ap=toate")
    if r not in _vizibile(request.user):
        raise PermissionDenied
    ctx = {"r": r, "reg": REGISTRE[r], "asociatie": Asociatie.curenta(), "acum": timezone.localtime(),
           "ultima": Operatie.ultima(), "complet": poate(request.user, "vede_registre_complete")}
    ctx.update(_date_registru(request, r))
    jurnal(request, "registru_export", f"Export pentru tipar: {REGISTRE[r][0]}")
    return render(request, "registre/tipar.html", ctx)


# --- Registrul unic: mențiuni de corectură; indexul: starea hotărârilor ----------------------

@cere("corecteaza_registre")
@require_http_methods(GET_POST)
def mentiune(request, pk):
    inr = get_object_or_404(Inregistrare, pk=pk)
    form = MentiuneForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        Operatie.consemneaza("pv", inr.ref, Operatie.Tip.MENTIUNE, {"text": form.cleaned_data["text"]},
                             utilizator=request.user)
        jurnal(request, "registru_mentiune", f"Mențiune de corectură la nr. {inr.numar} din registrul unic de "
                                             f"procese-verbale")
        messages.success(request, f"Mențiunea a fost adăugată la nr. {inr.numar}.")
        return redirect(f"{reverse('registre')}?r=pv")
    return render(request, TPL_FORM, {
        "titlu": f"Mențiune de corectură · nr. {inr.numar}", "form": form, "inapoi": f"{reverse('registre')}?r=pv",
        "nota": f"{inr.obiect}. Procesul-verbal publicat rămâne neschimbat; mențiunea se adaugă în registru, cu data "
                "și numele tău.", "nav": "registre"})


@cere("corecteaza_registre")
@require_http_methods(GET_POST)
def stare_hotarare(request, pk):
    h = get_object_or_404(Hotarare, pk=pk, numar__isnull=False)
    form = StareHotarareForm(request.POST or None, hotarare=h, initial={"stare": h.stare})
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        with transaction.atomic():
            vechi = h.stare
            h.stare = d["stare"]
            h.save(update_fields=["stare"])
            Operatie.consemneaza("hot", ref_hotarare(h), Operatie.Tip.STARE, {
                "inainte": {"stare": vechi}, "dupa": {"stare": h.stare}, "prin": d["prin"]},
                utilizator=request.user, motiv=d["motiv"])
        jurnal(request, "hotarare_stare", f"{h.denumire}: {h.get_stare_display().lower()}"
                                          + (f" ({d['prin']})" if d["prin"] else ""))
        messages.success(request, f"{h.denumire} este acum „{h.get_stare_display().lower()}”.")
        return redirect(f"{reverse('registre')}?r=hot")
    return render(request, TPL_FORM, {
        "titlu": f"Starea · {h.denumire}", "form": form, "inapoi": f"{reverse('registre')}?r=hot",
        "nota": h.text[:300], "istoric": Operatie.objects.filter(obiect=ref_hotarare(h)).order_by("nr"),
        "nav": "registre"})


# --- Cartea tehnică ----------------------------------------------------------------------------

@cere("corecteaza_registre")
@require_http_methods(GET_POST)
def cladire(request):
    obj = DateCladire.curente()
    form = DateCladireForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        valori = {c: form.cleaned_data[c] for c in DateCladire.CAMPURI}
        obj = DateCladire.objects.get(pk=1)
        op = obj.corecteaza(valori, "Actualizarea datelor clădirii", request.user, tip=Operatie.Tip.DATE)
        if op:
            jurnal(request, "carte_tehnica", "Datele clădirii din cartea tehnică au fost actualizate")
            messages.success(request, "Datele clădirii au fost salvate. Valorile vechi rămân în istoric.")
        return redirect(f"{reverse('registre')}?r=teh")
    return render(request, TPL_FORM, {"titlu": "Cartea tehnică · datele clădirii", "form": form,
                                      "inapoi": f"{reverse('registre')}?r=teh", "istoric": obj.corecturi(),
                                      "nav": "registre"})


@cere("inregistreaza_registre")
@require_http_methods(GET_POST)
def eveniment_nou(request):
    form = EvenimentForm(request.POST or None, request.FILES or None, initial={"data": timezone.localdate()})
    if request.method == "POST" and form.is_valid():
        d = {k: v for k, v in form.cleaned_data.items() if k != "fisier"}
        with transaction.atomic():
            ev = EvenimentTehnic.adauga(utilizator=request.user, **d)
            if form.cleaned_data.get("fisier"):
                ev.fisier = form.cleaned_data["fisier"]
                ev.save(update_fields=["fisier"])
                Operatie.consemneaza("teh", ev.ref, Operatie.Tip.DATE, {
                    "inainte": {"fisier": ""}, "dupa": {"fisier": ev.fisier.name}},
                    utilizator=request.user, motiv="Fișier atașat la înscriere")
        jurnal(request, "carte_tehnica", f"Eveniment nou în cartea tehnică: nr. {ev.numar}, {ev.titlu}")
        messages.success(request, f"Evenimentul a fost înscris în jurnal cu nr. {ev.numar}.")
        return redirect("eveniment", pk=ev.pk)
    return render(request, TPL_FORM, {"titlu": "Eveniment nou în cartea tehnică", "form": form,
                                      "inapoi": f"{reverse('registre')}?r=teh", "nav": "registre",
                                      "nota": "Numărul se atribuie automat, în continuarea jurnalului. O înscriere "
                                              "nu se șterge; o greșeală se corectează, cu istoric."})


@cere("vede_registre")
@require_GET
def eveniment(request, pk):
    ev = get_object_or_404(EvenimentTehnic.objects.select_related("apartament", "hotarare__proces_verbal__sedinta",
                                                                  "inregistrat_de"), pk=pk)
    return render(request, "registre/eveniment.html", {
        "ev": ev, "operatii": ev.operatii(), "nav": "registre",
        "poate_corecta": poate(request.user, "inregistreaza_registre")})


def _corectura(request, obj, form_cls, titlu, inapoi, nota=""):
    form = form_cls(request.POST or None, instance=obj, corectura=True)
    if request.method == "POST" and form.is_valid():
        campuri = [c for c in form.fields if c != "motiv"]
        valori = {c: form.cleaned_data[c] for c in campuri}
        obj.refresh_from_db()
        op = obj.corecteaza(valori, form.cleaned_data["motiv"], request.user)  # starea → actualizare, restul → corectură
        if op is None:
            messages.info(request, "Nu ai schimbat nimic.")
        else:
            jurnal(request, "registru_corectura", f"Corectură în {REGISTRE[obj.COD_REGISTRU][0].lower()}: {obj}")
            messages.success(request, "Corectura a fost salvată. Valoarea veche rămâne în istoric.")
        return redirect(inapoi)
    return render(request, TPL_FORM, {"titlu": titlu, "form": form, "inapoi": inapoi, "nota": nota,
                                      "istoric": obj.corecturi(), "nav": "registre"})


@cere("inregistreaza_registre")
@require_http_methods(GET_POST)
def eveniment_corecteaza(request, pk):
    ev = get_object_or_404(EvenimentTehnic, pk=pk)
    return _corectura(request, ev, EvenimentForm, f"Corectură · ev. {ev.numar}", reverse("eveniment", args=[ev.pk]),
                      "Schimbă doar ce e greșit sau ce s-a schimbat (ex. starea, după rezolvare).")


@cere("vede_registre")
@require_GET
def eveniment_fisier(request, pk):
    return _fisier(get_object_or_404(EvenimentTehnic, pk=pk).fisier)


@cere("corecteaza_registre")
@require_http_methods(GET_POST)
def document_tehnic_nou(request):
    form = DocumentTehnicForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        doc = form.save(commit=False)
        doc.adaugat_de = request.user
        with transaction.atomic():
            doc.save()
            doc.consemneaza_inscrierea(utilizator=request.user)
        jurnal(request, "carte_tehnica", f"Document adăugat în cartea tehnică: {doc.titlu}")
        messages.success(request, "Documentul a fost adăugat în inventarul cărții tehnice.")
        return redirect(f"{reverse('registre')}?r=teh")
    return render(request, TPL_FORM, {"titlu": "Document în cartea tehnică", "form": form,
                                      "inapoi": f"{reverse('registre')}?r=teh", "nav": "registre",
                                      "nota": "Inventarul arată ce piese ale cărții tehnice există și unde se află "
                                              "originalele. Copia scanată e opțională."})


@cere("corecteaza_registre")
@require_http_methods(GET_POST)
def document_tehnic_corecteaza(request, pk):
    doc = get_object_or_404(DocumentTehnic, pk=pk)
    return _corectura(request, doc, DocumentTehnicForm, f"Corectură · {doc.titlu}", f"{reverse('registre')}?r=teh")


@cere("vede_registre")
@require_GET
def document_tehnic_fisier(request, pk):
    return _fisier(get_object_or_404(DocumentTehnic, pk=pk).fisier)


# --- Evidența corespondenței ---------------------------------------------------------------------

@cere("inregistreaza_registre")
@require_http_methods(GET_POST)
def corespondenta_noua(request):
    initial = {"data": timezone.localdate()}
    if request.GET.get("raspuns_la"):
        initial.update({"raspuns_la": request.GET["raspuns_la"], "directie": "iesire"})
    form = CorespondentaForm(request.POST or None, request.FILES or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        d = {k: v for k, v in form.cleaned_data.items() if k != "fisier"}
        with transaction.atomic():
            c = Corespondenta.adauga(utilizator=request.user, **d)
            if form.cleaned_data.get("fisier"):
                c.fisier = form.cleaned_data["fisier"]
                c.save(update_fields=["fisier"])
                Operatie.consemneaza("cor", c.ref, Operatie.Tip.DATE, {
                    "inainte": {"fisier": ""}, "dupa": {"fisier": c.fisier.name}},
                    utilizator=request.user, motiv="Fișier atașat la înscriere")
        jurnal(request, "corespondenta", f"Corespondență înregistrată cu nr. {c.nr_complet}: {c.obiect}")
        messages.success(request, f"Înregistrat cu nr. {c.nr_complet}. Scrie numărul pe document.")
        return redirect(f"{reverse('registre')}?r=cor")
    return render(request, TPL_FORM, {"titlu": "Înregistrează corespondență", "form": form,
                                      "inapoi": f"{reverse('registre')}?r=cor", "nav": "registre",
                                      "nota": "Numărul se atribuie automat, în continuare pe anul curent."})


@cere("inregistreaza_registre")
@require_http_methods(GET_POST)
def corespondenta_corecteaza(request, pk):
    c = get_object_or_404(Corespondenta, pk=pk)
    return _corectura(request, c, CorespondentaForm, f"Corectură · nr. {c.nr_complet}", f"{reverse('registre')}?r=cor")


@cere("vede_evidente")
@require_GET
def corespondenta_fisier(request, pk):
    return _fisier(get_object_or_404(Corespondenta, pk=pk).fisier)


# --- Cartea de imobil ----------------------------------------------------------------------------

def _apartament_permis(request, ap_pk):
    """Apartamentul cerut, doar dacă utilizatorul are voie să-i vadă pagina (INIT 7.1)."""
    if not request.user.is_authenticated:
        raise PermissionDenied
    ap = servicii.apartamente_vizibile(request.user).filter(pk=ap_pk).first()
    if ap is None:
        raise PermissionDenied
    return ap


@cere("vede_registre")
@require_GET
def carte_imobil(request):
    aps = list(servicii.apartamente_vizibile(request.user))
    if not aps:
        raise PermissionDenied
    cerut = request.GET.get("ap")
    ap = next((a for a in aps if str(a.pk) == cerut), None) if cerut else aps[0]
    if ap is None:
        raise PermissionDenied  # pagina altui apartament (INIT 7.1)
    arata = request.GET.get("acte") == "1"
    inscrieri = list(InscriereImobil.objects.filter(apartament=ap).order_by("data_mutare", "pk"))
    corectate = set(Operatie.objects.filter(obiect__in=[i.ref for i in inscrieri], tip=Operatie.Tip.CORECTURA)
                    .values_list("obiect", flat=True))
    for i in inscrieri:
        i.corectata = i.ref in corectate
    jurnal(request, "carte_imobil_afisare" if not arata else "carte_imobil_acte",
           f"Cartea de imobil, ap. {ap.numar}: " + ("afișare cu datele actelor de identitate" if arata
                                                     else "afișarea paginii"))
    return render(request, "registre/carte_imobil.html", {
        "aps": aps, "ap": ap, "inscrieri": inscrieri, "arata": arata, "nav": "registre",
        "e_presedinte": servicii.e_presedinte(request.user), "asoc": Asociatie.curenta()})


@cere("gestioneaza_carte_imobil")
@require_http_methods(GET_POST)
def inscriere_noua(request, ap_pk):
    ap = get_object_or_404(Apartament, pk=ap_pk)
    a = Asociatie.curenta()
    initial = {"data_mutare": timezone.localdate(),
               "domiciliu_act": ", ".join(x for x in [a.localitate, a.adresa, f"ap. {ap.numar}"] if x)}
    form = InscriereForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            i = form.save(commit=False)
            i.apartament, i.inregistrat_de = ap, request.user
            i.save()
            i.consemneaza_inscrierea(utilizator=request.user)
        jurnal(request, "carte_imobil_inscriere", f"Cartea de imobil, ap. {ap.numar}: persoană înscrisă")
        messages.success(request, f"{i.nume_tipar} a fost înscris(ă) pe pagina apartamentului {ap.numar}.")
        return redirect(f"{reverse('carte_imobil')}?ap={ap.pk}")
    return render(request, TPL_FORM, {
        "titlu": f"Înscrie o persoană · ap. {ap.numar}", "form": form, "nav": "registre",
        "inapoi": f"{reverse('carte_imobil')}?ap={ap.pk}",
        "nota": "Datele se copiază din actul de identitate. Sunt date cu caracter personal: le văd doar președintele "
                "și proprietarul apartamentului."})


@cere("gestioneaza_carte_imobil")
@require_http_methods(GET_POST)
def inscriere_corecteaza(request, pk):
    i = get_object_or_404(InscriereImobil, pk=pk)
    return _corectura(request, i, InscriereForm, f"Corectură · {i.nume_tipar}",
                      f"{reverse('carte_imobil')}?ap={i.apartament_id}",
                      "Pentru o persoană care se mută, folosește „Înregistrează plecarea”, nu corectura.")


@cere("gestioneaza_carte_imobil")
@require_http_methods(GET_POST)
def inscriere_plecare(request, pk):
    i = get_object_or_404(InscriereImobil, pk=pk, data_plecare__isnull=True)
    form = PlecareForm(request.POST or None, inscriere=i, initial={"data_plecare": timezone.localdate()})
    inapoi = f"{reverse('carte_imobil')}?ap={i.apartament_id}"
    if request.method == "POST" and form.is_valid():
        i.corecteaza({"data_plecare": form.cleaned_data["data_plecare"]}, "Mutare (plecare) din imobil",
                     request.user, tip=Operatie.Tip.PLECARE)
        jurnal(request, "carte_imobil_plecare", f"Cartea de imobil, ap. {i.apartament.numar}: plecare înregistrată")
        messages.success(request, f"Plecarea a fost înregistrată. {i.nume_tipar} rămâne înscris(ă) pe pagină.")
        return redirect(inapoi)
    return render(request, TPL_FORM, {"titlu": f"Plecare · {i.nume_tipar}", "form": form, "inapoi": inapoi,
                                      "nav": "registre",
                                      "nota": "Persoana rămâne în cartea de imobil, cu data plecării."})


@cere("vede_registre")
@require_GET
def carte_imobil_tipar(request):
    """Pagina (sau toate paginile, pentru președinte) în formatul tipizat."""
    cerut = request.GET.get("ap", "")
    if cerut == "toate":
        if not servicii.e_presedinte(request.user):
            raise PermissionDenied
        aps = list(Apartament.objects.select_related("scara"))
    else:
        aps = [_apartament_permis(request, cerut if cerut.isdigit() else 0)]
    inscrieri = {}
    for i in InscriereImobil.objects.filter(apartament__in=aps).order_by("data_mutare", "pk"):
        inscrieri.setdefault(i.apartament_id, []).append(i)
    pagini = [{"ap": a, "inscrieri": inscrieri.get(a.pk, [])} for a in aps]
    jurnal(request, "carte_imobil_export", "Cartea de imobil: export pentru tipar, "
           + ("toate paginile" if cerut == "toate" else f"ap. {aps[0].numar}"))
    return render(request, "registre/carte_imobil_tipar.html", {
        "pagini": pagini, "asociatie": Asociatie.curenta(), "acum": timezone.localtime(),
        "inapoi": f"{reverse('carte_imobil')}" + ("" if cerut == "toate" else f"?ap={aps[0].pk}")})
