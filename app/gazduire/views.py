from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods, require_safe

from asociatie.models import Asociatie
from asociatie.permisiuni import poate

from . import servicii
from .models import Acceptare


@require_http_methods(["GET", "HEAD", "POST"])
@login_required
def acord(request):
    """The agreement in force: everyone signed in can read it, the president accepts it."""
    a = servicii.curent()
    if a is None:
        raise Http404
    acceptari = list(Acceptare.objects.all())
    acceptata = next((x for x in acceptari if x.versiune == a.versiune), None)
    poate_accepta = acceptata is None and poate(request.user, "accepta_acordul_gazduirii")
    eroare = ""
    if request.method == "POST" and poate_accepta:
        if request.POST.get("amprenta") != a.amprenta:
            eroare = _("Textul s-a schimbat între timp. Citește-l din nou înainte să-l accepți.")
        elif not request.POST.get("accept"):
            eroare = _("Bifează căsuța ca să accepți acordul.")
        else:
            servicii.accepta(request, a)
            messages.success(request, _("Acordul a fost acceptat. Îl găsești oricând în pagina Asociația."))
            return redirect("home")
    elif request.method == "POST":
        return redirect("acord_gazduire")
    return render(request, "gazduire/acord.html", {
        "nav": "asociatie", "acord": a, "acceptata": acceptata, "poate_accepta": poate_accepta, "eroare": eroare,
        "vechi": [x for x in acceptari if x is not acceptata], "date_asociatie": Asociatie.curenta(),
        "fara_fereastra": True,
    })


@require_safe
@login_required
def acceptat(request, pk):
    """The exact text accepted at some point, also after newer versions."""
    return render(request, "gazduire/acceptat.html", {"nav": "asociatie", "x": get_object_or_404(Acceptare, pk=pk)})
