"""The association's documents: versioned publishing and proof of information (spec 5.C).

The board sees tracking per owner (sent, delivered, opened, acknowledged, on paper);
the owner reads the document and confirms "I acknowledge" with a one-time code
(the `verificare` app), not just a click.
"""
import mimetypes

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from asociatie import permisiuni
from asociatie.audit import jurnal
from asociatie.models import Asociatie
from asociatie.permisiuni import cere, poate
from verificare import flux
from verificare.semnatura import hash_cu_semnatura
from verificare.servicii import afisare_contact

from . import servicii
from .forms import BorderouForm, ContinutForm, DocumentForm, HartieForm, RetrageForm
from .models import Document, Informare, Notificare, Versiune
from django.utils.translation import gettext as _, gettext_lazy, ngettext
from core import limba

FILTRE = [
    ("toti", gettext_lazy("Toți"), None),
    ("nedeschis", gettext_lazy("Nedeschis"), {"trimis", "livrat", "nenotificat", "eroare"}),
    ("deschis", gettext_lazy("Deschis, fără confirmare"), {"deschis"}),
    ("confirmat", gettext_lazy("Confirmat"), {"confirmat", "hartie"}),
]


# --- Permissions ---------------------------------------------------------------------

def vizibil(user, doc: Document) -> bool:
    if poate(user, "vede_documente_toate"):
        return True
    if not poate(user, "vede_documente") or doc.stare == Document.Stare.CIORNA:
        return False
    if doc.destinatari == Document.Destinatari.PROPRIETARI:
        return True
    p = permisiuni.persoana(user)
    return p is not None and Informare.objects.filter(versiune__document=doc, persoana=p).exists()


def _document(request, pk, verificare=vizibil):
    doc = get_object_or_404(Document, pk=pk)
    if not verificare(request.user, doc):
        raise PermissionDenied
    return doc


def _poate_publica(user):
    return poate(user, "publica_documente")


def _informarea_mea(request, v: Versiune | None):
    p = permisiuni.persoana(request.user)
    if p is None or v is None:
        return None
    return v.informari.filter(persoana=p).first()


def _fisier(f, nume=None):
    if not f:
        raise Http404
    tip = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
    return FileResponse(f.open("rb"), content_type=tip, filename=nume)


# --- List ----------------------------------------------------------------------------

@cere("vede_documente")
@require_GET
def lista(request):
    toate = poate(request.user, "vede_documente_toate")
    qs = Document.objects.prefetch_related("versiuni").order_by("-publicat_la", "-creat_la")
    if not toate:
        qs = qs.filter(stare=Document.Stare.PUBLICAT)
    p = permisiuni.persoana(request.user)
    ale_mele = {}
    if p is not None:
        for inf in Informare.objects.filter(persoana=p).select_related("versiune"):
            ale_mele[inf.versiune_id] = inf
    randuri, de_confirmat = [], []
    for d in qs:
        v = d.versiune_publicata() or d.versiune_curenta()
        inf = ale_mele.get(v.pk) if v else None
        if not toate and d.destinatari != Document.Destinatari.PROPRIETARI and inf is None:
            continue
        r = {"d": d, "v": v, "inf": inf}
        if toate and d.publicat and v and v.publicata_la:
            r["st"] = servicii.statistici(v)[0]
        if inf and d.publicat and d.cere_confirmare and not inf.confirmat_la:
            de_confirmat.append(r)
        randuri.append(r)
    publicate = [r for r in randuri if r["d"].stare == Document.Stare.PUBLICAT]
    return render(request, "documente/lista.html", {
        "nav": "documente", "publicate": publicate, "de_confirmat": de_confirmat,
        "ciorne": [r for r in randuri if r["d"].stare == Document.Stare.CIORNA],
        "retrase": [r for r in randuri if r["d"].stare == Document.Stare.RETRAS],
        "vede_tot": toate, "poate_publica": _poate_publica(request.user),
    })


# --- Create and edit ----------------------------------------------------------------

@cere("publica_documente")
@require_http_methods(["GET", "POST"])
def nou(request):
    initial = {}
    if request.GET.get("sedinta", "").isdigit():
        initial["sedinta"] = request.GET["sedinta"]
    form = DocumentForm(request.POST or None, initial=initial)
    cform = ContinutForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid() and cform.is_valid():
        doc = form.save(commit=False)
        doc.creat_de = request.user
        doc.save()
        servicii.salveaza_versiune(request, doc, text=cform.cleaned_data["text"].strip(),
                                   fisier=cform.cleaned_data.get("fisier"))
        jurnal(request, "document_creat", f"Document nou (ciornă): „{doc.titlu}”")
        messages.success(request, _("Documentul a fost salvat ca ciornă. Verifică-l, apoi publică-l."))
        return redirect("document", pk=doc.pk)
    return render(request, "documente/form.html", {
        "form": form, "cform": cform, "titlu": _("Document nou"), "nav": "documente",
        "nota": _("Documentul rămâne ciornă, vizibil doar conducerii, până îl publici.")})


@login_required
@require_http_methods(["GET", "POST"])
def editeaza(request, pk):
    doc = _document(request, pk, lambda u, d: _poate_publica(u) and d.stare == Document.Stare.CIORNA)
    v = doc.versiune_curenta()
    form = DocumentForm(request.POST or None, instance=doc)
    cform = ContinutForm(request.POST or None, request.FILES or None, are_fisier=bool(v.fisier),
                         initial={"text": v.text})
    if request.method == "POST" and form.is_valid() and cform.is_valid():
        form.save()
        servicii.inlocuieste_ciorna(request, v, text=cform.cleaned_data["text"].strip(),
                                    fisier=cform.cleaned_data.get("fisier"),
                                    sterge_fisier=cform.cleaned_data.get("sterge_fisier"))
        jurnal(request, "document_editat", f"Ciornă modificată: „{doc.titlu}”")
        messages.success(request, _("Modificările au fost salvate."))
        return redirect("document", pk=doc.pk)
    return render(request, "documente/form.html", {
        "form": form, "cform": cform, "titlu": _("Editează ciorna"), "nav": "documente", "v": v, "doc": doc})


@login_required
@require_http_methods(["GET", "POST"])
def versiune_noua(request, pk):
    doc = _document(request, pk, lambda u, d: _poate_publica(u) and d.stare == Document.Stare.PUBLICAT)
    anterior = doc.versiune_curenta()
    cform = ContinutForm(request.POST or None, request.FILES or None, cu_nota=True, initial={"text": anterior.text})
    if request.method == "POST" and cform.is_valid():
        fisier = cform.cleaned_data.get("fisier")
        if not fisier and anterior.fisier and not cform.cleaned_data.get("sterge_fisier"):
            fisier = None  # new version without a new file: only the text changes
        v = servicii.salveaza_versiune(request, doc, text=cform.cleaned_data["text"].strip(), fisier=fisier,
                                       nota=cform.cleaned_data.get("nota", ""))
        if v.amprenta == anterior.amprenta:
            if v.fisier:
                v.fisier.delete(save=False)
            v.delete()
            cform.add_error(None, _("Conținutul e identic cu versiunea publicată. Schimbă textul sau încarcă alt fișier."))
        else:
            n, rez = servicii.publica(request, doc, trimite_electronic=request.POST.get("electronic") == "1")
            messages.success(request, _("Versiunea {numar} a fost publicată. Confirmările versiunii anterioare "
                                        "rămân în istoric; {n} persoane trebuie să confirme din nou.").format(
                                 numar=v.numar, n=n) + _text_trimitere(rez))
            return redirect("document", pk=doc.pk)
    return render(request, "documente/versiune_noua.html", {
        "cform": cform, "doc": doc, "anterior": anterior, "nav": "documente"})


# --- Document page ------------------------------------------------------------------

def _context_cititor(request, doc, v, inf, vp=None):
    vp = vp or (flux.pas(request, inf.persoana, **_args_verificare(v)) if inf and not inf.confirmat_la else None)
    return {
        "doc": doc, "v": v, "inf": inf, "vp": vp, "nav": "documente",
        "pasi": _pasi(inf, doc),
        "versiuni_vechi": [x for x in doc.versiuni.filter(publicata_la__isnull=False) if x.pk != v.pk],
        "actiune": reverse("document_confirma", args=[doc.pk]),
        "url_fisier": reverse("document_fisier", args=[doc.pk, v.numar]),
    }


def _args_verificare(v):
    return {"scop": servicii.SCOP_CONFIRMARE, "obiect": servicii.obiect_verificare(v),
            "descriere": servicii.descriere_confirmare(v), "hash_continut": v.amprenta, "bifa_obligatorie": True,
            "semnatura": v.document.cere_semnatura}


def _pasi(inf, doc):
    """The "Proof of information" steps from the mobile mockup."""
    if inf is None:
        return []
    notif = sorted(inf.notificari_bune(), key=lambda n: n.trimis_la)
    canale = _(" și ").join(sorted({n.get_canal_display().lower() if n.canal == "email" else "SMS" for n in notif}))
    livrat = next((n.livrat_la for n in notif if n.livrat_la), None)
    deschis = inf.deschis_la or next((n.deschis_la for n in notif if n.deschis_la), None)
    pasi = [
        {"eticheta": _("Trimis"), "cand": notif[0].trimis_la if notif else inf.versiune.publicata_la,
         "detaliu": canale or _("în aplicație"), "gata": True},
        {"eticheta": _("Livrat"), "cand": livrat,
         "detaliu": "" if livrat else (_("raport de livrare în așteptare") if notif else _("în aplicație")),
         "gata": bool(livrat) or not notif},
        {"eticheta": _("Deschis"), "cand": deschis, "detaliu": "" if deschis else _("încă nu"), "gata": bool(deschis)},
    ]
    if doc.cere_confirmare or inf.confirmat_la:
        conf = inf.confirmat_la
        pasi.append({"eticheta": _("Am luat la cunoștință"), "cand": conf,
                     "detaliu": (_("pe borderou, pe hârtie") if inf.mod == Informare.Mod.HARTIE else _("verificat cu cod"))
                     if conf else _("Așteaptă confirmarea ta"), "gata": bool(conf), "curent": not conf})
    if doc.cere_semnatura:
        semnat = inf.confirmat_la if (inf.semnatura is not None or inf.mod == Informare.Mod.HARTIE) else None
        pasi.append({"eticheta": _("Semnat"), "cand": semnat,
                     "detaliu": (_("pe borderou, pe hârtie") if inf.mod == Informare.Mod.HARTIE
                                 else _("semnătură olografă pe ecran")) if semnat
                     else _("Semnezi odată cu confirmarea"), "gata": bool(semnat)})
    return pasi


@login_required
@require_GET
def document(request, pk):
    doc = _document(request, pk)
    v = doc.versiune_publicata() if doc.publicat or doc.stare == Document.Stare.RETRAS else doc.versiune_curenta()
    v = v or doc.versiune_curenta()
    inf = _informarea_mea(request, v) if doc.stare != Document.Stare.CIORNA else None
    toate = poate(request.user, "vede_documente_toate")
    if toate and request.GET.get("vezi") != "cititor":
        return _pagina_conducere(request, doc, v, inf)
    if inf and doc.publicat:
        servicii.marcheaza_deschis(inf)
    return render(request, "documente/document_cititor.html", _context_cititor(request, doc, v, inf))


def _pagina_conducere(request, doc, v, inf):
    ctx = {"doc": doc, "v": v, "inf_mea": inf, "nav": "documente", "poate_publica": _poate_publica(request.user),
           "poate_borderou": poate(request.user, "inregistreaza_borderou"),
           "versiuni": doc.versiuni.all(), "url_fisier": reverse("document_fisier", args=[doc.pk, v.numar])}
    if v.publicata_la:
        st, informari = servicii.statistici(v)
        f = request.GET.get("f", "toti")
        filtru = next((x for x in FILTRE if x[0] == f), FILTRE[0])
        numere = {"toti": st["total"], "nedeschis": st["nedeschis"], "deschis": st["deschis_neconfirmat"],
                  "confirmat": st["confirmat_total"]}
        informari.sort(key=lambda i: (min((a.numar_sortare for a in i.apartamente.all()), default=10**6),
                                      i.persoana.nume))
        ctx.update(st=st, f=filtru[0],
                   filtre=[{"id": x[0], "eticheta": x[1], "n": numere[x[0]]} for x in FILTRE],
                   randuri=[i for i in informari if filtru[2] is None or i.nivel[0] in filtru[2]],
                   de_reamintit=st["neconfirmat"], hartie_form=HartieForm())
    return render(request, "documente/document_conducere.html", ctx)


@login_required
@require_POST
def confirma(request, pk):
    doc = _document(request, pk)
    v = doc.versiune_publicata()
    inf = _informarea_mea(request, v)
    if not doc.publicat or inf is None:
        raise PermissionDenied
    if inf.confirmat_la:
        return redirect(reverse("document", args=[doc.pk]) + "?vezi=cititor")
    vp = flux.pas(request, inf.persoana, **_args_verificare(v))
    if vp.verificat:
        servicii.confirma(request, inf, vp.verificare, semnatura_png=vp.semnatura_png)
        messages.success(request, _("Gata. Confirmarea ta e înregistrată în jurnalul asociației."))
        return redirect(reverse("document", args=[doc.pk]) + "?vezi=cititor#dovada")
    if vp.redirect:
        return redirect(reverse("document", args=[doc.pk]) + "?vezi=cititor#dovada")
    return render(request, "documente/document_cititor.html", _context_cititor(request, doc, v, inf, vp))


@login_required
@require_GET
def fisier(request, pk, numar):
    doc = _document(request, pk)
    v = get_object_or_404(Versiune, document=doc, numar=numar)
    if v.publicata_la is None and not poate(request.user, "vede_documente_toate"):
        raise Http404
    inf = _informarea_mea(request, v)
    if inf and doc.publicat:
        servicii.marcheaza_deschis(inf)
    return _fisier(v.fisier, v.nume_fisier or None)


# --- Publishing and notifications ------------------------------------------------------

def _text_trimitere(rez):
    if not rez:
        return ""
    parti = []
    if rez["email"]:
        parti.append(ngettext("{n} e-mail", "{n} e-mailuri", rez["email"]).format(n=rez["email"]))
    if rez["sms"]:
        parti.append(ngettext("{n} SMS", "{n} SMS-uri", rez["sms"]).format(n=rez["sms"]))
    if parti:
        text = " " + _("Trimise: {lista}.").format(lista=_(" și ").join(parti))
    else:
        text = " " + _("Nu s-a trimis nimic electronic.")
    if rez["erori"]:
        text += " " + _("{erori} trimiteri au eșuat.").format(erori=rez["erori"])
    return text


@login_required
@require_http_methods(["GET", "POST"])
def publica(request, pk):
    doc = _document(request, pk, lambda u, d: _poate_publica(u))
    if doc.stare != Document.Stare.CIORNA:
        return redirect("document", pk=doc.pk)
    v = doc.versiune_curenta()
    lista_dest = servicii._lista_destinatari(doc)
    cu_acord = sum(1 for r in lista_dest if r["persoana"].acorduri.filter(retras_la__isnull=True).exists())
    if request.method == "POST":
        n, rez = servicii.publica(request, doc, trimite_electronic=request.POST.get("electronic") == "1")
        messages.success(request, _("Documentul a fost publicat pentru {n} persoane.").format(n=n) + _text_trimitere(rez))
        return redirect("document", pk=doc.pk)
    return render(request, "documente/publica.html", {
        "doc": doc, "v": v, "nav": "documente", "n": len(lista_dest), "cu_acord": cu_acord})


@login_required
@require_POST
def reamintire(request, pk):
    doc = _document(request, pk, lambda u, d: _poate_publica(u) and d.publicat)
    rez = servicii.trimite_notificari(request, doc.versiune_publicata(), reamintire=True)
    if rez["persoane"]:
        messages.success(request, _("Reamintire trimisă către {persoane} persoane.").format(persoane=rez["persoane"])
                         + _text_trimitere(rez))
    else:
        messages.info(request, _("Nu am avut cui trimite: cei neconfirmați fie nu au acord pentru e-mail / SMS, "
                               "fie au primit un mesaj în ultimele 12 ore. Pentru ei folosește borderoul pe hârtie."))
    return redirect("document", pk=doc.pk)


@login_required
@require_http_methods(["GET", "POST"])
def retrage(request, pk):
    doc = _document(request, pk, lambda u, d: _poate_publica(u) and d.publicat)
    form = RetrageForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        servicii.retrage(request, doc, form.cleaned_data["motiv"])
        messages.success(request, _("Documentul a fost retras. Rămâne în istoric, cu toate confirmările."))
        return redirect("document", pk=doc.pk)
    return render(request, "asociatie/form.html", {
        "form": form, "titlu": f"Retrage „{doc.titlu}”", "nav": "documente",
        "nota": _("Documentul nu mai apare proprietarilor ca valabil, dar nu se șterge: confirmările rămân ca dovadă.")})


@login_required
@require_POST
def sterge_ciorna(request, pk):
    doc = _document(request, pk, lambda u, d: _poate_publica(u) and d.stare == Document.Stare.CIORNA)
    for v in doc.versiuni.all():
        if v.fisier:
            v.fisier.delete(save=False)
        v.delete()
    jurnal(request, "document_sters", f"Ciornă ștearsă: „{doc.titlu}”")
    doc.delete()
    messages.success(request, _("Ciorna a fost ștearsă."))
    return redirect("documente")


# --- Paper: acknowledgement sheet -------------------------------------------------------

@login_required
@require_GET
@limba.romana  # official document: always in Romanian
def borderou(request, pk):
    doc = _document(request, pk, lambda u, d: poate(u, "vede_documente_toate") and d.publicat)
    v = doc.versiune_publicata()
    _, informari = servicii.statistici(v)
    informari.sort(key=lambda i: (min((a.numar_sortare for a in i.apartamente.all()), default=10**6), i.persoana.nume))
    doar = request.GET.get("doar") == "neconfirmati"
    if doar:
        informari = [i for i in informari if not i.confirmat_la]
    return render(request, "documente/borderou.html", {
        "doc": doc, "v": v, "informari": informari, "a": Asociatie.curenta(), "doar": doar,
        "azi": timezone.localdate()})


@login_required
@require_POST
def hartie(request, pk, inf_pk):
    doc = _document(request, pk, lambda u, d: poate(u, "inregistreaza_borderou") and d.publicat)
    inf = get_object_or_404(Informare, pk=inf_pk, versiune=doc.versiune_publicata())
    if request.POST.get("anuleaza") == "1":
        servicii.confirma_pe_hartie(request, inf, None, anuleaza=True)
        messages.success(request, _("Am anulat semnătura pe borderou pentru {persoana}.").format(persoana=inf.persoana))
    else:
        form = HartieForm(request.POST)
        data = form.cleaned_data["data"] if form.is_valid() else timezone.localdate()
        servicii.confirma_pe_hartie(request, inf, data)
        messages.success(request, _("Consemnat: {persoana} a semnat borderoul.").format(persoana=inf.persoana))
    return redirect(reverse("document", args=[doc.pk]) + f"?f={request.POST.get('f', 'toti')}#i{inf.pk}")


@login_required
@require_http_methods(["GET", "POST"])
def borderou_scan(request, pk):
    if request.method == "GET":
        doc = _document(request, pk, lambda u, d: poate(u, "vede_documente_toate"))
        v = doc.versiune_publicata()
        jurnal(request, "document_borderou", f"Deschis borderoul scanat: „{doc.titlu}” v{v.numar}")
        return _fisier(v.borderou_scan if v else None)
    doc = _document(request, pk, lambda u, d: poate(u, "inregistreaza_borderou") and d.publicat)
    v = doc.versiune_publicata()
    form = BorderouForm(request.POST, request.FILES)
    if form.is_valid():
        if v.borderou_scan:
            v.borderou_scan.delete(save=False)
        v.borderou_scan.save(form.cleaned_data["scan"].name, form.cleaned_data["scan"], save=False)
        v.borderou_scan_la = timezone.now()
        v.save(update_fields=["borderou_scan", "borderou_scan_la"])
        jurnal(request, "document_borderou", f"Borderou semnat încărcat: „{doc.titlu}” v{v.numar}")
        messages.success(request, _("Borderoul semnat a fost încărcat."))
    else:
        messages.error(request, " ".join(form.errors.get("scan", [_("Fișier invalid.")])))
    return redirect("document", pk=doc.pk)


# --- Proof of an acknowledgement -------------------------------------------------------

@login_required
@require_GET
def dovada(request, pk, inf_pk):
    doc = _document(request, pk)
    inf = get_object_or_404(Informare.objects.select_related("persoana", "versiune", "verificare"), pk=inf_pk,
                            versiune__document=doc)
    p = permisiuni.persoana(request.user)
    if not poate(request.user, "vede_documente_toate") and (p is None or inf.persoana_id != p.pk):
        raise PermissionDenied
    vf = inf.verificare
    sem = inf.semnatura
    asteptat = inf.versiune.amprenta
    if sem is not None:
        asteptat = hash_cu_semnatura(asteptat, sem.sha256)
    return render(request, "documente/dovada.html", {"sem": sem,
                                                     "sem_integra": sem.integra if sem else None,
        "doc": doc, "inf": inf, "v": inf.versiune, "vf": vf, "nav": "documente",
        "contact": afisare_contact(vf.canal, vf.contact) if vf else "",
        "notificari": inf.notificari.select_related("mesaj").order_by("trimis_la"),
        "integru": vf.calculeaza_hash_dovada() == vf.hash_dovada if vf else None,
        "potrivire": vf.hash_continut == asteptat if vf else None,
    })


# --- Personal link from email / SMS ----------------------------------------------------

def _context_link(request, notif, token, vp=None):
    inf = notif.informare
    v, doc = inf.versiune, inf.versiune.document
    curenta = doc.versiune_publicata()
    activ = doc.publicat and curenta and curenta.pk == v.pk
    if vp is None and activ and doc.cere_confirmare and not inf.confirmat_la:
        vp = flux.pas(request, inf.persoana, **_args_verificare(v))
    return {"doc": doc, "v": v, "inf": inf, "vp": vp, "activ": activ, "public": True,
            "a": Asociatie.curenta(), "pasi": _pasi(inf, doc),
            "actiune": reverse("document_link", args=[token]),
            "url_fisier": reverse("document_link_fisier", args=[token])}


@require_http_methods(["GET", "POST"])
def link(request, token):
    """Personal link: records "opened"; "I acknowledge" still requires the verification code."""
    notif = Notificare.din_token(token)
    if notif is None:
        return render(request, "documente/link_invalid.html", status=404)
    inf = notif.informare
    limba.pentru_vizitator(request, inf.persoana)
    servicii.marcheaza_deschis(inf, notif)
    ctx = _context_link(request, notif, token)
    if request.method == "POST":
        vp = ctx["vp"]
        if vp is None:
            return redirect("document_link", token=token)
        if vp.verificat:
            servicii.confirma(request, inf, vp.verificare, prin_link=True, semnatura_png=vp.semnatura_png)
            messages.success(request, _("Mulțumim! Confirmarea ta e înregistrată în jurnalul asociației."))
            return redirect(reverse("document_link", args=[token]) + "#dovada")
        if vp.redirect:
            return redirect(reverse("document_link", args=[token]) + "#dovada")
    return render(request, "documente/document_cititor.html", ctx)


@require_GET
def link_fisier(request, token):
    notif = Notificare.din_token(token)
    if notif is None:
        raise Http404
    servicii.marcheaza_deschis(notif.informare, notif)
    v = notif.informare.versiune
    return _fisier(v.fisier, v.nume_fisier or None)
