"""Consultations: non-binding polls of the owners' opinion (spec 5.B).

The board (president, committee) creates a consultation with one or more questions, opens it and
follows participation; the auditor sees everything read-only. Owners answer from the app or from
the personal link in the email / SMS, without a verification code: it is not a vote.
"""
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Max
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _, gettext_lazy, ngettext
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from asociatie import permisiuni
from asociatie.audit import jurnal
from asociatie.permisiuni import cere, poate
from core import csv_sigur, limba

from . import servicii
from .forms import ConsultareForm, IntrebareForm, RaspunsForm
from .models import Consultare, Intrebare, Notificare, Optiune

FILTRE = [
    ("toti", gettext_lazy("Toți"), None),
    ("au_raspuns", gettext_lazy("Au răspuns"), True),
    ("nu_au_raspuns", gettext_lazy("N-au răspuns încă"), False),
]


# --- Permissions ---------------------------------------------------------------------

def vizibila(user, c: Consultare) -> bool:
    if poate(user, "vede_consultari_toate"):
        return True
    if not poate(user, "vede_consultari") or c.stare == Consultare.Stare.CIORNA:
        return False
    if c.destinatari == Consultare.Destinatari.PROPRIETARI:
        return True
    p = permisiuni.persoana(user)
    return p is not None and c.participanti.filter(persoana=p).exists()


def _consultare(request, pk) -> Consultare:
    c = get_object_or_404(Consultare, pk=pk)
    if not vizibila(request.user, c):
        raise PermissionDenied
    c.inchide_daca_a_expirat()
    return c


def _de_gestionat(request, pk, ciorna=False) -> Consultare:
    if not poate(request.user, "gestioneaza_consultari"):
        raise PermissionDenied
    c = _consultare(request, pk)
    if ciorna and c.stare != Consultare.Stare.CIORNA:
        messages.error(request, _("Consultarea a fost deschisă: întrebările nu se mai pot schimba."))
        raise _Redirect(c)
    return c


class _Redirect(Exception):
    def __init__(self, c):
        self.c = c


def _cu_redirect(view):
    from functools import wraps

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except _Redirect as e:
            return redirect("consultare", pk=e.c.pk)
    return wrapper


# --- List ----------------------------------------------------------------------------

@cere("vede_consultari")
@require_GET
def lista(request):
    Consultare.inchide_expirate()
    toate = poate(request.user, "vede_consultari_toate")
    p = permisiuni.persoana(request.user)
    ale_mele = {x.consultare_id: x for x in p.consultari.all()} if p is not None else {}
    randuri = []
    for c in Consultare.objects.prefetch_related("intrebari"):
        if not toate and not vizibila(request.user, c):
            continue
        r = {"c": c, "part": ale_mele.get(c.pk)}
        if c.stare != Consultare.Stare.CIORNA:
            r["st"] = servicii.statistici(c)
        randuri.append(r)
    deschise = [r for r in randuri if r["c"].stare == Consultare.Stare.DESCHISA]
    de_raspuns = [r for r in deschise if (r["part"] and not r["part"].raspuns_la) or
                  (r["part"] is None and p is not None and not toate
                   and r["c"].destinatari == Consultare.Destinatari.PROPRIETARI
                   and p.proprietati_active().exists())]
    return render(request, "consultari/lista.html", {
        "nav": "consultari", "deschise": deschise, "de_raspuns": de_raspuns,
        "inchise": [r for r in randuri if r["c"].stare == Consultare.Stare.INCHISA],
        "ciorne": [r for r in randuri if r["c"].stare == Consultare.Stare.CIORNA] if toate else [],
        "vede_tot": toate, "poate_gestiona": poate(request.user, "gestioneaza_consultari"),
    })


# --- Create and edit ----------------------------------------------------------------

@cere("gestioneaza_consultari")
@require_http_methods(["GET", "POST"])
def noua(request):
    form = ConsultareForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        c = form.save(commit=False)
        c.creat_de = request.user
        c.save()
        jurnal(request, "consultare_creata", f"Consultare nouă (ciornă): „{c.titlu}”")
        messages.success(request, _("Ciorna e salvată. Adaugă acum întrebările."))
        return redirect(reverse("consultare_intrebare_noua", args=[c.pk]))
    return render(request, "consultari/form.html", {"nav": "consultari", "form": form,
                                                    "titlu": _("Consultare nouă")})


@_cu_redirect
@require_http_methods(["GET", "POST"])
def editeaza(request, pk):
    c = _de_gestionat(request, pk, ciorna=True)
    form = ConsultareForm(request.POST or None, instance=c)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Modificările sunt salvate."))
        return redirect("consultare", pk=c.pk)
    return render(request, "consultari/form.html", {"nav": "consultari", "form": form, "c": c,
                                                    "titlu": _("Editează consultarea")})


@_cu_redirect
@require_POST
def sterge(request, pk):
    c = _de_gestionat(request, pk, ciorna=True)
    jurnal(request, "consultare_stearsa", f"Ciornă de consultare ștearsă: „{c.titlu}”")
    c.delete()
    messages.success(request, _("Ciorna a fost ștearsă."))
    return redirect("consultari")


def _salveaza_intrebare(form, c, intrebare=None):
    with transaction.atomic():
        i = form.save(commit=False)
        i.consultare = c
        if intrebare is None:
            i.ordine = (c.intrebari.aggregate(m=Max("ordine"))["m"] or 0) + 1
        i.save()
        i.optiuni.all().delete()
        Optiune.objects.bulk_create([Optiune(intrebare=i, ordine=n, text=t)
                                     for n, t in enumerate(form.cleaned_data["lista_variante"], 1)])
    return i


@_cu_redirect
@require_http_methods(["GET", "POST"])
def intrebare_noua(request, pk):
    c = _de_gestionat(request, pk, ciorna=True)
    form = IntrebareForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        _salveaza_intrebare(form, c)
        messages.success(request, _("Întrebarea a fost adăugată."))
        if "inca_una" in request.POST:
            return redirect("consultare_intrebare_noua", pk=c.pk)
        return redirect("consultare", pk=c.pk)
    return render(request, "consultari/intrebare_form.html", {
        "nav": "consultari", "c": c, "form": form, "nr": c.intrebari.count() + 1,
        "titlu": _("Întrebare nouă")})


@_cu_redirect
@require_http_methods(["GET", "POST"])
def intrebare_editeaza(request, pk, ipk):
    c = _de_gestionat(request, pk, ciorna=True)
    i = get_object_or_404(Intrebare, pk=ipk, consultare=c)
    form = IntrebareForm(request.POST or None, instance=i)
    if request.method == "POST" and form.is_valid():
        _salveaza_intrebare(form, c, i)
        messages.success(request, _("Întrebarea a fost salvată."))
        return redirect("consultare", pk=c.pk)
    return render(request, "consultari/intrebare_form.html", {
        "nav": "consultari", "c": c, "form": form, "i": i, "titlu": _("Editează întrebarea")})


@_cu_redirect
@require_POST
def intrebare_sterge(request, pk, ipk):
    c = _de_gestionat(request, pk, ciorna=True)
    get_object_or_404(Intrebare, pk=ipk, consultare=c).delete()
    for n, i in enumerate(c.intrebari.all(), 1):
        if i.ordine != n:
            Intrebare.objects.filter(pk=i.pk).update(ordine=n)
    messages.success(request, _("Întrebarea a fost ștearsă."))
    return redirect("consultare", pk=c.pk)


@_cu_redirect
@require_POST
def intrebare_muta(request, pk, ipk):
    c = _de_gestionat(request, pk, ciorna=True)
    lista_ = list(c.intrebari.all())
    poz = next((n for n, i in enumerate(lista_) if i.pk == ipk), None)
    if poz is None:
        return redirect("consultare", pk=c.pk)
    alt = poz - 1 if request.POST.get("directie") == "sus" else poz + 1
    if 0 <= alt < len(lista_):
        lista_[poz], lista_[alt] = lista_[alt], lista_[poz]
        for n, i in enumerate(lista_, 1):
            Intrebare.objects.filter(pk=i.pk).update(ordine=n)
    return redirect(reverse("consultare", args=[c.pk]) + f"#q{ipk}")


# --- Opening, reminders, closing -----------------------------------------------------

@_cu_redirect
@require_http_methods(["GET", "POST"])
def deschide(request, pk):
    c = _de_gestionat(request, pk, ciorna=True)
    probleme = servicii.probleme_deschidere(c)
    if request.method == "POST" and not probleme:
        n, rez = servicii.deschide(request, c, trimite_electronic=bool(request.POST.get("trimite")))
        text = ngettext("Consultarea e deschisă pentru o persoană.", "Consultarea e deschisă pentru {n} persoane.",
                        n).format(n=n)
        if rez:
            text += " " + _("Trimise: {email} e-mail, {sms} SMS.").format(email=rez["email"], sms=rez["sms"])
            if rez["erori"]:
                text += " " + _("Erori: {erori}.").format(erori=rez["erori"])
        messages.success(request, text)
        return redirect("consultare", pk=c.pk)
    lista_ = list(servicii._lista(c))
    cu_acord = sum(1 for r in lista_ if r["persoana"].acorduri.filter(retras_la__isnull=True).exists())
    return render(request, "consultari/deschide.html", {
        "nav": "consultari", "c": c, "probleme": probleme, "n": len(lista_), "cu_acord": cu_acord})


@_cu_redirect
@require_POST
def inchide(request, pk):
    c = _de_gestionat(request, pk)
    if c.stare == Consultare.Stare.DESCHISA:
        servicii.inchide(request, c)
        messages.success(request, _("Consultarea e închisă. Rezultatele sunt finale."))
    return redirect("consultare", pk=c.pk)


@_cu_redirect
@require_POST
def reamintire(request, pk):
    c = _de_gestionat(request, pk)
    if not c.deschisa:
        return redirect("consultare", pk=c.pk)
    rez = servicii.trimite_notificari(request, c, reamintire=True)
    if rez["persoane"]:
        messages.success(request, ngettext("Reamintire trimisă unei persoane ({email} e-mail, {sms} SMS).",
                                           "Reamintire trimisă către {n} persoane ({email} e-mail, {sms} SMS).",
                                           rez["persoane"]).format(n=rez["persoane"], email=rez["email"],
                                                                   sms=rez["sms"]))
    else:
        messages.info(request, _("Nu e nimeni de reamintit acum: ceilalți au răspuns, nu au acord de comunicare "
                                 "sau au primit un mesaj în ultimele 12 ore."))
    return redirect("consultare", pk=c.pk)


# --- Detail ----------------------------------------------------------------------------

@require_http_methods(["GET", "POST"])
def consultare(request, pk):
    if not request.user.is_authenticated:
        from django.contrib.auth.views import redirect_to_login
        return redirect_to_login(request.get_full_path())
    c = _consultare(request, pk)
    p = servicii.participantul(c, permisiuni.persoana(request.user))
    if poate(request.user, "vede_consultari_toate") and request.GET.get("vezi") != "raspuns":
        if request.method == "POST":
            return redirect("consultare", pk=c.pk)
        return _pagina_conducere(request, c, p)
    return _pagina_raspuns(request, c, p, template="consultari/raspuns.html")


def _pagina_conducere(request, c, p):
    st = servicii.statistici(c) if c.stare != Consultare.Stare.CIORNA else None
    ctx = {"nav": "consultari", "c": c, "st": st, "part_meu": p,
           "intrebari": c.intrebari.prefetch_related("optiuni"),
           "poate_gestiona": poate(request.user, "gestioneaza_consultari")}
    if st:
        if c.rezultate_disponibile:
            ctx["rez"] = servicii.rezultate(c, cu_texte=True, cu_nume=not c.anonima)
        f = request.GET.get("f", "toti")
        f = f if f in {x[0] for x in FILTRE} else "toti"
        participanti = list(c.participanti.select_related("persoana").prefetch_related(
            "apartamente", "notificari__mesaj"))
        ctx["filtre"] = [{"id": i, "eticheta": e,
                          "n": sum(1 for x in participanti if v is None or bool(x.raspuns_la) == v)}
                         for i, e, v in FILTRE]
        val = dict((i, v) for i, _e, v in FILTRE)[f]
        ctx["randuri"] = [x for x in participanti if val is None or bool(x.raspuns_la) == val]
        ctx["f"] = f
        if c.deschisa:
            ctx["de_reamintit"] = servicii.de_reamintit(c)
    return render(request, "consultari/consultare.html", ctx)


def _pagina_raspuns(request, c, p, template, token=None):
    a_raspuns = bool(p and p.raspuns_la)
    poate_r = servicii.poate_raspunde(c, p)
    schimba = request.GET.get("schimba") == "1" or request.method == "POST"
    form = None
    if poate_r and (not a_raspuns or schimba):
        form = RaspunsForm(request.POST or None, consultare=c, initiale=servicii.raspunsurile_mele(c, p))
        if request.method == "POST" and form.is_valid():
            servicii.salveaza_raspuns(request, c, p, form.valori(), prin_link=token is not None)
            messages.success(request, _("Mulțumim! Răspunsul tău a fost înregistrat."))
            return redirect(reverse("consultare_link", args=[token]) if token else
                            reverse("consultare", args=[c.pk]) + ("?vezi=raspuns"
                                                                  if poate(request.user, "vede_consultari_toate")
                                                                  else ""))
    elif request.method == "POST":
        return redirect(reverse("consultare_link", args=[token]) if token else reverse("consultare", args=[c.pk]))
    if p is not None and request.method == "GET":
        servicii.marcheaza_deschis(p)
    vede_rez = c.rezultate_vizibile(a_raspuns) or (
        c.rezultate_disponibile and request.user.is_authenticated
        and poate(request.user, "vede_consultari_toate"))
    ctx = {"nav": "consultari", "c": c, "p": p, "form": form, "a_raspuns": a_raspuns, "token": token,
           "poate_schimba": poate_r and a_raspuns and not c.anonima and form is None,
           "ale_mele": _ale_mele_afisare(c, p) if a_raspuns and form is None else [],
           "rez": servicii.rezultate(c) if vede_rez else None,
           "st": servicii.statistici(c) if vede_rez else None,
           "conducere": request.user.is_authenticated and poate(request.user, "vede_consultari_toate")}
    return render(request, template, ctx)


def _ale_mele_afisare(c, p):
    """The person's own answer, for the "your answer" card (named consultations only)."""
    valori = servicii.raspunsurile_mele(c, p)
    rez = []
    for i in c.intrebari.prefetch_related("optiuni"):
        v = valori.get(i.pk)
        if i.tip == Intrebare.Tip.TEXT:
            text = v or ""
        else:
            text = ", ".join(o.text for o in i.optiuni.all() if o.pk in (v or []))
        rez.append({"i": i, "text": text})
    return rez


# --- Personal link (without logging in) ------------------------------------------------

@require_http_methods(["GET", "POST"])
def link(request, token):
    notif = Notificare.din_token(token)
    if notif is None:
        return render(request, "consultari/link_invalid.html", status=404)
    p = notif.participant
    c = p.consultare
    c.inchide_daca_a_expirat()
    limba.pentru_vizitator(request, p.persoana)
    if request.method == "GET":
        servicii.marcheaza_deschis(p, notif)
    return _pagina_raspuns(request, c, p, template="consultari/raspuns.html", token=token)


# --- Export ----------------------------------------------------------------------------

@require_GET
def export_csv(request, pk):
    if not request.user.is_authenticated or not poate(request.user, "vede_consultari_toate"):
        raise PermissionDenied
    c = _consultare(request, pk)
    r = HttpResponse(content_type="text/csv; charset=utf-8")
    r["Content-Disposition"] = f'attachment; filename="asocio-consultare-{c.pk}.csv"'
    r.write("﻿")
    w = csv_sigur.writer(r, delimiter=";")
    intrebari = list(c.intrebari.prefetch_related("optiuni"))
    w.writerow([_("Întrebare"), _("Variantă"), _("Răspunsuri"), _("Procent")])
    for rand in servicii.rezultate(c, cu_texte=True, cu_nume=False) if c.rezultate_disponibile else []:
        for v in rand["variante"]:
            w.writerow([rand["i"].text, v["o"].text, v["n"], f"{v['pct']}%"])
        for t in rand["texte"]:
            w.writerow([rand["i"].text, t["text"], "", ""])
    if not c.anonima:
        w.writerow([])
        w.writerow([_("Ap."), _("Nume"), _("A răspuns la")] + [i.text for i in intrebari])
        for p in c.participanti.select_related("persoana").prefetch_related("apartamente"):
            valori = servicii.raspunsurile_mele(c, p)
            celule = []
            for i in intrebari:
                v = valori.get(i.pk)
                celule.append(v or "" if i.tip == Intrebare.Tip.TEXT else
                              ", ".join(o.text for o in i.optiuni.all() if o.pk in (v or [])))
            cand = timezone.localtime(p.raspuns_la).strftime("%d.%m.%Y %H:%M") if p.raspuns_la else ""
            w.writerow([p.lista_apartamente(), str(p.persoana), cand] + celule)
    return r
