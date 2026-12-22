"""Report a problem, follow your own reports and, for the president, the ones about the building."""
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import F
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from asociatie.audit import jurnal
from asociatie.permisiuni import cere, poate

from . import servicii
from .forms import ProblemaForm
from .models import Problema

BLOC = Problema.Destinatie.BLOC


@require_GET
@login_required
def lista(request):
    primite = None
    if poate(request.user, "rezolva_sesizari"):
        primite = (Problema.objects.filter(destinatie=BLOC)
                   .order_by(F("rezolvata_la").desc(nulls_first=True), "-creata_la")[:200])
    return render(request, "probleme/lista.html", {
        "nav": "probleme", "primite": primite, "ale_mele": Problema.objects.filter(autor=request.user)[:50],
        "poate_raporta": bool(servicii.destinatii(request.user))})


@require_http_methods(["GET", "POST"])
@login_required
def noua(request):
    destinatii = servicii.destinatii(request.user)
    if not destinatii:
        return redirect("probleme")
    form = ProblemaForm(request.POST or None, request.FILES or None, destinatii=destinatii,
                        initial={"de": servicii.pagina_sigura(request.GET.get("de", ""))})
    if request.method == "POST" and form.is_valid():
        if servicii.prea_multe(request.user):
            form.add_error(None, _("Ai trimis deja {n} raportări în ultimele 24 de ore. Încearcă din nou mâine.").format(
                n=servicii.MAX_PE_ZI))
        else:
            d = form.cleaned_data
            p = servicii.raporteaza(request, d["destinatie"], d["text"], d["captura"], d["de"])
            if p.destinatie == BLOC:
                messages.success(request, _("Mulțumim! Sesizarea a ajuns la președinte."))
            elif p.email_stare == Problema.Email.EROARE:
                messages.warning(request, _("Raportul e salvat, dar e-mailul către echipa Asocio nu a plecat. "
                                            "Dacă e urgent, scrie la {email}.").format(email=settings.ASOCIO_SUPPORT_EMAIL))
            elif p.email_stare == Problema.Email.SIMULAT:
                messages.success(request, _("Raportul e salvat. Aici nu se trimit e-mailuri reale."))
            else:
                messages.success(request, _("Mulțumim! Raportul a ajuns la echipa Asocio."))
            return redirect("probleme")
    return render(request, "probleme/noua.html", {"nav": "problema_noua", "form": form,
                                                   "pagina": form["de"].value()})


@require_GET
@login_required
def captura(request, pk):
    p = get_object_or_404(Problema, pk=pk)
    a_mea = p.autor_id == request.user.pk
    if not p.captura or not (a_mea or (p.destinatie == BLOC and poate(request.user, "rezolva_sesizari"))):
        raise Http404
    return FileResponse(p.captura.open("rb"), content_type=servicii.tip_captura(p))


@require_POST
@cere("rezolva_sesizari")
def rezolvata(request, pk):
    """Mark a building report as solved, or open it again."""
    p = get_object_or_404(Problema, pk=pk, destinatie=BLOC)
    if p.rezolvata_la:
        p.rezolvata_la = p.rezolvata_de = None
        actiune, text = "sesizare_redeschisa", f"Sesizarea nr. {p.pk} a fost redeschisă"
    else:
        p.rezolvata_la, p.rezolvata_de = timezone.now(), request.user
        actiune, text = "sesizare_rezolvata", f"Sesizarea nr. {p.pk} a fost marcată rezolvată"
    p.save(update_fields=["rezolvata_la", "rezolvata_de"])
    jurnal(request, actiune, text)
    return redirect("probleme")
