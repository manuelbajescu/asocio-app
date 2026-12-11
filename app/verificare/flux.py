"""The in-page verification step, reusable from any view (document, vote).

Usage in a view:

    vp = flux.pas(request, persoana, scop="document_confirmare", obiect="document:5:v2",
                  descriere="Am luat la cunoștință «Regulament», versiunea 2", hash_continut=h,
                  bifa_obligatorie=True)
    if vp.verificat:
        with transaction.atomic():
            servicii.foloseste(vp.verificare)
            ... the action, linked to vp.verificare ...
        return redirect(...)
    if vp.redirect:
        return redirect(request.get_full_path())
    return render(..., {"vp": vp})

The template includes `verificare/_pas.html` with `vp`, `actiune` (the form URL), `bifa` and `buton`.
The form posts `pas=trimite` (with `canal`) and then `pas=cod` (with `cod`), or `pas=renunta`.

With `semnatura=True` the person also draws a handwritten signature before asking for the code
(`semnatura` field, PNG data URL). The PNG waits in the session until the code is confirmed, and the
code is bound to `hash_cu_semnatura(hash_continut, sha256(png))`; after success `vp.semnatura_png`
holds the image and `vp.hash_continut` the bound hash. Save it with `servicii.salveaza_semnatura`.
"""
import base64

from django.conf import settings
from django.contrib import messages
from django.utils import timezone

from . import semnatura as sem
from . import servicii
from .models import Verificare, sha256
from django.utils.translation import gettext as _


class Pas:
    def __init__(self):
        self.verificat = False
        self.redirect = False
        self.verificare = None
        self.canale = []
        self.eroare = ""
        self.cod_demo = None
        self.cere_semnatura = False
        self.semnatura_png = None
        self.hash_continut = ""

    @property
    def stare(self):
        if self.verificat:
            return "verificat"
        return "cod" if self.verificare else "alege"

    @property
    def contact_afisat(self):
        v = self.verificare
        return servicii.afisare_contact(v.canal, v.contact) if v else ""

    @property
    def semnatura_url(self):
        return sem.data_url(self.semnatura_png) if self.semnatura_png else ""

    @property
    def valabil_minute(self):
        return Verificare.VALABIL_MINUTE


def _cheie(obiect):
    return f"verificare:{obiect}"


def _hash(hash_continut, png):
    return sem.hash_cu_semnatura(hash_continut, sha256(png)) if png is not None else hash_continut


def pas(request, persoana, *, scop, obiect, descriere, hash_continut, bifa_obligatorie=False,
        semnatura=False) -> Pas:
    vp = Pas()
    vp.canale = servicii.canale(persoana)
    vp.cere_semnatura = semnatura
    cheie = _cheie(obiect)
    cheie_sem = cheie + ":semnatura"
    png = None
    if semnatura and request.session.get(cheie_sem):
        png = base64.b64decode(request.session[cheie_sem])
    pk = request.session.get(cheie)
    v = Verificare.objects.filter(pk=pk, persoana=persoana, obiect=obiect).first() if pk else None
    if v is not None and not v.in_asteptare:
        v = None
        request.session.pop(cheie, None)
    vp.verificare = v

    if request.method == "POST":
        actiune = request.POST.get("pas")
        if actiune == "renunta":
            for k in (cheie, cheie + ":demo", cheie_sem):
                request.session.pop(k, None)
            vp.verificare, vp.redirect = None, True
        elif actiune == "trimite":
            if bifa_obligatorie and request.POST.get("bifa") != "1":
                vp.eroare = _("Bifează întâi că ai citit documentul.")
            else:
                try:
                    png_nou = sem.din_data_url(request.POST.get("semnatura", "")) if semnatura else None
                    v, cod = servicii.trimite_cod(request, persoana, canal=request.POST.get("canal", ""), scop=scop,
                                                  obiect=obiect, descriere=descriere,
                                                  hash_continut=_hash(hash_continut, png_nou))
                except (servicii.EroareVerificare, sem.SemnaturaInvalida) as e:
                    vp.eroare = str(e)
                else:
                    if semnatura:
                        request.session[cheie_sem] = base64.b64encode(png_nou).decode()
                    request.session[cheie] = v.pk
                    if settings.ASOCIO_DEMO:
                        request.session[cheie + ":demo"] = cod
                    vp.redirect = True
        elif actiune == "cod" and v is not None:
            try:
                if semnatura and png is None:
                    v.expira_la = timezone.now()
                    v.save(update_fields=["expira_la"])
                    raise servicii.EroareVerificare(_("Semnătura s-a pierdut între timp. Semnează din nou și cere un cod nou."))
                servicii.confirma(request, v, request.POST.get("cod", ""), _hash(hash_continut, png))
            except servicii.EroareVerificare as e:
                vp.eroare = str(e)
                if not v.in_asteptare:
                    request.session.pop(cheie, None)
                    vp.verificare = None
                    messages.error(request, vp.eroare)
                    vp.redirect = True
            else:
                for k in (cheie, cheie + ":demo", cheie_sem):
                    request.session.pop(k, None)
                vp.verificat = True
                vp.semnatura_png = png
                vp.hash_continut = _hash(hash_continut, png)
        elif actiune == "cod":
            messages.error(request, _("Codul a expirat. Cere unul nou."))
            vp.redirect = True
    if vp.verificare is not None and not vp.verificat:
        vp.semnatura_png = png
    if settings.ASOCIO_DEMO and vp.verificare is not None:
        vp.cod_demo = request.session.get(cheie + ":demo")
    return vp
