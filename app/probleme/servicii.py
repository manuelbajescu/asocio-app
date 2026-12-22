"""Problem reports: context, delivery by email and hand-over to the hosting console.

About the app: one email to `ASOCIO_SUPPORT_EMAIL` (screenshot attached) and, on hosted instances, the
server's collector takes the report with `manage.py probleme` (no URL, no secret, like `statistici`).
About the building: an email to the president, with a link; the content stays in the instance.
"""
import base64
import logging
import mimetypes
from datetime import timedelta
from email.utils import make_msgid

from django.conf import settings
from django.core.mail import EmailMessage
from django.urls import Resolver404, resolve, reverse
from django.utils import timezone
from django.utils.translation import gettext as _

from accounts.notify import SEMNATURA, trimite
from asociatie.models import Asociatie, Mandat
from asociatie.permisiuni import PRESEDINTE, persoana, poate, rol_principal
from core import limba

from .models import Problema

log = logging.getLogger(__name__)
MAX_PE_ZI = 10


def destinatii(user) -> list[str]:
    """What this user can report. The president gets the building's problems, so doesn't send them to
    themselves; without a support address (self-hosting) there is nobody to send the app's problems to."""
    rez = []
    if settings.ASOCIO_SUPPORT_EMAIL or settings.ASOCIO_DEMO:
        rez.append(Problema.Destinatie.APP.value)
    if not poate(user, "rezolva_sesizari"):
        rez.append(Problema.Destinatie.BLOC.value)
    return rez


def pagina_sigura(cale: str) -> str:
    """The page the report is about: path only, with personal link tokens masked.

    The query string is dropped (searches can hold names) and so is anything that isn't a page of the app.
    """
    cale = (cale or "").split("?")[0].split("#")[0]
    if not cale.startswith("/"):
        return ""
    try:
        m = resolve(cale)
    except Resolver404:
        return ""
    for nume, valoare in m.kwargs.items():
        if "token" in nume:
            cale = cale.replace(str(valoare), "…")
    return cale[:200]


def prea_multe(user) -> bool:
    return Problema.objects.filter(autor=user, creata_la__gte=timezone.now() - timedelta(days=1)).count() >= MAX_PE_ZI


def raporteaza(request, destinatie, text, captura=None, pagina="") -> Problema:
    user = request.user
    p = persoana(user)
    problema = Problema(
        destinatie=destinatie, text=text.strip(), autor=user,
        autor_nume=(p.nume_complet if p else user.get_full_name())[:200],
        autor_contact=user.email or user.telefon or "", rol=rol_principal(user), pagina=pagina_sigura(pagina),
        versiune=settings.ASOCIO_VERSION[:60], browser=request.META.get("HTTP_USER_AGENT", "")[:300])
    if captura:
        problema.captura.save(captura.name, captura, save=False)
    problema.save()
    if destinatie == Problema.Destinatie.APP:
        _trimite_echipei(problema)
    else:
        _anunta_presedintele(problema)
    return problema


def _trimite_echipei(p: Problema):
    """Not through `accounts.notify.trimite`: that log is the association's bill, and this isn't their message.

    The text is for the support team, so it stays in Romanian whatever the reporter's language.
    """
    if not settings.ASOCIO_SUPPORT_EMAIL:
        return
    corp = "\n".join([
        p.text, "", "---",
        f"Asociația: {Asociatie.curenta().denumire} ({settings.ASOCIO_SLUG})",
        f"De la: {p.autor_nume or '(fără nume)'} · {p.autor_contact or 'fără contact'}",
        f"Rol: {p.rol or '-'}",
        f"Pagina: {settings.ASOCIO_BASE_URL.rstrip('/') + p.pagina if p.pagina else '-'}",
        f"Versiunea: {p.versiune}",
        f"Browser: {p.browser or '-'}",
        f"Cod: {p.cod}",
    ])
    try:
        mesaj = EmailMessage(
            subject=f"[{settings.ASOCIO_SLUG}] Problemă: {p.rezumat}", body=corp, to=[settings.ASOCIO_SUPPORT_EMAIL],
            reply_to=[p.autor_contact] if "@" in p.autor_contact else None,
            headers={"Message-ID": make_msgid(domain=settings.ASOCIO_DOMAIN)})
        if p.captura:
            with p.captura.open("rb") as f:
                mesaj.attach(p.captura.name.rsplit("/", 1)[-1], f.read(), tip_captura(p))
        mesaj.send()
        simulat = settings.ASOCIO_DEMO or "console" in settings.EMAIL_BACKEND
        p.email_stare = Problema.Email.SIMULAT if simulat else Problema.Email.TRIMIS
    except Exception:  # noqa: BLE001 - the report is saved; the console still gets it
        log.exception("Raportul %s nu a plecat pe e-mail", p.cod)
        p.email_stare = Problema.Email.EROARE
    p.save(update_fields=["email_stare"])


def _anunta_presedintele(p: Problema):
    """Email each president with an address (no SMS: it costs, and the dashboard shows it too)."""
    link = settings.ASOCIO_BASE_URL.rstrip("/") + reverse("probleme")
    for m in Mandat.objects.filter(Mandat.Q_ACTIV, rol=PRESEDINTE).select_related("persoana__utilizator"):
        dest = m.persoana
        if not dest.email:
            continue
        with limba.pentru_persoana(dest):
            text = "\n\n".join([
                _("Bună ziua, {nume},").format(nume=dest.nume_complet) if dest.nume_complet else _("Bună ziua,"),
                _("{autor} a trimis o sesizare în Asocio:").format(autor=p.autor_nume or _("Un proprietar")),
                p.text, _("O vezi și o marchezi rezolvată aici:") + f"\n{link}", str(SEMNATURA)])
            trimite("email", dest.email, text, subiect=_("Sesizare nouă: {rezumat}").format(rezumat=p.rezumat),
                    scop="sesizare", persoana=dest)


def tip_captura(p: Problema) -> str:
    return mimetypes.guess_type(p.captura.name)[0] or "application/octet-stream"


# --- Hand-over to the hosting console (manage.py probleme) ----------------------------------

def de_preluat():
    """Reports about the app the console hasn't taken yet. Never the building ones; never from the demo,
    whose password is public."""
    if settings.ASOCIO_DEMO:
        return Problema.objects.none()
    return Problema.objects.filter(destinatie=Problema.Destinatie.APP, preluata_la__isnull=True).order_by("creata_la")


def pentru_consola(p: Problema) -> dict:
    captura = None
    if p.captura:
        try:
            with p.captura.open("rb") as f:
                captura = {"tip": tip_captura(p), "base64": base64.b64encode(f.read()).decode()}
        except OSError:  # a missing file must not block the queue
            log.warning("Captura raportului %s lipsește", p.cod)
    return {
        "cod": str(p.cod), "creata_la": timezone.localtime(p.creata_la).isoformat(timespec="seconds"),
        "text": p.text, "autor_nume": p.autor_nume, "autor_contact": p.autor_contact, "rol": p.rol,
        "pagina": p.pagina, "versiune": p.versiune, "browser": p.browser, "email_stare": p.email_stare,
        "captura": captura,
    }
