"""Pasul de verificare în pagină, reutilizabil de orice view (document, vot).

Folosire într-un view:

    vp = flux.pas(request, persoana, scop="document_confirmare", obiect="document:5:v2",
                  descriere="Am luat la cunoștință «Regulament», versiunea 2", hash_continut=h,
                  bifa_obligatorie=True)
    if vp.verificat:
        with transaction.atomic():
            servicii.foloseste(vp.verificare)
            ... acțiunea, cu legătura către vp.verificare ...
        return redirect(...)
    if vp.redirect:
        return redirect(request.get_full_path())
    return render(..., {"vp": vp})

Șablonul include `verificare/_pas.html` cu `vp`, `actiune` (URL-ul formularului), `bifa` și `buton`.
Formularul trimite `pas=trimite` (cu `canal`) și apoi `pas=cod` (cu `cod`), sau `pas=renunta`.
"""
from django.conf import settings
from django.contrib import messages

from . import servicii
from .models import Verificare


class Pas:
    def __init__(self):
        self.verificat = False
        self.redirect = False
        self.verificare = None
        self.canale = []
        self.eroare = ""
        self.cod_demo = None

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
    def valabil_minute(self):
        return Verificare.VALABIL_MINUTE


def _cheie(obiect):
    return f"verificare:{obiect}"


def pas(request, persoana, *, scop, obiect, descriere, hash_continut, bifa_obligatorie=False) -> Pas:
    vp = Pas()
    vp.canale = servicii.canale(persoana)
    cheie = _cheie(obiect)
    pk = request.session.get(cheie)
    v = Verificare.objects.filter(pk=pk, persoana=persoana, obiect=obiect).first() if pk else None
    if v is not None and not v.in_asteptare:
        v = None
        request.session.pop(cheie, None)
    vp.verificare = v

    if request.method == "POST":
        actiune = request.POST.get("pas")
        if actiune == "renunta":
            request.session.pop(cheie, None)
            request.session.pop(cheie + ":demo", None)
            vp.verificare, vp.redirect = None, True
        elif actiune == "trimite":
            if bifa_obligatorie and request.POST.get("bifa") != "1":
                vp.eroare = "Bifează întâi că ai citit documentul."
            else:
                try:
                    v, cod = servicii.trimite_cod(request, persoana, canal=request.POST.get("canal", ""), scop=scop,
                                                  obiect=obiect, descriere=descriere, hash_continut=hash_continut)
                except servicii.EroareVerificare as e:
                    vp.eroare = str(e)
                else:
                    request.session[cheie] = v.pk
                    if settings.ASOCIO_DEMO:
                        request.session[cheie + ":demo"] = cod
                    vp.redirect = True
        elif actiune == "cod" and v is not None:
            try:
                servicii.confirma(request, v, request.POST.get("cod", ""), hash_continut)
            except servicii.EroareVerificare as e:
                vp.eroare = str(e)
                if not v.in_asteptare:
                    request.session.pop(cheie, None)
                    vp.verificare = None
                    messages.error(request, vp.eroare)
                    vp.redirect = True
            else:
                request.session.pop(cheie, None)
                request.session.pop(cheie + ":demo", None)
                vp.verificat = True
        elif actiune == "cod":
            messages.error(request, "Codul a expirat. Cere unul nou.")
            vp.redirect = True
    if settings.ASOCIO_DEMO and vp.verificare is not None:
        vp.cod_demo = request.session.get(cheie + ":demo")
    return vp
