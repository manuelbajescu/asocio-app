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

from . import demo, discutie as discutii, lista, servicii, situatie
from .demo import ciorna_demo, exemplu
from .forms import AcordForm, CerereForm, CheieForm, ListaForm, MesajForm, PreferinteForm
from .furnizori import MESAJE, EroareFurnizor
from .models import Ciorna, Poza, SetariAsistent
from .pagini import PAGINI, linkuri
from .sarcini import SARCINI
from .sarcini.formulare import SarcinaFormular, pune_poza
from .sarcini.pv import sedinte_posibile
from .unelte import amprenta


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


# --- The conversation --------------------------------------------------------------------------

def _discutie(request, eroare: str = ""):
    """What the chat window shows, on any page."""
    d = discutii.curenta(request.user)
    mesaje = list(d.mesaje.prefetch_related("poze")) if d else []
    ciorne = {str(c.cod): c for c in d.ciorne.filter(stare=Ciorna.Stare.GATA).select_related("sedinta")} if d else {}
    ultima = {cod: m.pk for m in mesaje for cod in m.date.get("ciorne", [])}
    for m in mesaje:
        # A draft shows its present content, so only under the last message that changed it.
        m.ciorne_aratate = [_card(ciorne[cod]) for cod in m.date.get("ciorne", [])
                            if cod in ciorne and ultima[cod] == m.pk]
        m.linkuri = linkuri(m.date.get("pagini", []))
        m.recomandari = [{**r, "din": PAGINI[r["sursa"]][1] if r.get("sursa") in PAGINI else ""}
                         for r in m.date.get("recomandari", [])]
    return {"d": d, "mesaje": mesaje, "ultimul": mesaje[-1] if mesaje else None, "eroare_mesaj": eroare,
            "semnale": () if mesaje else situatie.semnale()[:3],
            "inceputuri": () if mesaje else demo.INCEPUTURI() if settings.ASOCIO_DEMO else (
                _("Ce am de făcut?"), _("Vreau să pregătesc o ședință."), _("Scrie un anunț pentru proprietari.")),
            "plina": discutii.plina(d), "mesaj_eroare": MESAJE.get(d.eroare, MESAJE["intrerupta"]) if d and d.eroare else ""}


def _card(c):
    sarcina = SARCINI[c.sarcina]
    return {"c": c, "rezumat": sarcina.rezumat(c), "de_verificat": sarcina.de_verificat(c)}


def _raspuns_discutie(request, eroare=""):
    if request.headers.get("X-Asistent") != "1":  # sent without JavaScript, from the assistant's page
        if eroare:
            messages.error(request, eroare)
        return redirect("asistent")
    r = render(request, "asistent/_discutie.html", _discutie(request, eroare))
    r["Cache-Control"] = "no-store"
    return r


@require_GET
@folosire
def discutie(request):
    return _raspuns_discutie(request)


@require_POST
@folosire
def discutie_trimite(request):
    if settings.ASOCIO_DEMO:  # the demo's password is public: only the prepared lines, nothing kept from the visitor
        demo.discuta(request.user, request.POST.get("text", ""))
        return _raspuns_discutie(request)
    form = MesajForm(request.POST, request.FILES)
    if not form.is_valid():
        return _raspuns_discutie(request, " ".join(e for erori in form.errors.values() for e in erori))
    d = form.cleaned_data
    if discutii.trimite(request, d["text"].strip(), d["poze"], d["cale"]) is None:
        return _raspuns_discutie(request, _("Așteaptă răspunsul la mesajul dinainte sau începe o discuție nouă."))
    return _raspuns_discutie(request)


@require_POST
@folosire
def discutie_noua(request):
    d = discutii.curenta(request.user)
    if d:
        discutii.incheie(d)
    return _raspuns_discutie(request)


@require_POST
@folosire
def discutie_reincearca(request):
    d = discutii.curenta(request.user)
    if d:
        discutii.reincearca(d)
    return _raspuns_discutie(request)


# --- Drafts ------------------------------------------------------------------------------------

@require_GET
@folosire
def asistent(request):
    """The conversation, the tasks and the drafts."""
    servicii.expira()
    ciorne = list(Ciorna.objects.filter(sarcina__in=SARCINI).select_related("sedinta")[:50])
    for c in ciorne:
        if c.stare == Ciorna.Stare.GATA:
            c.de_verificat = SARCINI[c.sarcina].de_verificat(c)
    return render(request, "asistent/asistent.html", {
        "nav": "asistent", "sarcini": SARCINI.values(), "ciorne": ciorne, "fara_fereastra": True,
        "consum": servicii.consum(SetariAsistent.curente()), "prin_serviciu": _prin_serviciu(),
        **_discutie(request)})


@require_http_methods(["GET", "POST"])
@folosire
def cerere_noua(request, cod):
    """A request for a task chosen by the president."""
    if cod == "lista":
        return redirect("asistent_import")
    sarcina = SARCINI.get(cod)
    if sarcina is None:
        raise Http404
    ctx = {"nav": "asistent", "sarcina": sarcina, "max_poze": servicii.MAX_POZE,
           "fara_sedinta": sarcina.cu_sedinta and not sedinte_posibile().exists()}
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
        d = form.cleaned_data
        c = servicii.creeaza_ciorna(request, cod, d["poze"], d["text"].strip(), d.get("sedinta"))
        return redirect("asistent_ciorna", cod=c.cod)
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
        c = servicii.creeaza_ciorna(request, "lista", form.cleaned_data["poze"],
                                    scara=form.cleaned_data["scara"].strip())
        return redirect("asistent_ciorna", cod=c.cod)
    return render(request, "asistent/lista_noua.html", {
        "nav": "asistent", "form": form, "max_poze": servicii.MAX_POZE, "scari": Scara.objects.all()})


@require_http_methods(["GET", "POST"])
@folosire
def ciorna(request, cod):
    servicii.expira()
    c = Ciorna.objects.filter(cod=cod, sarcina__in=SARCINI).select_related("sedinta").first()
    if c is None:  # saved or given up, perhaps from another tab
        return _nu_mai_exista(request)
    if c.stare != Ciorna.Stare.GATA:
        return _in_curs(request, c, c.eroare)
    c.versiune = amprenta(c)
    if request.method == "POST" and request.POST.get("versiune", c.versiune) != c.versiune:
        # The rows are told apart by their place, so a form of an older version could put a text on another row.
        messages.error(request, _("Ciorna s-a schimbat între timp, din discuția cu asistentul sau din altă fereastră. Nu am salvat nimic. Uită-te încă o dată."))
        return redirect("asistent_ciorna", cod=c.cod)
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
        "de_reincercat": eroare not in ("sedinta", "nimic", "nu_e_lista", "poza")})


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
                servicii.noteaza(c, mesaj, url)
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
                    servicii.noteaza(c, mesaj, url)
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
    servicii.reincearca(get_object_or_404(Ciorna, cod=cod))
    return redirect("asistent_ciorna", cod=cod)


@require_POST
@folosire
def ciorna_renunta(request, cod):
    c = get_object_or_404(Ciorna, cod=cod)
    servicii.noteaza(c, _("Ai șters ciorna: {titlu}.").format(titlu=str(c.titlu).lower()))
    servicii.sterge_ciorna(c)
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

def _prin_serviciu() -> bool:
    """No key to give and nothing to choose. The demo shows the assistant this way too."""
    return settings.ASOCIO_DEMO or bool(servicii.adresa_serviciu())


def _pagina_setari(request, s, cheie_form=None, pref_form=None, acord_form=None):
    serviciu = _prin_serviciu()
    return render(request, "asistent/setari.html", {
        "nav": "asistent", "s": s, "are_cheie": bool(servicii.cheia(s)), "serviciu": serviciu,
        "pornit": servicii.activ(), "consum": servicii.consum(s), "prin_serviciu": serviciu,
        "acord_form": acord_form or AcordForm(serviciu=serviciu),
        "cheie_form": cheie_form or CheieForm(), "pref_form": pref_form or PreferinteForm(instance=s),
        "inlocuieste": bool(cheie_form) or "inlocuieste" in request.GET})


@require_http_methods(["GET", "POST"])
@configurare
def setari(request):
    s = SetariAsistent.curente()
    if request.method == "GET" or _prin_serviciu():  # with the service, the server chooses these
        return _pagina_setari(request, s)
    form = PreferinteForm(request.POST, instance=s)
    if form.is_valid():
        servicii.salveaza_preferinte(request, s, form.cleaned_data["model"], form.cleaned_data["limita_usd"])
        messages.success(request, _("Setările au fost salvate."))
        return redirect("asistent_setari")
    return _pagina_setari(request, SetariAsistent.curente(), pref_form=form)


@require_POST
@configurare
def stare(request):
    s = SetariAsistent.curente()
    porneste, serviciu = request.POST.get("activ") == "1", bool(servicii.adresa_serviciu())
    if porneste and not settings.ASOCIO_DEMO:
        if not serviciu and not servicii.cheia(s):
            messages.error(request, _("Adaugă întâi cheia API."))
            return redirect("asistent_setari")
        form = AcordForm(request.POST, serviciu=serviciu)
        if not form.is_valid():
            return _pagina_setari(request, s, acord_form=form)
    servicii.porneste_sau_opreste(request, s, porneste)
    messages.success(request, _("Asistentul e pornit. Îl deschizi de oriunde, din butonul din dreapta jos.") if porneste
                     else _("Asistentul e oprit. Nu mai pleacă nimic la furnizor."))
    return redirect("asistent_setari")


@sensitive_post_parameters("cheie", "parola")
@require_POST
@configurare
def cheie(request):
    if _prin_serviciu():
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
    messages.success(request, _("Cheia a fost ștearsă. Șterge-o și din contul de la furnizor dacă nu o mai folosești."))
    return redirect("asistent_setari")
