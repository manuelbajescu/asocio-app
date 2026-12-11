import mimetypes
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Max, Prefetch, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from asociatie import permisiuni
from asociatie.audit import jurnal
from asociatie.models import Asociatie
from asociatie.permisiuni import cere, poate

from verificare import flux

from . import cvorum, reguli, servicii
from .forms import (AfisForm, AnulareForm, DocumentForm, HotarareForm, NoteForm, ObservatiiCenzorForm, PropunereForm,
                    PunctForm, PVForm, PVSemnatForm, RsvpForm, SedintaForm, TabelScanForm)
from .models import ConvocareElectronica, DocumentSedinta, Hotarare, Participant, ProcesVerbal, PunctOrdineZi, Sedinta
from django.utils.translation import gettext as _
from core import limba

TPL_FORM = "asociatie/form.html"
CONDUCERE = {permisiuni.PRESEDINTE, permisiuni.COMITET, permisiuni.CENZOR}


# --- Permissions ------------------------------------------------------------------------

def _din_conducere(user):
    return bool(permisiuni.roluri(user) & CONDUCERE)


def vizibila(user, s: Sedinta) -> bool:
    if not s.este_ag:
        return poate(user, "vede_sedinte_comitet")
    if _din_conducere(user):
        return True
    return poate(user, "vede_sedinte") and s.stare != Sedinta.Stare.CIORNA


def poate_edita(user, s: Sedinta) -> bool:
    """Meeting preparation: details, agenda, documents."""
    if s.este_ag:
        return poate(user, "editeaza_ordinea_de_zi")
    return poate(user, "gestioneaza_sedinta_comitet")


def poate_convoca(user, s: Sedinta) -> bool:
    return poate(user, "convoaca_ag" if s.este_ag else "gestioneaza_sedinta_comitet")


def poate_conduce(user, s: Sedinta) -> bool:
    """Check-in, attendance, closing."""
    return poate(user, "inregistreaza_prezenta" if s.este_ag else "gestioneaza_sedinta_comitet")


def _sedinta(request, pk, verificare=vizibila):
    s = get_object_or_404(Sedinta, pk=pk)
    if not request.user.is_authenticated:
        raise PermissionDenied
    if not vizibila(request.user, s) or not verificare(request.user, s):
        raise PermissionDenied
    return s


def _participantul_meu(request, s):
    p = permisiuni.persoana(request.user)
    if p is None:
        return None
    return s.participanti.filter(persoana=p).first()


def _fisier(f, nume=None):
    if not f:
        raise Http404
    tip = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
    return FileResponse(f.open("rb"), content_type=tip, filename=nume)


def _tipuri_permise(user):
    tipuri = []
    if poate(user, "creeaza_sedinta_ag"):
        tipuri += [Sedinta.Tip.AG_ORDINARA, Sedinta.Tip.AG_EXTRAORDINARA]
    if poate(user, "gestioneaza_sedinta_comitet"):
        tipuri.append(Sedinta.Tip.COMITET)
    return tipuri


# --- Meeting list and form ---------------------------------------------------

@cere("vede_sedinte")
@require_GET
def lista(request):
    qs = Sedinta.objects.annotate(n_puncte=Count("puncte", filter=Q(puncte__stare="acceptat"), distinct=True))
    if not poate(request.user, "vede_sedinte_comitet"):
        qs = qs.exclude(tip=Sedinta.Tip.COMITET)
    if not _din_conducere(request.user):
        qs = qs.exclude(stare=Sedinta.Stare.CIORNA)
    acum = timezone.now()
    viitoare = qs.filter(stare__in=["ciorna", "convocata", "in_desfasurare"]).order_by("data_ora")
    trecute = qs.exclude(pk__in=viitoare.values("pk")).select_related("proces_verbal").order_by("-data_ora")
    return render(request, "sedinte/lista.html", {
        "viitoare": viitoare, "trecute": trecute, "acum": acum, "nav": "sedinte",
        "poate_crea": bool(_tipuri_permise(request.user)),
    })


@login_required
@require_http_methods(["GET", "POST"])
def noua(request):
    tipuri = _tipuri_permise(request.user)
    if not tipuri:
        raise PermissionDenied
    tip_initial = request.GET.get("tip") if request.GET.get("tip") in tipuri else tipuri[0]
    form = SedintaForm(request.POST or None, tipuri=tipuri,
                       initial={"tip": tip_initial, "data": timezone.localdate() + timedelta(days=14)})
    if request.method == "POST" and form.is_valid():
        s = form.save(commit=False)
        s.creata_de = request.user
        s.save()
        jurnal(request, "sedinta_creata", f"Ședință nouă (ciornă): {s}")
        messages.success(request, _("Ședința a fost creată ca ciornă. Adaugă ordinea de zi și documentele, apoi convoac-o."))
        return redirect("sedinta", pk=s.pk)
    return render(request, TPL_FORM, {"form": form, "titlu": _("Ședință nouă"), "nav": "sedinte",
                                      "nota": _("Ședința rămâne ciornă, vizibilă doar conducerii, până la convocare.")})


@require_http_methods(["GET", "POST"])
def editeaza(request, pk):
    s = _sedinta(request, pk, poate_edita)
    if not s.editabila:
        raise PermissionDenied
    form = SedintaForm(request.POST or None, instance=s, tipuri=_tipuri_permise(request.user) or [s.tip])
    if request.method == "POST" and form.is_valid():
        form.save()
        jurnal(request, "sedinta_modificata", f"Modificată: {s}")
        if s.stare == Sedinta.Stare.CONVOCATA:
            messages.warning(request, _("Ședința era deja convocată. Dacă s-au schimbat data, ora sau locul, "
                                      "refă afișul și anunță proprietarii."))
        messages.success(request, _("Datele ședinței au fost salvate."))
        return redirect("sedinta", pk=s.pk)
    return render(request, TPL_FORM, {"form": form, "titlu": _("Editează ședința"), "nav": "sedinte"})


# --- Meeting page ------------------------------------------------------------------

def _puncte(s):
    return s.puncte.select_related("propus_de").prefetch_related("documente")


def _randuri_participanti(s):
    participanti = (s.participanti.select_related("persoana")
                    .prefetch_related("apartamente", "apartamente__scara",
                                      Prefetch("convocari", queryset=ConvocareElectronica.objects.select_related("mesaj"))))
    rez = []
    for p in participanti:
        aps = list(p.apartamente.all())
        conv = [c for c in p.convocari.all() if not c.reamintire]
        reamintiri = [c.trimis_la for c in p.convocari.all() if c.reamintire and not c.esuata]
        rez.append({"p": p, "aps": aps, "ap_sort": min((a.numar_sortare for a in aps), default=10**6),
                    "cota": sum((a.cota_parte or 0 for a in aps), 0),
                    "conv": {c.canal: c for c in conv}, "reamintit": max(reamintiri, default=None)})
    rez.sort(key=lambda r: (r["ap_sort"], r["p"].persoana.nume))
    return rez


@require_GET
def sedinta(request, pk):
    s = _sedinta(request, pk)
    if not _din_conducere(request.user):
        return _pagina_proprietar(request, s)
    tab = request.GET.get("tab") or ("prezenta" if s.stare == Sedinta.Stare.IN_DESFASURARE else
                                     "pv" if s.stare == Sedinta.Stare.INCHEIATA else "ordine")
    ctx = {
        "s": s, "tab": tab, "nav": "sedinte",
        "puncte": _puncte(s), "documente_generale": s.documente.filter(punct__isnull=True),
        "poate_edita": poate_edita(request.user, s) and s.editabila,
        "poate_convoca": poate_convoca(request.user, s),
        "poate_conduce": poate_conduce(request.user, s),
        "cvorum_rsvp": cvorum.calculeaza(s, "rsvp"), "cvorum": cvorum.calculeaza(s),
        "nota_legala": reguli.NOTA_LEGALA,
        "termen": reguli.TERMEN_CONVOCARE_ZILE.get(s.tip, 0),
    }
    if s.stare != Sedinta.Stare.CIORNA:
        ctx["st"] = servicii.statistici_convocare(s)
        ctx["neconvocati"] = servicii.persoane_neconvocate(s).count()
    if tab in ("participanti", "prezenta", "convocare"):
        ctx["randuri"] = _randuri_participanti(s)
    if tab == "convocare":
        ctx["filtru"] = request.GET.get("filtru", "")
        if ctx["filtru"] == "neconfirmati":
            ctx["randuri"] = [r for r in ctx["randuri"] if not r["p"].luat_la_cunostinta_la]
        ctx["poate_reaminti"] = servicii.poate_reaminti(s)
    if tab == "pv":
        ctx["pv"] = pv = ProcesVerbal.objects.filter(sedinta=s).first()
        if pv and pv.publicat:
            ctx["semnaturi"] = _semnaturi_pv(pv)
            eu = permisiuni.persoana(request.user)
            ctx["pot_semna_pv"] = (eu is not None and bool(servicii.calitate_pv(eu))
                                   and not any(x.persoana_id == eu.pk for x in ctx["semnaturi"]))
    if tab == "vot":
        from vot.servicii import puncte_cu_vot

        ctx["voturi"] = puncte_cu_vot(s, _participantul_meu(request, s))
    rsvp = dict(s.participanti.exclude(rsvp="").values_list("rsvp").annotate(n=Count("pk")))
    ctx["rsvp"] = rsvp
    ctx["fara_raspuns"] = s.participanti.filter(rsvp="").count()
    ctx["imputerniciri"] = s.participanti.filter(rsvp="reprezentant").count()
    p_meu = _participantul_meu(request, s)
    if p_meu and s.activa:
        ctx["p_meu"] = p_meu
        ctx["form_meu"] = RsvpForm(sedinta=s, participant=p_meu,
                                   initial={"rsvp": p_meu.rsvp, "reprezentant": p_meu.reprezentant})
    return render(request, "sedinte/sedinta.html", ctx)


def _pagina_proprietar(request, s, form=None):
    p = _participantul_meu(request, s)
    servicii.marcheaza_vazut(p)
    if form is None:
        form = RsvpForm(sedinta=s, participant=p,
                        initial={"rsvp": p.rsvp, "reprezentant": p.reprezentant} if p else None)
    pv = ProcesVerbal.objects.filter(sedinta=s, stare=ProcesVerbal.Stare.PUBLICAT).first()
    from vot.servicii import puncte_cu_vot

    voturi = {r["pt"].pk: r for r in puncte_cu_vot(s, p)} if s.stare in ("in_desfasurare", "incheiata") else {}
    puncte = list(_puncte(s).filter(stare="acceptat"))
    for pt in puncte:
        pt.vot_info = voturi.get(pt.pk)
    return render(request, "sedinte/sedinta_proprietar.html", {
        "s": s, "p": p, "form": form, "nav": "sedinte", "puncte": puncte, "primite": _convocari_primite(p),
        "vot_deschis": next((r for r in voturi.values() if r["vp"] and r["vp"].deschis), None),
        "propuneri": s.puncte.exclude(stare="acceptat").filter(propus_de=permisiuni.persoana(request.user)),
        "documente_generale": s.documente.filter(punct__isnull=True),
        "cvorum_rsvp": cvorum.calculeaza(s, "rsvp"), "pv": pv,
        "poate_propune": poate(request.user, "propune_punct") and s.editabila and p is not None,
        "propunere_form": PropunereForm(),
    })


def _convocari_primite(p):
    """Which channels the notice was sent on (first send, no reminders)."""
    if p is None:
        return []
    return list(p.convocari.filter(reamintire=False).select_related("mesaj").order_by("trimis_la"))


@require_GET
def convocare(request, pk):
    """The notice, as a document to read in the app: what, when, where, agenda, documents, how to take part."""
    s = _sedinta(request, pk)
    if s.stare == Sedinta.Stare.CIORNA:
        raise Http404
    p = _participantul_meu(request, s)
    servicii.marcheaza_vazut(p)
    ctx = {"s": s, "p": p, "nav": "sedinte", "a": Asociatie.curenta(), "puncte": _puncte(s).filter(stare="acceptat"),
           "documente_generale": s.documente.filter(punct__isnull=True), "in_cont": True,
           "data_lunga": servicii.data_lunga(s.data_ora), "loc": servicii.loc_si_forma(s),
           "primite": _convocari_primite(p)}
    if settings.ASOCIO_DEMO and p is not None:
        # No emails go out on demo: show the exact text the owner would have received.
        ctx["email_demo"] = servicii._text_email(s, p, f"{settings.ASOCIO_BASE_URL.rstrip('/')}/c/…/",
                                                 Asociatie.curenta().denumire)
    return render(request, "sedinte/convocare.html", ctx)


# --- Agenda ------------------------------------------------------------------

@require_http_methods(["GET", "POST"])
def punct_form(request, pk, punct_pk=None):
    s = _sedinta(request, pk, poate_edita)
    if not s.editabila:
        raise PermissionDenied
    pt = get_object_or_404(PunctOrdineZi, pk=punct_pk, sedinta=s) if punct_pk else None
    form = PunctForm(request.POST or None, instance=pt)
    if request.method == "POST" and form.is_valid():
        pt = form.save(commit=False)
        pt.sedinta = s
        if not punct_pk:
            pt.ordine = (s.puncte.aggregate(m=Max("ordine"))["m"] or 0) + 1
        pt.save()
        jurnal(request, "ordine_de_zi", f"{'Modificat' if punct_pk else 'Adăugat'} pe ordinea de zi a ședinței {s}: {pt.titlu}")
        messages.success(request, _("Ordinea de zi a fost actualizată."))
        return redirect("sedinta", pk=s.pk)
    nota = None
    if s.stare == Sedinta.Stare.CONVOCATA:
        nota = _("Ședința e deja convocată: o schimbare a ordinii de zi trebuie adusă la cunoștința proprietarilor.")
    return render(request, TPL_FORM, {"form": form, "titlu": _("Punct pe ordinea de zi"), "nav": "sedinte", "nota": nota})


@require_POST
def punct_sterge(request, pk, punct_pk):
    s = _sedinta(request, pk, poate_edita)
    pt = get_object_or_404(PunctOrdineZi, pk=punct_pk, sedinta=s)
    if not s.editabila or pt.documente.exists():
        messages.error(request, _("Punctul are documente atașate sau ședința nu mai poate fi modificată."))
        return redirect("sedinta", pk=s.pk)
    jurnal(request, "ordine_de_zi", f"Scos de pe ordinea de zi a ședinței {s}: {pt.titlu}")
    pt.delete()
    _renumeroteaza(s)
    return redirect("sedinta", pk=s.pk)


def _renumeroteaza(s):
    for i, pt in enumerate(s.puncte_acceptate().order_by("ordine", "pk"), 1):
        if pt.ordine != i:
            pt.ordine = i
            pt.save(update_fields=["ordine"])


@require_POST
def punct_muta(request, pk, punct_pk):
    s = _sedinta(request, pk, poate_edita)
    if not s.editabila:
        raise PermissionDenied
    _renumeroteaza(s)
    puncte = list(s.puncte_acceptate().order_by("ordine"))
    idx = next((i for i, x in enumerate(puncte) if x.pk == int(punct_pk)), None)
    if idx is None:
        raise Http404
    j = idx - 1 if request.POST.get("dir") == "sus" else idx + 1
    if 0 <= j < len(puncte):
        a, b = puncte[idx], puncte[j]
        a.ordine, b.ordine = b.ordine, a.ordine
        a.save(update_fields=["ordine"])
        b.save(update_fields=["ordine"])
    return redirect("sedinta", pk=s.pk)


@require_POST
def punct_decizie(request, pk, punct_pk):
    """The board accepts or declines an item proposed by an owner."""
    s = _sedinta(request, pk, poate_edita)
    pt = get_object_or_404(PunctOrdineZi, pk=punct_pk, sedinta=s, stare=PunctOrdineZi.Stare.PROPUS)
    if request.POST.get("decizie") == "accepta":
        pt.stare = PunctOrdineZi.Stare.ACCEPTAT
        pt.ordine = (s.puncte_acceptate().aggregate(m=Max("ordine"))["m"] or 0) + 1
        pt.raspuns = "Preluat pe ordinea de zi."
        messages.success(request, _("Propunerea a fost adăugată pe ordinea de zi."))
    else:
        pt.stare = PunctOrdineZi.Stare.RESPINS
        pt.raspuns = request.POST.get("raspuns", "").strip()[:300] or "Nepreluat pe ordinea acestei ședințe."
        messages.info(request, _("Propunerea a fost marcată ca nepreluată. Proprietarul vede răspunsul."))
    pt.save()
    jurnal(request, "propunere", f"Propunerea „{pt.titlu}” ({s}): {pt.get_stare_display().lower()}",
           persoana=pt.propus_de)
    return redirect("sedinta", pk=s.pk)


@require_POST
def punct_note(request, pk, punct_pk):
    s = _sedinta(request, pk, poate_conduce)
    pt = get_object_or_404(PunctOrdineZi, pk=punct_pk, sedinta=s)
    form = NoteForm(request.POST)
    if form.is_valid() and s.stare in (Sedinta.Stare.IN_DESFASURARE, Sedinta.Stare.INCHEIATA):
        pt.note_secretar = form.cleaned_data["note"]
        pt.save(update_fields=["note_secretar"])
        messages.success(request, _("Notițele la punctul „{titlu}” au fost salvate.").format(titlu=pt.titlu))
    return redirect(f"/sedinte/{s.pk}/?tab=prezenta#punct-{pt.pk}")


@require_POST
def propune(request, pk):
    s = _sedinta(request, pk)
    p = _participantul_meu(request, s)
    if not (poate(request.user, "propune_punct") and s.editabila and p):
        raise PermissionDenied
    form = PropunereForm(request.POST)
    if form.is_valid():
        pt = PunctOrdineZi.objects.create(
            sedinta=s, titlu=form.cleaned_data["titlu"], descriere=form.cleaned_data["descriere"],
            stare=PunctOrdineZi.Stare.PROPUS, propus_de=p.persoana, propus_la=timezone.now(), majoritate="")
        jurnal(request, "propunere", f"{p.persoana.nume_complet} a propus un punct pentru {s}: {pt.titlu}",
               persoana=p.persoana)
        messages.success(request, _("Propunerea ta a fost trimisă conducerii. Vei vedea aici răspunsul."))
    else:
        messages.error(request, _("Scrie pe scurt ce propui."))
    return redirect("sedinta", pk=s.pk)


# --- Documents -------------------------------------------------------------------------

@require_http_methods(["GET", "POST"])
def document_nou(request, pk):
    s = _sedinta(request, pk, poate_edita)
    if s.stare in (Sedinta.Stare.ANULATA,):
        raise PermissionDenied
    form = DocumentForm(request.POST or None, request.FILES or None, sedinta=s,
                        initial={"punct": request.GET.get("punct")})
    if request.method == "POST" and form.is_valid():
        d = form.save(commit=False)
        d.sedinta, d.incarcat_de, d.marime = s, request.user, form.cleaned_data["fisier"].size
        d.save()
        jurnal(request, "document_sedinta", f"Document atașat la {s}: {d.titlu}")
        messages.success(request, _("Documentul a fost atașat."))
        return redirect("sedinta", pk=s.pk)
    return render(request, TPL_FORM, {"form": form, "titlu": _("Atașează un document"), "nav": "sedinte",
                                      "nota": _("Documentele sunt vizibile tuturor celor convocați, după convocare.")})


@require_GET
def document(request, pk, doc_pk):
    s = _sedinta(request, pk)
    d = get_object_or_404(DocumentSedinta, pk=doc_pk, sedinta=s)
    return _fisier(d.fisier)


@require_POST
def document_sterge(request, pk, doc_pk):
    s = _sedinta(request, pk, poate_edita)
    d = get_object_or_404(DocumentSedinta, pk=doc_pk, sedinta=s)
    if s.stare != Sedinta.Stare.CIORNA:
        messages.error(request, _("După convocare, documentele nu se mai șterg (rămân ca dovadă a informării)."))
        return redirect("sedinta", pk=s.pk)
    jurnal(request, "document_sedinta", f"Document șters de la {s}: {d.titlu}")
    d.fisier.delete(save=False)
    d.delete()
    return redirect("sedinta", pk=s.pk)


# --- Notice -------------------------------------------------------------------------

@require_http_methods(["GET", "POST"])
def convoaca(request, pk):
    s = _sedinta(request, pk, poate_convoca)
    if s.stare != Sedinta.Stare.CIORNA:
        return redirect("sedinta", pk=s.pk)
    avertizari = servicii.avertizari_convocare(s)
    if request.method == "POST":
        n, rez = servicii.convoaca(request, s, trimite_electronic=request.POST.get("electronic") == "1")
        text = _("Ședința a fost convocată. {n} persoane sunt în tabelul nominal convocator.").format(n=n)
        if rez:
            text += " " + _("Convocări trimise: {email} pe e-mail, {sms} pe SMS.").format(email=rez["email"], sms=rez["sms"])
            if rez["erori"]:
                messages.error(request, _("{erori} mesaje nu au putut fi trimise. Le poți retrimite din tabul Convocare.").format(erori=rez["erori"]))
        messages.success(request, text)
        return redirect(f"/sedinte/{s.pk}/?tab=convocare")
    previzualizare = servicii._participanti_ag() if s.este_ag else servicii._participanti_comitet()
    cu_acord = 0
    for r in previzualizare:
        if r["persoana"].acorduri.filter(retras_la__isnull=True).exists():
            cu_acord += 1
    return render(request, "sedinte/convoaca.html", {
        "s": s, "avertizari": avertizari, "nav": "sedinte", "n": len(list(previzualizare)), "cu_acord": cu_acord,
        "termen": reguli.TERMEN_CONVOCARE_ZILE.get(s.tip, 0), "nota_legala": reguli.NOTA_LEGALA,
    })


@require_POST
def trimite(request, pk):
    s = _sedinta(request, pk, poate_convoca)
    if s.stare not in (Sedinta.Stare.CONVOCATA,):
        raise PermissionDenied
    noi = servicii.sincronizeaza_participanti(s)
    rez = servicii.trimite_convocari(request, s)
    if rez["email"] or rez["sms"]:
        text = _("Trimise acum: {email} pe e-mail, {sms} pe SMS.").format(email=rez["email"], sms=rez["sms"])
        if noi:
            text += " " + _("{n} proprietari noi au fost adăugați în tabel.").format(n=noi)
        messages.success(request, text)
    else:
        text = _("Nu era nimic de trimis: toți cei cu acord au primit deja convocarea.")
        if noi:
            text += " " + _("{n} proprietari noi au fost adăugați în tabel.").format(n=noi)
        messages.info(request, text)
    if rez["erori"]:
        messages.error(request, _("{erori} mesaje nu au putut fi trimise.").format(erori=rez["erori"]))
    return redirect(f"/sedinte/{s.pk}/?tab=convocare")


def _afis_vizibil(user, s):
    """The board notice is public: anyone with access to the meeting sees it, after the notice is issued."""
    return s.stare != Sedinta.Stare.CIORNA or poate_edita(user, s)


@require_GET
@limba.romana  # official document: always in Romanian
def afis(request, pk):
    s = _sedinta(request, pk, _afis_vizibil)
    return render(request, "sedinte/afis.html", {"s": s, "a": Asociatie.curenta(), "puncte": s.puncte_acceptate(),
                                                 "data_lunga": servicii.data_lunga(s.data_ora),
                                                 "loc": servicii.loc_si_forma(s)})


@require_http_methods(["GET", "POST"])
def afis_inregistreaza(request, pk):
    s = _sedinta(request, pk, poate_convoca)
    form = AfisForm(request.POST or None, request.FILES or None,
                    initial={"afisat_la": s.afis_afisat_la or timezone.localdate()})
    if request.method == "POST" and form.is_valid():
        s.afis_afisat_la = form.cleaned_data["afisat_la"]
        if form.cleaned_data.get("foto"):
            s.afis_foto = form.cleaned_data["foto"]
        s.save()
        jurnal(request, "afis", f"Afișul pentru {s} a fost pus la avizier pe {s.afis_afisat_la:%d.%m.%Y}"
                                + (" (cu fotografie)" if s.afis_foto else ""))
        messages.success(request, _("Afișarea la avizier a fost consemnată."))
        return redirect(f"/sedinte/{s.pk}/?tab=convocare")
    return render(request, TPL_FORM, {"form": form, "titlu": _("Afișul la avizier"), "nav": "sedinte",
                                      "nota": _("Tipărește afișul, pune-l la avizier, apoi consemnează aici data și o fotografie.")})


@require_GET
def afis_foto(request, pk):
    s = _sedinta(request, pk)
    return _fisier(s.afis_foto)


@require_GET
@limba.romana  # official document: always in Romanian
def tabel(request, pk):
    s = _sedinta(request, pk, poate_edita)
    return render(request, "sedinte/tabel.html", {"s": s, "a": Asociatie.curenta(), "randuri": _randuri_participanti(s),
                                                  "data_lunga": servicii.data_lunga(s.data_ora),
                                                  "loc": servicii.loc_si_forma(s)})


@require_http_methods(["GET", "POST"])
def tabel_scan(request, pk):
    s = _sedinta(request, pk, poate_edita)
    if request.method == "GET":
        return _fisier(s.tabel_scan)
    form = TabelScanForm(request.POST, request.FILES)
    if form.is_valid():
        s.tabel_scan = form.cleaned_data["scan"]
        s.tabel_scan_la = timezone.now()
        s.save(update_fields=["tabel_scan", "tabel_scan_la"])
        jurnal(request, "tabel_convocator", f"Tabelul nominal convocator semnat pentru {s} a fost încărcat")
        messages.success(request, _("Tabelul semnat a fost încărcat."))
    else:
        messages.error(request, " ".join(form.errors.get("scan", [])) or _("Alege un fișier."))
    return redirect(f"/sedinte/{s.pk}/?tab=convocare")


@require_POST
def participant_semnat(request, pk, part_pk):
    s = _sedinta(request, pk, poate_edita)
    p = get_object_or_404(Participant, pk=part_pk, sedinta=s)
    p.tabel_semnat_la = None if p.tabel_semnat_la else timezone.now()
    p.save(update_fields=["tabel_semnat_la"])
    jurnal(request, "tabel_convocator", f"{p.persoana.nume_complet}: semnătura în tabelul nominal convocator "
                                        f"pentru {s} {'consemnată' if p.tabel_semnat_la else 'anulată'}",
           persoana=p.persoana)
    return redirect(f"/sedinte/{s.pk}/?tab=convocare#p{p.pk}")


# --- The owner's reply --------------------------------------------------------

@require_POST
def rsvp(request, pk):
    s = _sedinta(request, pk)
    p = _participantul_meu(request, s)
    if p is None or not s.activa:
        raise PermissionDenied
    form = RsvpForm(request.POST, request.FILES, sedinta=s, participant=p)
    if form.is_valid():
        d = form.cleaned_data
        servicii.inregistreaza_rsvp(request, p, d["rsvp"], d.get("reprezentant", "").strip(), d.get("imputernicire"))
        messages.success(request, {"fizic": _("Mulțumim! Te așteptăm la ședință."),
                                   "online": _("Mulțumim! Linkul de participare îl găsești pe această pagină."),
                                   "reprezentant": _("Am notat reprezentantul și împuternicirea."),
                                   "nu": _("Am notat că nu participi.")}[d["rsvp"]])
        return redirect("sedinta", pk=s.pk)
    return _pagina_proprietar(request, s, form)


@require_http_methods(["GET", "POST"])
def participant_rsvp(request, pk, part_pk):
    """The board records an owner's reply (e.g. a proxy brought on paper)."""
    s = _sedinta(request, pk, poate_conduce)
    p = get_object_or_404(Participant, pk=part_pk, sedinta=s)
    form = RsvpForm(request.POST or None, request.FILES or None, sedinta=s, participant=p,
                    initial={"rsvp": p.rsvp, "reprezentant": p.reprezentant})
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        servicii.inregistreaza_rsvp(request, p, d["rsvp"], d.get("reprezentant", "").strip(), d.get("imputernicire"),
                                    in_numele=True)
        messages.success(request, _("Răspunsul lui {nume_complet} a fost înregistrat.").format(nume_complet=p.persoana.nume_complet))
        return redirect(f"/sedinte/{s.pk}/?tab=participanti")
    return render(request, TPL_FORM, {"form": form, "titlu": f"Participarea: {p.persoana.nume_complet}",
                                      "nav": "sedinte", "nota": _("Folosește formularul când proprietarul îți răspunde "
                                      "pe hârtie, la telefon sau la ușă. Răspunsul rămâne în jurnal cu numele tău.")})


@require_GET
def imputernicire(request, pk, part_pk):
    s = _sedinta(request, pk)
    p = get_object_or_404(Participant, pk=part_pk, sedinta=s)
    eu = permisiuni.persoana(request.user)
    if not (_din_conducere(request.user) or p.persoana == eu):
        raise PermissionDenied
    jurnal(request, "imputernicire", f"Împuternicirea lui {p.persoana.nume_complet} pentru {s} a fost deschisă",
           persoana=p.persoana)
    return _fisier(p.imputernicire)


@require_POST
def la_cunostinta(request, pk):
    s = _sedinta(request, pk)
    p = _participantul_meu(request, s)
    if p is None:
        raise PermissionDenied
    if servicii.ia_la_cunostinta(request, p):
        messages.success(request, _("Mulțumim! Am consemnat că ai luat la cunoștință convocarea."))
    else:
        messages.error(request, _("Confirmarea s-a închis: ședința a început sau nu mai e convocată."))
    if request.POST.get("inapoi") == "convocare":
        return redirect("sedinta_convocare", pk=s.pk)
    return redirect("sedinta", pk=s.pk)


@require_POST
def reaminteste(request, pk):
    s = _sedinta(request, pk, poate_convoca)
    if not servicii.poate_reaminti(s):
        messages.error(request, _("Reamintirea se poate trimite doar până la începerea ședinței, cel mult o dată pe zi."))
        return redirect(f"/sedinte/{s.pk}/?tab=convocare")
    rez = servicii.trimite_reamintiri(request, s)
    messages.success(request, _("Reamintire trimisă către {persoane} persoane ({email} pe e-mail, {sms} pe SMS).").format(persoane=rez['persoane'], email=rez['email'], sms=rez['sms']))
    if rez["fara_acord"]:
        messages.info(request, _("{fara_acord} persoane fără acord pentru e-mail sau SMS n-au confirmat și nici n-au semnat tabelul nominal: pentru ele rămâne semnătura pe tabel, la ușă.").format(fara_acord=rez['fara_acord']))
    if rez["erori"]:
        messages.error(request, _("{erori} mesaje nu au putut fi trimise.").format(erori=rez['erori']))
    return redirect(f"/sedinte/{s.pk}/?tab=convocare&filtru=neconfirmati")


@require_http_methods(["GET", "POST"])
def convocare_token(request, token):
    """The link from email / SMS: records "opened" and allows "I acknowledge" without an account."""
    conv = ConvocareElectronica.din_token(token)
    if conv is None:
        return render(request, "sedinte/convocare_invalida.html", status=404)
    s, p = conv.participant.sedinta, conv.participant
    limba.pentru_vizitator(request, p.persoana)
    if not conv.deschis_la:
        conv.deschis_la = timezone.now()
        conv.save(update_fields=["deschis_la"])
    if request.method == "POST":
        if servicii.ia_la_cunostinta(request, p, conv):
            messages.success(request, _("Mulțumim! Am consemnat că ai luat la cunoștință convocarea."))
        else:
            messages.error(request, _("Confirmarea s-a închis: ședința a început sau nu mai e convocată."))
        return redirect("convocare_token", token=token)
    return render(request, "sedinte/convocare_publica.html", {
        "s": s, "p": p, "conv": conv, "a": Asociatie.curenta(),
        "puncte": s.puncte_acceptate().prefetch_related("documente"),
        "documente_generale": s.documente.filter(punct__isnull=True),
        "data_lunga": servicii.data_lunga(s.data_ora), "loc": servicii.loc_si_forma(s),
    })


# --- Running the meeting --------------------------------------------------------

@require_POST
def incepe(request, pk):
    s = _sedinta(request, pk, poate_conduce)
    if s.stare != Sedinta.Stare.CONVOCATA:
        raise PermissionDenied
    servicii.incepe(request, s)
    messages.success(request, _("Check-in deschis. Bifează prezența pe măsură ce sosesc proprietarii."))
    return redirect(f"/sedinte/{s.pk}/?tab=prezenta")


@require_POST
def prezenta(request, pk, part_pk):
    s = _sedinta(request, pk, poate_conduce)
    if s.stare != Sedinta.Stare.IN_DESFASURARE:
        messages.error(request, _("Prezența se înregistrează doar în timpul ședinței."))
        return redirect("sedinta", pk=s.pk)
    p = get_object_or_404(Participant, pk=part_pk, sedinta=s)
    valoare = request.POST.get("prezenta", "")
    if valoare not in ("",) + tuple(Participant.Prezenta.values):
        raise Http404
    if valoare == Participant.Prezenta.REPREZENTANT and not p.reprezentant:
        reprezentant = request.POST.get("reprezentant", "").strip()
        if not reprezentant:
            messages.error(request, _("Scrie numele reprezentantului (și cere împuternicirea semnată)."))
            return redirect(f"/sedinte/{s.pk}/?tab=prezenta#p{p.pk}")
        p.reprezentant = reprezentant
        p.save(update_fields=["reprezentant"])
    if p.semnatura_prezenta_id and valoare != p.prezenta:
        messages.error(request, _("{persoana} a semnat deja lista de prezență; prezența nu se mai poate schimba.").format(
            persoana=p.persoana))
        return redirect(f"/sedinte/{s.pk}/?tab=prezenta#p{p.pk}")
    servicii.inregistreaza_prezenta(request, p, valoare)
    return redirect(f"/sedinte/{s.pk}/?tab=prezenta#p{p.pk}")


SEMNEAZA_PREZENTA = (Participant.Prezenta.FIZIC, Participant.Prezenta.ONLINE)


@require_http_methods(["GET", "POST"])
def prezenta_semneaza(request, pk, part_pk):
    """The participant signs the attendance list: on the board's device at check-in, or on their own phone."""
    s = _sedinta(request, pk)
    p = get_object_or_404(Participant.objects.select_related("persoana"), pk=part_pk, sedinta=s)
    eu = permisiuni.persoana(request.user)
    al_meu = eu is not None and p.persoana_id == eu.pk
    if not (al_meu or poate_conduce(request.user, s)):
        raise PermissionDenied
    inapoi = f"/sedinte/{s.pk}/?tab=prezenta#p{p.pk}" if not al_meu else f"/sedinte/{s.pk}/"
    if p.semnatura_prezenta_id:
        messages.info(request, _("Lista de prezență e deja semnată."))
        return redirect(inapoi)
    if s.stare != Sedinta.Stare.IN_DESFASURARE or p.prezenta not in SEMNEAZA_PREZENTA:
        messages.error(request, _("Lista de prezență se semnează în timpul ședinței, după ce prezența e bifată "
                                  "(fizic sau online). Reprezentanții semnează pe hârtie."))
        return redirect(inapoi)
    vp = flux.pas(request, p.persoana, **servicii.args_prezenta(p))
    if vp.verificat:
        servicii.semneaza_prezenta(request, p, vp.verificare, vp.semnatura_png)
        messages.success(request, _("{persoana} a semnat lista de prezență.").format(persoana=p.persoana))
        return redirect(inapoi)
    if vp.redirect:
        return redirect(request.path)
    return render(request, "sedinte/semneaza.html", {
        "s": s, "nav": "sedinte", "vp": vp, "actiune": request.path, "inapoi": inapoi, "p": p, "al_meu": al_meu,
        "titlu": _("Semnează lista de prezență"),
        "bifa": _("Confirm că sunt prezent(ă) la ședință și semnez lista de prezență."),
        "buton": _("Semnez lista de prezență")})


@require_POST
def incheie(request, pk):
    s = _sedinta(request, pk, poate_conduce)
    if s.stare != Sedinta.Stare.IN_DESFASURARE:
        raise PermissionDenied
    servicii.incheie(request, s)
    messages.success(request, _("Ședința s-a încheiat. Proiectul de proces-verbal a fost generat din datele ședinței."))
    return redirect(f"/sedinte/{s.pk}/?tab=pv")


@require_http_methods(["GET", "POST"])
def anuleaza(request, pk):
    s = _sedinta(request, pk, poate_convoca)
    if not s.editabila:
        raise PermissionDenied
    form = AnulareForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        servicii.anuleaza(request, s, form.cleaned_data["motiv"])
        messages.success(request, _("Ședința a fost anulată. Dacă fusese convocată, anunță proprietarii la avizier."))
        return redirect("sedinta", pk=s.pk)
    return render(request, TPL_FORM, {"form": form, "titlu": _("Anulează ședința"), "nav": "sedinte",
                                      "nota": _("Ședința rămâne în istoric, marcată ca anulată.")})


# --- Minutes ---------------------------------------------------------------

def _pv(request, pk):
    s = _sedinta(request, pk)
    pv = get_object_or_404(ProcesVerbal, sedinta=s)
    if not pv.publicat and not _din_conducere(request.user):
        raise Http404
    return s, pv


@require_http_methods(["GET", "POST"])
def pv_editeaza(request, pk):
    s, pv = _pv(request, pk)
    if pv.publicat or not poate(request.user, "redacteaza_pv"):
        raise PermissionDenied
    form = PVForm(request.POST or None, instance=pv)
    if request.method == "POST" and form.is_valid():
        if request.POST.get("regenereaza") == "1":
            pv.continut = servicii.genereaza_continut_pv(s)
        else:
            pv = form.save(commit=False)
        pv.redactat_de = request.user
        pv.save()
        jurnal(request, "pv", f"Proiectul de proces-verbal pentru {s} a fost modificat")
        messages.success(request, _("Proiectul de proces-verbal a fost salvat."))
        return redirect(f"/sedinte/{s.pk}/?tab=pv")
    return render(request, "sedinte/pv_form.html", {"s": s, "pv": pv, "form": form, "nav": "sedinte"})


@require_http_methods(["GET", "POST"])
def pv_observatii(request, pk):
    s, pv = _pv(request, pk)
    if pv.publicat or not poate(request.user, "observatii_pv"):
        raise PermissionDenied
    form = ObservatiiCenzorForm(request.POST or None, instance=pv)
    if request.method == "POST" and form.is_valid():
        form.save()
        jurnal(request, "pv", f"Cenzorul a adăugat observații la procesul-verbal al ședinței {s}")
        messages.success(request, _("Observațiile au fost salvate."))
        return redirect(f"/sedinte/{s.pk}/?tab=pv")
    return render(request, TPL_FORM, {"form": form, "titlu": _("Observațiile cenzorului"), "nav": "sedinte"})


@require_http_methods(["GET", "POST"])
def hotarare_form(request, pk, h_pk=None):
    s, pv = _pv(request, pk)
    if pv.publicat or not poate(request.user, "redacteaza_pv"):
        raise PermissionDenied
    h = get_object_or_404(Hotarare, pk=h_pk, proces_verbal=pv) if h_pk else None
    form = HotarareForm(request.POST or None, instance=h, sedinta=s)
    if request.method == "POST" and form.is_valid():
        h = form.save(commit=False)
        h.proces_verbal = pv
        h.tip = Hotarare.Tip.HOTARARE_AG if s.este_ag else Hotarare.Tip.DECIZIE_COMITET
        h.save()
        jurnal(request, "pv", f"{'Modificată' if h_pk else 'Adăugată'} în proiectul de PV ({s}): {h.get_tip_display()}")
        return redirect(f"/sedinte/{s.pk}/?tab=pv")
    titlu = _("Hotărâre a adunării generale") if s.este_ag else _("Decizie a comitetului")
    return render(request, TPL_FORM, {"form": form, "titlu": titlu, "nav": "sedinte",
                                      "nota": _("Numărul se atribuie automat la publicarea procesului-verbal.")})


@require_POST
def hotarare_sterge(request, pk, h_pk):
    s, pv = _pv(request, pk)
    if pv.publicat or not poate(request.user, "redacteaza_pv"):
        raise PermissionDenied
    get_object_or_404(Hotarare, pk=h_pk, proces_verbal=pv).delete()
    return redirect(f"/sedinte/{s.pk}/?tab=pv")


@require_POST
def pv_publica(request, pk):
    s, pv = _pv(request, pk)
    if pv.publicat or not poate(request.user, "publica_pv"):
        raise PermissionDenied
    if request.POST.get("confirm") != "1":
        messages.error(request, _("Bifează confirmarea înainte de publicare."))
        return redirect(f"/sedinte/{s.pk}/?tab=pv")
    inr = servicii.publica_pv(request, pv)
    messages.success(request, _("Procesul-verbal a fost publicat și înregistrat în registrul unic cu nr. {numar}.").format(numar=inr.numar))
    return redirect(f"/sedinte/{s.pk}/?tab=pv")


def _semnaturi_pv(pv):
    amprenta = pv.amprenta()
    rez = []
    for sem in pv.semnaturi.select_related("persoana", "verificare__semnatura"):
        sem.valida = servicii.semnatura_valida(sem.verificare, amprenta)
        rez.append(sem)
    return rez


@require_http_methods(["GET", "POST"])
def pv_semneaza(request, pk):
    """A board member signs the published minutes by hand, on screen, with a one-time code."""
    s, pv = _pv(request, pk)
    eu = permisiuni.persoana(request.user)
    if not pv.publicat or eu is None or not servicii.calitate_pv(eu):
        raise PermissionDenied
    inapoi = f"/sedinte/{s.pk}/?tab=pv"
    if pv.semnaturi.filter(persoana=eu).exists():
        messages.info(request, _("Ai semnat deja procesul-verbal."))
        return redirect(inapoi)
    vp = flux.pas(request, eu, **servicii.args_pv(pv))
    if vp.verificat:
        servicii.semneaza_pv(request, pv, eu, vp.verificare, vp.semnatura_png)
        messages.success(request, _("Ai semnat procesul-verbal."))
        return redirect(inapoi)
    if vp.redirect:
        return redirect(request.path)
    return render(request, "sedinte/semneaza.html", {
        "s": s, "nav": "sedinte", "vp": vp, "actiune": request.path, "inapoi": inapoi, "pv": pv, "p": None,
        "calitate": servicii.calitate_pv(eu), "titlu": _("Semnează procesul-verbal"),
        "bifa": _("Am citit procesul-verbal publicat și îl semnez."), "buton": _("Semnez procesul-verbal")})


@require_GET
@limba.romana  # official document: always in Romanian
def pv_tipar(request, pk):
    s, pv = _pv(request, pk)
    return render(request, "sedinte/pv_tipar.html", {
        "s": s, "pv": pv, "a": Asociatie.curenta(), "hotarari": pv.hotarari.select_related("punct"),
        "prezenti": [r for r in _randuri_participanti(s) if r["p"].prezenta],
        "c": cvorum.calculeaza(s), "semnaturi": _semnaturi_pv(pv) if pv.publicat else [],
    })


@require_http_methods(["GET", "POST"])
def pv_semnat(request, pk):
    s, pv = _pv(request, pk)
    if request.method == "GET":
        return _fisier(pv.fisier_semnat)
    if not poate(request.user, "redacteaza_pv"):
        raise PermissionDenied
    form = PVSemnatForm(request.POST, request.FILES)
    if form.is_valid():
        pv.fisier_semnat = form.cleaned_data["fisier"]
        pv.save(update_fields=["fisier_semnat"])
        jurnal(request, "pv", f"Procesul-verbal semnat pentru {s} a fost încărcat")
        messages.success(request, _("Exemplarul semnat a fost încărcat."))
    else:
        messages.error(request, " ".join(form.errors.get("fisier", [])) or _("Alege un fișier."))
    return redirect(f"/sedinte/{s.pk}/?tab=pv")
