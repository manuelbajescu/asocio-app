from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from sedinte.models import PunctOrdineZi, Sedinta
from sedinte.views import _din_conducere, _participantul_meu, _sedinta, poate_conduce
from verificare import flux
from verificare.servicii import EroareVerificare

from . import numarare, reguli, servicii
from .models import Vot, VotPunct
from django.utils.translation import gettext as _


def _punct(request, pk, punct_pk):
    s = _sedinta(request, pk)
    pt = get_object_or_404(PunctOrdineZi, pk=punct_pk, sedinta=s, stare=PunctOrdineZi.Stare.ACCEPTAT,
                           tip=PunctOrdineZi.Tip.VOT)
    return s, pt


def _vp(pt):
    return VotPunct.objects.filter(punct=pt).first()


def _url(s, pt, nume="vot_punct"):
    return reverse(nume, args=[s.pk, pt.pk])


@require_GET
def punct(request, pk, punct_pk):
    """Voting page for the board and auditor: result, voting paths, recording in the room."""
    s, pt = _punct(request, pk, punct_pk)
    if not _din_conducere(request.user):
        return redirect(_url(s, pt, "vot_buletin"))
    vp = _vp(pt)
    unitati = numarare.unitati(s)
    rez = numarare.calculeaza(vp, unitati) if vp else None
    randuri = []
    if vp:
        voturi = {numarare.cheie_vot(v): v for v in
                  vp.voturi_valabile().select_related("participant__persoana", "verificare", "inregistrat_de")}
        filtru = request.GET.get("f", "")
        for u in unitati:
            v = voturi.get(u["cheie"])
            if filtru == "nevotat" and (v or not u["prezent"]):
                continue
            if filtru == "votat" and not v:
                continue
            randuri.append({**u, "vot": v,
                            "reprezentant": next((p.reprezentant for p in u["participanti"]
                                                  if p.prezenta == "reprezentant"), "")})
    p_meu = _participantul_meu(request, s)
    return render(request, "vot/punct.html", {
        "s": s, "pt": pt, "vp": vp, "rez": rez, "randuri": randuri, "nav": "sedinte",
        "nr": servicii.numar_punct(pt), "total_puncte": s.puncte_acceptate().count(),
        "poate_conduce": poate_conduce(request.user, s), "filtru": request.GET.get("f", ""),
        "nota_legala": reguli.NOTA_LEGALA, "nota_absenti": reguli.NOTA_ABSENTI,
        "descriere_majoritate": reguli.descriere(vp.majoritate if vp else (pt.majoritate or "simpla"),
                                                 comitet=not s.este_ag),
        "numarare_text": (vp.get_numarare_display() if vp else
                          dict(VotPunct.Numarare.choices)[servicii._numarare_implicita(s)]),
        "eu_votez": p_meu is not None and p_meu.cu_drept_de_vot,
    })


@require_POST
def deschide(request, pk, punct_pk):
    s, pt = _punct(request, pk, punct_pk)
    if not poate_conduce(request.user, s):
        raise PermissionDenied
    try:
        servicii.deschide(request, pt)
        messages.success(request, _("Votul e deschis. Cei prezenți pot vota din aplicație, cu cod; voturile din sală "
                                  "le consemnezi mai jos."))
    except servicii.EroareVot as e:
        messages.error(request, str(e))
    return redirect(_url(s, pt))


@require_POST
def inchide(request, pk, punct_pk):
    s, pt = _punct(request, pk, punct_pk)
    vp = _vp(pt)
    if not poate_conduce(request.user, s) or vp is None:
        raise PermissionDenied
    rez = servicii.inchide(request, vp)
    messages.success(request, _("Votul s-a închis și s-a înghețat: {text}. Rezultatul intră în procesul-verbal.").format(text=rez.text))
    return redirect(_url(s, pt))


@require_POST
def consemneaza(request, pk, punct_pk):
    s, pt = _punct(request, pk, punct_pk)
    vp = _vp(pt)
    if not poate_conduce(request.user, s) or vp is None:
        raise PermissionDenied
    cheie = request.POST.get("unitate", "")
    try:
        servicii.consemneaza(request, vp, cheie, request.POST.get("optiune", ""))
    except servicii.EroareVot as e:
        messages.error(request, str(e))
    f = request.POST.get("f", "")
    return redirect(_url(s, pt) + (f"?f={f}" if f in ("votat", "nevotat") else "") + f"#u-{cheie}")


@require_http_methods(["GET", "POST"])
def buletin(request, pk, punct_pk):
    """The ballot of the owner (or committee member): choose, receive the code, confirm."""
    s, pt = _punct(request, pk, punct_pk)
    vp = _vp(pt)
    participant = _participantul_meu(request, s)
    url = _url(s, pt, "vot_buletin")
    cheie_opt = f"vot_optiune:{vp.pk}" if vp else ""
    ctx = {"s": s, "pt": pt, "vp": vp, "nav": "sedinte", "participant": participant,
           "nr": servicii.numar_punct(pt), "total_puncte": s.puncte_acceptate().count(),
           "documente": pt.documente.all(), "optiuni": Vot.Optiune.choices,
           "descriere_majoritate": reguli.descriere(vp.majoritate if vp else (pt.majoritate or "simpla"),
                                                    comitet=not s.este_ag),
           "conducere": _din_conducere(request.user)}
    if vp is None:
        return render(request, "vot/buletin.html", ctx)
    ctx["votul_meu"] = votul_meu = servicii.votul_meu(vp, participant)
    ctx["apartamente"] = servicii.apartamente_votant(vp, participant) if participant else []
    if vp.inchis:
        ctx["rez"] = numarare.calculeaza(vp)
        if request.method == "POST":
            messages.error(request, _("Votul pe acest punct s-a închis."))
            return redirect(url)
        return render(request, "vot/buletin.html", ctx)
    ok, motiv = servicii.poate_vota(vp, participant)
    ctx["motiv"] = motiv
    pas = request.POST.get("pas") if request.method == "POST" else None
    in_verificare = request.session.get(f"verificare:vot:{vp.pk}:{participant.pk}") if participant else None
    schimba = request.GET.get("schimba") == "1" or pas or in_verificare
    if not ok or (votul_meu and not schimba):
        if request.method == "POST":
            messages.error(request, motiv or _("Nu s-a putut înregistra votul."))
            return redirect(url)
        return render(request, "vot/buletin.html", ctx)

    # The option chosen at "send" stays in the session until the code is entered: the code is bound to it.
    if pas == "trimite":
        optiune = request.POST.get("optiune", "")
        if optiune not in Vot.Optiune.values:
            messages.error(request, _("Alege o opțiune: Pentru, Împotrivă sau Abținere."))
            return redirect(url + "?schimba=1")
        request.session[cheie_opt] = optiune
    optiune = request.session.get(cheie_opt, "")
    if pas == "cod" and not optiune:
        messages.error(request, _("Alegerea ta nu mai e în sesiune. Alege din nou și cere un cod nou."))
        return redirect(url + "?schimba=1")
    hash_continut = servicii.hash_vot(vp, participant, optiune) if optiune else ""
    vpas = flux.pas(request, participant.persoana, scop="vot", obiect=f"vot:{vp.pk}:{participant.pk}",
                    descriere=servicii.descriere_vot(vp, participant, optiune) if optiune else "",
                    hash_continut=hash_continut)
    if vpas.verificat:
        try:
            servicii.voteaza(request, vp, participant, optiune, vpas.verificare, hash_continut)
        except (servicii.EroareVot, EroareVerificare) as e:
            messages.error(request, str(e))
        else:
            messages.success(request, _("Votul tău e înregistrat și verificat."))
        request.session.pop(cheie_opt, None)
        return redirect(url)
    if vpas.redirect:
        if pas == "renunta":
            request.session.pop(cheie_opt, None)
            return redirect(url + "?schimba=1")
        return redirect(url)
    if vpas.stare == "alege":
        optiune = ""
    ctx.update(vpas=vpas, schimba=True, optiune_aleasa=optiune,
               optiune_aleasa_text=Vot.Optiune(optiune).label if optiune else "")
    return render(request, "vot/buletin.html", ctx)
