"""The president's assistant: drafts, the review of a list read from photos, settings."""
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts import limitare
from asociatie.audit import ip_client
from asociatie.models import Scara
from asociatie.permisiuni import cere

from . import lista, servicii
from .demo import ciorna_demo
from .forms import CheieForm, ListaForm, PreferinteForm
from .furnizori import MESAJE
from .models import Ciorna, Poza, SetariAsistent


def _daca_exista(view):
    """404 where the server has the assistant off."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not servicii.disponibil():
            raise Http404
        return view(request, *args, **kwargs)
    return wrapper


def configurare(view):
    return cere("configureaza_asistent")(_daca_exista(view))


def folosire(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not servicii.activ():
            messages.info(request, _("Asistentul e oprit. Îl pornești de aici."))
            return redirect("asistent_setari")
        return view(request, *args, **kwargs)
    return cere("foloseste_asistent")(_daca_exista(wrapper))


def _consum(s):
    folosit = servicii.folosit_luna()
    return {"folosit": folosit, "limita": s.limita_usd, "procent": min(100, round(100 * folosit / s.limita_usd))}


# --- Drafts ------------------------------------------------------------------------------------

@require_GET
@folosire
def asistent(request):
    servicii.expira()
    ciorne = list(Ciorna.objects.all()[:50])
    for c in ciorne:
        if c.stare == Ciorna.Stare.GATA:
            c.de_verificat = sum(v["blocat"] for v in lista.analizeaza(c.randuri))
    return render(request, "asistent/asistent.html", {
        "nav": "asistent", "ciorne": ciorne, "consum": _consum(SetariAsistent.curente())})


@require_http_methods(["GET", "POST"])
@folosire
def lista_noua(request):
    if settings.ASOCIO_DEMO:  # the demo's password is public: no uploads, a fictional list and a ready answer
        if request.method == "POST":
            return redirect("asistent_ciorna", cod=ciorna_demo(request.user).cod)
        return render(request, "asistent/lista_noua.html", {"nav": "asistent"})
    form = ListaForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        c = servicii.creeaza_ciorna(request, form.cleaned_data["poze"], form.cleaned_data["scara"].strip())
        return redirect("asistent_ciorna", cod=c.cod)
    return render(request, "asistent/lista_noua.html", {
        "nav": "asistent", "form": form, "max_poze": servicii.MAX_POZE, "scari": Scara.objects.all()})


@require_http_methods(["GET", "POST"])
@folosire
def ciorna(request, cod):
    servicii.expira()
    c = Ciorna.objects.filter(cod=cod).first()
    if c is None:  # imported or given up, perhaps from another tab
        messages.info(request, _("Ciorna nu mai există. A fost deja importată sau ștearsă."))
        return redirect("asistent")
    if c.stare != Ciorna.Stare.GATA:
        return render(request, "asistent/in_curs.html", {
            "nav": "asistent", "c": c, "mesaj": MESAJE.get(c.eroare, MESAJE["intrerupta"])})
    erori = []
    if request.method == "POST":
        servicii.salveaza_randuri(c, request.POST)
        if request.POST.get("actiune") != "importa":
            messages.success(request, _("Ciorna e salvată. O găsești în pagina asistentului."))
            return redirect("asistent_ciorna", cod=c.cod)
        analiza = lista.analizeaza(c.randuri)
        if any(v["blocat"] for v in analiza):
            erori = [_("Mai sunt rânduri de verificat. Nu am importat nimic.")]
        elif any(v["de_importat"] for v in analiza):
            rez, erori = servicii.importa(request, c)
            if rez:
                messages.success(request, _("Import reușit: {apartamente} apartamente noi, {persoane} persoane noi, {proprietati} proprietăți noi.").format(**rez))
                return redirect("apartamente")
    analiza = lista.analizeaza(c.randuri)
    return render(request, "asistent/verifica.html", {
        "nav": "asistent", "c": c, "randuri": analiza, "erori": erori, "poze": c.poze.filter(pregatita=True),
        "detalii": any(r[d] for r in c.randuri for d in lista.DETALII),
        "cu_scara": bool(Scara.objects.exists() or any(r["scara"] for r in c.randuri)),
        "de_verificat": sum(v["blocat"] for v in analiza),
        "de_importat": sum(v["de_importat"] for v in analiza),
        "noi": sum(v["persoana_noua"] for v in analiza),
        "n_apartamente": len({(r["scara"].lower(), r["apartament"].lower()) for r in c.randuri})})


@require_POST
@folosire
def ciorna_reincearca(request, cod):
    c = get_object_or_404(Ciorna, cod=cod)
    servicii.reincearca(c)
    return redirect("asistent_ciorna", cod=c.cod)


@require_POST
@folosire
def ciorna_renunta(request, cod):
    servicii.sterge_ciorna(get_object_or_404(Ciorna, cod=cod))
    messages.success(request, _("Ciorna și pozele ei au fost șterse."))
    return redirect("asistent")


@require_GET
@folosire
def poza(request, pk):
    p = get_object_or_404(Poza, pk=pk, pregatita=True)
    try:
        r = FileResponse(p.fisier.open("rb"), content_type="image/jpeg")
    except FileNotFoundError as exc:
        raise Http404 from exc
    r["Cache-Control"] = "private, no-store"
    return r


# --- Settings ----------------------------------------------------------------------------------

def _pagina_setari(request, s, cheie_form=None, pref_form=None):
    are_cheie = settings.ASOCIO_DEMO or bool(servicii.cheia(s))
    return render(request, "asistent/setari.html", {
        "nav": "asistent", "s": s, "are_cheie": are_cheie, "consum": _consum(SetariAsistent.curente()),
        "cheie_form": cheie_form or CheieForm(), "pref_form": pref_form or PreferinteForm(instance=s),
        "inlocuieste": bool(cheie_form) or "inlocuieste" in request.GET})


@require_http_methods(["GET", "POST"])
@configurare
def setari(request):
    s = SetariAsistent.curente()
    form = PreferinteForm(request.POST or None, instance=s)
    if request.method == "POST" and form.is_valid():
        servicii.salveaza_preferinte(request, s, form.cleaned_data["model"], form.cleaned_data["limita_usd"])
        messages.success(request, _("Setările au fost salvate."))
        return redirect("asistent_setari")
    return _pagina_setari(request, s, pref_form=form)


@require_POST
@configurare
def stare(request):
    s = SetariAsistent.curente()
    porneste = request.POST.get("activ") == "1"
    if porneste and not (settings.ASOCIO_DEMO or servicii.cheia(s)):
        messages.error(request, _("Adaugă întâi cheia API."))
        return redirect("asistent_setari")
    servicii.porneste_sau_opreste(request, s, porneste)
    messages.success(request, _("Asistentul e pornit.") if porneste else _("Asistentul e oprit. Cheia rămâne până o ștergi."))
    return redirect("asistent_setari")


@sensitive_post_parameters("cheie", "parola")
@require_POST
@configurare
def cheie(request):
    if settings.ASOCIO_DEMO:
        raise Http404
    s = SetariAsistent.curente()
    form = CheieForm(request.POST)
    if form.is_valid():
        cont, ip = request.user.email or request.user.telefon or request.user.username, ip_client(request)
        if limitare.blocat(cont, ip):
            form.add_error("parola", _("Prea multe încercări. Așteaptă câteva minute."))
        elif not request.user.check_password(form.cleaned_data["parola"]):
            limitare.esec(cont, ip)
            form.add_error("parola", _("Parola nu e corectă."))
        else:
            eroare = servicii.verifica_cheia(form.cleaned_data["cheie"], s.model)
            if eroare:
                form.add_error("cheie", MESAJE.get(eroare, MESAJE["retea"]))
            else:
                servicii.pune_cheia(request, s, form.cleaned_data["cheie"])
                messages.success(request, _("Cheia funcționează și e salvată criptat."))
                return redirect("asistent_setari")
    return _pagina_setari(request, s, cheie_form=form)


@require_POST
@configurare
def cheie_sterge(request):
    servicii.sterge_cheia(request, SetariAsistent.curente())
    messages.success(request, _("Cheia a fost ștearsă, iar asistentul e oprit. Șterge-o și din contul de la furnizor dacă nu o mai folosești."))
    return redirect("asistent_setari")
