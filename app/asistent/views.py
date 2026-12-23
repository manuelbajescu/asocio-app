"""The president's assistant: requests, the review of each kind of draft, settings."""
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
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
from .demo import ciorna_demo, exemplu
from .forms import CerereForm, CheieForm, ListaForm, PreferinteForm
from .furnizori import MESAJE, EroareFurnizor
from .models import Ciorna, Poza, SetariAsistent
from .sarcini import RASPUNS, SARCINI, dirijare
from .sarcini.formulare import SarcinaFormular, pune_poza
from .sarcini.pv import sedinte_posibile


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

@require_http_methods(["GET", "POST"])
@folosire
def asistent(request):
    """The free request, the tasks and the drafts."""
    form = CerereForm(request.POST or None, request.FILES or None)
    if request.method == "POST":
        if settings.ASOCIO_DEMO:
            return redirect("asistent")
        if form.is_valid():
            return _creeaza(request, form)
    servicii.expira()
    ciorne = list(Ciorna.objects.select_related("sedinta")[:50])
    for c in ciorne:
        if c.stare == Ciorna.Stare.GATA and c.sarcina in SARCINI:
            c.de_verificat = SARCINI[c.sarcina].de_verificat(c)
    return render(request, "asistent/asistent.html", {
        "nav": "asistent", "form": form, "max_poze": servicii.MAX_POZE, "sarcini": SARCINI.values(), "ciorne": ciorne,
        "consum": _consum(SetariAsistent.curente())})


def _creeaza(request, form, sarcina=""):
    d = form.cleaned_data
    c = servicii.creeaza_ciorna(request, d["poze"], d["text"].strip(), sarcina, d.get("sedinta"))
    return redirect("asistent_ciorna", cod=c.cod)


@require_http_methods(["GET", "POST"])
@folosire
def cerere_noua(request, cod):
    """A request for a task chosen by the president."""
    if cod == "lista":
        return redirect("asistent_import")
    sarcina = SARCINI.get(cod)
    if sarcina is None and not (settings.ASOCIO_DEMO and cod == RASPUNS):
        raise Http404
    ctx = {"nav": "asistent", "sarcina": sarcina, "max_poze": servicii.MAX_POZE,
           "fara_sedinta": bool(sarcina and sarcina.cu_sedinta) and not sedinte_posibile().exists()}
    if settings.ASOCIO_DEMO:  # the demo's password is public: a ready example, nothing sent
        if request.method == "POST" and not ctx["fara_sedinta"]:
            return redirect("asistent_ciorna", cod=ciorna_demo(request.user, cod).cod)
        return render(request, "asistent/cerere_noua.html", {**ctx, "exemplu": exemplu(cod)})
    initial = {"sedinta": request.GET.get("sedinta")}
    if din := request.GET.get("din"):  # a request that wasn't enough: the president adds to it
        try:
            veche = Ciorna.objects.filter(cod=din).first()
        except ValidationError:
            veche = None
        if veche:
            initial.update(text=veche.text, sedinta=veche.sedinta_id or initial["sedinta"])
    form = CerereForm(request.POST or None, request.FILES or None, sarcina=sarcina, initial=initial)
    if request.method == "POST" and form.is_valid():
        return _creeaza(request, form, cod)
    return render(request, "asistent/cerere_noua.html", {**ctx, "form": form})


@require_http_methods(["GET", "POST"])
@folosire
def lista_noua(request):
    if settings.ASOCIO_DEMO:  # the demo's password is public: no uploads, a fictional list and a ready answer
        if request.method == "POST":
            return redirect("asistent_ciorna", cod=ciorna_demo(request.user).cod)
        return render(request, "asistent/lista_noua.html", {"nav": "asistent"})
    form = ListaForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        c = servicii.creeaza_ciorna(request, form.cleaned_data["poze"], sarcina="lista",
                                    scara=form.cleaned_data["scara"].strip())
        return redirect("asistent_ciorna", cod=c.cod)
    return render(request, "asistent/lista_noua.html", {
        "nav": "asistent", "form": form, "max_poze": servicii.MAX_POZE, "scari": Scara.objects.all()})


@require_http_methods(["GET", "POST"])
@folosire
def ciorna(request, cod):
    servicii.expira()
    c = Ciorna.objects.filter(cod=cod).select_related("sedinta").first()
    if c is None:  # saved or given up, perhaps from another tab
        return _nu_mai_exista(request)
    if c.stare != Ciorna.Stare.GATA:
        return _in_curs(request, c, c.eroare)
    if c.sarcina == RASPUNS:
        return render(request, "asistent/raspuns.html", {
            "nav": "asistent", "c": c, "poze": c.poze.filter(pregatita=True),
            "linkuri": dirijare.linkuri(c.date.get("pagini", []))})
    sarcina = SARCINI[c.sarcina]
    if sarcina.cu_sedinta and not sedinte_posibile().filter(pk=c.sedinta_id).exists():
        return _in_curs(request, c, "sedinta")  # published, or cancelled, since the draft was made
    if isinstance(sarcina, SarcinaFormular):
        return _verifica_formular(request, c, sarcina)
    if c.sarcina == "lista":
        return _verifica_lista(request, c)
    return _verifica_randuri(request, c, sarcina)


def _nu_mai_exista(request):
    messages.info(request, _("Ciorna nu mai există. A fost deja salvată sau ștearsă."))
    return redirect("asistent")


def _in_curs(request, c, eroare):
    nimic = eroare == "nimic" and c.sarcina in SARCINI
    mesaj = "nimic_poze" if nimic and c.poze.exists() else eroare
    return render(request, "asistent/in_curs.html", {
        "nav": "asistent", "c": c, "eroare": eroare, "mesaj": MESAJE.get(mesaj, MESAJE["intrerupta"]),
        "exemplu": SARCINI[c.sarcina].exemplu if nimic else "", "corecteaza": nimic and c.text,
        "sedinte": sedinte_posibile() if eroare == "alege_sedinta" else (),
        "de_reincercat": eroare not in ("sedinta", "fara_sedinta", "nimic", "nu_e_lista", "poza")})


def _pastrata(request, c):
    messages.success(request, _("Ciorna e salvată. O găsești în pagina asistentului."))
    return redirect("asistent_ciorna", cod=c.cod)


def _verifica_formular(request, c, sarcina):
    """A draft that is one of the app's forms, filled in."""
    post = request.method == "POST"
    forme, randuri = sarcina.deschide(c, request.POST if post else None, request.FILES if post else None)
    poze = c.poze.filter(pregatita=True)
    if post and request.POST.get("actiune") != "salveaza":
        sarcina.pastreaza(c, forme, randuri)
        c.save(update_fields=["date"])
        return _pastrata(request, c)
    alese = [f for f, inclus in randuri if inclus]
    if post and all([f.is_valid() for f in (*forme, *alese)]):  # a list: every form shows its errors
        if sarcina.poza_atasata is not None and "cu_poza" in request.POST:
            pune_poza(c, forme[0])
        try:
            with servicii.finalizare(request, c):
                url, mesaj = sarcina.salveaza(request, forme, alese)
        except Ciorna.DoesNotExist:
            return _nu_mai_exista(request)
        messages.success(request, mesaj)
        return redirect(url)
    return render(request, "asistent/verifica_formular.html", {
        "nav": "asistent", "c": c, "sarcina": sarcina, "forme": forme, "randuri": randuri, "poze": poze,
        "erori": [_("Mai e ceva de corectat mai jos. Nu am salvat nimic în aplicație.")] if post else [],
        "lipsa": [] if post else [sarcina.eticheta(forme, n) for n in c.date.get("lipsa", [])],
        "poza_de_atasat": sarcina.poza_atasata is not None and poze.count() == 1,
        "cu_poza": "cu_poza" in request.POST if post else sarcina.poza_atasata})


def _verifica_randuri(request, c, sarcina):
    """Minutes, decisions and changes to the records: rows checked by the task itself."""
    erori, inlocuire = [], c.sarcina == "pv" and sarcina.cere_inlocuire(c)
    if request.method == "POST":
        sarcina.pastreaza(c, request.POST)
        c.save(update_fields=["date"])
        if request.POST.get("actiune") != "salveaza":
            return _pastrata(request, c)
        analiza = sarcina.analizeaza(c)
        if any(v.get("erori") or v.get("blocat") for v in analiza):
            erori.append(_("Mai e ceva de corectat mai jos. Nu am salvat nimic în aplicație."))
        elif inlocuire and "inlocuieste" not in request.POST:
            erori.append(_("Textul din proiect a fost modificat de mână. Bifează jos dacă vrei să-l înlocuiești."))
        elif c.sarcina != "pv" and not any(v["de_salvat"] if "de_salvat" in v else v["r"]["inclus"] for v in analiza):
            erori.append(_("Nu ai bifat nimic de salvat."))
        else:
            try:
                with servicii.finalizare(request, c):
                    url, mesaj = sarcina.salveaza(request, c)
            except Ciorna.DoesNotExist:
                return _nu_mai_exista(request)
            except EroareFurnizor as exc:
                return _in_curs(request, c, exc.cod)
            messages.success(request, mesaj)
            return redirect(url)
    return render(request, f"asistent/verifica_{'date' if c.sarcina == 'date' else 'pv'}.html", {
        "nav": "asistent", "c": c, "s": c.sedinta, "sarcina": sarcina, "randuri": sarcina.analizeaza(c), "erori": erori,
        "poze": c.poze.filter(pregatita=True), "inlocuire": inlocuire,
        "inlocuire_bifata": "inlocuieste" in request.POST})


def _verifica_lista(request, c):
    erori = []
    if request.method == "POST":
        servicii.salveaza_randuri(c, request.POST)
        if request.POST.get("actiune") != "importa":
            return _pastrata(request, c)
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
    pk = request.POST.get("sedinta", "")
    servicii.reincearca(c, sedinte_posibile().filter(pk=pk).first() if pk.isascii() and pk.isdigit() else None)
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
