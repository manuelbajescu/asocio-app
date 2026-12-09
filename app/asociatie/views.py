import mimetypes

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Prefetch, Q, Sum
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from accounts.telefon import mascat

from . import permisiuni, servicii
from .audit import jurnal
from .forms import (AcordAplicatieForm, AcordHartieForm, ApartamentForm, AsociatieForm, CodForm, ImportForm,
                    MandatForm, PersoanaForm, ProprietateForm)
from .models import (AcordComunicare, Apartament, Asociatie, CodConfirmare, Eveniment, Mandat, Persoana,
                     Proprietate, Scara)
from .permisiuni import cere, poate
from .texte import ACORD_VERSIUNI, VERSIUNE_CURENTA, text_acord

CANALE = {"email": "E-mail", "sms": "SMS"}
FRAZA = {"email": "e-mail", "sms": "SMS"}
TPL_FORM = "asociatie/form.html"


def _demo_info(request, text):
    if settings.ASOCIO_DEMO:
        messages.info(request, text)


# --- Association -----------------------------------------------------------------

@cere("vede_asociatia")
def asociatie(request):
    a = Asociatie.curenta()
    scari = Scara.objects.annotate(n=Count("apartamente"))
    stats = Apartament.objects.aggregate(n=Count("id"), cote=Sum("cota_parte"), suprafata=Sum("suprafata_utila"))
    return render(request, "asociatie/asociatie.html", {
        "a": a, "scari": scari, "stats": stats, "nav": "asociatie",
        "mandate": Mandat.objects.filter(Mandat.Q_ACTIV).select_related("persoana"),
    })


@cere("editeaza_asociatia")
def asociatie_editeaza(request):
    a = Asociatie.curenta()
    form = AsociatieForm(request.POST or None, instance=a)
    if request.method == "POST" and form.is_valid():
        form.save()
        jurnal(request, "asociatie", "Datele asociației au fost actualizate")
        messages.success(request, "Datele asociației au fost salvate.")
        return redirect("asociatie")
    return render(request, TPL_FORM, {"form": form, "titlu": "Datele asociației", "nav": "asociatie",
                                                   "inapoi": "asociatie"})


# --- Apartments ---------------------------------------------------------------

def _persoane_cu_stare(qs):
    return qs.prefetch_related(
        Prefetch("acorduri", queryset=AcordComunicare.objects.filter(retras_la__isnull=True), to_attr="acorduri_active"),
        "invitatii",
    ).select_related("utilizator")


@cere("vede_apartamente")
def apartamente(request):
    scara = request.GET.get("scara", "")
    stare = request.GET.get("stare", "")
    q = request.GET.get("q", "").strip()
    proprietati = Proprietate.objects.filter(Proprietate.Q_ACTIVA).select_related("persoana", "persoana__utilizator")
    aps = Apartament.objects.select_related("scara").prefetch_related(
        Prefetch("proprietati", queryset=proprietati, to_attr="active"))
    if scara:
        aps = aps.filter(scara__denumire=scara)
    if q:
        aps = aps.filter(Q(numar__iexact=q) | Q(proprietati__persoana__nume__icontains=q)
                         | Q(proprietati__persoana__prenume__icontains=q)).distinct()
    persoane = {p.pk: p for p in _persoane_cu_stare(Persoana.proprietari_actuali())}
    randuri = []
    for ap in aps:
        oameni = []
        for pr in ap.active:
            p = persoane.get(pr.persoana_id, pr.persoana)
            cod, eticheta = p.stare_inrolare
            canale = {a.canal for a in getattr(p, "acorduri_active", [])}
            oameni.append({"p": p, "pr": pr, "stare": cod, "stare_eticheta": eticheta,
                           "acord_email": "email" in canale, "acord_sms": "sms" in canale,
                           "tel_mascat": mascat(p.telefon) if p.telefon else ""})
        if stare and not any(o["stare"] == stare for o in oameni) and not (stare == "fara_proprietar" and not oameni):
            continue
        randuri.append({"ap": ap, "oameni": oameni})
    total = Apartament.objects.aggregate(n=Count("id"), cote=Sum("cota_parte"))
    stari = {}
    for p in persoane.values():
        stari[p.stare_inrolare[0]] = stari.get(p.stare_inrolare[0], 0) + 1
    return render(request, "asociatie/apartamente.html", {
        "randuri": randuri, "scari": Scara.objects.all(), "f_scara": scara, "f_stare": stare, "q": q,
        "total": total, "stari": stari, "nr_persoane": len(persoane), "nav": "apartamente",
        "n_de_invitat": stari.get("neinvitat", 0) + stari.get("expirata", 0),
        "cote_ok": total["cote"] is not None and abs(total["cote"] - 100) < 0.01,
    })


@cere("gestioneaza_proprietari")
def apartament_form(request, pk=None):
    ap = get_object_or_404(Apartament, pk=pk) if pk else None
    form = ApartamentForm(request.POST or None, instance=ap)
    if request.method == "POST" and form.is_valid():
        ap = form.save()
        jurnal(request, "apartament", f"{'Modificat' if pk else 'Adăugat'}: {ap}")
        messages.success(request, f"{ap} a fost salvat.")
        return redirect("apartament", pk=ap.pk)
    return render(request, TPL_FORM, {
        "form": form, "titlu": f"Editează {ap}" if ap else "Apartament nou", "nav": "apartamente",
        "inapoi": "apartamente"})


@cere("vede_apartamente")
def apartament(request, pk):
    ap = get_object_or_404(Apartament.objects.select_related("scara"), pk=pk)
    active = ap.proprietati.filter(Proprietate.Q_ACTIVA).select_related("persoana")
    istoric = ap.proprietati.filter(data_sfarsit__isnull=False).select_related("persoana")
    return render(request, "asociatie/apartament.html", {
        "ap": ap, "active": active, "istoric": istoric, "nav": "apartamente"})


@cere("gestioneaza_proprietari")
def proprietar_adauga(request, pk):
    ap = get_object_or_404(Apartament, pk=pk)
    existenta_id = request.POST.get("existenta") or request.GET.get("existenta")
    existenta = Persoana.objects.filter(pk=existenta_id).first() if existenta_id else None
    pform = None if existenta else PersoanaForm(request.POST or None, prefix="p")
    prform = ProprietateForm(request.POST or None, prefix="pr",
                             initial={"contact_principal": not ap.proprietati.filter(Proprietate.Q_ACTIVA).exists()})
    if request.method == "POST" and prform.is_valid() and (existenta or pform.is_valid()):
        p = existenta or pform.save()
        pr = prform.save(commit=False)
        pr.persoana, pr.apartament = p, ap
        pr.save()
        jurnal(request, "proprietate", f"{p.nume_complet} adăugat ca {pr.get_tip_display().lower()} la {ap}", persoana=p)
        messages.success(request, f"{p.nume_complet} a fost adăugat la {ap}.")
        return redirect("persoana", pk=p.pk)
    return render(request, "asociatie/proprietar_adauga.html", {
        "ap": ap, "pform": pform, "prform": prform, "existenta": existenta, "nav": "apartamente",
        "persoane": Persoana.objects.exclude(proprietati__apartament=ap, proprietati__data_sfarsit__isnull=True)})


@cere("gestioneaza_proprietari")
@require_POST
def proprietate_incheie(request, pk):
    pr = get_object_or_404(Proprietate, pk=pk, data_sfarsit__isnull=True)
    pr.data_sfarsit = timezone.localdate()
    pr.save(update_fields=["data_sfarsit"])
    jurnal(request, "proprietate_incheiata", f"{pr.persoana.nume_complet} nu mai e proprietar la {pr.apartament} "
           f"(din {pr.data_sfarsit:%d.%m.%Y})", persoana=pr.persoana)
    messages.success(request, f"{pr.persoana.nume_complet} a fost trecut în istoricul apartamentului.")
    return redirect("apartament", pk=pr.apartament_id)


# --- CSV import ----------------------------------------------------------------

@cere("gestioneaza_proprietari")
def importa(request):
    form = ImportForm(request.POST or None, request.FILES or None)
    erori, rez = [], None
    if request.method == "POST" and form.is_valid():
        rez, erori = servicii.importa_csv(request, form.cleaned_data["fisier"].read())
        if rez:
            messages.success(request, f"Import reușit: {rez['apartamente']} apartamente noi, {rez['persoane']} "
                                      f"persoane noi, {rez['proprietati']} proprietăți noi.")
            return redirect("apartamente")
    return render(request, "asociatie/import.html", {"form": form, "erori": erori, "nav": "apartamente",
                                                     "coloane": servicii.COLOANE_CSV})


@cere("gestioneaza_proprietari")
def import_model(request):
    r = HttpResponse(content_type="text/csv; charset=utf-8")
    r["Content-Disposition"] = 'attachment; filename="asocio-model-apartamente.csv"'
    r.write("﻿" + ";".join(servicii.COLOANE_CSV) + "\n")
    r.write("A;1;P;2;52,30;1,5625;Ion;Popescu;ion.popescu@exemplu.ro;0722 000 001;proprietar\n")
    r.write("A;1;P;;;;Maria;Popescu;;0722 000 002;coproprietar\n")
    r.write("A;2;P;3;68,10;2,0310;Elena;Marin;;;proprietar\n")
    return r


# --- People ---------------------------------------------------------------------

@cere("vede_apartamente")
def persoana(request, pk):
    p = get_object_or_404(Persoana.objects.select_related("utilizator"), pk=pk)
    vede_contacte = poate(request.user, "vede_contacte")
    acorduri = {c: p.acord_activ(c) for c in CANALE}
    return render(request, "asociatie/persoana.html", {
        "p": p, "nav": "apartamente", "vede_contacte": vede_contacte,
        "tel_mascat": mascat(p.telefon) if p.telefon else "",
        "proprietati": p.proprietati.select_related("apartament", "apartament__scara").order_by("data_sfarsit"),
        "mandate": p.mandate.all(), "invitatii": p.invitatii.order_by("-creata_la")[:5],
        "acord_email": acorduri["email"], "acord_sms": acorduri["sms"],
        "istoric_acorduri": p.acorduri.all(),
        "evenimente": p.evenimente.select_related("utilizator")[:20] if poate(request.user, "vede_jurnal") else [],
        "mesaje": p.mesaje.all()[:10] if vede_contacte else [],
        "stare": p.stare_inrolare,
    })


@cere("gestioneaza_proprietari")
def persoana_editeaza(request, pk):
    p = get_object_or_404(Persoana, pk=pk)
    vechi = (p.email, p.telefon)
    form = PersoanaForm(request.POST or None, instance=p)
    if request.method == "POST" and form.is_valid():
        email, telefon = form.cleaned_data["email"], form.cleaned_data["telefon"]
        p = form.save(commit=False)
        p.email, p.telefon = vechi
        p.save()
        servicii.actualizeaza_contact(request, p, email, telefon)
        messages.success(request, "Datele au fost salvate.")
        return redirect("persoana", pk=p.pk)
    return render(request, TPL_FORM, {
        "form": form, "titlu": f"Editează {p}", "nav": "apartamente",
        "nota": "Dacă schimbi e-mailul sau telefonul, acordul pe acel canal se retrage automat: noul contact "
                "trebuie confirmat de proprietar. Contul se va autentifica de acum cu noile date.",
    })


@cere("trimite_invitatii")
@require_POST
def persoana_invita(request, pk):
    p = get_object_or_404(Persoana, pk=pk)
    canal = request.POST.get("canal")
    if not servicii.poate_fi_invitata(p):
        messages.error(request, "Persoana e deja înrolată sau nu are niciun contact.")
        return redirect("persoana", pk=pk)
    try:
        inv, token, m = servicii.invita(request, p, canal)
    except ValueError as exc:
        messages.error(request, str(exc))
        return redirect("persoana", pk=pk)
    if m.stare == m.Stare.EROARE:
        messages.error(request, f"Invitația nu a putut fi trimisă: {m.eroare}")
    else:
        messages.success(request, f"Invitația a fost trimisă pe {inv.get_canal_display()} către {p.nume_complet}.")
        _demo_info(request, f"Instanță demo: nu se trimite nimic real. Linkul de înrolare este {inv.link(token)}")
    return redirect("persoana", pk=pk)


def _de_invitat(p, toti):
    cod = p.stare_inrolare[0]
    # Select explicitly: an invitation that is still valid can be resent too.
    return cod in ("neinvitat", "expirata") or (cod == "invitat" and not toti)


def _mesaje_invitatii(request, trimise, erori, sarite):
    if trimise:
        messages.success(request, f"Am trimis {trimise} invitați{'e' if trimise == 1 else 'i'} de înrolare.")
        _demo_info(request, "Instanță demo: invitațiile nu pleacă real. Linkul fiecăruia apare pe pagina persoanei "
                            "după o retrimitere.")
    if erori:
        messages.error(request, f"{erori} invitații nu au putut fi trimise. Vezi pagina fiecărei persoane.")
    if not trimise and not erori:
        messages.info(request, "Nu era nimeni de invitat: persoanele alese sunt înrolate, au deja o invitație "
                               "valabilă sau nu au contact.")
    elif sarite:
        messages.info(request, f"{sarite} persoane au fost sărite (înrolate, invitate deja sau fără contact).")


@cere("trimite_invitatii")
@require_POST
def invitatii_grup(request):
    toti = request.POST.get("toti") == "1"
    qs = Persoana.proprietari_actuali()
    if not toti:
        qs = qs.filter(pk__in=request.POST.getlist("persoane"))
    trimise = erori = sarite = 0
    for p in qs:
        if not _de_invitat(p, toti):
            sarite += 1
            continue
        _, _, m = servicii.invita(request, p)
        if m.stare == m.Stare.EROARE:
            erori += 1
        else:
            trimise += 1
    _mesaje_invitatii(request, trimise, erori, sarite)
    inapoi = request.POST.get("inapoi", "")
    if not url_has_allowed_host_and_scheme(inapoi, allowed_hosts={request.get_host()},
                                           require_https=request.is_secure()):
        inapoi = reverse("apartamente")
    return redirect(inapoi)


# --- Consents (board view) --------------------------------------------------------

@cere("vede_acorduri")
def acorduri(request):
    persoane = _persoane_cu_stare(
        Persoana.proprietari_actuali().prefetch_related(
            Prefetch("proprietati", queryset=Proprietate.objects.filter(Proprietate.Q_ACTIVA).select_related(
                "apartament", "apartament__scara"), to_attr="pr_active")))
    randuri, n_email, n_sms, n_niciunul = [], 0, 0, 0
    for p in persoane:
        act = {a.canal: a for a in p.acorduri_active}
        n_email += "email" in act
        n_sms += "sms" in act
        n_niciunul += not act
        randuri.append({"p": p, "email": act.get("email"), "sms": act.get("sms"),
                        "aps": ", ".join(pr.apartament.numar for pr in p.pr_active)})
    randuri.sort(key=lambda r: [int(x) if x.isdigit() else 0 for x in r["aps"].split(", ")[:1]])
    return render(request, "asociatie/acorduri.html", {
        "randuri": randuri, "n_email": n_email, "n_sms": n_sms, "n_niciunul": n_niciunul,
        "total": len(randuri), "nav": "acorduri", "versiune": VERSIUNE_CURENTA})


@cere("inregistreaza_acord_hartie")
def acord_hartie(request, pk):
    p = get_object_or_404(Persoana, pk=pk)
    form = AcordHartieForm(request.POST or None, request.FILES or None, persoana=p,
                           initial={"data_semnarii": timezone.localdate()})
    if request.method == "POST" and form.is_valid():
        servicii.acorda(request, p, form.cleaned_data["canal"], AcordComunicare.Mod.HARTIE,
                        document=form.cleaned_data["document"], data_semnarii=form.cleaned_data["data_semnarii"])
        messages.success(request, "Acordul pe hârtie a fost înregistrat.")
        return redirect("persoana", pk=pk)
    return render(request, "asociatie/acord_hartie.html", {
        "p": p, "form": form, "nav": "apartamente",
        "text": text_acord(Asociatie.curenta().denumire, "email", "……………………………"), "versiune": VERSIUNE_CURENTA})


@cere("inregistreaza_acord_hartie")
@require_POST
def acord_retrage_scris(request, pk):
    acord = get_object_or_404(AcordComunicare, pk=pk, retras_la__isnull=True)
    servicii.retrage(request, acord, "Retras printr-o cerere scrisă, înregistrată de președinte.")
    messages.success(request, f"Acordul pentru {acord.get_canal_display()} a fost retras.")
    return redirect("persoana", pk=acord.persoana_id)


@login_required
@require_GET
def acord_document(request, pk):
    acord = get_object_or_404(AcordComunicare, pk=pk)
    proprie = permisiuni.persoana(request.user) == acord.persoana
    if not (proprie or poate(request.user, "vede_acorduri")):
        raise PermissionDenied
    if not acord.document:
        raise Http404
    jurnal(request, "acord_document", f"Formularul scanat al acordului {acord.get_canal_display()} al lui "
           f"{acord.persoana.nume_complet} a fost deschis", persoana=acord.persoana)
    tip = mimetypes.guess_type(acord.document.name)[0] or "application/octet-stream"
    return FileResponse(acord.document.open("rb"), content_type=tip)


@login_required
@require_GET
def acord_text(request):
    a = Asociatie.curenta()
    versiuni = [{"v": v, "data": d["data"], "text": text_acord(a.denumire, "email", "[adresa ta de e-mail]", v)}
                for v, d in sorted(ACORD_VERSIUNI.items(), reverse=True)]
    return render(request, "asociatie/acord_text.html", {"versiuni": versiuni, "nav": "profil"})


# --- Roles ---------------------------------------------------------------------

@cere("vede_roluri")
def roluri(request):
    form = None
    if poate(request.user, "gestioneaza_roluri"):
        form = MandatForm(request.POST or None, initial={"data_inceput": timezone.localdate()})
        if request.method == "POST" and form.is_valid():
            d = form.cleaned_data
            with transaction.atomic():
                p = form.persoana_aleasa()
                servicii.adauga_mandat(request, p, d["rol"], d["data_inceput"], d["hotarare"])
            messages.success(request, f"Mandatul a fost adăugat pentru {p}.")
            if not p.utilizator_id and (p.email or p.telefon):
                messages.info(request, f"{p} nu are încă cont. Îi poți trimite invitația din pagina lui.")
            return redirect("roluri")
    active = Mandat.objects.filter(Mandat.Q_ACTIV).select_related("persoana")
    proprietari = set(Persoana.proprietari_actuali().values_list("pk", flat=True))
    ordine = {"presedinte": 0, "comitet": 1, "cenzor": 2}
    return render(request, "asociatie/roluri.html", {
        "active": sorted(active, key=lambda m: (ordine[m.rol], m.persoana.nume)),
        "proprietari": proprietari,
        "istoric": Mandat.objects.filter(data_sfarsit__isnull=False).select_related("persoana").order_by("-data_sfarsit"),
        "form": form, "nav": "roluri"})


@cere("gestioneaza_roluri")
@require_POST
def mandat_incheie(request, pk):
    m = get_object_or_404(Mandat, pk=pk, data_sfarsit__isnull=True)
    if m.rol == Mandat.Rol.PRESEDINTE and m.persoana.utilizator_id == request.user.id:
        messages.error(request, "Nu-ți poți încheia propriul mandat de președinte. Adaugă întâi noul președinte: "
                                "mandatul tău se încheie automat.")
        return redirect("roluri")
    servicii.incheie_mandat(request, m)
    messages.success(request, f"Mandatul lui {m.persoana} s-a încheiat.")
    return redirect("roluri")


# --- Audit log ---------------------------------------------------------------

@cere("vede_jurnal")
def jurnal_audit(request):
    ev = Eveniment.objects.select_related("utilizator", "persoana")[:300]
    return render(request, "asociatie/jurnal.html", {"evenimente": ev, "nav": "jurnal"})


# --- My profile ---------------------------------------------------------------

def _persoana_mea(request):
    p = permisiuni.persoana(request.user)
    if p is None:
        raise Http404("Contul nu e legat de o persoană din evidența asociației.")
    return p


def _canale_profil(p):
    canale = []
    for c, eticheta in CANALE.items():
        contact = servicii.contact_pe_canal(p, c)
        afisat = mascat(contact) if c == "sms" and contact else contact
        canale.append({"canal": c, "eticheta": eticheta, "contact": contact, "fraza": FRAZA[c],
                       "afisat": afisat, "acord": p.acord_activ(c)})
    return canale


@login_required
@require_GET
def profil(request):
    p = permisiuni.persoana(request.user)
    ctx = {"p": p, "nav": "profil", "versiune": VERSIUNE_CURENTA, "canale": [], "proprietati": [],
           "mandate": [], "istoric": [], "fara_acord": False}
    if p:
        ctx["canale"] = _canale_profil(p)
        ctx.update(proprietati=p.proprietati_active(), mandate=p.mandate_active(), istoric=p.acorduri.all(),
                   fara_acord=not any(c["acord"] for c in ctx["canale"]))
    return render(request, "asociatie/profil.html", ctx)


@login_required
def profil_acord(request, canal):
    if canal not in CANALE:
        raise Http404
    p = _persoana_mea(request)
    contact = servicii.contact_pe_canal(p, canal)
    if not contact:
        ce = "o adresă de e-mail" if canal == "email" else "un număr de telefon"
        messages.error(request, f"Nu ai {ce} în evidența asociației. Cere președintelui să o adauge.")
        return redirect("profil")
    form = AcordAplicatieForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        obj, cod, m = servicii.trimite_cod(p, canal)
        if m.stare == m.Stare.EROARE:
            messages.error(request, "Codul nu a putut fi trimis. Încearcă din nou peste câteva minute.")
            return redirect("profil")
        request.session["cod_acord"] = obj.pk
        if settings.ASOCIO_DEMO:
            request.session["cod_demo"] = cod
        return redirect("profil_acord_confirma", canal=canal)
    return render(request, "asociatie/profil_acord.html", {
        "canal": canal, "eticheta": FRAZA[canal], "contact": contact, "form": form,
        "nav": "profil",
        "text": text_acord(Asociatie.curenta().denumire, canal, contact), "versiune": VERSIUNE_CURENTA})


def _confirma_cod(request, p, canal, obj, form):
    """Return a redirect if the consent flow ended (successfully or not), otherwise None (the form has the error)."""
    if not obj.verifica(form.cleaned_data["cod"]):
        ramase = CodConfirmare.INCERCARI_MAXIME - obj.incercari
        urmare = f" Mai ai {ramase} încercări." if ramase > 0 else " Ai epuizat încercările; cere un cod nou."
        form.add_error("cod", "Codul nu e corect." + urmare)
        return None
    if obj.contact != servicii.contact_pe_canal(p, canal):
        messages.error(request, "Contactul s-a schimbat între timp. Reia confirmarea.")
        return redirect("profil")
    servicii.acorda(request, p, canal, AcordComunicare.Mod.APLICATIE, contact=obj.contact)
    request.session.pop("cod_acord", None)
    request.session.pop("cod_demo", None)
    messages.success(request, f"Gata. De acum primești convocările și hotărârile și pe {FRAZA[canal]}.")
    return redirect("profil")


@login_required
def profil_acord_confirma(request, canal):
    p = _persoana_mea(request)
    obj = CodConfirmare.objects.filter(pk=request.session.get("cod_acord"), persoana=p, canal=canal).first()
    if obj is None or not obj.valid:
        messages.error(request, "Codul a expirat sau a fost folosit. Cere unul nou.")
        return redirect("profil_acord", canal=canal)
    form = CodForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        raspuns = _confirma_cod(request, p, canal, obj, form)
        if raspuns:
            return raspuns
    return render(request, "asociatie/profil_cod.html", {
        "form": form, "canal": canal, "eticheta": FRAZA[canal], "nav": "profil",
        "contact": obj.contact if canal == "email" else mascat(obj.contact),
        "cod_demo": request.session.get("cod_demo") if settings.ASOCIO_DEMO else None})


@login_required
@require_POST
def profil_acord_retrage(request, canal):
    p = _persoana_mea(request)
    acord = p.acord_activ(canal)
    if acord:
        servicii.retrage(request, acord, "Retras de proprietar din aplicație.")
        messages.success(request, f"Ai retras acordul pentru {CANALE[canal]}. Se aplică de la următoarea comunicare.")
    return redirect("profil")


