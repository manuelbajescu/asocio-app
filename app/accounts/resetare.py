"""Password reset for accounts that are already active.

Two ways in:
- the owner asks on the "Forgot password" page, with the email or phone number they log in with;
  the link goes to that same contact (email or SMS);
- the president sends a link from the person's page (for owners who can't manage on their own).

The answer to a self-service request never says whether an account exists. Each link costs an
email or SMS (billed to the association), so self-service requests are capped per account.
"""
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils import timezone

from .models import ResetareParola
from .notify import trimite_resetare
from .telefon import normalizeaza


def gaseste_cont(identificator: str):
    """The account that logs in with this email or phone number, if any (same lookup as the login)."""
    ident = (identificator or "").strip()
    if not ident:
        return None
    user_model = get_user_model()
    if "@" in ident:
        return user_model.objects.filter(email__iexact=ident).first()
    return user_model.objects.filter(telefon=normalizeaza(ident)).first()


def poate_reseta(user) -> bool:
    """Only active, enrolled accounts. Not-yet-enrolled people need an enrollment link instead."""
    return user is not None and user.is_active and user.has_usable_password()


def in_carantina(user) -> bool:
    """Someone else changed the account's contact recently: no reset links to the new contact yet."""
    from asociatie.models import Persoana

    p = Persoana.objects.filter(utilizator=user).first()
    return p is not None and p.contact_in_carantina


def canale_cont(user):
    """Channels a reset link can go out on: the contacts the account logs in with."""
    return [c for c, contact in (("email", user.email), ("sms", user.telefon)) if contact]


def cere(request, identificator: str):
    """Self-service request. Returns the sent message, or None when nothing was sent (on purpose silent)."""
    from asociatie.audit import jurnal

    user = gaseste_cont(identificator)
    if not poate_reseta(user):
        return None
    if in_carantina(user):
        jurnal(request, "resetare_parola", f"Cerere de resetare a parolei refuzată pentru {user}: contactul a fost "
               "schimbat recent de altcineva (carantină)", utilizator=user)
        return None
    canal = "email" if "@" in identificator else "sms"
    o_zi = timezone.now() - timedelta(days=1)
    recente = ResetareParola.objects.filter(utilizator=user, creata_de__isnull=True, creata_la__gte=o_zi).count()
    if recente >= settings.PASSWORD_RESET_MAX_PER_DAY:
        jurnal(request, "resetare_parola", f"Cerere de resetare a parolei refuzată pentru {user}: limita de "
               f"{settings.PASSWORD_RESET_MAX_PER_DAY} cereri în 24 de ore", utilizator=user)
        return None
    r, token = ResetareParola.creeaza(user, canal)
    m = trimite_resetare(r, token)
    jurnal(request, "resetare_parola", f"{user} a cerut resetarea parolei; link trimis pe {r.get_canal_display()} "
           f"({m.get_stare_display().lower()})", persoana=m.persoana, utilizator=user)
    return m


def trimite_de_presedinte(request, user, canal):
    """The president sends a reset link. Returns (reset, token, message)."""
    from asociatie.audit import jurnal

    if canal not in canale_cont(user):
        raise ValueError("canal")
    if in_carantina(user):
        raise PermissionError("carantina")
    r, token = ResetareParola.creeaza(user, canal, creata_de=request.user)
    m = trimite_resetare(r, token)
    jurnal(request, "resetare_parola", f"Link de resetare a parolei trimis pe {r.get_canal_display()} către "
           f"{user} ({m.get_stare_display().lower()})", persoana=m.persoana)
    return r, token, m


def finalizeaza(request, r, parola):
    """Set the new password and use up the link (and any other open link of the account)."""
    from asociatie.audit import jurnal

    user = r.utilizator
    user.set_password(parola)
    user.save(update_fields=["password"])
    acum = timezone.now()
    r.folosita_la = acum
    r.save(update_fields=["folosita_la"])
    ResetareParola.objects.filter(utilizator=user, folosita_la__isnull=True, expira_la__gt=acum).update(expira_la=acum)
    from asociatie.models import Persoana

    jurnal(request, "resetare_parola", f"{user} și-a setat o parolă nouă cu linkul de resetare",
           persoana=Persoana.objects.filter(utilizator=user).first(), utilizator=user)
