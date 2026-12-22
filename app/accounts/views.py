import uuid

from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.views import LoginView
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone

from django.conf import settings
from django.views.decorators.http import require_GET, require_http_methods

from . import limitare, resetare
from .forms import InrolareForm, ParolaUitataForm, SetareParolaForm
from .models import Invitatie, ResetareParola
from django.utils.translation import gettext as _


class Autentificare(LoginView):
    """The login page, with throttling of failed attempts (accounts.limitare)."""

    template_name = "accounts/login.html"

    def post(self, request, *args, **kwargs):
        from asociatie.audit import ip_client

        ident = request.POST.get("username", "")
        if limitare.blocat(ident, ip_client(request)):
            form = self.get_form()
            return self.render_to_response(self.get_context_data(form=form, blocat=True,
                                                                  minute=settings.LOGIN_FAILURE_WINDOW_MINUTES),
                                           status=429)
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        limitare.succes(self.request.POST.get("username", ""))
        return super().form_valid(form)

    def form_invalid(self, form):
        from asociatie.audit import ip_client

        limitare.esec(self.request.POST.get("username", ""), ip_client(self.request))
        return super().form_invalid(form)


def inrolare(request, token):
    inv = Invitatie.gaseste_valida(token)
    if inv is None:
        return render(request, "accounts/inrolare_invalida.html", status=410)

    user_model = get_user_model()
    cere_nume = not (inv.persoana.nume_complet if inv.persoana_id else inv.nume.strip())
    form = InrolareForm(request.POST or None, cere_nume=cere_nume)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            inv = Invitatie.objects.select_for_update().get(pk=inv.pk)
            if not inv.este_valida:
                return render(request, "accounts/inrolare_invalida.html", status=410)
            if inv.persoana_id:
                user, eroare = _utilizator_pentru_persoana(user_model, inv.persoana)
                if eroare:
                    form.add_error(None, eroare)
                    return render(request, "accounts/inrolare.html", {"inv": inv, "form": form})
            else:
                user = inv.utilizator or _gaseste_sau_creeaza(user_model, inv)
            if cere_nume:
                user.first_name, user.last_name = form.cleaned_data["prenume"], form.cleaned_data["nume"]
            user.set_password(form.cleaned_data["parola1"])
            user.is_active = True
            user.save()
            inv.utilizator = user
            inv.folosita_la = timezone.now()
            inv.save(update_fields=["utilizator", "folosita_la"])
            _leaga_persoana(user, inv, request)
        login(request, user, backend="accounts.backends.EmailOrPhoneBackend")
        messages.success(request, _("Contul tău e activ. Un ultim pas: alege dacă vrei să primești convocările "
                                  "și hotărârile pe e-mail sau SMS."))
        return redirect("profil")

    return render(request, "accounts/inrolare.html", {"inv": inv, "form": form})


def _gaseste_sau_creeaza(user_model, inv):
    if inv.email:
        user = user_model.objects.filter(email__iexact=inv.email).first()
        if user:
            return user
    if inv.telefon:
        user = user_model.objects.filter(telefon=inv.telefon).first()
        if user:
            return user
    prenume, _, nume = inv.nume.partition(" ")
    return user_model(
        username=uuid.uuid4().hex,
        email=inv.email or None,
        telefon=inv.telefon or None,
        first_name=prenume,
        last_name=nume,
        rol=inv.rol,
    )


def _utilizator_pentru_persoana(user_model, p):
    """Account of a person in the records. Never takes over someone else's account."""
    if p.utilizator_id:
        return p.utilizator, None
    conflict = None
    if p.email and user_model.objects.filter(email__iexact=p.email).exists():
        conflict = _("Există deja un cont cu adresa ta de e-mail. Cere președintelui asociației să verifice "
                     "datele de contact.")
    elif p.telefon and user_model.objects.filter(telefon=p.telefon).exists():
        conflict = _("Există deja un cont cu numărul tău de telefon. Cere președintelui asociației să verifice "
                     "datele de contact.")
    if conflict:
        return None, conflict
    return user_model(
        username=uuid.uuid4().hex, email=p.email or None, telefon=p.telefon or None,
        first_name=p.prenume, last_name=p.nume, rol=user_model.Rol.PROPRIETAR,
    ), None


def _leaga_persoana(user, inv, request):
    """Link the account to the person in the records and, for the first president, create the mandate."""
    from asociatie import permisiuni
    from asociatie.audit import jurnal
    from asociatie.models import Mandat, Persoana

    p = inv.persoana
    if p is None:
        p = Persoana.objects.filter(utilizator=user).first()
        if p is None:
            p = Persoana.objects.create(prenume=user.first_name, nume=user.last_name, email=user.email or "",
                                        telefon=user.telefon or "", utilizator=user)
        if inv.rol == "presedinte" and not Mandat.objects.filter(rol="presedinte", data_sfarsit__isnull=True).exists():
            Mandat.objects.create(persoana=p, rol="presedinte", hotarare="Înrolat la crearea instanței")
    if not p.nume_complet and user.get_full_name():
        p.prenume, p.nume = user.first_name, user.last_name
        p.save(update_fields=["prenume", "nume"])
    if p.utilizator_id != user.pk:
        p.utilizator = user
        p.save(update_fields=["utilizator"])
    permisiuni.sincronizeaza_rol(user)
    jurnal(request, "inrolare", f"{p.nume_complet} și-a activat contul (invitație pe {inv.get_canal_display()})",
           persoana=p, utilizator=user)


# --- Password reset ---------------------------------------------------------------

@require_http_methods(["GET", "POST"])
def parola_uitata(request):
    form = ParolaUitataForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        resetare.cere(request, form.cleaned_data["identificator"])
        # Same answer whether or not an account exists.
        return redirect("parola_uitata_trimis")
    return render(request, "accounts/parola_uitata.html", {"form": form})


@require_GET
def parola_uitata_trimis(request):
    return render(request, "accounts/parola_uitata_trimis.html", {
        "ore": settings.PASSWORD_RESET_LINK_HOURS, "demo": settings.ASOCIO_DEMO})


@require_http_methods(["GET", "POST"])
def parola_noua(request, token):
    from asociatie.models import Persoana
    from core import limba

    r = ResetareParola.gaseste_valida(token)
    if r is None:
        return render(request, "accounts/parola_noua_invalida.html", status=410)
    limba.pentru_vizitator(request, Persoana.objects.filter(utilizator=r.utilizator).first())
    user = r.utilizator
    form = SetareParolaForm(request.POST or None, user=user)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            r = ResetareParola.objects.select_for_update().select_related("utilizator").get(pk=r.pk)
            if not r.este_valida:
                return render(request, "accounts/parola_noua_invalida.html", status=410)
            resetare.finalizeaza(request, r, form.cleaned_data["parola1"])
        login(request, r.utilizator, backend="accounts.backends.EmailOrPhoneBackend")
        messages.success(request, _("Parola a fost schimbată. Ești autentificat cu parola nouă."))
        return redirect("home")
    return render(request, "accounts/parola_noua.html", {"form": form, "cont": user.email or user.telefon})
